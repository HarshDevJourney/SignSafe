"""Facade: one simple entry point for the routers over five smaller services."""
import base64
import binascii
import logging
import re
from io import BytesIO
from datetime import timedelta
from pathlib import Path

from pypdf import PdfReader

from app.config import Settings
from app.exceptions import (
    InvalidSignatureError,
    LinkExpiredError,
    LinkInvalidError,
    LinkUsedError,
    NotFoundError,
    SignedCopyExpiredError,
    OtpExpiredError,
    OtpInvalidError,
    OtpLockedError,
    OtpRequiredError,
    SigningFailedError,
)
from app.models import Document, Signature, SigningRequest, utcnow
from app.repositories import (
    DocumentRepository,
    SignatureRepository,
    SigningRequestRepository,
)
from app.schemas import AuditEventOut, AuditResponse, DiffReport, PublicCheckResponse, VerifyResponse
from app.services.audit import AuditService, RequestContext
from app.services.diff import build_diff, change_score
from app.services.diff import BROKEN_SNAPSHOT
from app.services.snapshot import build_snapshot, load_snapshot, snapshot_root, snapshot_secret
from app.services.crypto import CryptoService, safe_equal, sha256_hex
from app.services.images import image_type
from app.services.otp import OtpService
from app.services.pdf import PdfService
from app.services.tokens import SessionService, TokenService

log = logging.getLogger("signsafe.signing")

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
MAX_SIGNATURE_BYTES = 500_000
DATA_URL_PREFIX = "data:image/png;base64,"
# Every signed file carries the signer's PNG, base64-encoded, in its hidden metadata.
EMBEDDED_SIGNATURE = re.compile(rb"iVBORw0KGgo[A-Za-z0-9+/=]{64,}")
CHECK_URL = re.compile(r"/check/([0-9a-fA-F-]{36})")


class SigningService:
    def __init__(
        self,
        documents: DocumentRepository,
        requests: SigningRequestRepository,
        signatures: SignatureRepository,
        tokens: TokenService,
        sessions: SessionService,
        otp: OtpService,
        audit: AuditService,
        pdf: PdfService,
        crypto: CryptoService,
        settings: Settings,
    ) -> None:
        self.documents, self.requests, self.signatures = documents, requests, signatures
        self.tokens, self.sessions, self.otp = tokens, sessions, otp
        self.audit, self.pdf, self.crypto, self.settings = audit, pdf, crypto, settings

    # ---- helpers -------------------------------------------------------
    @property
    def _secret(self) -> bytes:
        return snapshot_secret(self.settings.session_secret)

    def _resolve(self, token: str) -> tuple[SigningRequest, Document]:
        req = self.requests.get_by_token_hash(self.tokens.hash(token))
        if req is None:
            raise LinkInvalidError()
        if req.is_used():
            raise LinkUsedError()
        if req.is_expired():
            raise LinkExpiredError()
        return req, req.document

    @staticmethod
    def _decode_signature(data_url: str) -> bytes:
        if not data_url.startswith(DATA_URL_PREFIX):
            raise InvalidSignatureError()
        try:
            png = base64.b64decode(data_url[len(DATA_URL_PREFIX):], validate=True)
        except (binascii.Error, ValueError) as exc:
            raise InvalidSignatureError() from exc
        if not png.startswith(PNG_MAGIC) or len(png) > MAX_SIGNATURE_BYTES:
            raise InvalidSignatureError()
        return png

    # ---- owner side ----------------------------------------------------
    def create_document(self, data: bytes, filename: str, owner_email: str, signer_email: str, ctx: RequestContext):
        safe_name = Path(filename or "document.pdf").name[:200] or "document.pdf"
        data, safe_name = self.pdf.normalize_upload(data, safe_name)  # kept as uploaded
        doc = self.documents.add(
            Document(
                owner_email=owner_email, filename=safe_name, file_data=data, original_hash=sha256_hex(data),
                kind="image" if image_type(data) else "pdf",
            )
        )
        token, token_hash = self.tokens.generate()
        req = self.requests.add(
            SigningRequest(
                document_id=doc.id,
                signer_email=signer_email,
                token_hash=token_hash,
                expires_at=utcnow() + timedelta(hours=self.settings.link_ttl_hours),
            )
        )
        self.audit.record(
            doc.id, "document_uploaded",
            {"filename": safe_name, "original_hash": doc.original_hash, "signer_email": signer_email}, ctx,
        )
        self.documents.commit()
        return doc, token, req

    # ---- signer side ---------------------------------------------------
    def open_link(self, token: str, ctx: RequestContext):
        req, doc = self._resolve(token)
        self.audit.record(doc.id, "link_opened", {}, ctx)
        self.documents.commit()
        return req, doc

    def get_pdf(self, token: str) -> Document:
        _, doc = self._resolve(token)
        return doc

    def request_otp(self, token: str, ctx: RequestContext) -> int:
        req, doc = self._resolve(token)
        self.otp.check_rate_limit(ctx.ip, "otp_request")
        self.otp.issue(req.id, req.signer_email, doc.filename)
        self.audit.record(doc.id, "otp_sent", {"signer_email": req.signer_email}, ctx)
        self.documents.commit()
        return self.otp.ttl

    def verify_otp(self, token: str, code: str, ctx: RequestContext) -> str:
        req, doc = self._resolve(token)
        try:
            self.otp.verify(req.id, code)
        except (OtpInvalidError, OtpExpiredError, OtpLockedError) as exc:
            self.audit.record(doc.id, "otp_failed", {"reason": exc.code}, ctx)
            self.documents.commit()
            raise
        self.audit.record(doc.id, "otp_verified", {}, ctx)
        self.documents.commit()
        return self.sessions.issue(req.id)

    def submit(self, token: str, session_token: str | None, signature_data_url: str, ctx: RequestContext) -> Document:
        req, doc = self._resolve(token)
        if not self.sessions.validate(session_token, req.id):
            raise OtpRequiredError()
        png = self._decode_signature(signature_data_url)

        # Fail closed: any problem embedding/sealing rejects the action, changes nothing.
        try:
            signed_at = utcnow()
            signed_bytes = self.pdf.embed_signature(
                doc.file_data, png, req.signer_email, signed_at.strftime("%Y-%m-%d %H:%M UTC"),
                f"{self.settings.frontend_url}/check/{doc.id}",
            )
            final_hash = sha256_hex(signed_bytes)
            seal = self.crypto.seal(final_hash)
            snapshot = build_snapshot(
                signed_bytes, self._secret, self.settings.snapshot_text, self.settings.merkle_min_pages
            )
        except Exception as exc:
            log.exception("Signing failed for document %s", doc.id)
            self.documents.session.rollback()
            raise SigningFailedError() from exc

        days = self.settings.signed_copy_days
        keep_until = signed_at + timedelta(days=days) if days > 0 else None
        doc.mark_signed(signed_bytes, final_hash, snapshot, keep_until)
        self.signatures.add(
            Signature(
                document_id=doc.id, signer_email=req.signer_email, signature_png=png,
                final_hash=final_hash, server_seal=seal, signed_at=signed_at,
            )
        )
        req.used_at = signed_at
        # The snapshot's hash (and Merkle root, for long documents) goes into the audit chain, so
        # editing the stored snapshot later can be detected.
        proof = {"snapshot_hash": sha256_hex(snapshot)}
        if root := snapshot_root(snapshot):
            proof["snapshot_root"] = root
        self.audit.record(
            doc.id, "document_signed",
            {"final_hash": final_hash, "signer_email": req.signer_email, **proof}, ctx,
        )
        self.documents.commit()
        return doc

    # ---- reading -------------------------------------------------------
    def get_audit(self, document_id: str) -> AuditResponse:
        doc = self.documents.get(document_id)
        if doc is None:
            raise NotFoundError()
        status = self.audit.verify_chain(doc.id)
        events = [
            AuditEventOut(
                id=e.id, event_type=e.event_type, created_at=e.created_at, ip=e.ip,
                event_hash=e.event_hash, short_hash=e.event_hash[:10],
            )
            for e in self.audit.repo.list_for_document(doc.id)
        ]
        return AuditResponse(
            document_id=doc.id, filename=doc.filename, is_image=doc.kind == "image", status=doc.status,
            download_available=doc.can_download, download_expires_at=doc.signed_data_expires_at,
            chain_intact=status.intact, broken_at=status.broken_at, events=events,
        )

    def get_signed_document(self, document_id: str) -> Document:
        doc = self.documents.get(document_id)
        if doc is None or not doc.is_signed:
            raise NotFoundError("No signed file exists for this document.")
        if doc.signed_data is None:
            raise SignedCopyExpiredError()
        return doc

    def verify_pdf(self, data: bytes, ctx: RequestContext) -> VerifyResponse:
        self.pdf.validate_for_verify(data)
        file_hash = sha256_hex(data)
        doc = self.documents.get_by_signed_hash(file_hash)
        if doc is None:
            found = self._find_original(data)
            if found is not None:
                return self._tampered_response(*found, ctx)
            return VerifyResponse(
                valid=False, document_id=None, filename=None, signer_email=None,
                file_hash_matches=False, seal_valid=None, audit_chain_intact=None,
                message="No signed record matches this file. It was changed or was never signed here.",
            )
        sig = self.signatures.get_for_document(doc.id)
        seal_ok = bool(
            sig and safe_equal(sig.final_hash, file_hash) and self.crypto.verify_seal(sig.final_hash, sig.server_seal)
        )
        chain = self.audit.verify_chain(doc.id)
        valid = seal_ok and chain.intact
        self.audit.record(doc.id, "document_verified", {"result": "valid" if valid else "invalid"}, ctx)
        self.documents.commit()
        return VerifyResponse(
            valid=valid, document_id=doc.id, filename=doc.filename,
            signer_email=sig.signer_email if sig else None,
            file_hash_matches=True, seal_valid=seal_ok, audit_chain_intact=chain.intact,
            message="Every check passed." if valid else "The file matches, but a record check failed.",
        )

    # ---- "what changed" --------------------------------------------------
    def _candidate_originals(self, data: bytes) -> list[Document]:
        """Which sealed documents could this file have come from? Uses what the file carries:
        the hidden signature image first, then the document id printed on the QR page."""
        found: dict[str, Document] = {}

        def add_by_signature(b64: bytes) -> None:
            text = b64.strip().rstrip(b"=")
            try:
                head = base64.b64decode(text[: len(text) // 4 * 4])
            except (binascii.Error, ValueError):
                return
            for sig in self.signatures.find_by_prefix(head[:256]) if head else []:
                doc = self.documents.get(sig.document_id)
                if sig.signature_png.startswith(head) and doc and doc.is_signed and bool(doc.snapshot):
                    found.setdefault(doc.id, doc)

        if data.startswith(b"%PDF-"):
            # PDF strings escape characters (a "/" becomes \057), so read the metadata properly.
            try:
                reader = PdfReader(BytesIO(data))
                add_by_signature(str((reader.metadata or {}).get("/SignSafeSignature", "")).encode())
                if not found:  # signature stripped: the QR page still names the document
                    for page in reader.pages[-3:]:
                        for doc_id in CHECK_URL.findall(page.extract_text() or ""):
                            doc = self.documents.get(doc_id)
                            if doc and doc.is_signed and bool(doc.snapshot):
                                found.setdefault(doc.id, doc)
            except Exception:
                pass
        else:  # images store it as plain JSON in a metadata chunk
            for match in list(EMBEDDED_SIGNATURE.finditer(data))[:3]:
                add_by_signature(match.group())
        return list(found.values())

    def _find_original(self, data: bytes) -> tuple[Document, DiffReport] | None:
        """Best matching sealed original and the diff against it, or None if there is none."""
        best: tuple[int, Document, DiffReport] | None = None
        for doc in self._candidate_originals(data):
            report = build_diff(load_snapshot(doc.snapshot), data, self._secret)
            if self._snapshot_edited(doc):  # stored snapshot no longer matches what was recorded at signing
                report.notes.insert(0, BROKEN_SNAPSHOT)
                if report.merkle:
                    report.merkle.snapshot_intact = False
            score = change_score(report)
            if best is None or score < best[0]:
                best = (score, doc, report)
        return (best[1], best[2]) if best else None

    def _snapshot_edited(self, doc: Document) -> bool:
        """True if the stored snapshot differs from the hash written to the audit chain at signing.
        Documents signed before this check existed have no recorded hash and are not flagged."""
        for event in self.audit.repo.list_for_document(doc.id):
            if event.event_type == "document_signed":
                recorded = event.payload.get("snapshot_hash")
                return bool(recorded) and recorded != sha256_hex(doc.snapshot)
        return False

    def _tampered_response(self, doc: Document, report: DiffReport, ctx: RequestContext) -> VerifyResponse:
        sig = self.signatures.get_for_document(doc.id)
        summary = {"additions": report.additions, "deletions": report.deletions, "kind": report.kind}
        if report.image:
            summary["changed_regions"] = len(report.image.regions)
        self.audit.record(doc.id, "tamper_detected", summary, ctx)
        self.documents.commit()
        return VerifyResponse(
            valid=False, document_id=doc.id, filename=doc.filename,
            signer_email=sig.signer_email if sig else None,
            file_hash_matches=False, seal_valid=None, audit_chain_intact=None,
            message="This file was changed after it was signed. The differences from the sealed original are shown below.",
            diff=report,
        )

    def public_check(self, document_id: str) -> PublicCheckResponse:
        """What the QR code opens. Read-only, reveals no email in full and writes no audit event."""
        doc = self.documents.get(document_id)
        if doc is None:
            raise NotFoundError("We have no record of this document.")
        chain = self.audit.verify_chain(doc.id)
        sig = self.signatures.get_for_document(doc.id)
        seal_ok = None
        if sig:
            seal_ok = bool(
                doc.signed_hash
                and safe_equal(sig.final_hash, doc.signed_hash)
                and self.crypto.verify_seal(sig.final_hash, sig.server_seal)
            )
        return PublicCheckResponse(
            document_id=doc.id, filename=doc.filename, signed=doc.is_signed,
            signer_hint=self._mask_email(sig.signer_email) if sig else None,
            signed_at=sig.signed_at if sig else None,
            final_hash=doc.signed_hash, seal_valid=seal_ok, audit_chain_intact=chain.intact,
        )

    @staticmethod
    def _mask_email(email: str) -> str:
        local, _, domain = email.partition("@")
        return f"{local[:1]}***@{domain}"
