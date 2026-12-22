from datetime import datetime
from typing import Literal, Optional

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
    download_available: bool = False
    download_expires_at: Optional[datetime] = None
    chain_intact: bool
    broken_at: Optional[int]
    events: list[AuditEventOut]


class DiffPart(BaseModel):
    """A run of text inside one line; `changed` marks the exact words that differ."""

    text: str
    changed: bool = False


class DiffRow(BaseModel):
    op: Literal["context", "add", "del"]
    old_no: Optional[int] = None
    new_no: Optional[int] = None
    text: str
    parts: Optional[list[DiffPart]] = None


class PageDiff(BaseModel):
    status: Literal["unchanged", "changed", "added", "removed"]
    old_page: Optional[int] = None
    new_page: Optional[int] = None
    label: Optional[str] = None
    additions: int = 0
    deletions: int = 0
    rows: list[DiffRow] = []
    note: Optional[str] = None


class ImageRegion(BaseModel):
    """A changed area as fractions (0 to 1) of the uploaded image."""

    x: float
    y: float
    w: float
    h: float


class ImageDiff(BaseModel):
    width: int
    height: int
    original_width: int
    original_height: int
    changed_percent: float
    regions: list[ImageRegion]


class MerkleInfo(BaseModel):
    """How the Merkle tree was used for this check."""

    root: str  # first characters of the root hash
    leaf_kind: Literal["pages", "tiles"]
    leaves: int  # pages or tiles in the document
    compared: int  # pages compared line by line, or tiles that differed
    snapshot_intact: bool = True


class DiffReport(BaseModel):
    kind: Literal["text", "image", "binary"]
    additions: int = 0
    deletions: int = 0
    pages: list[PageDiff] = []
    notes: list[str] = []
    image: Optional[ImageDiff] = None
    truncated: bool = False
    method: Literal["simple", "merkle"] = "simple"
    merkle: Optional[MerkleInfo] = None


class VerifyResponse(BaseModel):
    valid: bool
    document_id: Optional[str]
    filename: Optional[str]
    signer_email: Optional[str]
    file_hash_matches: bool
    seal_valid: Optional[bool]
    audit_chain_intact: Optional[bool]
    message: str
    diff: Optional[DiffReport] = None


class PublicCheckResponse(BaseModel):
    document_id: str
    filename: str
    signed: bool
    signer_hint: Optional[str]
    signed_at: Optional[datetime]
    final_hash: Optional[str]
    seal_valid: Optional[bool]
    audit_chain_intact: bool
