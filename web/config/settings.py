"""PostgreSQL-backed local integration; preview_settings remains the separate UI demo."""
import os

from django.core.exceptions import ImproperlyConfigured
from psycopg.conninfo import conninfo_to_dict

from .base import *

try:
    SECRET_KEY = os.environ['DJANGO_SECRET_KEY']
    connection = conninfo_to_dict(os.environ['DATABASE_URL'])
except KeyError as exc:
    raise ImproperlyConfigured('Set DATABASE_URL and DJANGO_SECRET_KEY; see the root README.') from exc

DEBUG = os.environ.get('DJANGO_DEBUG') == '1'
ALLOWED_HOSTS = os.environ.get('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1,[::1]').split(',')
ROOT_URLCONF = 'config.urls_live'
INSTALLED_APPS = ['django.contrib.auth', 'django.contrib.contenttypes', 'django.contrib.sessions',
                  'django.contrib.staticfiles', 'frontend', 'attendance']
MIDDLEWARE = [*MIDDLEWARE[:2], 'django.contrib.auth.middleware.AuthenticationMiddleware', *MIDDLEWARE[2:]]
DATABASES = {'default': {
    'ENGINE': 'django.db.backends.postgresql',
    'NAME': connection.pop('dbname', 'attendance'),
    'USER': connection.pop('user', ''),
    'PASSWORD': connection.pop('password', ''),
    'HOST': connection.pop('host', ''),
    'PORT': connection.pop('port', ''),
    'OPTIONS': {'connect_timeout': 5, **connection},
}}
SESSION_ENGINE = 'django.contrib.sessions.backends.db'
LOGIN_URL = '/login/'
LOGIN_REDIRECT_URL = '/'
LOGOUT_REDIRECT_URL = '/login/'
PRIVATE_MEDIA_ROOT = os.environ.get('PRIVATE_MEDIA_ROOT') or BASE_DIR.parent / 'var' / 'private-media'
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 10}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]
HTTPS_ENABLED = os.environ.get('DJANGO_HTTPS') == '1'
SESSION_COOKIE_SECURE = HTTPS_ENABLED
CSRF_COOKIE_SECURE = HTTPS_ENABLED
SECURE_SSL_REDIRECT = HTTPS_ENABLED
# Direct TLS terminates in the server; never trust client-supplied proxy headers.
SECURE_CONTENT_TYPE_NOSNIFF = True
