from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import Response
from pydantic import EmailStr

from app.config import get_settings
from app.deps import get_ctx, get_signing_service
from app.schemas import AuditResponse, CreateDocumentResponse
from app.services.images import image_type
from app.services.audit import RequestContext
from app.services.signing import SigningService

router = APIRouter(prefix="/api", tags=["documents"])


@router.post("/documents", response_model=CreateDocumentResponse, status_code=201)
def create_document(
    file: UploadFile = File(...),
    signer_email: EmailStr = Form(...),
    owner_email: EmailStr = Form(...),
    svc: SigningService = Depends(get_signing_service),
    ctx: RequestContext = Depends(get_ctx),
):
    settings = get_settings()
    data = file.file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    doc, token, req = svc.create_document(data, file.filename or "document.pdf", owner_email, signer_email, ctx)
    return CreateDocumentResponse(
        document_id=doc.id,
        signing_link=f"{settings.frontend_url}/sign/{token}",
        expires_at=req.expires_at,
    )


@router.get("/documents/{document_id}/audit", response_model=AuditResponse)
def get_audit(document_id: str, svc: SigningService = Depends(get_signing_service)):
    return svc.get_audit(document_id)


@router.get("/documents/{document_id}/download")
def download(document_id: str, svc: SigningService = Depends(get_signing_service)):
    doc = svc.get_signed_document(document_id)
    # Same name the sender uploaded: nothing in the filename reveals the file was signed.
    ascii_name = doc.filename.encode("ascii", "ignore").decode().replace('"', "") or "document.pdf"
    return Response(
        content=doc.signed_data,
        media_type=image_type(doc.signed_data) or "application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(doc.filename)}"
        },
    )
