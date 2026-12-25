import io

import pytest
from PIL import Image
from reportlab.lib.pdfencrypt import StandardEncryption
from reportlab.pdfgen.canvas import Canvas

from app.checks.file_check import MAX_BYTES, FileRejected, check_file


def pdf(pages: int = 1, password: str | None = None) -> bytes:
    buffer = io.BytesIO()
    canvas = Canvas(buffer, encrypt=StandardEncryption(password) if password else None)
    for number in range(pages):
        canvas.drawString(100, 700, f"Page {number + 1}")
        canvas.showPage()
    canvas.save()
    return buffer.getvalue()


def image(kind: str, size=(40, 30)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, "white").save(buffer, kind)
    return buffer.getvalue()


def rejected(data: bytes) -> str:
    with pytest.raises(FileRejected) as caught:
        check_file(data)
    assert caught.value.message
    return caught.value.code


def test_accepts_the_three_file_types():
    assert (check_file(pdf(2)).mime_type, check_file(pdf(2)).pages) == ("application/pdf", 2)
    assert check_file(image("PNG")).extension == ".png"
    assert check_file(image("JPEG")).mime_type == "image/jpeg"


def test_page_limit():
    assert check_file(pdf(10)).pages == 10
    assert rejected(pdf(11)) == "TOO_MANY_PAGES"


def test_size_limit():
    whole = image("PNG")
    assert check_file(whole + b"\0" * (MAX_BYTES - len(whole))).size == MAX_BYTES
    assert rejected(whole + b"\0" * (MAX_BYTES - len(whole) + 1)) == "FILE_TOO_LARGE"


def test_rejects_other_contents_whatever_the_name():
    assert rejected(b"MZ\x90\x00" + b"\0" * 200) == "FILE_TYPE"  # a Windows program
    assert rejected(b"<html></html>") == "FILE_TYPE"
    assert rejected(b"") == "FILE_EMPTY"


def test_rejects_locked_and_damaged_files():
    assert rejected(pdf(password="secret")) == "FILE_LOCKED"
    assert rejected(b"%PDF-1.7\nnot really a pdf") == "FILE_DAMAGED"
    assert rejected(image("PNG")[:40]) == "FILE_DAMAGED"


def test_rejects_pictures_with_too_many_pixels():
    buffer = io.BytesIO()
    Image.new("1", (10_000, 5_001)).save(buffer, "PNG")
    assert rejected(buffer.getvalue()) == "IMAGE_TOO_LARGE"
