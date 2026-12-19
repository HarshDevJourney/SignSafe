from fastapi import APIRouter, Depends, File, UploadFile

from app.config import get_settings
from app.deps import get_ctx, get_signing_service
from app.schemas import PublicCheckResponse, VerifyResponse
from app.services.audit import RequestContext
from app.services.signing import SigningService

router = APIRouter(prefix="/api", tags=["verify"])


@router.post("/verify", response_model=VerifyResponse)
def verify(
    file: UploadFile = File(...),
    svc: SigningService = Depends(get_signing_service),
    ctx: RequestContext = Depends(get_ctx),
):
    data = file.file.read(get_settings().max_upload_mb * 1024 * 1024 + 1)
    return svc.verify_pdf(data, ctx)


@router.get("/check/{document_id}", response_model=PublicCheckResponse)
def public_check(document_id: str, svc: SigningService = Depends(get_signing_service)):
    """Public, read-only record status. This is the page the QR code on the PDF opens."""
    return svc.public_check(document_id)
