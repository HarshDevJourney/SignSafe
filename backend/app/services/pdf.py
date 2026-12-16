import base64
import json
from io import BytesIO

from pypdf import PdfReader, PdfWriter
from reportlab.graphics import renderPDF
from reportlab.graphics.barcode import qr
from reportlab.graphics.shapes import Drawing
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.exceptions import InvalidFileError
from app.services.images import embed_hidden, image_type, validate_image

MAGIC = b"%PDF-"


class PdfService:
    def __init__(self, max_bytes: int) -> None:
        self.max_bytes = max_bytes

    # ---- uploads -------------------------------------------------------
    def normalize_upload(self, data: bytes, filename: str) -> tuple[bytes, str]:
        """Accept a PDF or an image. Both are kept exactly as uploaded."""
        if not data or len(data) > self.max_bytes:
            raise InvalidFileError()
        if data.startswith(MAGIC):
            self.validate(data, strict=True)
            return data, filename
        if image_type(data):
            validate_image(data)
            return data, filename
        raise InvalidFileError()

    def validate(self, data: bytes, strict: bool = True) -> None:
        """Magic bytes + size always. `strict` also parses the file (uploads only)."""
        if not data or len(data) > self.max_bytes or not data.startswith(MAGIC):
            raise InvalidFileError()
        if not strict:
            return
        try:
            reader = PdfReader(BytesIO(data))
            if reader.is_encrypted or len(reader.pages) == 0:
                raise InvalidFileError()
        except InvalidFileError:
            raise
        except Exception as exc:
            raise InvalidFileError() from exc

    def validate_for_verify(self, data: bytes) -> None:
        """Type and size only: tampered files may not parse, so they are just hashed."""
        # Signing adds the hidden signature, so a signed file can exceed the upload limit a little.
        if len(data) > self.max_bytes + 1_000_000 or not (data.startswith(MAGIC) or image_type(data)):
            raise InvalidFileError()

    # ---- signing -------------------------------------------------------
    @staticmethod
    def _qr_page(verify_url: str):
        buf = BytesIO()
        width, height = A4
        c = canvas.Canvas(buf, pagesize=A4)
        c.setFont("Helvetica-Bold", 24)
        c.drawCentredString(width / 2, height - 140, "Verify this document")
        c.setFont("Helvetica", 11)
        c.drawCentredString(width / 2, height - 164, "Scan the code to check whether this document has been")
        c.drawCentredString(width / 2, height - 179, "changed since it was signed.")

        widget = qr.QrCodeWidget(verify_url, barLevel="M")
        x0, y0, x1, y1 = widget.getBounds()
        size = 250
        drawing = Drawing(size, size, transform=[size / (x1 - x0), 0, 0, size / (y1 - y0), 0, 0])
        drawing.add(widget)
        top = (height - size) / 2 - 10
        renderPDF.draw(drawing, c, (width - size) / 2, top)

        c.setFont("Helvetica", 8)
        c.drawCentredString(width / 2, top - 16, verify_url)
        c.setFont("Helvetica", 9)
        c.drawCentredString(width / 2, 60, "SignSafe demo. This page is part of the sealed file.")
        c.showPage()
        c.save()
        buf.seek(0)
        return PdfReader(buf).pages[0]

    def embed_signature(
        self, pdf_bytes: bytes, png_bytes: bytes, signer_email: str, signed_at_text: str, verify_url: str
    ) -> bytes:
        """Keep the signature invisible. PDFs get one QR page; images get nothing added to view.

        No page of the original is touched. The signature image, signer and time live in custom
        document-info keys; one extra last page carries a QR code to the public check page.
        The server seal covers the whole file, QR page included.
        """
        if image_type(pdf_bytes):
            payload = json.dumps(
                {"signer": signer_email, "signed_at": signed_at_text,
                 "signature": base64.b64encode(png_bytes).decode()}
            )
            return embed_hidden(pdf_bytes, payload.encode("ascii"))
        writer = PdfWriter(clone_from=PdfReader(BytesIO(pdf_bytes)))
        writer.add_page(self._qr_page(verify_url))
        writer.add_metadata(
            {
                "/SignSafeSigner": signer_email,
                "/SignSafeSignedAt": signed_at_text,
                "/SignSafeSignature": base64.b64encode(png_bytes).decode(),
            }
        )
        out = BytesIO()
        writer.write(out)
        return out.getvalue()
