"""Generates the test fixtures in this folder. Run once: python -m uv run python tests/fixtures/make_fixtures.py"""
import io
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw
from pypdf import PdfReader, PdfWriter
from reportlab.lib.pagesizes import A4, landscape, letter
from reportlab.pdfgen import canvas

HERE = Path(__file__).parent


def pdf(pages: int, size=A4) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=size)
    for i in range(1, pages + 1):
        c.drawString(72, size[1] - 72, f"Page {i}")
        c.showPage()
    c.save()
    return buf.getvalue()


def write(name: str, data: bytes) -> None:
    (HERE / name).write_bytes(data)


def rotated() -> bytes:
    w = PdfWriter(clone_from=PdfReader(io.BytesIO(pdf(1))))
    w.pages[0].rotate(90)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def encrypted() -> bytes:
    w = PdfWriter(clone_from=PdfReader(io.BytesIO(pdf(1))))
    w.encrypt("secret")
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def scan() -> bytes:
    img = Image.new("RGB", (1240, 1754), "white")
    ImageDraw.Draw(img).text((100, 100), "Scan de test", fill="black")
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=70)
    return buf.getvalue()


def docx() -> bytes:
    parts = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/document.xml": '<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Lettre de test</w:t></w:r></w:p></w:body></w:document>',
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, xml in parts.items():
            z.writestr(name, xml)
    return buf.getvalue()


if __name__ == "__main__":
    write("portrait_4p.pdf", pdf(4))
    write("landscape_1p.pdf", pdf(1, landscape(A4)))
    write("rotate90_1p.pdf", rotated())
    write("letter_2p.pdf", pdf(2, letter))
    write("encrypted.pdf", encrypted())
    write("scan.jpg", scan())
    write("lettre.docx", docx())
