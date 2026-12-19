import hashlib
import hmac
import secrets
import time


class TokenService:
    """Signing-link tokens. Only the SHA-256 of a token is ever stored."""

    @staticmethod
    def hash(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    def generate(self) -> tuple[str, str]:
        token = secrets.token_urlsafe(32)
        return token, self.hash(token)


class SessionService:
    """Stateless short-lived session token issued after a correct OTP."""

    def __init__(self, secret: str, ttl_seconds: int) -> None:
        self._secret = secret.encode()
        self._ttl = ttl_seconds

    def _sign(self, body: str) -> str:
        return hmac.new(self._secret, body.encode(), hashlib.sha256).hexdigest()

    def issue(self, request_id: str) -> str:
        body = f"{request_id}.{int(time.time()) + self._ttl}"
        return f"{body}.{self._sign(body)}"

    def validate(self, token: str | None, request_id: str) -> bool:
        if not token:
            return False
        try:
            rid, exp, sig = token.rsplit(".", 2)
            body = f"{rid}.{exp}"
            return (
                hmac.compare_digest(sig, self._sign(body))
                and rid == request_id
                and int(exp) > time.time()
            )
        except ValueError:
            return False
