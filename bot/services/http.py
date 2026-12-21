"""Polite web requests: time limits, retries, saved replies and rate limits."""

import asyncio
import logging
import random
import time
from typing import Any, Mapping, Optional
from urllib.parse import urlencode

import aiohttp

import config
from bot.database.db import Database
from bot.errors import ServiceError

log = logging.getLogger("ry.http")

DAY = 24 * 60 * 60
_RETRY_STATUSES = {429, 500, 502, 503, 504}


class RateLimiter:
    """Leaves a minimum gap between requests to one service."""

    def __init__(self, gap: float) -> None:
        self._gap = gap
        self._lock = asyncio.Lock()
        self._next = 0.0

    async def wait(self) -> None:
        async with self._lock:
            delay = self._next - time.monotonic()
            if delay > 0:
                await asyncio.sleep(delay)
            self._next = time.monotonic() + self._gap


class HttpClient:
    def __init__(self, db: Database, user_agent: str) -> None:
        self._db = db
        self._user_agent = user_agent
        self._session: Optional[aiohttp.ClientSession] = None
        self._running: dict[str, asyncio.Task[Any]] = {}
        # A service that keeps failing, or refuses us, is left alone for a while.
        self._resting: dict[str, float] = {}
        self._failures: dict[str, int] = {}

    async def start(self) -> None:
        self._session = aiohttp.ClientSession(
            headers={"User-Agent": self._user_agent, "Accept-Encoding": "gzip, deflate"},
            timeout=aiohttp.ClientTimeout(total=config.HTTP_TIMEOUT),
            connector=aiohttp.TCPConnector(limit=20, limit_per_host=6),
        )

    async def close(self) -> None:
        for task in list(self._running.values()):
            task.cancel()
        await asyncio.gather(*self._running.values(), return_exceptions=True)
        if self._session is not None:
            await self._session.close()

    async def get_json(
        self, service: str, url: str, params: Mapping[str, Any], *,
        keep_for: int, limiter: Optional[RateLimiter] = None, timeout: Optional[float] = None,
    ) -> Any:
        """Fetch JSON, reusing a saved reply when there is one."""
        key = f"{url}?{urlencode(sorted(params.items()))}"
        saved = await self._db.cache_get(key)
        if saved is not None:
            return saved

        # Two commands wanting the same thing at once share one request.
        task = self._running.get(key)
        if task is None:
            task = asyncio.create_task(self._fetch_json(service, url, params, key, keep_for, limiter, timeout))
            self._running[key] = task
            task.add_done_callback(lambda done: self._finished(key, done))
        return await asyncio.shield(task)

    def _finished(self, key: str, task: "asyncio.Task[Any]") -> None:
        self._running.pop(key, None)
        if not task.cancelled():
            task.exception()  # mark it as seen, in case nobody was still waiting

    async def _fetch_json(
        self, service: str, url: str, params: Mapping[str, Any], key: str, keep_for: int,
        limiter: Optional[RateLimiter], timeout: Optional[float],
    ) -> Any:
        _, body = await self._request(service, url, params=params, limiter=limiter, timeout=timeout, as_json=True)
        await self._db.cache_set(key, body, keep_for)
        return body

    async def saved(self, key: str) -> Any:
        """Something kept from earlier with save()."""
        return await self._db.cache_get(key)

    async def save(self, key: str, value: Any, keep_for: int) -> None:
        await self._db.cache_set(key, value, keep_for)

    async def exists(self, service: str, url: str) -> bool:
        """True if the address works, without downloading what's there."""
        saved = await self._db.cache_get(f"HEAD {url}")
        if saved is None:
            status, _ = await self._request(service, url, method="HEAD", allow_missing=True)
            saved = status < 400
            await self._db.cache_set(f"HEAD {url}", saved, 30 * DAY if saved else 7 * DAY)
        return saved

    async def get_image(self, service: str, url: str, max_bytes: int = 5_000_000) -> bytes:
        _, body = await self._request(service, url)
        if not body or len(body) > max_bytes:
            raise ServiceError(service)
        return body

    def _failed(self, service: str) -> ServiceError:
        self._failures[service] = self._failures.get(service, 0) + 1
        if self._failures[service] >= 3:
            self._resting[service] = time.monotonic() + 60
            log.warning("%s keeps failing, so it will be left alone for a minute", service)
        return ServiceError(service)

    async def _request(
        self, service: str, url: str, *, method: str = "GET",
        params: Optional[Mapping[str, Any]] = None, limiter: Optional[RateLimiter] = None,
        timeout: Optional[float] = None, as_json: bool = False, allow_missing: bool = False,
    ) -> tuple[int, Any]:
        assert self._session is not None, "HttpClient.start() was not called"
        if self._resting.get(service, 0) > time.monotonic():
            raise ServiceError(service)
        limit = aiohttp.ClientTimeout(total=timeout or config.HTTP_TIMEOUT)

        for attempt in range(config.HTTP_ATTEMPTS):
            if limiter is not None:
                await limiter.wait()
            pause = 1.0 * 2**attempt + random.random() / 2
            try:
                async with self._session.request(
                    method, url, params=params, timeout=limit, allow_redirects=method != "HEAD"
                ) as response:
                    if response.status == 404 and allow_missing:
                        return 404, None
                    if response.status in _RETRY_STATUSES:
                        log.info("%s replied %d", service, response.status)
                        retry_after = response.headers.get("Retry-After", "")
                        if retry_after.isdigit():
                            pause = min(int(retry_after), 8)
                    elif response.status == 403 and as_json:
                        # A refusal is a decision, not a glitch. Trying again would be rude.
                        self._resting[service] = time.monotonic() + 6 * 60 * 60
                        log.warning(
                            "%s refused the request (403), so it won't be used for 6 hours. "
                            "Check that CONTACT in .env is a real email or web address.", service
                        )
                        raise ServiceError(service)
                    elif response.status >= 400:
                        log.warning("%s replied %d for %s", service, response.status, url)
                        raise ServiceError(service)
                    else:
                        if method == "HEAD":
                            result = None
                        elif as_json:
                            result = await response.json(content_type=None)
                        else:
                            result = await response.read()
                        self._failures[service] = 0
                        return response.status, result
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as error:
                log.info("%s request failed: %r", service, error)
            if attempt < config.HTTP_ATTEMPTS - 1:
                await asyncio.sleep(pause)
        log.warning("%s didn't answer after %d tries", service, config.HTTP_ATTEMPTS)
        raise self._failed(service)
