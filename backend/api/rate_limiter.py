import time
from collections import defaultdict
from typing import Dict, List, Tuple
from backend.api.fastapi_compat import HTTPException, status


class SlidingWindowRateLimiter:
    """
    Sliding-window rate limiter protecting API endpoints against abuse,
    brute-force authentication attempts, and quota exhaustion.
    """

    def __init__(self, max_requests: int = 60, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: Dict[str, List[float]] = defaultdict(list)

    def check_rate_limit(self, client_key: str) -> Tuple[bool, int]:
        """
        Checks and records a request for `client_key` (e.g., IP or user_id).
        Returns (allowed: bool, remaining_requests: int).
        Raises HTTP 429 Too Many Requests if limit is exceeded.
        """
        now = time.time()
        cutoff = now - self.window_seconds
        history = [ts for ts in self._hits[client_key] if ts > cutoff]

        if len(history) >= self.max_requests:
            self._hits[client_key] = history
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded ({self.max_requests} requests per {self.window_seconds}s). Please retry shortly."
            )

        history.append(now)
        self._hits[client_key] = history
        remaining = max(0, self.max_requests - len(history))
        return True, remaining

    def reset(self) -> None:
        self._hits.clear()


# Global rate limiters for standard API routes and sensitive auth/AI routes
api_rate_limiter = SlidingWindowRateLimiter(max_requests=120, window_seconds=60)
auth_rate_limiter = SlidingWindowRateLimiter(max_requests=20, window_seconds=60)
