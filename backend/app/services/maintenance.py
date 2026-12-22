"""Housekeeping that keeps storage small. Runs at startup and then every hour.

1. Upgrade documents signed before snapshots existed (build the snapshot, drop the original).
2. Delete any original left behind on a signed document.
3. Delete signed copies whose download window has passed.
"""
import logging
from datetime import timedelta

from sqlalchemy.orm import Session

from app.config import Settings
from app.models import utcnow
from app.repositories import DocumentRepository
from app.services.images import image_type
from app.services.snapshot import build_snapshot, snapshot_secret

log = logging.getLogger("signsafe.maintenance")


def run_maintenance(session: Session, settings: Settings) -> dict[str, int]:
    repo = DocumentRepository(session)
    now = utcnow()
    secret = snapshot_secret(settings.session_secret)
    upgraded = 0
    while batch := repo.signed_without_snapshot():
        progressed = False
        for doc in batch:
            try:
                doc.snapshot = build_snapshot(doc.signed_data, secret, settings.snapshot_text, settings.merkle_min_pages)
            except Exception:
                log.exception("Could not build a snapshot for document %s", doc.id)
                doc.snapshot = b""  # mark as tried so the loop ends; verifying still works by hash
            doc.kind = "image" if image_type(doc.signed_data) else "pdf"
            if settings.signed_copy_days > 0:
                doc.signed_data_expires_at = doc.signed_data_expires_at or now + timedelta(days=settings.signed_copy_days)
            else:
                doc.signed_data = None
            upgraded += 1
            progressed = True
        session.commit()
        if not progressed:
            break
    dropped = repo.drop_leftover_originals()
    purged = repo.purge_expired_signed_copies(now)
    session.commit()
    result = {"upgraded": upgraded, "originals_dropped": dropped, "copies_expired": purged}
    if any(result.values()):
        log.info("Maintenance: %s", result)
    return result
