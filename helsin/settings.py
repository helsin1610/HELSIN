"""HELSIN Django settings.

All deployment-specific values (secret key, debug flag, database credentials, API keys)
are read from environment variables, optionally loaded from a local ``.env`` file.
Nothing secret is stored in this file.  See ``.env.example`` for the variable list.
"""
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


# --------------------------------------------------------------------------- env helpers
def _load_env_file(path):
    """Minimal ``.env`` loader (KEY=VALUE lines).  Real environment variables win."""
    if not path.exists():
        return
    for raw in path.read_text(encoding='utf-8-sig').splitlines():
        line = raw.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, _, value = line.partition('=')
        value = value.strip()
        if ' #' in value and not value.startswith(('"', "'")):
            value = value.split(' #', 1)[0].strip()
        value = value.strip('"').strip("'")
        os.environ.setdefault(key.strip(), value)


def env(name, default=''):
    return os.environ.get(name, default)


def env_bool(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {'1', 'true', 'yes', 'on'}


def env_list(name, default=''):
    return [item.strip() for item in env(name, default).split(',') if item.strip()]


_load_env_file(BASE_DIR / '.env')

# --------------------------------------------------------------------------- core
DEBUG = env_bool('HELSIN_DEBUG', False)

SECRET_KEY = env('HELSIN_SECRET_KEY')
if not SECRET_KEY:
    if DEBUG:
        # Development-only fallback.  Never used when HELSIN_DEBUG=0.
        SECRET_KEY = 'django-insecure-helsin-local-development-key-change-before-deploying'
    else:
        raise ImproperlyConfigured('HELSIN_SECRET_KEY must be set when HELSIN_DEBUG=0.')

ALLOWED_HOSTS = env_list('HELSIN_ALLOWED_HOSTS', '127.0.0.1,localhost')
CSRF_TRUSTED_ORIGINS = env_list('HELSIN_CSRF_TRUSTED_ORIGINS')

INSTALLED_APPS = [
    'django.contrib.admin', 'django.contrib.auth', 'django.contrib.contenttypes',
    'django.contrib.sessions', 'django.contrib.messages', 'django.contrib.staticfiles',
    'rest_framework',
    'products', 'accounts',
    'engagement', 'agent', 'dashboard', 'api',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware', 'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.locale.LocaleMiddleware', 'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware', 'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware', 'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'helsin.middleware.SecurityHeadersMiddleware',
]
ROOT_URLCONF = 'helsin.urls'
TEMPLATES = [{
    'BACKEND': 'django.template.backends.django.DjangoTemplates',
    'DIRS': [BASE_DIR / 'templates'],
    'APP_DIRS': True,
    'OPTIONS': {'context_processors': [
        'django.template.context_processors.request',
        'django.contrib.auth.context_processors.auth',
        'django.contrib.messages.context_processors.messages',
        'products.context_processors.store',
    ]},
}]
WSGI_APPLICATION = 'helsin.wsgi.application'

# --------------------------------------------------------------------------- database
# PostgreSQL is the operational database.  SQLite stays available only as an additional,
# explicitly selected test configuration (HELSIN_DB_ENGINE=sqlite) and as the *source* of
# the one-time data migration (the ``legacy_sqlite`` alias, see the migrate_sqlite_to_postgres command).
_db_engine = env('HELSIN_DB_ENGINE', 'postgres').lower()
if _db_engine == 'sqlite':
    DATABASES = {'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': env('HELSIN_SQLITE_PATH') or (BASE_DIR / 'db.sqlite3'),
    }}
elif _db_engine in {'postgres', 'postgresql'}:
    DATABASES = {'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': env('HELSIN_DB_NAME', 'helsin'),
        'USER': env('HELSIN_DB_USER', 'helsin_app'),
        'PASSWORD': env('HELSIN_DB_PASSWORD'),
        'HOST': env('HELSIN_DB_HOST', '127.0.0.1'),
        'PORT': env('HELSIN_DB_PORT', '5432'),
        'CONN_MAX_AGE': 60,
        'CONN_HEALTH_CHECKS': True,
        'OPTIONS': {'connect_timeout': 5},
        'TEST': {'NAME': 'test_' + env('HELSIN_DB_NAME', 'helsin')},
    }}
else:
    raise ImproperlyConfigured(f'Unsupported HELSIN_DB_ENGINE: {_db_engine!r}')

DATABASES['legacy_sqlite'] = {
    'ENGINE': 'django.db.backends.sqlite3',
    'NAME': env('HELSIN_LEGACY_SQLITE_PATH') or (BASE_DIR / 'db.sqlite3'),
}

# --------------------------------------------------------------------------- auth & sessions
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 8}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]
LOGIN_URL = 'accounts:login'
LOGIN_REDIRECT_URL = 'home'
LOGOUT_REDIRECT_URL = 'home'

SESSION_COOKIE_AGE = 60 * 60 * 24 * 14      # carts persist for two weeks
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'

# --------------------------------------------------------------------------- i18n
LANGUAGE_CODE = 'fa-ir'
TIME_ZONE = 'Asia/Tehran'
USE_I18N = True
USE_TZ = True

# --------------------------------------------------------------------------- static & media
STATIC_URL = 'static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
FILE_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
MAX_UPLOAD_IMAGE_BYTES = 2 * 1024 * 1024

# --------------------------------------------------------------------------- caching (rate limits)
# Per-process local-memory cache is enough for a single-process deployment.  With several
# worker processes switch to a shared backend (database or Redis) -- see docs/OPERATIONS.md.
CACHES = {'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'helsin-default'}}

# --------------------------------------------------------------------------- security hardening
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'same-origin'
X_FRAME_OPTIONS = 'DENY'
if not DEBUG:
    SECURE_SSL_REDIRECT = env_bool('HELSIN_SSL_REDIRECT', True)
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(env('HELSIN_HSTS_SECONDS', '31536000'))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True

# --------------------------------------------------------------------------- store configuration
# Money convention: every amount is stored and displayed in TOMAN as a whole number
# (DecimalField, max_digits=14, decimal_places=0).  See docs/MONEY_CONVENTION.md.
HELSIN_CURRENCY_LABEL = 'تومان'
HELSIN_LOW_STOCK_THRESHOLD = 5
HELSIN_MAX_CART_QUANTITY = 99
HELSIN_MAX_COMPARE_ITEMS = 4
HELSIN_REVIEWS_REQUIRE_PURCHASE = False   # True: only verified buyers may review (otherwise reviews are flagged instead)
# Shipping policy -- SAMPLE demonstration values, not real carrier prices.
HELSIN_SHIPPING_METHODS = {
    'standard': {'title': 'ارسال استاندارد (نمونه)', 'fee': 60000, 'free_over': 2000000},
    'express': {'title': 'ارسال سریع (نمونه)', 'fee': 120000, 'free_over': None},
}
HELSIN_DEFAULT_SHIPPING_METHOD = 'standard'
HELSIN_SANDBOX_PAYMENT = env_bool('HELSIN_SANDBOX_PAYMENT', DEBUG)

# --------------------------------------------------------------------------- AI agent
HELSIN_AGENT = {
    'PROVIDER': env('HELSIN_AGENT_PROVIDER', 'local'),          # local | anthropic
    'API_KEY': env('HELSIN_AGENT_API_KEY'),
    'MODEL': env('HELSIN_AGENT_MODEL', 'claude-sonnet-5-5'),
    'TIMEOUT_SECONDS': 15,
    'MAX_STEPS': 4,                  # tool-calling loop bound
    'MAX_TOOL_CALLS': 6,
    'MAX_MESSAGE_CHARS': 500,
    'MAX_HISTORY_TURNS': 8,
    'MAX_OUTPUT_TOKENS': 700,
    'RATE_LIMIT_USER': (20, 300),    # messages per window seconds (authenticated)
    'RATE_LIMIT_ANON': (10, 300),    # per IP when anonymous
}

# --------------------------------------------------------------------------- REST framework
REST_FRAMEWORK = {
    'DEFAULT_RENDERER_CLASSES': ['rest_framework.renderers.JSONRenderer'],
    'DEFAULT_PARSER_CLASSES': ['rest_framework.parsers.JSONParser'],
    'DEFAULT_PERMISSION_CLASSES': ['rest_framework.permissions.IsAuthenticatedOrReadOnly'],
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 12,
    'DEFAULT_THROTTLE_CLASSES': ['rest_framework.throttling.AnonRateThrottle', 'rest_framework.throttling.UserRateThrottle'],
    'DEFAULT_THROTTLE_RATES': {'anon': '120/min', 'user': '240/min', 'agent': '20/min'},
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework.authentication.SessionAuthentication',
    ],
}

# --------------------------------------------------------------------------- logging
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {'plain': {'format': '%(asctime)s %(levelname)s %(name)s %(message)s'}},
    'handlers': {'console': {'class': 'logging.StreamHandler', 'formatter': 'plain'}},
    'loggers': {
        'helsin': {'handlers': ['console'], 'level': 'INFO', 'propagate': False},
        'django.security': {'handlers': ['console'], 'level': 'WARNING', 'propagate': False},
    },
}
