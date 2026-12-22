"""Implement a Redis-backed asynchronous JSON cache with graceful fallback.

Cache entries include freshness metadata, use locks to reduce duplicate
provider requests, and can serve stale values when refreshes fail.
"""

import asyncio
import hashlib
import json
import random
import secrets
import time
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime
from typing import Any, Protocol

from redis.exceptions import RedisError

from backend.conf.settings import Settings
from backend.contracts import ApiResponse, CacheMetadata, CacheState


class AsyncRedis(Protocol):
    """Describe the Redis commands required by :class:`JsonCache`.

    Implementations may be the production Redis client or a lightweight test
    double.

    Examples:
        ```python
        value = await redis_client.get("cache:weather")
        ```
    """

    async def get(self, name: str) -> bytes | str | None:
        """Read a value by key.

        Args:
            name: Redis key to read.

        Returns:
            Stored bytes or text, or ``None`` when the key is absent.

        Examples:
            ```python
            value = await redis_client.get("cache:weather")
            ```
        """

    async def set(
        self,
        name: str,
        value: str,
        *,
        ex: int | None = None,
        nx: bool = False,
    ) -> Any:
        """Store a value with optional expiry and set-if-absent behavior.

        Args:
            name: Redis key to write.
            value: Text value to store.
            ex: Optional expiry in seconds.
            nx: Whether to set the key only if it does not already exist.

        Returns:
            The Redis client's result for the set operation.

        Examples:
            ```python
            stored = await redis_client.set("cache:weather", "{}", ex=60)
            ```
        """

    async def delete(self, *names: str) -> int:
        """Delete one or more keys.

        Args:
            names: Redis keys to delete.

        Returns:
            Number of keys removed.

        Examples:
            ```python
            removed = await redis_client.delete("cache:weather")
            ```
        """

    async def eval(
        self,
        script: str,
        numkeys: int,
        *keys_and_args: str,
    ) -> Any:
        """Run a Lua script against the given keys and arguments.

        Args:
            script: Lua source to evaluate.
            numkeys: Number of leading values in ``keys_and_args`` that are
                Redis keys.
            keys_and_args: Keys followed by script arguments.

        Returns:
            The result returned by the Lua script.

        Examples:
            ```python
            result = await redis_client.eval("return 1", 0)
            ```
        """


class JsonCache:
    """Cache JSON-compatible values with Redis and stale-data fallback.

    When Redis is unavailable, the cache bypasses Redis and calls the fetcher.
    With Redis enabled, it uses lock keys to reduce duplicate refreshes and
    serves stale values after a failed refresh when possible.

    Args:
        redis_client: Optional Redis-compatible client.
        settings: Cache timing, versioning, and locking configuration.
        clock: Function providing the current timestamp, injectable for tests.

    Examples:
        Create the cache with the shared Redis client and settings:

        ```python
        cache = JsonCache(redis_client, settings)
        ```
    """

    _UNLOCK_SCRIPT = (
        "if redis.call('get', KEYS[1]) == ARGV[1] then "
        "return redis.call('del', KEYS[1]) else return 0 end"
    )

    def __init__(
        self,
        redis_client: AsyncRedis | None,
        settings: Settings,
        *,
        clock: Callable[[], float] = time.time,
    ) -> None:
        """Initialize the cache with shared Redis and timing configuration.

        Args:
            redis_client: Optional Redis-compatible client.
            settings: Cache timing, versioning, and locking configuration.
            clock: Function providing the current timestamp.

        Returns:
            None.

        Examples:
            ```python
            cache = JsonCache(redis_client, settings)
            ```
        """
        self.redis = redis_client
        self.settings = settings
        self.clock = clock
        self.degraded = False

    def make_key(
        self,
        namespace: str,
        parameters: Mapping[str, Any] | None = None,
    ) -> str:
        """Build a deterministic cache key without exposing query values.

        Parameters are serialized canonically and hashed; the namespace and
        configured cache version remain readable for grouping and invalidation.

        Args:
            namespace: Logical cache namespace, such as ``weather:current``.
            parameters: Optional request parameters included in the hash.

        Returns:
            A versioned Redis key with a digest of the parameters.

        Examples:
            ```python
            key = cache.make_key(
                "weather:current",
                {"area": "north"},
            )
            ```
        """
        canonical = json.dumps(
            parameters or {},
            sort_keys=True,
            separators=(",", ":"),
            default=str,
        )
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:20]
        safe_namespace = namespace.strip(":").replace(" ", "-")
        return f"lta:{self.settings.cache_version}:{safe_namespace}:{digest}"

    async def get_or_fetch(
        self,
        namespace: str,
        parameters: Mapping[str, Any] | None,
        fetcher: Callable[[], Awaitable[Any]],
        *,
        ttl_seconds: int | None = None,
        stale_seconds: int | None = None,
    ) -> ApiResponse:
        """Return a cached response or fetch and cache a new value.

        Uses a Redis lock to limit concurrent refreshes. If refresh fails and a
        stale record exists, returns that record; otherwise, the fetcher error
        propagates.

        Args:
            namespace: Logical cache namespace.
            parameters: Request parameters used to distinguish cache entries.
            fetcher: Async function that retrieves the value on a cache miss.
            ttl_seconds: Optional fresh-entry lifetime override.
            stale_seconds: Optional extra stale-entry lifetime override.

        Returns:
            The fetched or cached data with cache metadata.

        Raises:
            Exception: Any exception raised by ``fetcher`` when no stale value
                is available.

        Examples:
            ```python
            response = await cache.get_or_fetch(
                "weather:current",
                {"area": "north"},
                fetch_weather,
                ttl_seconds=60,
            )
            ```
        """
        key = self.make_key(namespace, parameters)
        ttl = ttl_seconds or self.settings.cache_ttl_seconds
        stale_ttl = stale_seconds or self.settings.cache_stale_seconds

        if self.redis is None:
            data = await fetcher()
            return self._response(data, key, self.clock(), "bypass")

        fresh = await self._read(key)
        if fresh is not None:
            return self._from_record(fresh, key, "hit")

        stale_key = f"{key}:stale"
        stale = await self._read(stale_key)
        if self.degraded:
            data = await fetcher()
            return self._response(
                data,
                key,
                self.clock(),
                "degraded",
                redis_degraded=True,
            )

        lock_key = f"{key}:lock"
        token = secrets.token_urlsafe(18)
        lock_state = await self._acquire_lock(lock_key, token)
        if lock_state is None:
            data = await fetcher()
            return self._response(
                data,
                key,
                self.clock(),
                "degraded",
                redis_degraded=True,
            )

        if lock_state:
            try:
                try:
                    data = await fetcher()
                except Exception:
                    if stale is not None:
                        return self._from_record(
                            stale,
                            key,
                            "stale-if-error",
                            stale=True,
                        )
                    raise

                fetched_at = self.clock()
                record = {"data": data, "fetched_at": fetched_at}
                await self._write(key, record, self._jittered_ttl(ttl))
                await self._write(stale_key, record, ttl + stale_ttl)
                return self._response(data, key, fetched_at, "miss")
            finally:
                await self._release_lock(lock_key, token)

        waited = await self._wait_for_value(key)
        if waited is not None:
            return self._from_record(waited, key, "hit")
        if stale is not None:
            return self._from_record(
                stale,
                key,
                "stale-while-locked",
                stale=True,
            )

        data = await fetcher()
        return self._response(data, key, self.clock(), "bypass")

    def _jittered_ttl(self, ttl: int) -> int:
        """Apply configured random jitter to a cache lifetime.

        Args:
            ttl: Base cache lifetime in seconds.

        Returns:
            A positive lifetime adjusted by the configured jitter ratio.
        """
        ratio = self.settings.cache_ttl_jitter_ratio
        multiplier = random.uniform(1 - ratio, 1 + ratio)
        return max(1, round(ttl * multiplier))

    async def _read(self, key: str) -> dict[str, Any] | None:
        """Read and validate a serialized cache record.

        Invalid records are deleted where possible. Redis or decoding failures
        mark the cache as degraded and behave as a cache miss.

        Args:
            key: Redis key to read.

        Returns:
            A decoded record containing ``fetched_at``, or ``None`` if it is
            missing or unusable.
        """
        if self.redis is None:
            return None
        try:
            raw = await self.redis.get(key)
            if raw is None:
                return None
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8")
            value = json.loads(raw)
            if not isinstance(value, dict) or "fetched_at" not in value:
                await self.redis.delete(key)
                return None
            return value
        except (RedisError, OSError, ValueError, TypeError):
            self.degraded = True
            return None

    async def _write(
        self,
        key: str,
        record: dict[str, Any],
        ttl: int,
    ) -> None:
        """Write a serialized record unless Redis has degraded.

        Args:
            key: Redis key to write.
            record: Cache record containing data and its fetch timestamp.
            ttl: Expiry duration in seconds.

        Returns:
            None.
        """
        if self.redis is None or self.degraded:
            return
        try:
            await self.redis.set(
                key,
                json.dumps(record, separators=(",", ":"), default=str),
                ex=ttl,
            )
        except (RedisError, OSError, TypeError):
            self.degraded = True

    async def _acquire_lock(self, key: str, token: str) -> bool | None:
        """Attempt to acquire a refresh lock.

        Args:
            key: Redis lock key.
            token: Unique value used to verify lock ownership.

        Returns:
            ``True`` if acquired, ``False`` if another worker owns it, or
            ``None`` if Redis is unavailable.
        """
        if self.redis is None:
            return None
        try:
            result = await self.redis.set(
                key,
                token,
                ex=self.settings.cache_lock_seconds,
                nx=True,
            )
            return bool(result)
        except (RedisError, OSError):
            self.degraded = True
            return None

    async def _release_lock(self, key: str, token: str) -> None:
        """Release a lock only when its value matches the owner's token.

        Uses a compare-and-delete Lua script and falls back to a guarded read
        and delete when script evaluation is unsupported.

        Args:
            key: Redis lock key.
            token: Value that must match before the lock can be removed.

        Returns:
            None.
        """
        if self.redis is None or self.degraded:
            return
        try:
            await self.redis.eval(self._UNLOCK_SCRIPT, 1, key, token)
        except (RedisError, OSError, NotImplementedError):
            try:
                current = await self.redis.get(key)
                if current in (token, token.encode("utf-8")):
                    await self.redis.delete(key)
            except (RedisError, OSError):
                self.degraded = True

    async def _wait_for_value(self, key: str) -> dict[str, Any] | None:
        """Wait briefly for another worker to populate a cache key.

        Args:
            key: Fresh cache key to poll.

        Returns:
            The record written by another worker, or ``None`` if the wait
            expires or Redis becomes unavailable.
        """
        deadline = time.monotonic() + self.settings.cache_lock_wait_seconds
        while time.monotonic() < deadline:
            await asyncio.sleep(0.05)
            record = await self._read(key)
            if record is not None:
                return record
            if self.degraded:
                return None
        return None

    def _from_record(
        self,
        record: dict[str, Any],
        key: str,
        state: CacheState,
        *,
        stale: bool = False,
    ) -> ApiResponse:
        """Convert a stored record into a response with cache metadata.

        Args:
            record: Decoded cache record.
            key: Cache key associated with the record.
            state: Cache state to expose in the response.
            stale: Whether the returned record is stale.

        Returns:
            An API response containing the cached data and metadata.
        """
        return self._response(
            record.get("data"),
            key,
            float(record["fetched_at"]),
            state,
            stale=stale,
        )

    def _response(
        self,
        data: Any,
        key: str,
        fetched_at: float,
        state: CacheState,
        *,
        stale: bool = False,
        redis_degraded: bool = False,
    ) -> ApiResponse:
        """Build an API response and calculate its cache metadata.

        Args:
            data: Fetched or cached value.
            key: Cache key associated with the value.
            fetched_at: Unix timestamp when the value was fetched.
            state: Cache state to expose in the response.
            stale: Whether the value is stale.
            redis_degraded: Whether Redis was unavailable during the request.

        Returns:
            An API response containing the value and cache metadata.
        """
        age = max(0.0, self.clock() - fetched_at)
        metadata = CacheMetadata(
            state=state,
            key=key,
            fetched_at=datetime.fromtimestamp(fetched_at, tz=UTC),
            age_seconds=round(age, 3),
            stale=stale,
            redis_degraded=redis_degraded,
        )
        return ApiResponse(data=data, meta=metadata)
