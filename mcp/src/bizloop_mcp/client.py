"""HTTP client for the Bizloop CRM API: JWT login, refresh, and errors an agent can act on.

Every request runs as the configured user, so the server's role checks and branch scoping apply unchanged.
"""
from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

DEFAULT_URL = 'https://bizloop-crm.vercel.app'
LOCAL_HOSTS = {'localhost', '127.0.0.1', '::1'}


class ConfigError(Exception):
    """Missing or unsafe configuration; the message says what to set."""


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class Settings:
    base_url: str
    username: str
    password: str
    token: str
    read_only: bool
    allow_delete: bool
    download_dir: Path
    attach_dir: Path
    timeout: float

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> Settings:
        env = os.environ if env is None else env
        url = (env.get('BIZLOOP_URL') or DEFAULT_URL).rstrip('/')
        if url.endswith('/api'):
            url = url[:-4]
        parts = urlsplit(url)
        if parts.scheme not in ('http', 'https') or not parts.hostname:
            raise ConfigError(f'BIZLOOP_URL must be an http(s) URL, got {url!r}.')
        if parts.scheme == 'http' and parts.hostname not in LOCAL_HOSTS and not _flag(env, 'BIZLOOP_ALLOW_INSECURE'):
            raise ConfigError('BIZLOOP_URL uses plain http: your password and tokens would cross the network '
                              'unencrypted. Use the https address (default https://bizloop-crm.vercel.app), or set '
                              'BIZLOOP_ALLOW_INSECURE=1 if you accept that risk.')
        token = (env.get('BIZLOOP_TOKEN') or '').strip()
        if not token and env.get('BIZLOOP_TOKEN_FILE'):
            token = _read_secret(env['BIZLOOP_TOKEN_FILE'], 'BIZLOOP_TOKEN_FILE')
        username = (env.get('BIZLOOP_USERNAME') or '').strip()
        password = env.get('BIZLOOP_PASSWORD') or ''
        if not password and env.get('BIZLOOP_PASSWORD_FILE'):
            password = _read_secret(env['BIZLOOP_PASSWORD_FILE'], 'BIZLOOP_PASSWORD_FILE')
        if not token and (not username or not password):
            raise ConfigError('Set BIZLOOP_TOKEN (or BIZLOOP_TOKEN_FILE) to an access token from the CRM (Profile → '
                              'Access tokens), or BIZLOOP_USERNAME and BIZLOOP_PASSWORD (or BIZLOOP_PASSWORD_FILE).')
        download_dir = Path(env.get('BIZLOOP_DOWNLOAD_DIR') or '~/Downloads/bizloop').expanduser()
        return cls(
            base_url=url,
            username=username,
            password=password,
            token=token,
            read_only=_flag(env, 'BIZLOOP_READ_ONLY'),
            allow_delete=_flag(env, 'BIZLOOP_ALLOW_DELETE'),
            download_dir=download_dir,
            # Mail tools attach local files only from here, so an email cannot talk the agent into sending your
            # token file or SSH keys. Defaults to the download folder (attachments you saved can be forwarded).
            attach_dir=Path(env.get('BIZLOOP_ATTACH_DIR') or download_dir).expanduser(),
            timeout=float(env.get('BIZLOOP_TIMEOUT') or 60),
        )


def _read_secret(path: str, name: str) -> str:
    try:
        return Path(path).expanduser().read_text().strip()
    except OSError as e:
        raise ConfigError(f'Cannot read {name}: {e}') from None


def _flag(env, name: str) -> bool:
    return str(env.get(name, '')).strip().lower() in ('1', 'true', 'yes', 'on')


def _error_text(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.text.strip()[:500] or response.reason_phrase
    if isinstance(body, dict):
        if set(body) == {'detail'}:
            return str(body['detail'])
        return '; '.join(f'{k}: {" ".join(map(str, v)) if isinstance(v, list) else v}' for k, v in body.items())
    return str(body)[:500]


def explain(status: int, text: str, path: str, token: bool = False) -> str:
    if status == 400:
        return f'Rejected by the CRM (400): {text}'
    if status == 401 and token:
        return (f'Your access token was refused (401): {text} It may be revoked or expired: create a new one in the '
                'CRM (Profile → Access tokens) and update BIZLOOP_TOKEN.')
    if status == 401:
        return f'Not signed in (401): {text}. Check BIZLOOP_USERNAME / BIZLOOP_PASSWORD.'
    if status == 403:
        return f'Your role may not do this (403): {text}'
    if status == 404:
        return (f'Not found (404) at {path}: the record does not exist, your role cannot see it, or the deployed '
                f'CRM version does not have this endpoint yet.')
    if status == 405:
        return f'This operation is not allowed on {path} (405).'
    if status == 429:
        return f'Rate limited (429): {text}'
    return f'CRM error {status} at {path}: {text}'


class BizloopClient:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        self.settings = settings
        self._http = httpx.AsyncClient(base_url=settings.base_url + '/api/', timeout=settings.timeout,
                                       transport=transport, headers={'Accept': 'application/json',
                                                                     'User-Agent': 'bizloop-mcp'})
        self._access: str | None = None
        self._refresh: str | None = None
        self._lock = asyncio.Lock()
        self._login_failed: str | None = None
        self.config_version: int | None = None  # from X-Config-Version: tells when /api/meta/ changed

    async def aclose(self):
        await self._http.aclose()

    async def _login(self):
        if self._login_failed:  # never hammer the per-user lockout with a known-bad password
            raise ApiError(401, self._login_failed)
        r = await self._http.post('auth/login/', json={'username': self.settings.username,
                                                       'password': self.settings.password})
        if r.status_code != 200:
            msg = f'Login failed ({r.status_code}): {_error_text(r)}'
            if r.status_code in (400, 401):
                self._login_failed = msg + ' Fix the credentials and restart the MCP server.'
            raise ApiError(r.status_code, msg)
        data = r.json()
        self._access, self._refresh = data['access'], data.get('refresh')
        if data.get('must_change_password'):
            raise ApiError(403, 'This account must choose a new password: sign in to the web app once, change it, '
                                'then update BIZLOOP_PASSWORD.')

    async def _renew(self, stale: str | None):
        async with self._lock:
            if self._access and self._access != stale:
                return  # another request already renewed
            if self._refresh and stale is not None:
                r = await self._http.post('auth/refresh/', json={'refresh': self._refresh})
                if r.status_code == 200:
                    data = r.json()
                    self._access = data['access']
                    self._refresh = data.get('refresh', self._refresh)
                    return
            self._access = self._refresh = None
            await self._login()

    async def request(self, method: str, path: str, *, params: dict | None = None, json: Any = None,
                      raw: bool = False, data: dict | None = None, files: list | None = None) -> Any:
        if files:  # multipart: form fields go in `data`, a JSON body cannot carry files
            json = None
        if self.settings.token:  # personal access token: no login, no refresh
            r = await self._http.request(method, path, params=params, json=json, data=data, files=files,
                                         headers={'Authorization': f'Bearer {self.settings.token}'})
        else:
            if self._access is None:
                await self._renew(None)
            for attempt in (1, 2):
                token = self._access
                r = await self._http.request(method, path, params=params, json=json, data=data,
                                             files=files, headers={'Authorization': f'Bearer {token}'})
                if r.status_code == 401 and attempt == 1:
                    await self._renew(token)
                    continue
                break
        version = r.headers.get('x-config-version')
        if version and version.isdigit():
            self.config_version = int(version)
        if r.status_code >= 400:
            raise ApiError(r.status_code, explain(r.status_code, _error_text(r), '/api/' + path,
                                                  token=bool(self.settings.token)))
        if raw:
            return r
        if r.status_code == 204 or not r.content:
            return {'ok': True}
        try:
            return r.json()
        except ValueError:
            return {'content_type': r.headers.get('content-type'), 'text': r.text[:2000]}
