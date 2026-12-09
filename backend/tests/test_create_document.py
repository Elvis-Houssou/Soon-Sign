import asyncio
import io
import re
import shutil
import sys
import time
import uuid

import pytest
from PIL import Image
from pypdf import PdfReader
from sqlalchemy import func, select, update

from app.models import Document, Event, Folder
from app.services import convert
from app.storage import LocalStorage, get_storage


@pytest.fixture(autouse=True)
def storage(app, tmp_path):
    s = LocalStorage(tmp_path, "secret")
    app.dependency_overrides[get_storage] = lambda: s
    return s


def pdf_file(fixture_bytes, name="portrait_4p.pdf"):
    return [("files", ("c.pdf", fixture_bytes(name), "application/pdf"))]


async def test_create_from_pdf(member_login, fixture_bytes, versions_of, storage, console_session):
    c = await member_login("lesmetis")
    r = await c.post("/api/documents", data={"title": "Contrat de prestation 2027"}, files=pdf_file(fixture_bytes))
    assert r.status_code == 201
    assert r.json()["page_count"] == 4 and re.fullmatch(r"SS-\d{4}-\d{5}", r.json()["ref"])
    assert r.json()["status"] == "draft" and r.json()["title"] == "Contrat de prestation 2027"
    [v] = await versions_of(r.json()["id"])
    assert (v.seq, v.kind, v.label, v.page_count) == (1, "original", "Fichier importé", 4)
    assert re.fullmatch(rf"{c.tenant.id}/{r.json()['id']}/001-original-[0-9a-f]{{8}}\.pdf", v.storage_key)
    assert len(PdfReader(io.BytesIO(storage.get(v.storage_key))).pages) == 4
    async with console_session() as s:
        events = (await s.execute(select(Event).where(Event.document_id == uuid.UUID(r.json()["id"])))).scalars().all()
    assert [e.type for e in events] == ["created"]


async def test_refs_increase(member_login, fixture_bytes, frozen_time):
    c = await member_login("lesmetis")
    refs = [(await c.post("/api/documents", data={"title": "x"}, files=pdf_file(fixture_bytes))).json()["ref"]
            for _ in range(2)]
    assert refs == ["SS-2026-00001", "SS-2026-00002"]


async def test_create_from_two_photos(member_login, fixture_bytes, versions_of):
    c = await member_login("lesmetis")
    img = fixture_bytes("scan.jpg")
    r = await c.post("/api/documents", data={"title": "Scan"},
                     files=[("files", ("1.jpg", img, "image/jpeg")), ("files", ("2.jpg", img, "image/jpeg"))])
    assert r.json()["page_count"] == 2
    assert [v.label for v in await versions_of(r.json()["id"])] == ["Scan original"]


async def test_create_from_png_ignores_client_type(member_login, versions_of, storage):
    c = await member_login("lesmetis")
    buf = io.BytesIO()
    Image.new("RGBA", (300, 200), (255, 0, 0, 0)).save(buf, "PNG")  # fully transparent
    r = await c.post("/api/documents", data={"title": "x"},
                     files=[("files", ("photo.pdf", buf.getvalue(), "application/pdf"))])
    assert r.status_code == 201 and r.json()["page_count"] == 1
    [v] = await versions_of(r.json()["id"])
    page = PdfReader(io.BytesIO(storage.get(v.storage_key))).pages[0]
    assert page.images[0].image.convert("RGB").getpixel((10, 10)) == (255, 255, 255)  # white background, not the hidden red


async def test_too_many_files(member_login):
    c = await member_login("lesmetis")
    buf = io.BytesIO()
    Image.new("RGB", (2, 2)).save(buf, "PNG")
    files = [("files", (f"{i}.png", buf.getvalue(), "image/png")) for i in range(51)]
    r = await c.post("/api/documents", data={"title": "x"}, files=files)
    assert r.status_code == 413 and r.json()["detail"] == "Trop de fichiers (50 maximum)"


async def test_blank_title(member_login, fixture_bytes):
    c = await member_login("lesmetis")
    r = await c.post("/api/documents", data={"title": "   "}, files=pdf_file(fixture_bytes))
    assert r.status_code == 422 and r.json()["detail"] == "Le titre est obligatoire."


async def test_encrypted_pdf_rejected(member_login, fixture_bytes):
    c = await member_login("lesmetis")
    r = await c.post("/api/documents", data={"title": "x"}, files=pdf_file(fixture_bytes, "encrypted.pdf"))
    assert r.status_code == 400 and "protégé" in r.json()["detail"]


def _approval_signed(pdf: bytes, dev_seal) -> bytes:
    from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
    from pyhanko.sign import signers

    signer = signers.SimpleSigner.load_pkcs12_data(dev_seal.p12, [], dev_seal.password.encode())
    w = IncrementalPdfFileWriter(io.BytesIO(pdf))
    return signers.PdfSigner(signers.PdfSignatureMetadata(field_name="Autre"), signer).sign_pdf(w).getvalue()


async def test_already_signed_pdf_rejected(member_login, fixture_bytes, dev_seal):
    from app.services.seal import seal

    c = await member_login("lesmetis")
    pdf = fixture_bytes("portrait_4p.pdf")
    # pyhanko runs its own event loop: build the signed PDFs in a worker thread, as the app does
    sealed = await asyncio.to_thread(lambda: seal(pdf, p12=dev_seal.p12, password=dev_seal.password))
    for signed in (sealed, await asyncio.to_thread(_approval_signed, pdf, dev_seal)):
        r = await c.post("/api/documents", data={"title": "x"}, files=[("files", ("c.pdf", signed, "application/pdf"))])
        assert r.status_code == 422
        assert r.json()["detail"] == "Ce PDF contient déjà une signature électronique. Importez la version non signée."


async def test_too_large_and_wrong_type(member_login):
    c = await member_login("lesmetis")
    big = b"%PDF-1.7" + b"0" * (26 * 1024 * 1024)
    r = await c.post("/api/documents", data={"title": "x"}, files=[("files", ("b.pdf", big, "application/pdf"))])
    assert r.status_code == 413 and r.json()["detail"] == "Fichier trop volumineux (25 Mo maximum)"
    r = await c.post("/api/documents", data={"title": "x"}, files=[("files", ("a.exe", b"MZ", "application/octet-stream"))])
    assert r.status_code == 415 and r.json()["detail"] == "Format non pris en charge. Utilisez PDF, Word, JPG ou PNG."


async def test_mixed_or_multiple_documents_rejected(member_login, fixture_bytes):
    c = await member_login("lesmetis")
    pdf, img = fixture_bytes("portrait_4p.pdf"), fixture_bytes("scan.jpg")
    for files in ([("files", ("a.pdf", pdf, "application/pdf")), ("files", ("b.jpg", img, "image/jpeg"))],
                  [("files", ("a.pdf", pdf, "application/pdf")), ("files", ("b.pdf", pdf, "application/pdf"))],
                  [("files", ("l.docx", fixture_bytes("lettre.docx"), "application/octet-stream")),
                   ("files", ("b.jpg", img, "image/jpeg"))]):
        assert (await c.post("/api/documents", data={"title": "x"}, files=files)).status_code == 415
    r = await c.post("/api/documents", data={"title": "x"})
    assert r.status_code == 415 and r.json()["detail"] == "Format non pris en charge. Utilisez PDF, Word, JPG ou PNG."


async def test_unknown_folder(member_login, fixture_bytes, make_tenant, console_session):
    c = await member_login("lesmetis")
    other = await make_tenant("autre")
    async with console_session() as s:
        foreign = Folder(tenant_id=other.id, name="Autre")
        s.add(foreign)
    for folder_id in (uuid.uuid4(), foreign.id):
        r = await c.post("/api/documents", data={"title": "x", "folder_id": str(folder_id)}, files=pdf_file(fixture_bytes))
        assert r.status_code == 404 and r.json()["detail"] == "Dossier introuvable"


async def test_requires_login(tenant_client, fixture_bytes):
    c = await tenant_client("lesmetis")
    assert (await c.post("/api/documents", data={"title": "x"}, files=pdf_file(fixture_bytes))).status_code == 401


async def test_reorder_and_drop_pages(member_login, fixture_bytes, versions_of, storage):
    c = await member_login("lesmetis")
    d = (await c.post("/api/documents", data={"title": "x"}, files=pdf_file(fixture_bytes))).json()["id"]
    r = await c.post(f"/api/documents/{d}/pages", json={"order": [2, 1, 4], "rotate": {"4": 90}})
    assert r.json()["page_count"] == 3
    versions = await versions_of(d)
    assert [v.label for v in versions] == ["Fichier importé", "Pages réorganisées"]
    assert [(v.seq, v.kind) for v in versions] == [(1, "original"), (2, "original")]
    pages = PdfReader(io.BytesIO(storage.get(versions[1].storage_key))).pages
    assert [p.extract_text().strip() for p in pages] == ["Page 2", "Page 1", "Page 4"]
    assert [p.rotation for p in pages] == [0, 0, 90]
    assert len(PdfReader(io.BytesIO(storage.get(versions[0].storage_key))).pages) == 4


async def test_rotation_adds_to_existing(member_login, fixture_bytes, versions_of, storage):
    c = await member_login("lesmetis")
    d = (await c.post("/api/documents", data={"title": "x"}, files=pdf_file(fixture_bytes, "rotate90_1p.pdf"))).json()["id"]
    await c.post(f"/api/documents/{d}/pages", json={"order": [1], "rotate": {"1": 270}})
    await c.post(f"/api/documents/{d}/pages", json={"order": [1], "rotate": {"1": 90}})
    versions = await versions_of(d)
    assert [v.seq for v in versions] == [1, 2, 3]
    assert PdfReader(io.BytesIO(storage.get(versions[2].storage_key))).pages[0].rotation == 90


@pytest.mark.parametrize("body", [
    {"order": []}, {"order": [1, 1]}, {"order": [0]}, {"order": [5]},
    {"order": [1], "rotate": {"2": 90}}, {"order": [1], "rotate": {"1": 45}},
])
async def test_reorder_invalid(member_login, fixture_bytes, body):
    c = await member_login("lesmetis")
    d = (await c.post("/api/documents", data={"title": "x"}, files=pdf_file(fixture_bytes))).json()["id"]
    assert (await c.post(f"/api/documents/{d}/pages", json=body)).status_code == 422


async def test_reorder_only_drafts(member_login, fixture_bytes, console_session):
    c = await member_login("lesmetis")
    d = (await c.post("/api/documents", data={"title": "x"}, files=pdf_file(fixture_bytes))).json()["id"]
    async with console_session() as s:
        await s.execute(update(Document).where(Document.id == uuid.UUID(d)).values(status="sent"))
    r = await c.post(f"/api/documents/{d}/pages", json={"order": [1]})
    assert r.status_code == 409 and r.json()["detail"] == "Seul un brouillon peut être modifié."


async def test_reorder_trashed_draft(member_login, fixture_bytes, console_session):
    c = await member_login("lesmetis")
    d = (await c.post("/api/documents", data={"title": "x"}, files=pdf_file(fixture_bytes))).json()["id"]
    async with console_session() as s:
        await s.execute(update(Document).where(Document.id == uuid.UUID(d)).values(deleted_at=func.now()))
    assert (await c.post(f"/api/documents/{d}/pages", json={"order": [1]})).status_code == 404


async def test_reorder_after_rolled_back_attempt(app, member_login, fixture_bytes, storage, versions_of):
    c = await member_login("lesmetis")
    d = (await c.post("/api/documents", data={"title": "x"}, files=pdf_file(fixture_bytes))).json()["id"]
    storage.put(f"{c.tenant.id}/{d}/002-original.pdf", b"orphelin", "application/pdf")  # old deterministic key

    class FailsAfterPut(LocalStorage):
        def put(self, key, data, content_type):
            super().put(key, data, content_type)
            raise RuntimeError("panne après écriture")

    app.dependency_overrides[get_storage] = lambda: FailsAfterPut(storage.root, storage.secret)
    with pytest.raises(RuntimeError):
        await c.post(f"/api/documents/{d}/pages", json={"order": [1]})
    app.dependency_overrides[get_storage] = lambda: storage
    r = await c.post(f"/api/documents/{d}/pages", json={"order": [1]})
    assert r.status_code == 200 and [v.seq for v in await versions_of(d)] == [1, 2]


async def test_reorder_other_tenant_or_unknown(member_login, fixture_bytes):
    a = await member_login("lesmetis")
    b = await member_login("autre")
    d = (await a.post("/api/documents", data={"title": "x"}, files=pdf_file(fixture_bytes))).json()["id"]
    assert (await b.post(f"/api/documents/{d}/pages", json={"order": [1]})).status_code == 404
    assert (await a.post(f"/api/documents/{uuid.uuid4()}/pages", json={"order": [1]})).status_code == 404


@pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice absent")
async def test_create_from_docx(member_login, fixture_bytes):
    c = await member_login("lesmetis")
    r = await c.post("/api/documents", data={"title": "Lettre"},
                     files=[("files", ("lettre.docx", fixture_bytes("lettre.docx"), "application/octet-stream"))])
    assert r.status_code == 201 and r.json()["page_count"] >= 1


FAKE_SOFFICE = """
import shutil, sys
outdir = sys.argv[sys.argv.index("--outdir") + 1]
assert any(a.startswith("-env:UserInstallation=file:") for a in sys.argv)
shutil.copy(sys.argv[1], outdir + "/document.pdf")
"""


def test_docx_with_fake_soffice(monkeypatch, fixture_bytes, tmp_path):
    pdf = tmp_path / "out.pdf"
    pdf.write_bytes(fixture_bytes("letter_2p.pdf"))
    monkeypatch.setattr(convert, "_SOFFICE", [sys.executable, "-c", FAKE_SOFFICE, str(pdf)])
    out = convert.to_pdf([("lettre.docx", fixture_bytes("lettre.docx"))])
    assert convert.page_count(out) == 2


def test_docx_timeout_kills_converter(monkeypatch, fixture_bytes):
    monkeypatch.setattr(convert, "_SOFFICE", [sys.executable, "-c", "import time; time.sleep(30)"])
    monkeypatch.setattr(convert, "_SOFFICE_TIMEOUT_S", 1)
    start = time.monotonic()
    with pytest.raises(convert.ConversionError, match="Word"):
        convert.to_pdf([("lettre.docx", fixture_bytes("lettre.docx"))])
    assert time.monotonic() - start < 10


def _jpeg(w: int, h: int, exif_orientation: int | None = None) -> bytes:
    img = Image.effect_noise((w, h), 64).convert("RGB")  # high entropy, like a real photo
    buf = io.BytesIO()
    if exif_orientation:
        exif = Image.Exif()
        exif[0x0112] = exif_orientation
        img.save(buf, "JPEG", quality=85, exif=exif)
    else:
        img.save(buf, "JPEG", quality=85)
    return buf.getvalue()


def test_upright_jpeg_is_embedded_as_is():
    """A browser-prepared photo goes into the PDF untouched (DCTDecode), not re-encoded: fast and small."""
    data = _jpeg(1500, 2000)
    pdf = convert._images_to_pdf([data])
    xobj = next(iter(PdfReader(io.BytesIO(pdf)).pages[0]["/Resources"]["/XObject"].values())).get_object()
    assert xobj["/Filter"] in ("/DCTDecode", ["/DCTDecode"])
    assert len(pdf) < len(data) * 1.2


def test_rotated_jpeg_is_still_turned_upright():
    pdf = convert._images_to_pdf([_jpeg(2000, 1500, exif_orientation=6)])  # 90° clockwise in EXIF
    xobj = next(iter(PdfReader(io.BytesIO(pdf)).pages[0]["/Resources"]["/XObject"].values())).get_object()
    assert (xobj["/Width"], xobj["/Height"]) == (1500, 2000)
