from typing import Optional

from datetime import datetime

from sqlalchemy import func, select, update

from app.models import AuditEvent, Document, Signature, SigningRequest
from app.repositories.base import BaseRepository


class DocumentRepository(BaseRepository[Document]):
    @property
    def model(self) -> type[Document]:
        return Document

    def signed_without_snapshot(self, limit: int = 100) -> list[Document]:
        """Documents signed before snapshots existed. Maintenance upgrades them."""
        stmt = select(Document).where(
            Document.status == "signed", Document.snapshot.is_(None), Document.signed_data.is_not(None)
        ).limit(limit)
        return list(self.session.execute(stmt).scalars())

    def drop_leftover_originals(self) -> int:
        stmt = update(Document).where(
            Document.status == "signed", Document.file_data.is_not(None), Document.snapshot.is_not(None)
        ).values(file_data=None)
        return self.session.execute(stmt).rowcount

    def purge_expired_signed_copies(self, now: datetime) -> int:
        stmt = update(Document).where(
            Document.signed_data.is_not(None),
            Document.signed_data_expires_at.is_not(None),
            Document.signed_data_expires_at < now,
        ).values(signed_data=None)
        return self.session.execute(stmt).rowcount

    def get_by_signed_hash(self, signed_hash: str) -> Optional[Document]:
        stmt = select(Document).where(Document.signed_hash == signed_hash)
        return self.session.execute(stmt).scalars().first()


class SigningRequestRepository(BaseRepository[SigningRequest]):
    @property
    def model(self) -> type[SigningRequest]:
        return SigningRequest

    def get_by_token_hash(self, token_hash: str) -> Optional[SigningRequest]:
        stmt = select(SigningRequest).where(SigningRequest.token_hash == token_hash)
        return self.session.execute(stmt).scalars().first()


class AuditEventRepository(BaseRepository[AuditEvent]):
    @property
    def model(self) -> type[AuditEvent]:
        return AuditEvent

    def last_for_document(self, document_id: str) -> Optional[AuditEvent]:
        stmt = (
            select(AuditEvent)
            .where(AuditEvent.document_id == document_id)
            .order_by(AuditEvent.id.desc())
            .limit(1)
        )
        return self.session.execute(stmt).scalars().first()

    def list_for_document(self, document_id: str) -> list[AuditEvent]:
        stmt = (
            select(AuditEvent)
            .where(AuditEvent.document_id == document_id)
            .order_by(AuditEvent.id.asc())
        )
        return list(self.session.execute(stmt).scalars())


class SignatureRepository(BaseRepository[Signature]):
    @property
    def model(self) -> type[Signature]:
        return Signature

    def get_for_document(self, document_id: str) -> Optional[Signature]:
        stmt = select(Signature).where(Signature.document_id == document_id)
        return self.session.execute(stmt).scalars().first()

    def find_by_prefix(self, prefix: bytes, limit: int = 5) -> list[Signature]:
        """Signatures whose image starts with these bytes (the fingerprint hidden in a file)."""
        stmt = (
            select(Signature)
            .where(func.substr(Signature.signature_png, 1, len(prefix)) == prefix)
            .limit(limit)
        )
        return list(self.session.execute(stmt).scalars())
