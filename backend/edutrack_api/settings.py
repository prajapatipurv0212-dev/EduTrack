import os
from pathlib import Path
from dotenv import load_dotenv
import pymysql

pymysql.install_as_MySQLdb()

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env', override=True)

SECRET_KEY = os.getenv('JWT_SECRET', 'edutrack_django_dev_secret_2026')
DEBUG = os.getenv('NODE_ENV', 'development') != 'production'
ALLOWED_HOSTS = ['*']

INSTALLED_APPS = [
    'django.contrib.contenttypes',
    'django.contrib.auth',
    'corsheaders',
    'rest_framework',
    'apps.auth_users',
    'apps.academics',
    'apps.operations',
    'apps.assessments',
]

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.middleware.common.CommonMiddleware',
]

ROOT_URLCONF = 'edutrack_api.urls'
WSGI_APPLICATION = 'edutrack_api.wsgi.application'

DB_HOST = os.getenv('DB_HOST', '127.0.0.1')
DB_PORT = os.getenv('DB_PORT', '3306')
DB_USER = os.getenv('DB_USER', 'root')
DB_PASSWORD = os.getenv('DB_PASSWORD', '')
DB_NAME = os.getenv('DB_NAME', 'edutrack')
DB_SSL = os.getenv('DB_SSL', 'false').lower() == 'true' or 'tidbcloud.com' in DB_HOST

DB_OPTIONS = {'charset': 'utf8mb4'}
if DB_SSL:
    DB_OPTIONS['ssl'] = {'ssl_mode': 'VERIFY_IDENTITY'}

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.mysql',
        'NAME': DB_NAME,
        'USER': DB_USER,
        'PASSWORD': DB_PASSWORD,
        'HOST': DB_HOST,
        'PORT': DB_PORT,
        'OPTIONS': DB_OPTIONS,
        'CONN_MAX_AGE': 60,
    }
}

# CORS configuration
raw_cors = os.getenv('CORS_ORIGIN', 'http://localhost:5173')
CORS_ALLOWED_ORIGINS = [
    o.strip() if o.strip().startswith(('http://', 'https://')) else f'https://{o.strip()}'
    for o in raw_cors.split(',')
    if o.strip()
]
if 'http://localhost:5173' in CORS_ALLOWED_ORIGINS and 'http://127.0.0.1:5173' not in CORS_ALLOWED_ORIGINS:
    CORS_ALLOWED_ORIGINS.append('http://127.0.0.1:5173')

CORS_ALLOWED_ORIGIN_REGEXES = [
    r'^https://edutrack(?:-[a-z0-9-]+)?\.onrender\.com$',
    r'^https://edutrack(?:-[a-z0-9-]+)?\.vercel\.app$',
]
CORS_ALLOW_CREDENTIALS = True

# JWT configuration
JWT_SECRET = os.getenv('JWT_SECRET', SECRET_KEY)
JWT_EXPIRES_IN = os.getenv('JWT_EXPIRES_IN', '1h')

REST_FRAMEWORK = {
    'URL_FORMAT_OVERRIDE': None,
    'DEFAULT_RENDERER_CLASSES': (
        'rest_framework.renderers.JSONRenderer',
    ),
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'core.authentication.JWTAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    'EXCEPTION_HANDLER': 'core.exceptions.custom_exception_handler',
    'UNAUTHENTICATED_USER': None,
}

# Serve built React frontend in single-service deployments
FRONTEND_DIST_DIR = BASE_DIR.parent / 'frontend' / 'dist'
STATIC_URL = '/assets/'
STATICFILES_DIRS = [FRONTEND_DIST_DIR / 'assets'] if (FRONTEND_DIST_DIR / 'assets').exists() else []
STATIC_ROOT = BASE_DIR / 'staticfiles'

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = False
USE_TZ = True
