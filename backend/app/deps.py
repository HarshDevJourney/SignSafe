from functools import lru_cache

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.repositories import (
    AuditEventRepository,
    DocumentRepository,
    SignatureRepository,
    SigningRequestRepository,
)
from app.senders.email_sender import ConsoleEmailSender, EmailSender, SmtpEmailSender
from app.services.audit import AuditService, RequestContext
from app.services.crypto import CryptoService
from app.services.otp import OtpService
from app.services.pdf import PdfService
from app.services.signing import SigningService
from app.services.tokens import SessionService, TokenService
from app.stores.otp_store import InMemoryOtpStore, OtpStore, RedisOtpStore


@lru_cache
def get_otp_store() -> OtpStore:
    s = get_settings()
    return InMemoryOtpStore() if s.otp_store == "memory" else RedisOtpStore(s.redis_url)


@lru_cache
def get_email_sender() -> EmailSender:
    s = get_settings()
    if s.email_backend == "console":
        return ConsoleEmailSender()
    return SmtpEmailSender(s.smtp_host, s.smtp_port, s.email_from)


@lru_cache
def get_crypto() -> CryptoService:
    return CryptoService(get_settings().key_path)


def get_signing_service(
    db: Session = Depends(get_db),
    store: OtpStore = Depends(get_otp_store),
    sender: EmailSender = Depends(get_email_sender),
    crypto: CryptoService = Depends(get_crypto),
) -> SigningService:
    s = get_settings()
    otp = OtpService(
        store, sender, s.session_secret, s.otp_ttl_seconds, s.otp_max_attempts,
        s.otp_lock_seconds, s.otp_rate_limit, s.otp_rate_window,
    )
    return SigningService(
        documents=DocumentRepository(db),
        requests=SigningRequestRepository(db),
        signatures=SignatureRepository(db),
        tokens=TokenService(),
        sessions=SessionService(s.session_secret, s.session_ttl_seconds),
        otp=otp,
        audit=AuditService(AuditEventRepository(db)),
        pdf=PdfService(s.max_upload_mb * 1024 * 1024),
        crypto=crypto,
        settings=s,
    )


def get_ctx(request: Request) -> RequestContext:
    ip = request.client.host if request.client else "unknown"
    return RequestContext(ip=ip, user_agent=request.headers.get("user-agent", ""))
