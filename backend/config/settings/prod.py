import os

from django.core.exceptions import ImproperlyConfigured

from .base import *
from .base import env_list


def _vercel_hosts() -> list[str]:
    if not os.environ.get("VERCEL"):
        return []
    return [".vercel.app"]


DEBUG = False

SECRET_KEY = os.environ.get("SECRET_KEY", "")
if not SECRET_KEY or SECRET_KEY == "your-secret-key":
    raise ImproperlyConfigured("Set SECRET_KEY before running production.")

ALLOWED_HOSTS = [*env_list("ALLOWED_HOSTS"), *_vercel_hosts()]
if not ALLOWED_HOSTS:
    raise ImproperlyConfigured("Set ALLOWED_HOSTS before running production.")

CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS")
if not CORS_ALLOWED_ORIGINS:
    raise ImproperlyConfigured("Set CORS_ALLOWED_ORIGINS before running production.")

redis_url = os.environ.get("REDIS_URL")
if redis_url:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": redis_url,
        }
    }
elif os.environ.get("VERCEL"):
    # /var/task is read-only on Vercel. /tmp lasts for one running instance.
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.filebased.FileBasedCache",
            "LOCATION": "/tmp/weather-cache",
        }
    }
