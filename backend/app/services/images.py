"""Images stay images: the format is kept and no pixel is re-encoded.

The hidden signature is added as a metadata block that image viewers ignore:
PNG tEXt chunk, JPEG comment segments, or a private WEBP (RIFF) chunk.
"""
import struct
import zlib
from io import BytesIO

from PIL import Image

from app.exceptions import InvalidFileError

Image.MAX_IMAGE_PIXELS = 50_000_000  # reject decompression bombs
KEY = b"SignSafe"


def image_type(data: bytes) -> str | None:
    """MIME type from the magic bytes, or None if this is not a supported image."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def validate_image(data: bytes) -> None:
    try:
        with Image.open(BytesIO(data)) as img:
            img.load()  # full decode, so truncated files are rejected
    except Exception as exc:
        raise InvalidFileError() from exc


def embed_hidden(data: bytes, payload: bytes) -> bytes:
    """Return the same image with `payload` (ASCII) stored in its metadata."""
    kind = image_type(data)
    if kind == "image/png":
        body = b"tEXt" + KEY + b"\0" + payload
        chunk = struct.pack(">I", len(body) - 4) + body + struct.pack(">I", zlib.crc32(body))
        end = data.rindex(b"IEND") - 4  # start of the IEND chunk
        return data[:end] + chunk + data[end:]
    if kind == "image/jpeg":
        pos = 2
        # Stay after JFIF/EXIF, but before any MPF block so its relative offsets still hold.
        while data[pos : pos + 2] in (b"\xff\xe0", b"\xff\xe1"):
            pos += 2 + int.from_bytes(data[pos + 2 : pos + 4], "big")
        segments = b""
        for i in range(0, len(payload), 60_000):  # one segment holds under 64 KB
            body = KEY + b"\0" + payload[i : i + 60_000]
            segments += b"\xff\xfe" + struct.pack(">H", len(body) + 2) + body
        return data[:pos] + segments + data[pos:]
    if kind == "image/webp":
        end = 8 + int.from_bytes(data[4:8], "little")
        chunk = b"SSIG" + struct.pack("<I", len(payload)) + payload + b"\0" * (len(payload) % 2)
        riff = data[8:end] + chunk
        return b"RIFF" + struct.pack("<I", len(riff)) + riff + data[end:]
    raise InvalidFileError()
