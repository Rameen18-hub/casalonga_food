"""
Simple in-memory sliding-window rate limiter.

Audit finding addressed: "no rate limiting on the extraction endpoint,
which runs a CPU-bound OCR job per request."

This is a lightweight, dependency-free limiter suitable for a single-worker
deployment. It is process-local: with multiple Uvicorn workers or replicas
each process has its own counter, so the effective limit multiplies by
worker count. A production multi-replica deployment should move this to a
shared store (Redis) — documented in LIMITATIONS.md, not implemented here
to avoid adding new infrastructure under a tight deadline.
"""
import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import HTTPException, Request, status

from app.config import settings

_hits: dict[str, deque] = defaultdict(deque)
_lock = Lock()


async def rate_limit(request: Request):
    client_ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    window = settings.RATE_LIMIT_WINDOW_SECONDS

    with _lock:
        hits = _hits[client_ip]
        while hits and now - hits[0] > window:
            hits.popleft()

        if len(hits) >= settings.RATE_LIMIT_REQUESTS:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded: max {settings.RATE_LIMIT_REQUESTS} requests "
                       f"per {window}s. Try again shortly.",
            )
        hits.append(now)
