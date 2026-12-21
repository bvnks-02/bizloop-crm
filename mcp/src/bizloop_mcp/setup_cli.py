"""One-command setup for a teammate: `uvx --refresh --from <source> bizloop-mcp-setup`.

Asks for a personal access token (CRM → Profile → Access tokens), checks it once against the CRM, saves it to a private
file, installs the server as a uv tool and registers it in every agent found on this computer: Claude Code, Claude
Desktop, Cursor, opencode and Codex. `--password` signs in with username and password instead (CRM versions without
access tokens).
"""
from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

from .client import DEFAULT_URL, ApiError, BizloopClient, ConfigError, Settings

REPO = 'git+ssh://git@github.com/bvnks-02/bizloop-crm.git'
NAME = 'bizloop'


def source(ref: str) -> str:
    return f'{REPO}@{ref}#subdirectory=mcp'


def install(src: str) -> Path:
    """Install (or reinstall) the server as a uv tool and return its executable.

    Agents start an installed tool in about a second, with no network. `uvx --from git+...` checks GitHub on every
    start (several seconds), long enough for opencode's protocol probe to time out and the connection to fail.
    """
    uv = shutil.which('uv')
    if not uv:
        sys.exit('uv not found. Install it first: https://docs.astral.sh/uv/getting-started/installation/')
    r = subprocess.run([uv, 'tool', 'install', '--force', '--reinstall', src], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'Installing the server failed:\n{(r.stderr or r.stdout).strip()[-1500:]}\n'
                 'Check that `ssh -T git@github.com` works and that you can read bvnks-02/bizloop-crm.')
    bin_dir = Path(subprocess.run([uv, 'tool', 'dir', '--bin'], capture_output=True, text=True, check=True)
                   .stdout.strip())
    exe = bin_dir / ('bizloop-mcp.exe' if platform.system() == 'Windows' else 'bizloop-mcp')
    if not exe.exists():
        sys.exit(f'Installed, but {exe} is missing.')
    return exe


def config_dir() -> Path:
    if platform.system() == 'Windows':
        return Path(os.environ.get('APPDATA', Path.home() / 'AppData' / 'Roaming')) / 'bizloop'
    return Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'bizloop'


def _save_secret(name: str, value: str) -> Path:
    folder = config_dir()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / name
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f:
        f.write(value)
    if platform.system() != 'Windows':
        os.chmod(folder, 0o700)
        os.chmod(target, 0o600)
    return target


def save_password(password: str) -> Path:
    return _save_secret('password', password)


def save_token(token: str) -> Path:
    return _save_secret('token', token)


async def check_login(env: dict[str, str]) -> dict:
    client = BizloopClient(Settings.from_env(env))
    try:
        return await client.request('GET', 'auth/me/')
    finally:
        await client.aclose()


# --- client configs ------------------------------------------------------------------------------------------

def load_json(path: Path) -> dict | None:
    """The file as a dict; {} when absent; None when it exists but is not plain JSON (we never rewrite those)."""
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding='utf-8') or '{}')
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def write_json(path: Path, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        shutil.copy2(path, path.with_name(path.name + '.bak-bizloop'))
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def merge_mcp_servers(path: Path, command: list[str], env: dict) -> str:
    data = load_json(path)
    if data is None:
        return f'skipped: {path} is not plain JSON; add the block from the README by hand'
    data.setdefault('mcpServers', {})[NAME] = {'command': command[0], 'args': command[1:], 'env': env}
    write_json(path, data)
    return f'updated {path}'


def merge_opencode(path: Path, command: list[str], env: dict) -> str:
    data = load_json(path)
    if data is None:
        return f'skipped: {path} is not plain JSON (comments?); add the block from the README by hand'
    data.setdefault('$schema', 'https://opencode.ai/config.json')
    # protocol=legacy: opencode otherwise probes the 2026-07-28 protocol first with a short timeout; a server still
    # starting misses it, opencode falls back to `initialize` on the same pipe and the connection fails.
    data.setdefault('mcp', {})[NAME] = {'type': 'local', 'command': command, 'environment': env, 'enabled': True,
                                        'protocol': 'legacy'}
    write_json(path, data)
    return f'updated {path}'


def merge_codex(path: Path, command: list[str], env: dict) -> str:
    text = path.read_text(encoding='utf-8') if path.exists() else ''
    if f'[mcp_servers.{NAME}]' in text:
        return f'skipped: {path} already has [mcp_servers.{NAME}]; edit it by hand if the settings changed'
    q = json.dumps  # TOML basic strings accept JSON string escapes
    block = (f'\n[mcp_servers.{NAME}]\ncommand = {q(command[0])}\nargs = [{", ".join(q(a) for a in command[1:])}]\n'
             f'env = {{ {", ".join(f"{k} = {q(v)}" for k, v in env.items())} }}\n')
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        shutil.copy2(path, path.with_name(path.name + '.bak-bizloop'))
    path.write_text(text + block, encoding='utf-8')
    return f'updated {path}'


def claude_desktop_config(home: Path) -> Path:
    system = platform.system()
    if system == 'Darwin':
        return home / 'Library' / 'Application Support' / 'Claude' / 'claude_desktop_config.json'
    if system == 'Windows':
        return Path(os.environ.get('APPDATA', home / 'AppData' / 'Roaming')) / 'Claude' / 'claude_desktop_config.json'
    return home / '.config' / 'Claude' / 'claude_desktop_config.json'


def register_claude_code(command: list[str], env: dict) -> str:
    claude = shutil.which('claude')
    subprocess.run([claude, 'mcp', 'remove', NAME, '-s', 'user'], capture_output=True)
    args = [claude, 'mcp', 'add', NAME, '-s', 'user']
    for k, v in env.items():
        args += ['-e', f'{k}={v}']
    r = subprocess.run(args + ['--', *command], capture_output=True, text=True)
    if r.returncode != 0:
        return f'failed: {(r.stderr or r.stdout).strip()[:300]}'
    return 'added for all projects (claude mcp get bizloop)'


def detect(home: Path) -> dict[str, bool]:
    oc = Path(os.environ.get('XDG_CONFIG_HOME') or home / '.config') / 'opencode'
    return {
        'claude-code': bool(shutil.which('claude')),
        'claude-desktop': claude_desktop_config(home).parent.exists(),
        'cursor': (home / '.cursor').exists(),
        'opencode': bool(shutil.which('opencode')) or oc.exists(),
        'codex': bool(shutil.which('codex')) or (home / '.codex').exists(),
    }


def register(client: str, home: Path, command: list[str], env: dict) -> str:
    if client == 'claude-code':
        return register_claude_code(command, env)
    if client == 'claude-desktop':
        return merge_mcp_servers(claude_desktop_config(home), command, env)
    if client == 'cursor':
        return merge_mcp_servers(home / '.cursor' / 'mcp.json', command, env)
    if client == 'opencode':
        folder = Path(os.environ.get('XDG_CONFIG_HOME') or home / '.config') / 'opencode'
        if (folder / 'opencode.jsonc').exists() and not (folder / 'opencode.json').exists():
            return f'skipped: {folder / "opencode.jsonc"} has comments; add the block from the README by hand'
        return merge_opencode(folder / 'opencode.json', command, env)
    if client == 'codex':
        return merge_codex(home / '.codex' / 'config.toml', command, env)
    raise ValueError(client)


# --- main ----------------------------------------------------------------------------------------------------

def main(argv: list[str] | None = None):
    p = argparse.ArgumentParser(prog='bizloop-mcp-setup', description=__doc__.split('\n\n')[0])
    p.add_argument('--password', action='store_true',
                   help='sign in with username and password instead of an access token')
    p.add_argument('--username', help='CRM username or email, with --password (asked if left out)')
    p.add_argument('--url', default=DEFAULT_URL, help=f'CRM address (default {DEFAULT_URL})')
    p.add_argument('--ref', default='main', help='git branch or tag of the MCP to run (default main)')
    p.add_argument('--source', help=argparse.SUPPRESS)  # local path, for testing
    p.add_argument('--read-only', action='store_true', help='register the server read-only')
    p.add_argument('--clients', help='comma list among claude-code,claude-desktop,cursor,opencode,codex '
                                     '(default: every one found on this computer)')
    p.add_argument('--skip-check', action='store_true', help='do not test the login (offline setup)')
    a = p.parse_args(argv)

    home = Path.home()
    env = {}
    if a.password:
        print('Bizloop CRM MCP setup. Your password is stored only on this computer.\n')
        env['BIZLOOP_USERNAME'] = (a.username or input('CRM username or email: ')).strip()
        secret, secret_var = getpass.getpass('CRM password (hidden): '), 'BIZLOOP_PASSWORD'
    else:
        print('Bizloop CRM MCP setup. Create an access token in the CRM first: Profile → Access tokens → New token.\n'
              'The token is stored only on this computer.\n')
        secret, secret_var = getpass.getpass('Paste your access token (hidden): ').strip(), 'BIZLOOP_TOKEN'
    if a.url.rstrip('/') != DEFAULT_URL:
        env['BIZLOOP_URL'] = a.url.rstrip('/')
    if a.read_only:
        env['BIZLOOP_READ_ONLY'] = '1'

    if not a.skip_check:
        print('Checking the login once...')
        try:
            me = asyncio.run(check_login({**env, secret_var: secret}))
        except (ConfigError, ApiError) as e:
            sys.exit(f'Login check failed, nothing was changed: {e}')
        except Exception as e:  # network
            sys.exit(f'Could not reach {a.url}: {type(e).__name__}: {e}. Nothing was changed.')
        who = ' '.join(filter(None, [me.get('first_name'), me.get('last_name')])) or me.get('username')
        print(f'OK: signed in as {who} ({me.get("role", "?")}).')

    if a.password:
        saved = save_password(secret)
        env['BIZLOOP_PASSWORD_FILE'] = str(saved)
    else:
        saved = save_token(secret)
        env['BIZLOOP_TOKEN_FILE'] = str(saved)
    print(f'Saved to {saved} (only you can read it).\n')

    print(f'Installing the server from {a.ref}...')
    command = [str(install(a.source or source(a.ref)))]
    print(f'Installed: {command[0]}')
    found = detect(home)
    wanted = [c.strip() for c in a.clients.split(',')] if a.clients else [c for c, ok in found.items() if ok]
    if not wanted:
        print('No supported agent found. Add the server by hand with the README blocks, using:')
        print('  command:', ' '.join(command))
        print('  env:', json.dumps(env))
        return
    for c in wanted:
        try:
            print(f'- {c}: {register(c, home, command, env)}')
        except Exception as e:
            print(f'- {c}: failed: {e}')
    print('\nRestart Claude Desktop / Cursor / opencode if they are open, then ask your agent: '
          '"Using bizloop, what are my open tasks?"')
    print('Update later with: uv tool upgrade bizloop-mcp')


if __name__ == '__main__':
    main()
