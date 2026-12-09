import io
from datetime import UTC, datetime

import pytest
from PIL import Image
from pypdf import PdfReader, PdfWriter
from pypdf.generic import RectangleObject

from app.frdates import fr_date
from app.services.stamp import Zone, auto_zone, initial_all_pages, stamp
from tests.pdf_helpers import visual_y_of_text

SIGNED = datetime(2026, 12, 8, 14, 32, tzinfo=UTC)


def _stamp(pdf: bytes, zone: Zone | None = None, **kw) -> bytes:
    args = dict(signature_png=None, typed_name="K", full_name="Koffi Yao", place="Abidjan",
                signed_at=datetime(2026, 12, 8, tzinfo=UTC), ref="SS-2026-00001")
    return stamp(pdf, zone or auto_zone(0, 1), **{**args, **kw})


def _variant(src: bytes, rotation: int, mediabox=None, cropbox=None) -> bytes:
    w = PdfWriter(clone_from=PdfReader(io.BytesIO(src)))
    p = w.pages[-1]
    if mediabox:
        p.mediabox = RectangleObject(mediabox)
    if cropbox:
        p.cropbox = RectangleObject(cropbox)
    p.rotation = rotation
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def test_fr_date_in_abidjan_time():
    assert fr_date(datetime(2026, 12, 8, 23, 59, tzinfo=UTC)) == "8 décembre 2026"
    assert fr_date(datetime(2026, 2, 1, tzinfo=UTC)) == "1 février 2026"
    with pytest.raises(ValueError):
        fr_date(datetime(2026, 12, 8))


def test_auto_zones_side_by_side():
    a, b = auto_zone(0, 2), auto_zone(1, 2)
    assert a.page == b.page == -1 and a.y == b.y and a.x < b.x and a.x + a.w < b.x
    assert a.x == pytest.approx(0.08) and b.x + b.w == pytest.approx(0.92) and b.x - (a.x + a.w) == pytest.approx(0.04)
    assert a.h == 0.13 and a.y + a.h == pytest.approx(0.92)


def test_stamp_keeps_pages_and_writes_mention(fixture_bytes):
    src = fixture_bytes("portrait_4p.pdf")
    original = bytes(src)
    out = stamp(src, auto_zone(0, 1), signature_png=None, typed_name="Koffi Yao",
                full_name="Koffi Yao", place="Abidjan", signed_at=SIGNED, ref="SS-2026-04813")
    assert src == original
    r = PdfReader(io.BytesIO(out))
    assert len(r.pages) == 4
    txt = r.pages[3].extract_text()
    assert "Lu et approuvé" in txt and "Abidjan, le 8 décembre 2026" in txt and "Réf. SS-2026-04813" in txt
    assert "Koffi Yao,\n" in txt and "signé électroniquement le 08/12/2026 à 14:32" in txt
    assert "Lu et approuvé" not in r.pages[0].extract_text()
    assert r.pages[0].extract_text() == PdfReader(io.BytesIO(src)).pages[0].extract_text()


@pytest.mark.parametrize("name", ["landscape_1p.pdf", "rotate90_1p.pdf", "letter_2p.pdf"])  # Review Focus 1
def test_stamp_lands_at_visual_bottom(fixture_bytes, name):
    out = _stamp(fixture_bytes(name))
    y_ratio = visual_y_of_text(out, "Réf. SS-2026-00001")
    assert 0.80 < y_ratio < 0.97
    assert PdfReader(io.BytesIO(out)).pages[-1].rotation == PdfReader(io.BytesIO(fixture_bytes(name))).pages[-1].rotation


@pytest.mark.parametrize("rotation,mediabox,cropbox", [
    (180, None, None),
    (270, None, None),
    (0, (100, 200, 695, 1042), None),
    (90, (-50, 30, 545, 872), None),
    (0, (0, 0, 595, 842), (50, 100, 545, 742)),
    (90, (0, 0, 595, 842), (50, 100, 545, 742)),
])
def test_stamp_handles_rotation_and_box_origin(fixture_bytes, rotation, mediabox, cropbox):
    out = _stamp(_variant(fixture_bytes("portrait_4p.pdf"), rotation, mediabox, cropbox))
    assert 0.80 < visual_y_of_text(out, "Réf. SS-2026-00001") < 0.97


def test_stamp_explicit_zone_and_page(fixture_bytes):
    out = _stamp(fixture_bytes("portrait_4p.pdf"), Zone(page=2, x=0.1, y=0.1, w=0.5, h=0.15))
    r = PdfReader(io.BytesIO(out))
    assert "Lu et approuvé" in r.pages[1].extract_text() and "Lu et approuvé" not in r.pages[3].extract_text()
    assert 0.1 < visual_y_of_text(out, "Réf. SS-2026-00001", page=1) < 0.25


def test_stamp_with_transparent_png(fixture_bytes):
    img = Image.new("RGBA", (400, 100), (0, 0, 0, 0))
    img.paste((27, 47, 179, 255), (20, 40, 380, 60))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    out = _stamp(fixture_bytes("portrait_4p.pdf"), signature_png=buf.getvalue(), typed_name=None)
    page = PdfReader(io.BytesIO(out)).pages[-1]
    images = page.images
    assert len(images) == 1
    xobj = images[0].indirect_reference.get_object()
    assert "/SMask" in xobj or "/Mask" in xobj  # transparency kept


@pytest.mark.parametrize("kw", [
    dict(signature_png=None, typed_name=None),
    dict(signature_png=b"\x89PNG\r\n\x1a\n", typed_name="K"),
    dict(signed_at=datetime(2026, 12, 8)),
    dict(zone=Zone(page=5, x=0.1, y=0.1, w=0.3, h=0.1)),
    dict(zone=Zone(page=0, x=0.1, y=0.1, w=0.3, h=0.1)),
])
def test_stamp_rejects_bad_input(fixture_bytes, kw):
    zone = kw.pop("zone", None)
    with pytest.raises(ValueError):
        _stamp(fixture_bytes("portrait_4p.pdf"), zone, **kw)


def test_initial_all_pages_except_last(fixture_bytes):
    out = initial_all_pages(fixture_bytes("portrait_4p.pdf"), "KY")
    r = PdfReader(io.BytesIO(out))
    assert len(r.pages) == 4
    assert all("KY" in r.pages[i].extract_text() for i in range(3)) and "KY" not in r.pages[3].extract_text()
    assert visual_y_of_text(out, "KY", page=0) > 0.9


def test_initials_follow_rotation(fixture_bytes):
    w = PdfWriter(clone_from=PdfReader(io.BytesIO(fixture_bytes("portrait_4p.pdf"))))
    w.pages[0].rotation = 90
    buf = io.BytesIO()
    w.write(buf)
    out = initial_all_pages(buf.getvalue(), "KY")
    assert visual_y_of_text(out, "KY", page=0) > 0.9


def test_typed_name_uses_handwriting_font(fixture_bytes):
    from app.services.stamp import HAND_FONT  # embedded TTF when present, built-in fallback otherwise

    page = PdfReader(io.BytesIO(_stamp(fixture_bytes("portrait_4p.pdf")))).pages[-1]
    fonts = [str(f.get_object()["/BaseFont"]) for f in page["/Resources"]["/Font"].values()]
    assert any(HAND_FONT in f for f in fonts)


@pytest.mark.parametrize("name", ["portrait_4p.pdf", "landscape_1p.pdf"])
def test_three_signers_readable_and_inside_zone(fixture_bytes, name):
    from reportlab.pdfbase.pdfmetrics import stringWidth

    from tests.pdf_helpers import text_runs

    src = fixture_bytes(name)
    pw, ph = (float(v) for v in PdfReader(io.BytesIO(src)).pages[-1].mediabox.upper_right)
    names = ["Aminata Kouassi-N'Guessan Bamba", "Koffi Yao", "Jean-Baptiste Ouattara-Diomandé"]
    sizes = []
    for i, full in enumerate(names):
        z = auto_zone(i, 3)
        out = _stamp(src, z, typed_name=full, full_name=full, place="Grand-Bassam")
        runs = [r for r in text_runs(out) if not r[0].startswith("Page")]
        assert {"Lu et approuvé", "Réf. SS-2026-00001"} <= {r[0].strip() for r in runs}
        left, right, bottom, top = z.x * pw, (z.x + z.w) * pw, (1 - z.y - z.h) * ph, (1 - z.y) * ph
        for text, x, y, size, font in runs:
            assert size >= 6 - 1e-6, (text, size)
            assert left - 1 <= x and bottom - 1 <= y <= top + 1, text
            if "Helvetica" in font:  # tilted stamp lines may lean ~1pt past their start
                assert x + stringWidth(text, font.lstrip("/"), size) <= right + 1, text
        sizes.append({r[0].strip()[:4]: round(r[3], 2) for r in runs if "Helvetica" in r[4]})
    assert sizes[0]["Réf."] == sizes[1]["Réf."] == sizes[2]["Réf."]
    assert sizes[0]["Lu e"] == sizes[1]["Lu e"] == sizes[2]["Lu e"]


@pytest.mark.parametrize("zone", [Zone(-1, -0.1, 0.5, 0.3, 0.1), Zone(-1, 0.8, 0.5, 0.3, 0.1),
                                  Zone(-1, 0.1, 0.95, 0.3, 0.1), Zone(-1, 0.1, 0.5, 0, 0.1)])
def test_stamp_rejects_zone_outside_page(fixture_bytes, zone):
    with pytest.raises(ValueError):
        _stamp(fixture_bytes("portrait_4p.pdf"), zone)


def test_initials_slot_shifts_left(fixture_bytes):
    from tests.pdf_helpers import text_runs

    out = initial_all_pages(initial_all_pages(fixture_bytes("portrait_4p.pdf"), "AB"), "CD", slot=1)
    runs = {t: x for t, x, *_ in text_runs(out, page=0) if t in ("AB", "CD")}
    from reportlab.pdfbase.pdfmetrics import stringWidth
    assert runs["CD"] + stringWidth("CD", "Helvetica", 9) < runs["AB"]
