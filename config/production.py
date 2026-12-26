"""Render production settings; secrets are required, never defaulted."""
from .settings import *
from django.core.exceptions import ImproperlyConfigured
import dj_database_url

DEBUG = False
SECRET_KEY = os.environ['SECRET_KEY']
if len(SECRET_KEY) < 50 or SECRET_KEY.startswith('local-development'):
    raise ImproperlyConfigured('Set a strong production SECRET_KEY')
hostname = os.getenv('RENDER_EXTERNAL_HOSTNAME', '')
ALLOWED_HOSTS = [h.strip() for h in os.getenv('ALLOWED_HOSTS', hostname).split(',') if h.strip()]
if not ALLOWED_HOSTS or '*' in ALLOWED_HOSTS:
    raise ImproperlyConfigured('Set explicit production ALLOWED_HOSTS')
CSRF_TRUSTED_ORIGINS = ['https://' + host for host in ALLOWED_HOSTS]
DATABASES = {'default': dj_database_url.parse(os.environ['DATABASE_URL'], conn_max_age=60, ssl_require=True)}
if DATABASES['default']['ENGINE'] != 'django.db.backends.postgresql':
    raise ImproperlyConfigured('Production requires an external PostgreSQL database')
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 3600
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
SECURE_REFERRER_POLICY = 'same-origin'
STATIC_ROOT = BASE_DIR / 'staticfiles'
MIDDLEWARE.insert(1, 'whitenoise.middleware.WhiteNoiseMiddleware')
MIDDLEWARE.append('moves.middleware.UsageLimitMiddleware')
STORAGES = {
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage'},
    'default': {'BACKEND': 'moves.storage.DisabledUploadStorage'},
}
PRIVATE_UPLOADS_ENABLED = bool(os.getenv('UPLOAD_BUCKET'))
if PRIVATE_UPLOADS_ENABLED:
    if not os.environ.get('UPLOAD_ENDPOINT', '').startswith('https://'):
        raise ImproperlyConfigured('Private uploads require an HTTPS storage endpoint')
    STORAGES['default'] = {'BACKEND': 'storages.backends.s3.S3Storage', 'OPTIONS': {
        'bucket_name': os.environ['UPLOAD_BUCKET'], 'endpoint_url': os.environ['UPLOAD_ENDPOINT'],
        'access_key': os.environ['UPLOAD_ACCESS_KEY'], 'secret_key': os.environ['UPLOAD_SECRET_KEY'],
        'region_name': os.getenv('UPLOAD_REGION', 'auto'), 'default_acl': None,
        'querystring_auth': True, 'file_overwrite': False,
    }}
AI_PROVIDER = os.getenv('AI_PROVIDER', 'openrouter')
if AI_PROVIDER != 'openrouter':
    raise ImproperlyConfigured('The free Render deployment requires OpenRouter')
if not OPENROUTER_API_KEY:
    raise ImproperlyConfigured('Set OPENROUTER_API_KEY before deploying')
if OPENROUTER_MODEL != 'google/gemma-4-31b-it:free':
    raise ImproperlyConfigured('Only the approved free model is enabled')
if not CALENDAR_TOKEN_KEY or len(CALENDAR_TOKEN_KEY) < 32:
    raise ImproperlyConfigured('Set a stable CALENDAR_TOKEN_KEY of at least 32 characters')
GOOGLE_CALENDAR_REDIRECT_URI = os.getenv('GOOGLE_CALENDAR_REDIRECT_URI', 'https://' + ALLOWED_HOSTS[0] + '/calendar/google/callback/')
DATA_UPLOAD_MAX_MEMORY_SIZE = 12 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024
LOGGING = {'version': 1, 'disable_existing_loggers': False,
           'handlers': {'console': {'class': 'logging.StreamHandler'}},
           'root': {'handlers': ['console'], 'level': 'WARNING'}}
