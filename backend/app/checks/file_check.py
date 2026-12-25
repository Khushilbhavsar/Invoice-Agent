"""Checks an uploaded file by looking at its contents, not only its name."""

import hashlib
import io
import warnings
from dataclasses import dataclass
from threading import Lock

import pypdfium2 as pdfium
from PIL import Image

MAX_BYTES = 5 * 1024 * 1024
MAX_PAGES = 10
MAX_PIXELS = 50_000_000  # a small file can unpack into a huge picture

# PDFium must only be used by one thread at a time.
pdfium_lock = Lock()


class FileRejected(Exception):
    """The file cannot be accepted. The message is written for the person uploading it."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class FileInfo:
    mime_type: str
    extension: str
    size: int
    pages: int
    sha256: str


def _count_pdf_pages(data: bytes) -> int:
    with pdfium_lock:
        try:
            document = pdfium.PdfDocument(data)
        except pdfium.PdfiumError as error:
            if "password" in str(error).lower():
                raise FileRejected(
                    "FILE_LOCKED",
                    "This PDF is password-protected. Remove the password and try again.",
                ) from None
            raise FileRejected(
                "FILE_DAMAGED", "This PDF is damaged and cannot be opened."
            ) from None
        try:
            return len(document)
        finally:
            document.close()


def _check_image(data: bytes) -> None:
    damaged = FileRejected("FILE_DAMAGED", "This image is damaged and cannot be opened.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as image:
                if image.width * image.height > MAX_PIXELS:
                    raise FileRejected(
                        "IMAGE_TOO_LARGE", "This image is too large. Use one under 50 megapixels."
                    )
                image.load()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise damaged from None


def check_file(data: bytes) -> FileInfo:
    if not data:
        raise FileRejected("FILE_EMPTY", "This file is empty.")
    if len(data) > MAX_BYTES:
        raise FileRejected("FILE_TOO_LARGE", "This file is over 5 MB. Upload a smaller one.")

    pages = 1
    if data.startswith(b"%PDF-"):
        mime_type, extension = "application/pdf", ".pdf"
        pages = _count_pdf_pages(data)
        if pages == 0:
            raise FileRejected("FILE_DAMAGED", "This PDF has no pages.")
        if pages > MAX_PAGES:
            raise FileRejected(
                "TOO_MANY_PAGES", f"This PDF has {pages} pages. The limit is {MAX_PAGES}."
            )
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):
        mime_type, extension = "image/png", ".png"
        _check_image(data)
    elif data.startswith(b"\xff\xd8\xff"):
        mime_type, extension = "image/jpeg", ".jpg"
        _check_image(data)
    else:
        raise FileRejected(
            "FILE_TYPE", "Only PDF, JPG and PNG files are accepted. This file is something else."
        )

    return FileInfo(mime_type, extension, len(data), pages, hashlib.sha256(data).hexdigest())
