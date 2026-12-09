import io

from pypdf import PdfReader


def visual_y_of_text(pdf: bytes, needle: str, page: int = -1) -> float:
    """Displayed vertical position of `needle` on `page` (0 = top, 1 = bottom), honouring /Rotate and the cropbox."""
    p = PdfReader(io.BytesIO(pdf)).pages[page]
    found: list[tuple[float, float]] = []

    def visit(text, cm, tm, font, size):
        if needle in text:
            found.append((tm[4] * cm[0] + tm[5] * cm[2] + cm[4], tm[4] * cm[1] + tm[5] * cm[3] + cm[5]))

    p.extract_text(visitor_text=visit)
    assert found, f"{needle!r} introuvable"
    x, y = found[0]
    box = p.cropbox
    x0, y0, w, h = float(box.left), float(box.bottom), float(box.width), float(box.height)
    return {0: 1 - (y - y0) / h, 90: (x - x0) / w, 180: (y - y0) / h, 270: 1 - (x - x0) / w}[p.rotation % 360]


def text_runs(pdf: bytes, page: int = -1) -> list[tuple[str, float, float, float, str]]:
    """(text, x, y, effective size, font name) of every non-blank text run, in PDF user space."""
    runs = []

    def visit(text, cm, tm, font, size):
        if text.strip():
            a, b = tm[0] * cm[0] + tm[1] * cm[2], tm[0] * cm[1] + tm[1] * cm[3]
            x, y = tm[4] * cm[0] + tm[5] * cm[2] + cm[4], tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
            runs.append((text, x, y, size * (a * a + b * b) ** 0.5, str(font.get("/BaseFont", "")) if font else ""))

    PdfReader(io.BytesIO(pdf)).pages[page].extract_text(visitor_text=visit)
    return runs


def validate_first_signature(pdf: bytes, trust):
    """pyhanko status (intact, valid, docmdp_ok...) of the first signature, trusting the `trust` certificate."""
    from asn1crypto import x509
    from cryptography.hazmat.primitives.serialization import Encoding
    from pyhanko.pdf_utils.reader import PdfFileReader
    from pyhanko.sign.validation import validate_pdf_signature
    from pyhanko_certvalidator import ValidationContext

    root = x509.Certificate.load(trust.public_bytes(Encoding.DER))
    sig = PdfFileReader(io.BytesIO(pdf)).embedded_signatures[0]
    return validate_pdf_signature(sig, ValidationContext(trust_roots=[root]))


def append_incremental_text(pdf: bytes, text: str) -> bytes:
    """Appends a text-drawing content stream to page 1 as an incremental update (what a tamperer would do)."""
    from pyhanko.pdf_utils import generic
    from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter

    w = IncrementalPdfFileWriter(io.BytesIO(pdf))
    stream = generic.StreamObject(stream_data=f"BT /F1 12 Tf 72 72 Td ({text}) Tj ET".encode("latin-1"))
    w.add_stream_to_page(0, w.add_object(stream))
    out = io.BytesIO()
    w.write(out)
    return out.getvalue()
