import hashlib
import hmac
import secrets

from app.exceptions import (
    OtpExpiredError,
    OtpInvalidError,
    OtpLockedError,
    RateLimitError,
)
from app.senders.email_sender import EmailSender
from app.stores.otp_store import OtpStore


class OtpService:
    """Composition + DI: receives its store and sender, knows neither concretely."""

    def __init__(
        self,
        store: OtpStore,
        sender: EmailSender,
        secret: str,
        ttl: int = 300,
        max_attempts: int = 3,
        lock_seconds: int = 900,
        rate_limit: int = 5,
        rate_window: int = 600,
    ) -> None:
        self.store, self.sender = store, sender
        self._secret = secret.encode()
        self.ttl, self.max_attempts, self.lock_seconds = ttl, max_attempts, lock_seconds
        self.rate_limit, self.rate_window = rate_limit, rate_window

    def _hash(self, request_id: str, code: str) -> str:
        return hmac.new(self._secret, f"{request_id}:{code}".encode(), hashlib.sha256).hexdigest()

    def check_rate_limit(self, ip: str, route: str) -> None:
        if self.store.hit(f"{ip}:{route}", self.rate_window) > self.rate_limit:
            raise RateLimitError()

    def issue(self, request_id: str, to_email: str, filename: str) -> None:
        if self.store.get_attempts(request_id) >= self.max_attempts:
            raise OtpLockedError()
        code = f"{secrets.randbelow(1_000_000):06d}"
        self.store.set_code(request_id, self._hash(request_id, code), self.ttl)
        self.sender.send(
            to_email,
            "Your SignSafe verification code",
            f"Your code to sign \"{filename}\" is {code}.\n"
            f"It expires in {self.ttl // 60} minutes. If you did not expect this, ignore this email.",
        )

    def verify(self, request_id: str, code: str) -> None:
        if self.store.get_attempts(request_id) >= self.max_attempts:
            raise OtpLockedError()
        stored = self.store.get_code(request_id)
        if stored is None:
            raise OtpExpiredError()
        if hmac.compare_digest(stored, self._hash(request_id, code.strip())):
            self.store.delete_code(request_id)
            return
        attempts = self.store.incr_attempts(request_id, self.lock_seconds)
        if attempts >= self.max_attempts:
            raise OtpLockedError()
        raise OtpInvalidError(attempts_left=self.max_attempts - attempts)
