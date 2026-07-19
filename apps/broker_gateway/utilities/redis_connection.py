import redis
from django.conf import settings

_redis_client = None

def get_redis_client():
    global _redis_client

    if _redis_client is None:
        if not settings.PRICE_DATA_REDIS_URL:
            raise RuntimeError("REDIS_URL is not set")

        _redis_client = redis.Redis.from_url(
            settings.PRICE_DATA_REDIS_URL,
            decode_responses=True,
            socket_timeout=None,
            socket_connect_timeout=5,
            retry_on_timeout=True,
        )

    return _redis_client
