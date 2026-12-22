from fastapi import APIRouter, Depends, Header
from fastapi.responses import Response

from app.deps import get_ctx, get_signing_service
from app.schemas import (
    LinkInfo,
    OtpRequestResponse,
    OtpVerifyBody,
    OtpVerifyResponse,
    SubmitBody,
    SubmitResponse,
)
from app.services.images import image_type
from app.services.audit import RequestContext
from app.services.signing import SigningService

router = APIRouter(prefix="/api/sign", tags=["signing"])


@router.get("/{token}", response_model=LinkInfo)
def link_info(token: str, svc: SigningService = Depends(get_signing_service), ctx: RequestContext = Depends(get_ctx)):
    req, doc = svc.open_link(token, ctx)
    return LinkInfo(document_id=doc.id, filename=doc.filename, signer_email=req.signer_email,
                    expires_at=req.expires_at, is_image=bool(image_type(doc.file_data)))


@router.get("/{token}/pdf")
def preview_pdf(token: str, svc: SigningService = Depends(get_signing_service)):
    doc = svc.get_pdf(token)
    return Response(content=doc.file_data, media_type=image_type(doc.file_data) or "application/pdf", headers={"Content-Disposition": "inline"})


@router.post("/{token}/otp/request", response_model=OtpRequestResponse)
def otp_request(token: str, svc: SigningService = Depends(get_signing_service), ctx: RequestContext = Depends(get_ctx)):
    return OtpRequestResponse(expires_in=svc.request_otp(token, ctx))


@router.post("/{token}/otp/verify", response_model=OtpVerifyResponse)
def otp_verify(
    token: str, body: OtpVerifyBody,
    svc: SigningService = Depends(get_signing_service), ctx: RequestContext = Depends(get_ctx),
):
    return OtpVerifyResponse(session_token=svc.verify_otp(token, body.code, ctx))


@router.post("/{token}/submit", response_model=SubmitResponse)
def submit(
    token: str, body: SubmitBody,
    x_session_token: str | None = Header(default=None),
    svc: SigningService = Depends(get_signing_service), ctx: RequestContext = Depends(get_ctx),
):
    doc = svc.submit(token, x_session_token, body.signature_png, ctx)
    return SubmitResponse(document_id=doc.id, final_hash=doc.signed_hash or "")
