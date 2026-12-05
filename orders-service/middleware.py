from metrics import CATALOG_CALLS
import asyncio
import time
from collections import deque
from enum import Enum

import httpx
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse


class RateLimiter:
    def __init__(self, max_requests=100, window=60):
        self.max_requests = max_requests
        self.window = window
        self.requests = deque()
        self.counts = {}

    def is_allowed(self, ip):
        now = time.monotonic()
        while self.requests and self.requests[0][0] <= now - self.window:
            _, expired_ip = self.requests.popleft()
            self.counts[expired_ip] -= 1
            if self.counts[expired_ip] == 0:
                del self.counts[expired_ip]

        count = self.counts.get(ip, 0)
        if count >= self.max_requests:
            return False
        self.requests.append((now, ip))
        self.counts[ip] = count + 1
        return True


rate_limiter = RateLimiter()


async def rate_limit_middleware(request: Request, call_next):
    if request.url.path == "/metrics":
        return await call_next(request)
    ip = request.client.host if request.client else "unknown"
    if not rate_limiter.is_allowed(ip):
        return JSONResponse(
            status_code=429,
            content={"detail": "Demasiadas solicitudes"},
            headers={"Retry-After": str(rate_limiter.window)},
        )
    return await call_next(request)


class CircuitState(Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreaker:
    def __init__(self, failure_threshold=5, recovery_timeout=60):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.failure_count = 0
        self.last_failure = None
        self.state = CircuitState.CLOSED
        self.generation = 0

    def acquire(self):
        if self.state is CircuitState.HALF_OPEN:
            return None
        if self.state is CircuitState.OPEN:
            if time.monotonic() - self.last_failure < self.recovery_timeout:
                return None
            self.state = CircuitState.HALF_OPEN
        return self.generation

    def record_success(self, generation):
        if generation == self.generation:
            self.failure_count = 0
            self.state = CircuitState.CLOSED

    def record_failure(self, generation):
        if generation != self.generation:
            return
        self.failure_count += 1
        self.last_failure = time.monotonic()
        if self.failure_count >= self.failure_threshold:
            self.state = CircuitState.OPEN
            self.generation += 1


catalog_breaker = CircuitBreaker()


async def retry_with_backoff(operation, max_attempts=3, initial_delay=1, retry_on=Exception):
    if max_attempts < 1:
        raise ValueError("max_attempts debe ser mayor que cero")
    for attempt in range(max_attempts):
        try:
            return await operation()
        except retry_on:
            if attempt == max_attempts - 1:
                raise
            await asyncio.sleep(initial_delay * 2 ** attempt)


async def call_catalog(url):
    async with httpx.AsyncClient(timeout=5.0) as client:
        async def fetch():
            generation = catalog_breaker.acquire()
            if generation is None:
                raise HTTPException(503, "Circuito de catalog-service no disponible")
            is_probe = catalog_breaker.state is CircuitState.HALF_OPEN
            try:
                response = await asyncio.wait_for(client.get(url), timeout=5.0)
                CATALOG_CALLS.labels(str(response.status_code)).inc()
                if response.status_code == 404:
                    catalog_breaker.record_success(generation)
                    raise HTTPException(404, "Espacio no encontrado en catálogo")
                response.raise_for_status()
                data = response.json()
            except (httpx.HTTPError, TimeoutError, ValueError) as exc:
                if not isinstance(exc, httpx.HTTPStatusError):
                    CATALOG_CALLS.labels("error").inc()
                catalog_breaker.record_failure(generation)
                raise
            except asyncio.CancelledError:
                if is_probe:
                    catalog_breaker.record_failure(generation)
                raise
            catalog_breaker.record_success(generation)
            return data

        try:
            return await retry_with_backoff(
                fetch, retry_on=(httpx.HTTPError, TimeoutError, ValueError)
            )
        except (httpx.HTTPError, TimeoutError, ValueError) as exc:
            raise HTTPException(503, "Catalog service unavailable") from exc
