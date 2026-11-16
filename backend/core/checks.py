"""Deployment checks shown by `manage.py check --deploy`."""
from django.conf import settings
from django.core.checks import Warning, register


@register(deploy=True)
def public_url_is_https(app_configs, **kwargs):
    # Links in Telegram messages and e-mails are built from APP_PUBLIC_URL (audit B1-07).
    if not settings.DEBUG and not settings.APP_PUBLIC_URL.startswith('https://'):
        return [Warning('APP_PUBLIC_URL is not HTTPS; links sent by Telegram would open over plain HTTP.',
                        hint='Use the tls profile with a domain and set APP_PUBLIC_URL=https://<domain>.',
                        id='bizloop.W001')]
    return []
