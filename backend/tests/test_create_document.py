import io
import re
import shutil
import uuid

import pytest
from PIL import Image
from pypdf import PdfReader
from sqlalchemy import select, update

from app.models import Document, Event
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
    assert v.storage_key == f"{c.tenant.id}/{r.json()['id']}/001-original.pdf"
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


async def test_create_from_png_ignores_client_type(member_login):
    c = await member_login("lesmetis")
    buf = io.BytesIO()
    Image.new("RGBA", (300, 200), (255, 0, 0, 128)).save(buf, "PNG")
    r = await c.post("/api/documents", data={"title": "x"},
                     files=[("files", ("photo.pdf", buf.getvalue(), "application/pdf"))])
    assert r.status_code == 201 and r.json()["page_count"] == 1


async def test_encrypted_pdf_rejected(member_login, fixture_bytes):
    c = await member_login("lesmetis")
    r = await c.post("/api/documents", data={"title": "x"}, files=pdf_file(fixture_bytes, "encrypted.pdf"))
    assert r.status_code == 400 and "protégé" in r.json()["detail"]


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
    assert (await c.post("/api/documents", data={"title": "x"})).status_code in (415, 422)


async def test_unknown_folder(member_login, fixture_bytes):
    c = await member_login("lesmetis")
    r = await c.post("/api/documents", data={"title": "x", "folder_id": str(uuid.uuid4())}, files=pdf_file(fixture_bytes))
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
