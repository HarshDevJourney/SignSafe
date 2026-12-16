from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class CreateDocumentResponse(BaseModel):
    document_id: str
    signing_link: str
    expires_at: datetime


class LinkInfo(BaseModel):
    document_id: str
    filename: str
    signer_email: str
    expires_at: datetime
    is_image: bool


class OtpRequestResponse(BaseModel):
    sent: bool = True
    expires_in: int


class OtpVerifyBody(BaseModel):
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class OtpVerifyResponse(BaseModel):
    session_token: str


class SubmitBody(BaseModel):
    signature_png: str = Field(description="data:image/png;base64,... string")


class SubmitResponse(BaseModel):
    document_id: str
    final_hash: str


class AuditEventOut(BaseModel):
    id: int
    event_type: str
    created_at: datetime
    ip: Optional[str]
    event_hash: str
    short_hash: str


class AuditResponse(BaseModel):
    document_id: str
    filename: str
    is_image: bool
    status: str
    chain_intact: bool
    broken_at: Optional[int]
    events: list[AuditEventOut]


class VerifyResponse(BaseModel):
    valid: bool
    document_id: Optional[str]
    filename: Optional[str]
    signer_email: Optional[str]
    file_hash_matches: bool
    seal_valid: Optional[bool]
    audit_chain_intact: Optional[bool]
    message: str


class PublicCheckResponse(BaseModel):
    document_id: str
    filename: str
    signed: bool
    signer_hint: Optional[str]
    signed_at: Optional[datetime]
    final_hash: Optional[str]
    seal_valid: Optional[bool]
    audit_chain_intact: bool
