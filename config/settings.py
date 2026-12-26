import os
from pathlib import Path
from dotenv import load_dotenv
BASE_DIR=Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR/'.env')
SECRET_KEY=os.environ.get('SECRET_KEY','local-development-only-replace-before-deploying')
DEBUG=os.environ.get('DEBUG','true').lower()=='true'
ALLOWED_HOSTS=os.environ.get('ALLOWED_HOSTS','localhost,127.0.0.1,testserver').split(',')
INSTALLED_APPS=['django.contrib.admin','django.contrib.auth','django.contrib.contenttypes','django.contrib.sessions','django.contrib.messages','django.contrib.staticfiles','moves']
MIDDLEWARE=['django.middleware.security.SecurityMiddleware','django.contrib.sessions.middleware.SessionMiddleware','django.middleware.common.CommonMiddleware','django.middleware.csrf.CsrfViewMiddleware','django.contrib.auth.middleware.AuthenticationMiddleware','django.contrib.messages.middleware.MessageMiddleware','django.middleware.clickjacking.XFrameOptionsMiddleware']
ROOT_URLCONF='config.urls'
TEMPLATES=[{'BACKEND':'django.template.backends.django.DjangoTemplates','DIRS':[BASE_DIR/'templates'],'APP_DIRS':True,'OPTIONS':{'context_processors':['django.template.context_processors.request','django.contrib.auth.context_processors.auth','django.contrib.messages.context_processors.messages','moves.navigation.navigation_state']}}]
WSGI_APPLICATION='config.wsgi.application'
DATABASES={'default': {'ENGINE':'django.db.backends.postgresql','NAME':os.getenv('POSTGRES_DB','moving'),'USER':os.getenv('POSTGRES_USER','moving'),'PASSWORD':os.getenv('POSTGRES_PASSWORD','moving-local-only'),'HOST':os.getenv('POSTGRES_HOST','localhost'),'PORT':os.getenv('POSTGRES_PORT','5432')}}
if os.getenv('USE_SQLITE')=='1': DATABASES={'default':{'ENGINE':'django.db.backends.sqlite3','NAME':BASE_DIR/'db.sqlite3'}}
AUTH_PASSWORD_VALIDATORS=[{'NAME':'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},{'NAME':'django.contrib.auth.password_validation.MinimumLengthValidator'},{'NAME':'django.contrib.auth.password_validation.CommonPasswordValidator'},{'NAME':'django.contrib.auth.password_validation.NumericPasswordValidator'}]
LANGUAGE_CODE='en-us'
TIME_ZONE='UTC'
USE_I18N=True
USE_TZ=True
STATIC_URL='static/'
STATICFILES_DIRS=[BASE_DIR/'static']
DEFAULT_AUTO_FIELD='django.db.models.BigAutoField'
LOGIN_URL='login'
LOGIN_REDIRECT_URL='dashboard'
LOGOUT_REDIRECT_URL='login'
SESSION_COOKIE_HTTPONLY=True
CSRF_COOKIE_HTTPONLY=True
OLLAMA_MODEL=os.environ.get('OLLAMA_MODEL','qwen3.5:0.8b')
OLLAMA_TIMEOUT=int(os.environ.get('OLLAMA_TIMEOUT','120'))
AI_PROVIDER=os.getenv('AI_PROVIDER','ollama')
OPENROUTER_API_KEY=os.getenv('OPENROUTER_API_KEY','')
OPENROUTER_MODEL=os.getenv('OPENROUTER_MODEL','google/gemma-4-31b-it:free')
AI_TIMEOUT=int(os.getenv('AI_TIMEOUT','60'))
AI_DAILY_LIMIT=int(os.getenv('AI_DAILY_LIMIT','40'))
GOOGLE_PLACES_API_KEY=os.environ.get('GOOGLE_PLACES_API_KEY','')
GOOGLE_PLACES_TIMEOUT=10
SERPAPI_API_KEY=os.environ.get('SERPAPI_API_KEY','')
FLIGHT_SEARCH_PROVIDER=os.environ.get('FLIGHT_SEARCH_PROVIDER','auto').strip().lower()
RAILCORE_KEY=os.environ.get('RAILCORE_KEY','')
GOOGLE_CALENDAR_CLIENT_ID=os.environ.get('GOOGLE_CALENDAR_CLIENT_ID','')
GOOGLE_CALENDAR_CLIENT_SECRET=os.environ.get('GOOGLE_CALENDAR_CLIENT_SECRET','')
GOOGLE_CALENDAR_REDIRECT_URI=os.environ.get('GOOGLE_CALENDAR_REDIRECT_URI','http://127.0.0.1:8000/calendar/google/callback/')
CALENDAR_TOKEN_KEY=os.environ.get('CALENDAR_TOKEN_KEY','')
MEDIA_ROOT=BASE_DIR/'private_media'
MEDIA_URL='/private-media/'
