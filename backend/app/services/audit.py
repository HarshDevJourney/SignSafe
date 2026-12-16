from dataclasses import dataclass
from typing import Optional

from app.models import GENESIS_HASH, AuditEvent, utcnow
from app.repositories import AuditEventRepository


@dataclass
class RequestContext:
    ip: str = "unknown"
    user_agent: str = ""


@dataclass
class ChainStatus:
    intact: bool
    broken_at: Optional[int] = None


class AuditService:
    """Append-only, hash-chained event log (each event commits to the previous)."""

    def __init__(self, repo: AuditEventRepository) -> None:
        self.repo = repo

    def record(self, document_id: str, event_type: str, payload: dict, ctx: RequestContext) -> AuditEvent:
        last = self.repo.last_for_document(document_id)
        event = AuditEvent(
            document_id=document_id,
            event_type=event_type,
            payload=payload,
            ip=ctx.ip,
            user_agent=(ctx.user_agent or "")[:255],
            created_at=utcnow(),
            prev_hash=last.event_hash if last else GENESIS_HASH,
        )
        event.event_hash = event.compute_hash()
        return self.repo.add(event)

    def verify_chain(self, document_id: str) -> ChainStatus:
        expected_prev = GENESIS_HASH
        for event in self.repo.list_for_document(document_id):
            if event.prev_hash != expected_prev or event.event_hash != event.compute_hash():
                return ChainStatus(False, event.id)
            expected_prev = event.event_hash
        return ChainStatus(True)
