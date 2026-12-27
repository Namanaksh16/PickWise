"""Cache backend: Redis when REDIS_URL is reachable, otherwise in-process TTL dict."""
from __future__ import annotations

import json
import threading
import time
from typing import Any

from app.core.config import get_settings

settings = get_settings()


class _MemoryCache:
    def __init__(self) -> None:
        self._data: dict[str, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Any | None:
        with self._lock:
            item = self._data.get(key)
            if not item:
                return None
            expires, value = item
            if expires < time.time():
                self._data.pop(key, None)
                return None
            return value

    def set(self, key: str, value: Any, ttl: int) -> None:
        with self._lock:
            self._data[key] = (time.time() + ttl, value)

    def delete(self, key: str) -> None:
        with self._lock:
            self._data.pop(key, None)

    def incr(self, key: str, ttl: int) -> int:
        with self._lock:
            now = time.time()
            expires, value = self._data.get(key, (now + ttl, 0))
            if expires < now:
                expires, value = now + ttl, 0
            value += 1
            self._data[key] = (expires, value)
            return value

    def stats(self) -> dict:
        with self._lock:
            return {"backend": "memory", "keys": len(self._data)}


class Cache:
    def __init__(self) -> None:
        self.memory = _MemoryCache()
        self._redis = None
        self._redis_checked = False

    def _client(self):
        if self._redis_checked:
            return self._redis
        self._redis_checked = True
        if not settings.REDIS_URL:
            return None
        try:
            import redis

            client = redis.Redis.from_url(settings.REDIS_URL, socket_connect_timeout=1, socket_timeout=1, decode_responses=True)
            client.ping()
            self._redis = client
        except Exception:
            self._redis = None
        return self._redis

    def get(self, key: str) -> Any | None:
        client = self._client()
        if client is not None:
            try:
                raw = client.get(key)
                return json.loads(raw) if raw is not None else None
            except Exception:
                pass
        return self.memory.get(key)

    def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        ttl = ttl or settings.CACHE_TTL_SECONDS
        client = self._client()
        if client is not None:
            try:
                client.setex(key, ttl, json.dumps(value, default=str))
                return
            except Exception:
                pass
        self.memory.set(key, value, ttl)

    def delete(self, key: str) -> None:
        client = self._client()
        if client is not None:
            try:
                client.delete(key)
            except Exception:
                pass
        self.memory.delete(key)

    def incr(self, key: str, ttl: int = 60) -> int:
        client = self._client()
        if client is not None:
            try:
                pipe = client.pipeline()
                pipe.incr(key)
                pipe.expire(key, ttl)
                count, _ = pipe.execute()
                return int(count)
            except Exception:
                pass
        return self.memory.incr(key, ttl)

    def stats(self) -> dict:
        client = self._client()
        if client is not None:
            try:
                info = client.info("keyspace")
                return {"backend": "redis", "keyspace": info, "hit_rate_pct": None}
            except Exception:
                pass
        return self.memory.stats()


cache = Cache()
