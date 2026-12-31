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

TEXT_COLOR, INK_COLOR = HexColor("#0B1440"), HexColor("#1B2FB3")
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


# The stamp is one block drawn at a fixed size, in points, then scaled as a whole to fill its zone: (width, height).
# frontend/src/app/t/(espace)/documents/nouveau/zone.ts holds the same numbers for the preview.
STAMP = (180, 120)
MIN_W, AUTO_W, AUTO_GAP = 135, 165, 10  # under 135 pt wide the small lines are hard to read on paper


def fit_zone(zone: Zone, pw: float, ph: float) -> Zone:
    """Enlarges a zone too small to be read, kept inside the page."""
    w = min(1, max(zone.w, MIN_W / pw))
    h = min(1, max(zone.h, MIN_W * STAMP[1] / STAMP[0] / ph))
    return Zone(zone.page, min(zone.x, 1 - w), min(zone.y, 1 - h), w, h)


def auto_zone(index: int, count: int, pw: float = 595, ph: float = 842) -> Zone:
    """Bottom of the last page: one signature on the right, several spread over the width, in as many rows as needed."""
    room = 0.84 * pw
    cols = max(1, min(count, int((room + AUTO_GAP) / (MIN_W + AUTO_GAP))))
    wpt = min(AUTO_W, (room - AUTO_GAP * (cols - 1)) / cols)
    w, h = wpt / pw, wpt * STAMP[1] / STAMP[0] / ph
    x = 0.92 - w if cols == 1 else 0.08 + index % cols * (0.84 - w) / (cols - 1)
    below = (count - 1) // cols - index // cols  # rows under this one
    return Zone(page=-1, x=x, y=max(0, 0.95 - h - below * (h + 0.01)), w=w, h=h)


def last_page_size(pdf: bytes) -> tuple[float, float]:
    """Displayed width and height of the last page, in points."""
    page = PdfReader(io.BytesIO(pdf)).pages[-1]
    w, h = float(page.cropbox.width), float(page.cropbox.height)
    return (h, w) if page.rotation % 180 else (w, h)


MIN_PT = 6  # smallest readable size on paper


def _width(text: str, font: str, size: float) -> float:
    return pdfmetrics.stringWidth(text, font, size)


def _size(ref: str, font: str, size: float, width: float) -> float:
    """Largest size <= size that fits `ref` into width, never below MIN_PT."""
    return max(MIN_PT, min(size, width / max(_width(ref, font, 1), 1e-6)))


def _clip(text: str, font: str, size: float, width: float) -> str:
    """Truncates with '…' instead of shrinking below the floor."""
    if _width(text, font, size) <= width:
        return text
    while text and _width(text + "…", font, size) > width:
        text = text[:-1]
    return text.rstrip() + "…"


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
          place: str, signed_at: datetime, receipt: bool = False) -> bytes:
    """receipt: acknowledgement of receipt, the block reads « Reçu le … » instead of « Lu et approuvé »."""
    if (signature_png is None) == (typed_name is None):
        raise ValueError("signature_png ou typed_name, exactement l'un des deux")
    if signature_png is not None and not signature_png.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("la signature doit être une image PNG")
    if not (0 <= zone.x and 0 <= zone.y and zone.w > 0 and zone.h > 0
            and zone.x + zone.w <= 1 + 1e-9 and zone.y + zone.h <= 1 + 1e-9):
        raise ValueError("zone hors de la page")
    local = abidjan(signed_at)
    sig_img = ImageReader(io.BytesIO(signature_png)) if signature_png is not None else None

    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(pdf)))
    n = len(writer.pages)
    if zone.page != -1 and not 1 <= zone.page <= n:
        raise ValueError(f"page {zone.page} hors du document ({n} pages)")

    def draw(c: canvas.Canvas, pw: float, ph: float) -> None:
        z = fit_zone(zone, pw, ph)
        zw, zh = z.w * pw, z.h * ph
        W, H = STAMP
        k = min(zw / W, zh / H)
        c.translate(z.x * pw + (zw - W * k) / 2, ph - (z.y + z.h) * ph + (zh - H * k) / 2)
        c.scale(k, k)
        mid, inner = W / 2, W - 16
        c.setStrokeColor(INK_COLOR)
        c.setLineWidth(1)
        c.roundRect(1, 1, W - 2, H - 2, 6)
        mention = f"« Reçu le {local:%d/%m/%Y} »" if receipt else "« Lu et approuvé »"
        c.setFillColor(TEXT_COLOR)
        c.setFont("Times-BoldItalic", 17)
        c.drawCentredString(mid, 94, mention)
        c.setFillColor(INK_COLOR)
        line = c.beginPath()  # the pen stroke under the words, thin at both ends
        line.moveTo(mid - 40, 85)
        line.curveTo(mid - 15, 87.6, mid + 12, 85.4, mid + 42, 86)
        line.curveTo(mid + 12, 84.2, mid - 15, 86.4, mid - 40, 85)
        c.drawPath(line, stroke=0, fill=1)
        # « Fait à Abidjan, le … »: a long place shrinks then is cut, the date always stays whole
        date = f", à {local:%H} h {local:%M}" if receipt else f", le {fr_date(signed_at)}"
        rest = _width("Fait à " + date, "Times-Roman", 1)
        size = max(8, min(10, inner / (rest + _width(place, "Times-Bold", 1))))
        parts = [("Fait à ", "Times-Roman"), (_clip(place, "Times-Bold", size, inner - rest * size), "Times-Bold"), (date, "Times-Roman")]
        x = mid - sum(_width(s, font, size) for s, font in parts) / 2
        c.setFillColor(TEXT_COLOR)
        for s, font in parts:
            c.setFont(font, size)
            c.drawString(x, 69, s)
            x += _width(s, font, size)
        # signature standing on its line, name below
        c.setStrokeColor(TEXT_COLOR)
        c.setLineWidth(0.6)
        c.line(mid - 48, 24, mid + 48, 24)
        c.setFont("Times-Bold", 10.5)
        c.drawCentredString(mid, 11, _clip(full_name, "Times-Bold", 10.5, inner))
        sw, sh, sy = 130, 40, 22
        if sig_img is not None:
            iw, ih = sig_img.getSize()
            r = min(sw / iw, sh / ih)
            c.drawImage(sig_img, mid - iw * r / 2, sy, iw * r, ih * r, mask="auto")
        else:
            c.setFillColor(INK_COLOR)
            f = _size(typed_name, HAND_FONT, 34, sw)
            c.setFont(HAND_FONT, f)
            c.drawCentredString(mid, sy + 6, _clip(typed_name, HAND_FONT, f, sw))

    _draw_on(writer.pages[zone.page - 1 if zone.page != -1 else n - 1], draw)
    return _write(writer)


INITIALS_SLOT_PT = 30  # one slot per signer so successive initials never overlap


def initial_all_pages(pdf: bytes, initials: str, *, slot: int = 0) -> bytes:
    """Initials at the displayed bottom-right of every page but the last (which carries the full signature).
    slot = the signer's index: each slot shifts the initials one slot width to the left."""
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(pdf)))

    def draw(c: canvas.Canvas, pw: float, ph: float) -> None:
        c.setFillColor(INK_COLOR)
        c.setFont("Helvetica", 9)
        # shortcut: past ~15 signers on A4 the slots leave the page; wrap into rows if that ever happens
        c.drawRightString(pw * 0.96 - slot * INITIALS_SLOT_PT, ph * 0.03, initials)

    for page in list(writer.pages)[:-1]:
        _draw_on(page, draw)
    return _write(writer)
