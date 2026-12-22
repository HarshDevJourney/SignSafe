import hashlib
import hmac
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def safe_equal(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


class CryptoService:
    """SHA-256 hashing and the server's Ed25519 seal."""

    def __init__(self, key_path: str) -> None:
        self._private = self._load_or_create(Path(key_path))
        self._public = self._private.public_key()

    @staticmethod
    def _load_or_create(path: Path) -> Ed25519PrivateKey:
        if path.exists():
            return serialization.load_pem_private_key(path.read_bytes(), password=None)
        key = Ed25519PrivateKey.generate()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        path.chmod(0o600)
        return key

    def seal(self, hash_hex: str) -> str:
        return self._private.sign(hash_hex.encode()).hex()

    def verify_seal(self, hash_hex: str, seal_hex: str) -> bool:
        try:
            self._public.verify(bytes.fromhex(seal_hex), hash_hex.encode())
            return True
        except (InvalidSignature, ValueError):
            return False
