"""Django settings for the Bizloop CRM.

All environment-specific values come from environment variables (see `.env.example`).
"""

import os
import sys
from datetime import timedelta
from pathlib import Path

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(name, default=False):
    return os.environ.get(name, str(default)).lower() in ('1', 'true', 'yes', 'on')


def env_list(name, default=''):
    return [item.strip() for item in os.environ.get(name, default).split(',') if item.strip()]


TESTING = len(sys.argv) > 1 and sys.argv[1] == 'test'
if TESTING:
    os.environ.setdefault('DJANGO_TESTING', '1')

DEBUG = env_bool('DJANGO_DEBUG', False)
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY')
if not SECRET_KEY:
    if DEBUG or os.environ.get('DJANGO_TESTING'):
        SECRET_KEY = 'dev-only-insecure-key-change-me-0123456789abcdef'
    else:
        raise RuntimeError('DJANGO_SECRET_KEY must be set when DJANGO_DEBUG is off')

# localhost is always allowed so container health checks work behind any domain.
ALLOWED_HOSTS = list(dict.fromkeys(env_list('DJANGO_ALLOWED_HOSTS') + ['localhost', '127.0.0.1']))
CSRF_TRUSTED_ORIGINS = env_list('DJANGO_CSRF_TRUSTED_ORIGINS')

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.postgres',
    'corsheaders',
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',  # logout and ended sessions (audit B1-04)
    'django_filters',
    'drf_spectacular',
    'core',
    'crmapp',
    'sales',
    'delivery',
    'finance',
    'notifications',
    'voice',
    'email_inbox',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.gzip.GZipMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

CORS_ALLOWED_ORIGINS = env_list('DJANGO_CORS_ALLOWED_ORIGINS', 'http://localhost:5173')

ROOT_URLCONF = 'simplecrm.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'simplecrm.wsgi.application'

DATABASES = {
    'default': dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=int(os.environ.get('DB_CONN_MAX_AGE', '60')),
        conn_health_checks=True,
    )
}
IS_POSTGRES = DATABASES['default']['ENGINE'].endswith('postgresql')

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 10}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en'
TIME_ZONE = os.environ.get('TIME_ZONE', 'Africa/Algiers')
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
MEDIA_URL = '/media/'
MEDIA_ROOT = Path(os.environ.get('MEDIA_ROOT', BASE_DIR / 'media'))
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {
        'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'
        if os.environ.get('DJANGO_TESTING') else 'whitenoise.storage.CompressedManifestStaticFilesStorage'
    },
}
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 15 * 1024 * 1024

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

REST_FRAMEWORK = {
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'core.authentication.SessionAwareJWTAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_PAGINATION_CLASS': 'core.pagination.StandardPagination',
    'PAGE_SIZE': 25,
    'DEFAULT_FILTER_BACKENDS': [
        'django_filters.rest_framework.DjangoFilterBackend',
        'rest_framework.filters.SearchFilter',
        'rest_framework.filters.OrderingFilter',
    ],
    'DEFAULT_THROTTLE_CLASSES': [
        'rest_framework.throttling.UserRateThrottle',
    ],
    'DEFAULT_THROTTLE_RATES': {
        'user': os.environ.get('THROTTLE_USER', '3000/hour'),
        'login': os.environ.get('THROTTLE_LOGIN', '10/minute'),
        'voice': os.environ.get('THROTTLE_VOICE', '60/hour'),
    },
    # Client IP for throttling = the address our own nginx saw (audit B1-03). nginx appends it to
    # X-Forwarded-For, so a client-sent header cannot pick its bucket. 1 = nginx is the edge; 2 = Caddy/another
    # proxy in front of nginx (BEHIND_PROXY=1).
    # Proxies in front of gunicorn: nginx (1), plus Caddy with the tls profile (2). The client address is read
    # from that position in X-Forwarded-For, so a forged header cannot reset the login throttle (B1-03).
    'NUM_PROXIES': int(os.environ.get('API_PROXY_DEPTH') or (2 if os.environ.get('BEHIND_PROXY') == '1' else 1)),
    'COERCE_DECIMAL_TO_STRING': True,
    'DATETIME_FORMAT': '%Y-%m-%dT%H:%M:%S%z',
}
if DEBUG:
    REST_FRAMEWORK['DEFAULT_AUTHENTICATION_CLASSES'].append(
        'rest_framework.authentication.SessionAuthentication')

# Failed sign-ins per username before the account is locked for LOGIN_LOCKOUT_MINUTES (counted in the
# database, so it holds across gunicorn workers and IPs; audit B1-03).
LOGIN_LOCKOUT_ATTEMPTS = int(os.environ.get('LOGIN_LOCKOUT_ATTEMPTS', '5'))
LOGIN_LOCKOUT_MINUTES = int(os.environ.get('LOGIN_LOCKOUT_MINUTES', '15'))

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=int(os.environ.get('JWT_ACCESS_MINUTES', '30'))),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=int(os.environ.get('JWT_REFRESH_DAYS', '14'))),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'UPDATE_LAST_LOGIN': True,
}

SPECTACULAR_SETTINGS = {
    'TITLE': 'Bizloop CRM API',
    'DESCRIPTION': 'Internal CRM for Bizloop: sales, delivery, finance and notifications.',
    'VERSION': '2.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
    'SERVE_PERMISSIONS': ['rest_framework.permissions.IsAdminUser'] if not DEBUG else [],
}

CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'bizloop',
    }
}

# Security hardening (production)
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SECURE_SSL_REDIRECT = env_bool('DJANGO_SECURE_SSL_REDIRECT', False)
SECURE_REDIRECT_EXEMPT = [r'^api/health/$']
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_HSTS_SECONDS = int(os.environ.get('DJANGO_HSTS_SECONDS', '0'))
SECURE_HSTS_INCLUDE_SUBDOMAINS = SECURE_HSTS_SECONDS > 0
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'
SECURE_REFERRER_POLICY = 'same-origin'

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {'plain': {'format': '%(asctime)s %(levelname)s %(name)s %(message)s'}},
    'handlers': {'console': {'class': 'logging.StreamHandler', 'formatter': 'plain'}},
    'root': {'handlers': ['console'], 'level': os.environ.get('LOG_LEVEL', 'INFO')},
}

# Bizloop integrations
TELEGRAM_BOT_TOKEN = os.environ.get('TELEGRAM_BOT_TOKEN', '')
TELEGRAM_BOT_USERNAME = os.environ.get('TELEGRAM_BOT_USERNAME', '')
TELEGRAM_API_BASE = os.environ.get('TELEGRAM_API_BASE', 'https://api.telegram.org')
DIGEST_TIMES = env_list('DIGEST_TIMES', '10:00,16:00')
# Days without digests (Monday=0 … Sunday=6). Default: Friday and Saturday, the Algerian weekend.
DIGEST_SKIP_WEEKDAYS = [int(d) for d in env_list('DIGEST_SKIP_WEEKDAYS', '4,5')]
APP_PUBLIC_URL = os.environ.get('APP_PUBLIC_URL', 'http://localhost:5173')
VOICE_STT_URL = os.environ.get('VOICE_STT_URL', '')        # whisper.cpp server, e.g. http://whisper:8080
VOICE_LLM_URL = os.environ.get('VOICE_LLM_URL', '')        # llama.cpp server, e.g. http://llm:8080
VOICE_TIMEOUT_SECONDS = int(os.environ.get('VOICE_TIMEOUT_SECONDS', '60'))
USE_X_ACCEL_REDIRECT = env_bool('USE_X_ACCEL_REDIRECT', False)
# Company identity lives in core.CompanySettings (edited in the app), not here (audit F8-01).

RESEND_API_KEY = os.environ.get('RESEND_API_KEY', '')
RESEND_WEBHOOK_SECRET = os.environ.get('RESEND_WEBHOOK_SECRET', '')
# Public address of the mailbox: logos and unsubscribe links in outgoing emails.
MAIL_PUBLIC_URL = os.environ.get('MAIL_PUBLIC_URL', 'https://mail.bizloop.consulting').rstrip('/')
# Email writer: a text model writes, a decision model sorts and checks. Off until AI_API_KEY is set.
AI_API_KEY = os.environ.get('AI_API_KEY', '')
AI_WRITER_URL = os.environ.get('AI_WRITER_URL', 'https://opencode.ai/inference/go/v1/chat/completions')
AI_WRITER_MODEL = os.environ.get('AI_WRITER_MODEL', 'gemini-4-argon')
AI_DECISION_URL = os.environ.get('AI_DECISION_URL', 'https://opencode.ai/inference/go/systemone/v1/systemone')
AI_DECISION_MODEL = os.environ.get('AI_DECISION_MODEL', 'gemini-decision-2')
# Addresses the website's contact form sends from: their Reply-To is the visitor, who becomes the sender in the inbox.
WEBSITE_FORM_SENDERS = [a.strip().lower() for a in
                        os.environ.get('WEBSITE_FORM_SENDERS', 'site@bizloop.consulting').split(',') if a.strip()]
