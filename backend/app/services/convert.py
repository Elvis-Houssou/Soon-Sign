import io
import subprocess
import tempfile
import zipfile
from pathlib import Path

from PIL import Image, ImageOps
from pypdf import PdfReader, PdfWriter
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

_UNREADABLE = "Ce PDF est protégé ou illisible. Exportez-le sans mot de passe puis réessayez."


class ConversionError(Exception):
    def __init__(self, message_fr: str):
        super().__init__(message_fr)
        self.message_fr = message_fr


def kind(data: bytes) -> str | None:
    """Trust boundary: the type comes from the bytes, never from the client's name or content type."""
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")):
        return "image"
    if data.startswith(b"PK"):
        try:
            if "word/document.xml" in zipfile.ZipFile(io.BytesIO(data)).namelist():
                return "docx"
        except zipfile.BadZipFile:
            pass
    return None


def _reader(pdf: bytes) -> PdfReader:
    try:
        reader = PdfReader(io.BytesIO(pdf))
        if reader.is_encrypted or len(reader.pages) == 0:
            raise ConversionError(_UNREADABLE)
        return reader
    except ConversionError:
        raise
    except Exception:
        raise ConversionError(_UNREADABLE)


def page_count(pdf: bytes) -> int:
    return len(_reader(pdf).pages)


def _images_to_pdf(images: list[bytes]) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    margin = 0.5 * cm
    box_w, box_h = A4[0] - 2 * margin, A4[1] - 2 * margin
    for data in images:
        try:
            # Pillow's default MAX_IMAGE_PIXELS guard raises DecompressionBombError on huge images.
            img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
        except Exception:
            raise ConversionError("Cette image est illisible ou trop grande. Essayez une autre photo.")
        scale = min(box_w / img.width, box_h / img.height)
        w, h = img.width * scale, img.height * scale
        c.drawImage(ImageReader(img), (A4[0] - w) / 2, (A4[1] - h) / 2, w, h)
        c.showPage()
    c.save()
    return buf.getvalue()


def _docx_to_pdf(data: bytes) -> bytes:
    failed = ConversionError("Ce document Word n'a pas pu être converti. Exportez-le en PDF puis réessayez.")
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "document.docx"
        src.write_bytes(data)
        try:
            subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", tmp, str(src)],
                           check=True, timeout=60, capture_output=True)
            return (Path(tmp) / "document.pdf").read_bytes()
        except (OSError, subprocess.SubprocessError):
            raise failed


def to_pdf(files: list[tuple[str, bytes]]) -> bytes:
    """One PDF, one DOCX, or one or more JPG/PNG images (one page each, in order). Blocking: run in a thread."""
    kinds = [kind(data) for _, data in files]
    if kinds == ["pdf"]:
        page_count(files[0][1])
        return files[0][1]
    if kinds == ["docx"]:
        pdf = _docx_to_pdf(files[0][1])
        page_count(pdf)
        return pdf
    if kinds and all(k == "image" for k in kinds):
        return _images_to_pdf([data for _, data in files])
    raise ConversionError("Format non pris en charge. Utilisez PDF, Word, JPG ou PNG.")


def reorder_pages(pdf: bytes, order: list[int], rotate: dict[int, int]) -> bytes:
    """Keeps the 1-based pages of `order` in that order; rotation adds to each page's existing /Rotate."""
    reader, writer = _reader(pdf), PdfWriter()
    for n in order:
        page = writer.add_page(reader.pages[n - 1])
        page.rotation = page.rotation + rotate.get(n, 0)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()
