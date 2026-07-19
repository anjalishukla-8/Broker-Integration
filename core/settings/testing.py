from .base import *

DEBUG = True

ALLOWED_HOSTS = ['basic.backend.wealthtech.testing.kniwealth.com', '64.227.168.205']

CORS_ALLOWED_ORIGINS = [
    "https://basic.frontend.wealthtech.testing.kniwealth.com",
    "http://localhost:3000"
]

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(hours=15),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "TOKEN_OBTAIN_SERIALIZER": "apps.users.serializers.MyTokenObtainPairSerializer"
}
