"""
Django settings for the galle project.

Configuration comes from environment variables:

GALLE_DEBUG          - "1"/"true" or "0"/"false" (the default)
GALLE_SECRET_KEY     - required when debug is off
GALLE_ALLOWED_HOSTS  - comma separated list of host names
DATABASE_URL         - postgresql://user:password@host/name?sslmode=require
                       When it is not set a sqlite file is used instead:
GALLE_DB_PATH        - path of the sqlite database, db.sqlite3 by default
GALLE_DB_POOLED      - "1" when DATABASE_URL points at a connection pooler
                       (worked out from the host name for Neon)
GALLE_DB_CONN_MAX_AGE - seconds a database connection is kept, 60 by default
GALLE_CSRF_TRUSTED_ORIGINS - comma separated list of origins (optional)
"""

import os
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(name, default):
    value = os.environ.get(name)
    if value is None or value.strip() == '':
        return default
    return value.strip().lower() in ('1', 'true', 'yes', 'on')


def env_list(name):
    return [item.strip() for item in os.environ.get(name, '').split(',') if item.strip()]


# Off unless asked for: a deployment that forgets the variable must not run in debug mode.
DEBUG = env_bool('GALLE_DEBUG', False)

SECRET_KEY = os.environ.get('GALLE_SECRET_KEY')
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured('GALLE_SECRET_KEY must be set when GALLE_DEBUG is off')
    SECRET_KEY = 'dev-only-insecure-key-do-not-use-in-production'

ALLOWED_HOSTS = env_list('GALLE_ALLOWED_HOSTS')
if not ALLOWED_HOSTS and not DEBUG:
    ALLOWED_HOSTS = ['localhost', '127.0.0.1', '[::1]']

CSRF_TRUSTED_ORIGINS = env_list('GALLE_CSRF_TRUSTED_ORIGINS')

# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'pair'
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'pair.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'pair.wsgi.application'

REST_FRAMEWORK = {
    'DEFAULT_RENDERER_CLASSES': (
        'rest_framework.renderers.JSONRenderer',
        'rest_framework.renderers.BrowsableAPIRenderer',
    ),
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework.authentication.SessionAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticatedOrReadOnly',
    ),
}

# Database

def postgres_from_url(url):
    '''
    Database settings from a connection string such as the one Neon hands
    out: postgresql://user:password@host:5432/name?sslmode=require
    '''
    parts = urlsplit(url)
    if parts.scheme not in ('postgres', 'postgresql') or not parts.path.strip('/'):
        raise ImproperlyConfigured(
            'DATABASE_URL must look like postgresql://user:password@host/name')
    host = parts.hostname or ''
    try:
        port = str(parts.port or '')
        max_age = int(os.environ.get('GALLE_DB_CONN_MAX_AGE') or 60)
    except ValueError:
        raise ImproperlyConfigured(
            'The port of DATABASE_URL and GALLE_DB_CONN_MAX_AGE have to be numbers')
    return {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': unquote(parts.path.lstrip('/')),
        'USER': unquote(parts.username or ''),
        'PASSWORD': unquote(parts.password or ''),
        'HOST': host,
        'PORT': port,
        # sslmode, channel_binding and the like are passed on to the driver
        'OPTIONS': dict(parse_qsl(parts.query)),
        # a serverless database is slow to connect to, so keep connections for
        # a while, but check them: it also drops them when it goes to sleep
        'CONN_MAX_AGE': max_age,
        'CONN_HEALTH_CHECKS': True,
        # a pooled endpoint (PgBouncer, "-pooler" at Neon) hands every
        # transaction a different connection, which server side cursors
        # do not survive
        'DISABLE_SERVER_SIDE_CURSORS': env_bool('GALLE_DB_POOLED', '-pooler' in host),
    }


if os.environ.get('DATABASE_URL'):
    DATABASES = {'default': postgres_from_url(os.environ['DATABASE_URL'])}
else:
    # no setup needed for development: a file next to the code
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': os.environ.get('GALLE_DB_PATH') or BASE_DIR / 'db.sqlite3',
        }
    }

DEFAULT_AUTO_FIELD = 'django.db.models.AutoField'

# Password validation

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

LOGIN_URL = '/accounts/login/'
LOGIN_REDIRECT_URL = '/'
LOGOUT_REDIRECT_URL = '/'

# Internationalization

LANGUAGE_CODE = 'en-us'

TIME_ZONE = 'UTC'

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)

STATIC_URL = '/static/'
