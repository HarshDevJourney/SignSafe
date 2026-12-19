import time
from abc import ABC, abstractmethod
from typing import Optional



class OtpStore(ABC):
    """Abstraction for short-lived OTP state and rate-limit counters."""

    @abstractmethod
    def set_code(self, request_id: str, code_hash: str, ttl: int) -> None: ...

    @abstractmethod
    def get_code(self, request_id: str) -> Optional[str]: ...

    @abstractmethod
    def delete_code(self, request_id: str) -> None: ...

    @abstractmethod
    def get_attempts(self, request_id: str) -> int: ...

    @abstractmethod
    def incr_attempts(self, request_id: str, ttl: int) -> int: ...

    @abstractmethod
    def hit(self, key: str, window: int) -> int:
        """Count one hit in a fixed window and return the new count."""


class RedisOtpStore(OtpStore):
    def __init__(self, url: str) -> None:
        import redis  # imported lazily so memory-only runs and tests need no Redis client

        self.r = redis.Redis.from_url(url, decode_responses=True)

    def set_code(self, request_id, code_hash, ttl):
        self.r.set(f"otp:{request_id}", code_hash, ex=ttl)

    def get_code(self, request_id):
        return self.r.get(f"otp:{request_id}")

    def delete_code(self, request_id):
        self.r.delete(f"otp:{request_id}")

    def get_attempts(self, request_id):
        return int(self.r.get(f"otp_attempts:{request_id}") or 0)

    def incr_attempts(self, request_id, ttl):
        key = f"otp_attempts:{request_id}"
        count = int(self.r.incr(key))
        if count == 1:
            self.r.expire(key, ttl)
        return count

    def hit(self, key, window):
        full = f"rl:{key}"
        count = int(self.r.incr(full))
        if count == 1:
            self.r.expire(full, window)
        return count


class InMemoryOtpStore(OtpStore):
    """Fake store for unit tests and Redis-free local runs."""

    def __init__(self) -> None:
        self._data: dict[str, tuple[object, float]] = {}

    def _get(self, key: str):
        item = self._data.get(key)
        if item is None:
            return None
        value, expires = item
        if expires <= time.monotonic():
            del self._data[key]
            return None
        return value

    def _set(self, key: str, value, ttl: int) -> None:
        self._data[key] = (value, time.monotonic() + ttl)

    def set_code(self, request_id, code_hash, ttl):
        self._set(f"otp:{request_id}", code_hash, ttl)

    def get_code(self, request_id):
        return self._get(f"otp:{request_id}")

    def delete_code(self, request_id):
        self._data.pop(f"otp:{request_id}", None)

    def get_attempts(self, request_id):
        return int(self._get(f"otp_attempts:{request_id}") or 0)

    def incr_attempts(self, request_id, ttl):
        key = f"otp_attempts:{request_id}"
        count = self.get_attempts(request_id) + 1
        if count == 1:
            self._set(key, count, ttl)
        else:
            _, expires = self._data[key]
            self._data[key] = (count, expires)
        return count

    def hit(self, key, window):
        full = f"rl:{key}"
        count = int(self._get(full) or 0) + 1
        if count == 1:
            self._set(full, count, window)
        else:
            _, expires = self._data[full]
            self._data[full] = (count, expires)
        return count
