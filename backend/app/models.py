"""Entities. They guard their own rules (expiry, hashing) so routers stay thin."""
import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

GENESIS_HASH = "0" * 64


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(value: datetime) -> datetime:
    """SQLite returns naive datetimes; Postgres returns aware ones. Normalise."""
    return value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)


def new_id() -> str:
    return str(uuid.uuid4())


class Document(Base):
    """Aggregate root: owns its signing requests, audit events and signature."""

    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    owner_email: Mapped[str] = mapped_column(String(320))
    filename: Mapped[str] = mapped_column(String(255))
    kind: Mapped[str] = mapped_column(String(8), default="pdf")  # "pdf" or "image"
    # The upload, only while waiting to be signed. Deleted the moment the document is signed.
    file_data: Mapped[Optional[bytes]] = mapped_column(LargeBinary, nullable=True)
    # Temporary signed copy so people can download it. Cleared after `signed_copy_days`.
    signed_data: Mapped[Optional[bytes]] = mapped_column(LargeBinary, nullable=True)
    signed_data_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    # Small compressed fingerprint of the signed file (kept forever). Powers "what changed".
    snapshot: Mapped[Optional[bytes]] = mapped_column(LargeBinary, nullable=True)
    original_hash: Mapped[str] = mapped_column(String(64))
    signed_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    requests: Mapped[list["SigningRequest"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    audit_events: Mapped[list["AuditEvent"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="AuditEvent.id"
    )
    signature: Mapped[Optional["Signature"]] = relationship(
        back_populates="document", uselist=False, cascade="all, delete-orphan"
    )

    @property
    def is_signed(self) -> bool:
        return self.status == "signed"

    def mark_signed(
        self, signed_bytes: bytes, signed_hash: str, snapshot: bytes, keep_until: Optional[datetime]
    ) -> None:
        """Seal the document. The original upload is dropped; only the snapshot is kept for good."""
        self.signed_hash = signed_hash
        self.snapshot = snapshot
        self.file_data = None
        self.signed_data = signed_bytes if keep_until else None
        self.signed_data_expires_at = keep_until
        self.status = "signed"

    @property
    def can_download(self) -> bool:
        return self.signed_data is not None


class SigningRequest(Base):
    __tablename__ = "signing_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), index=True)
    signer_email: Mapped[str] = mapped_column(String(320))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    document: Mapped[Document] = relationship(back_populates="requests")

    def is_expired(self, now: datetime | None = None) -> bool:
        return as_utc(self.expires_at) <= (now or utcnow())

    def is_used(self) -> bool:
        return self.used_at is not None


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), index=True)
    event_type: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    ip: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    prev_hash: Mapped[str] = mapped_column(String(64))
    event_hash: Mapped[str] = mapped_column(String(64))

    document: Mapped[Document] = relationship(back_populates="audit_events")

    def compute_hash(self) -> str:
        """event_hash = SHA256(prev_hash + event_type + payload + timestamp)"""
        body = "|".join(
            [
                self.prev_hash,
                self.event_type,
                json.dumps(self.payload or {}, sort_keys=True, separators=(",", ":")),
                as_utc(self.created_at).isoformat(),
            ]
        )
        return hashlib.sha256(body.encode()).hexdigest()


class Signature(Base):
    __tablename__ = "signatures"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), unique=True)
    signer_email: Mapped[str] = mapped_column(String(320))
    signature_png: Mapped[bytes] = mapped_column(LargeBinary)
    final_hash: Mapped[str] = mapped_column(String(64))
    server_seal: Mapped[str] = mapped_column(String(256))
    signed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    document: Mapped[Document] = relationship(back_populates="signature")
