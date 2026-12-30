import asyncio
import logging
from django.core.cache import cache

logger = logging.getLogger(__name__)


def get_django_cache(key: str, default=None):
    try:
        asyncio.get_running_loop()
        # In an async view: returns a coroutine that offloads to a thread
        return cache.aget(key, default=default)
    except RuntimeError:
        # In a sync view: runs directly on the current thread
        return cache.get(key, default=default)


def set_django_cache(key, value):
    try:
        asyncio.get_running_loop()
        # In an async view: offloads to a thread
        cache.aset(key, value)
    except RuntimeError:
        # In a sync view: runs directly on the current thread
        cache.set(key, value)
