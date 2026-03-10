"""Redis client for caching and rate limiting."""

import json
from typing import Any

import redis.asyncio as aioredis
import structlog

from app.config import settings

logger = structlog.get_logger(__name__)


class RedisClient:
    """Async Redis client for caching."""

    def __init__(self) -> None:
        self._pool: aioredis.Redis | None = None

    async def connect(self) -> None:
        """Initialize the Redis connection pool."""
        self._pool = aioredis.from_url(
            settings.redis_url,
            decode_responses=True,
            max_connections=20,
        )

    async def disconnect(self) -> None:
        """Close the Redis connection pool."""
        if self._pool:
            await self._pool.close()

    @property
    def pool(self) -> aioredis.Redis:
        if self._pool is None:
            raise RuntimeError("Redis not connected. Call connect() first.")
        return self._pool

    async def get(self, key: str) -> str | None:
        """Get a value by key."""
        return await self.pool.get(key)

    async def set(
        self, key: str, value: str, ttl: int | None = None
    ) -> None:
        """Set a value with optional TTL in seconds."""
        if ttl:
            await self.pool.setex(key, ttl, value)
        else:
            await self.pool.set(key, value)

    async def get_json(self, key: str) -> dict | None:
        """Get and deserialize a JSON value."""
        raw = await self.pool.get(key)
        if raw:
            return json.loads(raw)
        return None

    async def set_json(
        self, key: str, value: Any, ttl: int | None = None
    ) -> None:
        """Serialize and set a JSON value."""
        raw = json.dumps(value)
        await self.set(key, raw, ttl=ttl)

    async def delete(self, key: str) -> None:
        """Delete a key."""
        await self.pool.delete(key)

    async def exists(self, key: str) -> bool:
        """Check if a key exists."""
        return bool(await self.pool.exists(key))

    async def incr(self, key: str) -> int:
        """Increment a counter."""
        return await self.pool.incr(key)

    async def expire(self, key: str, ttl: int) -> None:
        """Set TTL on an existing key."""
        await self.pool.expire(key, ttl)

    async def check_rate_limit(
        self, key: str, max_requests: int, window_seconds: int
    ) -> tuple[bool, int]:
        """Sliding window rate limiter.

        Returns:
            Tuple of (allowed: bool, remaining: int)
        """
        current = await self.incr(key)
        if current == 1:
            await self.expire(key, window_seconds)
        remaining = max(0, max_requests - current)
        return current <= max_requests, remaining

    async def health_check(self) -> bool:
        """Check if Redis is reachable."""
        try:
            return await self.pool.ping()
        except Exception as e:
            logger.error("redis_health_check_failed", error=str(e))
            return False


# Singleton instance
redis_client = RedisClient()
