from .base import *

DEBUG = True

ALLOWED_HOSTS = ['*']

LOGGING['root']['level'] = 'DEBUG'

CORS_ALLOW_ALL_ORIGINS = True
CORS_ALLOW_CREDENTIALS = True

REST_FRAMEWORK['DEFAULT_PERMISSION_CLASSES'] = [
    'rest_framework.permissions.AllowAny',
]