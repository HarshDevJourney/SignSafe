import base64
import re
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from reportlab.pdfgen import canvas
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401
from app.db import Base, get_db
from app.deps import get_crypto, get_email_sender, get_otp_store
from app.main import create_app
from app.senders.email_sender import EmailSender
from app.services.crypto import CryptoService
from app.stores.otp_store import InMemoryOtpStore


class CapturingSender(EmailSender):
    """Fake sender: this is what dependency injection buys us in tests."""

    def __init__(self):
        self.messages: list[tuple[str, str, str]] = []

    def send(self, to, subject, body):
        self.messages.append((to, subject, body))

    def last_code(self) -> str:
        return re.search(r"\b(\d{6})\b", self.messages[-1][2]).group(1)


@pytest.fixture()
def sender():
    return CapturingSender()


@pytest.fixture()
def session_factory():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@pytest.fixture()
def client(session_factory, sender, tmp_path):
    app = create_app()
    store = InMemoryOtpStore()
    crypto = CryptoService(str(tmp_path / "key.pem"))

    def override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_otp_store] = lambda: store
    app.dependency_overrides[get_email_sender] = lambda: sender
    app.dependency_overrides[get_crypto] = lambda: crypto
    return TestClient(app)


@pytest.fixture()
def pdf_bytes() -> bytes:
    buf = BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(100, 750, "Test agreement")
    c.save()
    return buf.getvalue()


@pytest.fixture()
def signature_data_url() -> str:
    img = Image.new("RGBA", (200, 60), (0, 0, 0, 0))
    for x in range(20, 180):
        img.putpixel((x, 30), (0, 0, 0, 255))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


class Flow:
    """Helper that walks the happy path step by step."""

    def __init__(self, client, sender, pdf_bytes, signature):
        self.client, self.sender, self.pdf, self.signature = client, sender, pdf_bytes, signature

    def upload(self, filename="contract.pdf", data=None, content_type="application/pdf"):
        res = self.client.post(
            "/api/documents",
            files={"file": (filename, data if data is not None else self.pdf, content_type)},
            data={"signer_email": "signer@example.com", "owner_email": "owner@example.com"},
        )
        assert res.status_code == 201, res.text
        body = res.json()
        self.document_id = body["document_id"]
        self.token = body["signing_link"].rsplit("/", 1)[1]
        return body

    def request_otp(self):
        return self.client.post(f"/api/sign/{self.token}/otp/request")

    def verify_otp(self, code=None):
        return self.client.post(f"/api/sign/{self.token}/otp/verify", json={"code": code or self.sender.last_code()})

    def submit(self, session_token):
        return self.client.post(
            f"/api/sign/{self.token}/submit",
            json={"signature_png": self.signature},
            headers={"X-Session-Token": session_token},
        )

    def sign_fully(self):
        self.upload()
        self.client.get(f"/api/sign/{self.token}")  # signer opens the link
        self.request_otp()
        session = self.verify_otp().json()["session_token"]
        res = self.submit(session)
        assert res.status_code == 200, res.text
        return res.json()


@pytest.fixture()
def flow(client, sender, pdf_bytes, signature_data_url):
    return Flow(client, sender, pdf_bytes, signature_data_url)
