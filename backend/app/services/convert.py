import io
import os
import signal
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from PIL import Image, ImageOps
from pypdf import PdfReader, PdfWriter
from reportlab import rl_config
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

_SOFFICE = ["soffice"]  # tests swap in a fake converter
_SOFFICE_TIMEOUT_S = 60
_UNREADABLE = "Ce PDF est protégé ou illisible. Exportez-le sans mot de passe puis réessayez."
_SIGNED = "Ce PDF contient déjà une signature électronique. Importez la version non signée."


class ConversionError(Exception):
    def __init__(self, message_fr: str, status: int = 400):
        super().__init__(message_fr)
        self.message_fr, self.status = message_fr, status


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
        # A filled signature field or DocMDP permissions would make our certification seal impossible at the end.
        if "/Perms" in reader.trailer["/Root"] or any(
                f.get("/FT") == "/Sig" and f.get("/V") is not None for f in (reader.get_fields() or {}).values()):
            raise ConversionError(_SIGNED, 422)
        return reader
    except ConversionError:
        raise
    except Exception:
        raise ConversionError(_UNREADABLE)


def page_count(pdf: bytes) -> int:
    return len(_reader(pdf).pages)


rl_config.useA85 = 0  # binary streams: ASCII85 only adds 25 % and time to every embedded photo


def _images_to_pdf(images: list[bytes]) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    margin = 0.5 * cm
    box_w, box_h = A4[0] - 2 * margin, A4[1] - 2 * margin
    for data in images:
        try:
            img = Image.open(io.BytesIO(data))
            # Pillow only raises above 2x MAX_IMAGE_PIXELS (it merely warns in between): refuse from 1x.
            if img.width * img.height > Image.MAX_IMAGE_PIXELS:
                raise ValueError("image trop grande")
            transparent = img.mode in ("RGBA", "LA") or "transparency" in img.info
            # An upright RGB/grey JPEG (what the web app sends) is embedded as is: re-encoding a photo as raw
            # pixels takes seconds and makes the PDF several times larger.
            as_is = (img.format == "JPEG" and img.mode in ("RGB", "L")
                     and img.getexif().get(0x0112, 1) == 1)
            img = ImageOps.exif_transpose(img)
            if transparent:
                rgba = img.convert("RGBA")
                img = Image.new("RGB", rgba.size, "white")
                img.paste(rgba, mask=rgba.getchannel("A"))
            else:
                img = img.convert("RGB")
        except Exception:
            raise ConversionError("Cette image est illisible ou trop grande. Essayez une autre photo.")
        scale = min(box_w / img.width, box_h / img.height)
        w, h = img.width * scale, img.height * scale
        c.drawImage(ImageReader(io.BytesIO(data) if as_is else img), (A4[0] - w) / 2, (A4[1] - h) / 2, w, h)
        c.showPage()
    c.save()
    return buf.getvalue()


def _kill_tree(p: subprocess.Popen) -> None:
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        p.kill()
    else:
        os.killpg(p.pid, signal.SIGKILL)  # soffice is a wrapper: kill soffice.bin too
    p.wait()


def _docx_to_pdf(data: bytes) -> bytes:
    failed = ConversionError("Ce document Word n'a pas pu être converti. Exportez-le en PDF puis réessayez.")
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp) / "document.docx", Path(tmp) / "document.pdf"
        src.write_bytes(data)
        # Own profile per call: a shared one makes concurrent conversions hand off or fail on its lock.
        cmd = [*_SOFFICE, f"-env:UserInstallation={(Path(tmp) / 'profile').as_uri()}", "--headless", "--norestore",
               "--convert-to", "pdf", "--outdir", tmp, str(src)]
        group = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if sys.platform == "win32"
                 else {"start_new_session": True})
        try:
            p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **group)
        except OSError:
            raise failed
        try:
            p.wait(timeout=_SOFFICE_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            _kill_tree(p)
            raise failed
        if p.returncode != 0 or not out.is_file():
            raise failed
        return out.read_bytes()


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
