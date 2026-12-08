import io
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from pypdf import PageObject, PdfReader, PdfWriter
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from app.frdates import abidjan, fr_date

STAMP_COLOR, INK_COLOR = HexColor("#6E3FA3"), HexColor("#1B2FB3")
_FONT_FILE = Path(__file__).parents[1] / "assets" / "MrsSaintDelafield-Regular.ttf"
if _FONT_FILE.is_file():
    pdfmetrics.registerFont(TTFont("MrsSaintDelafield", str(_FONT_FILE)))
    HAND_FONT = "MrsSaintDelafield"
else:
    HAND_FONT = "Times-Italic"  # shortcut: fallback until the OFL font is added to app/assets/


@dataclass
class Zone:
    """Fractions of the displayed page, top-left origin; page is 1-based, -1 = last page."""
    page: int
    x: float
    y: float
    w: float
    h: float


def auto_zone(index: int, count: int) -> Zone:
    margin, gap, h = 0.08, 0.04, 0.13
    w = (1 - 2 * margin - gap * (count - 1)) / count
    return Zone(page=-1, x=margin + index * (w + gap), y=1 - 0.08 - h, w=w, h=h)


def _fit(text: str, font: str, size: float, width: float) -> float:
    return min(size, width / max(pdfmetrics.stringWidth(text, font, 1), 1e-6))


def _draw_on(page: PageObject, draw: Callable[[canvas.Canvas, float, float], None]) -> None:
    """Calls draw(c, width, height) in displayed coordinates (bottom-left origin) and merges it over the page."""
    box = page.cropbox  # visible area; pypdf falls back to the mediabox
    x0, y0, w, h = float(box.left), float(box.bottom), float(box.width), float(box.height)
    rot = page.rotation % 360
    # displayed (u, v) -> PDF user space, for a page turned clockwise by /Rotate
    ctm = {0: (1, 0, 0, 1, x0, y0), 90: (0, 1, -1, 0, x0 + w, y0),
           180: (-1, 0, 0, -1, x0 + w, y0 + h), 270: (0, -1, 1, 0, x0, y0 + h)}[rot]
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(float(page.mediabox.right), float(page.mediabox.top)))
    c.transform(*ctm)
    draw(c, *((h, w) if rot in (90, 270) else (w, h)))
    c.save()
    page.merge_page(PdfReader(buf).pages[0])


def _write(writer: PdfWriter) -> bytes:
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def stamp(pdf: bytes, zone: Zone, *, signature_png: bytes | None, typed_name: str | None, full_name: str,
          place: str, signed_at: datetime, ref: str) -> bytes:
    if (signature_png is None) == (typed_name is None):
        raise ValueError("signature_png ou typed_name, exactement l'un des deux")
    if signature_png is not None and not signature_png.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("la signature doit être une image PNG")
    local = abidjan(signed_at)
    lines = ("Lu et approuvé", f"{place}, le {fr_date(signed_at)}")
    proof = (f"{full_name}, signé électroniquement le {local:%d/%m/%Y} à {local:%H:%M}", f"Réf. {ref}")
    sig_img = ImageReader(io.BytesIO(signature_png)) if signature_png is not None else None

    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(pdf)))
    n = len(writer.pages)
    if zone.page != -1 and not 1 <= zone.page <= n:
        raise ValueError(f"page {zone.page} hors du document ({n} pages)")

    def draw(c: canvas.Canvas, pw: float, ph: float) -> None:
        zx, zw, zh = zone.x * pw, zone.w * pw, zone.h * ph
        zb = ph - (zone.y + zone.h) * ph
        # bottom 30%: proof lines
        fs = min(_fit(t, "Helvetica", min(7, zh * 0.11), zw) for t in proof)
        c.setFillColor(INK_COLOR)
        c.setFont("Helvetica", fs)
        c.drawString(zx, zb + fs * 1.5, proof[0])
        c.drawString(zx, zb + fs * 0.3, proof[1])
        top_b, top_h, half = zb + zh * 0.3, zh * 0.7, zw / 2
        # top-left: "Lu et approuvé" stamp, tilted -4 degrees
        sw, sh = half * 0.92, top_h * 0.85
        c.saveState()
        c.translate(zx + half / 2, top_b + top_h / 2)
        c.rotate(-4)
        c.setStrokeColor(STAMP_COLOR)
        c.setFillColor(STAMP_COLOR)
        c.setLineWidth(max(0.6, sh * 0.03))
        c.roundRect(-sw / 2, -sh / 2, sw, sh, sh * 0.12)
        f1 = _fit(lines[0], "Helvetica-Bold", sh * 0.3, sw * 0.9)
        f2 = _fit(lines[1], "Helvetica", sh * 0.2, sw * 0.9)
        c.setFont("Helvetica-Bold", f1)
        c.drawCentredString(0, sh * 0.05, lines[0])
        c.setFont("Helvetica", f2)
        c.drawCentredString(0, -sh * 0.05 - f2, lines[1])
        c.restoreState()
        # top-right: the signature itself
        sx, sw2, sh2 = zx + half, half, top_h
        if sig_img is not None:
            iw, ih = sig_img.getSize()
            k = min(sw2 / iw, sh2 / ih)
            c.drawImage(sig_img, sx + (sw2 - iw * k) / 2, top_b + (sh2 - ih * k) / 2, iw * k, ih * k, mask="auto")
        else:
            c.setFillColor(INK_COLOR)
            f = _fit(typed_name, HAND_FONT, sh2 * 0.6, sw2 * 0.95)
            c.setFont(HAND_FONT, f)
            c.drawCentredString(sx + sw2 / 2, top_b + (sh2 - f) / 2 + f * 0.25, typed_name)

    _draw_on(writer.pages[zone.page - 1 if zone.page != -1 else n - 1], draw)
    return _write(writer)


def initial_all_pages(pdf: bytes, initials: str) -> bytes:
    """Initials at the displayed bottom-right of every page but the last (which carries the full signature)."""
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(pdf)))

    def draw(c: canvas.Canvas, pw: float, ph: float) -> None:
        c.setFillColor(INK_COLOR)
        c.setFont("Helvetica", 9)
        c.drawRightString(pw * 0.96, ph * 0.03, initials)

    for page in list(writer.pages)[:-1]:
        _draw_on(page, draw)
    return _write(writer)
