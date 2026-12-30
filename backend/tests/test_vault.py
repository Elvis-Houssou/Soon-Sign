import csv
import io
import uuid
import zipfile
from datetime import UTC, datetime, timedelta
from urllib.parse import unquote

import httpx
import pytest
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError

from app.models import Document, Event
from tests.test_send import send_body
from tests.conftest import sign_link
from tests.test_signing import doc_status


@pytest.fixture
async def login_as(app, make_user):
    """login_as(client, role): another logged-in user on the same tenant as client."""
    clients = []

    async def make(c: httpx.AsyncClient, role: str = "member") -> httpx.AsyncClient:
        other = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=str(c.base_url))
        clients.append(other)
        other.tenant = c.tenant
        email = f"{role}-{uuid.uuid4().hex[:6]}@x.ci"
        other.user = await make_user(c.tenant, email, "motdepasse-test", role=role)
        assert (await other.post("/api/auth/login", json={"email": email, "password": "motdepasse-test"})).status_code == 204
        return other

    yield make
    for c in clients:
        await c.aclose()


async def _age(console_session, d: str, years: int) -> None:
    """Moves completion back so the retention period is over (the 'completed' event is what purge_document trusts)."""
    past = datetime.now(UTC) - timedelta(days=366 * years)
    async with console_session() as s:
        await s.execute(update(Document).where(Document.id == uuid.UUID(d)).values(completed_at=past))
        await s.execute(update(Event).where(Event.document_id == uuid.UUID(d), Event.type == "completed")
                        .values(created_at=past))


# --- brief ---

async def test_member_sees_own_documents_admin_sees_all(admin_login, login_as, draft_doc):
    a = await admin_login("lesmetis"); m = await login_as(a)
    da, dm = await draft_doc(a, "Doc admin"), await draft_doc(m, "Doc membre")
    r = await m.get("/api/documents")
    assert r.json()["total"] == 1 and [i["id"] for i in r.json()["items"]] == [dm]
    assert {i["id"] for i in (await a.get("/api/documents")).json()["items"]} == {da, dm}
    assert (await m.get(f"/api/documents/{da}")).status_code == 404
    item = (await a.get("/api/documents")).json()["items"][0]
    assert set(item) == {"id", "ref", "title", "status", "signers_done", "signers_total", "updated_at", "signers", "watching",
                         "folder_id"}


async def test_search_by_signer_name(admin_login, draft_doc):
    c = await admin_login("lesmetis")
    d1, d2 = await draft_doc(c, "Bail commercial"), await draft_doc(c, "Contrat 100%")
    body = send_body(["koffi@x.ci"])
    body["signers"][0]["full_name"] = "Koffi Yao"
    assert (await c.post(f"/api/documents/{d1}/send", json=body)).status_code == 200
    ids = lambda r: [i["id"] for i in r.json()["items"]]  # noqa: E731
    assert ids(await c.get("/api/documents", params={"q": "yao"})) == [d1]
    assert ids(await c.get("/api/documents", params={"q": "KOFFI@"})) == [d1]
    assert ids(await c.get("/api/documents", params={"q": "100%"})) == [d2]
    assert ids(await c.get("/api/documents", params={"q": "%"})) == [d2]  # wildcards are literal
    ref = (await c.get(f"/api/documents/{d2}")).json()["ref"]
    assert ids(await c.get("/api/documents", params={"q": ref})) == [d2]
    r = await c.get("/api/documents", params={"status": "sent"})
    assert ids(r) == [d1] and r.json()["items"][0] | {"updated_at": None, "signers": None} == {
        "id": d1, "ref": r.json()["items"][0]["ref"], "title": "Bail commercial", "status": "sent",
        "signers_done": 0, "signers_total": 1, "updated_at": None, "signers": None, "watching": False,
        "folder_id": None}


async def test_detail_lists_versions_in_order(admin_login, completed_doc):
    c = await admin_login("lesmetis"); d = await completed_doc(c)
    r = await c.get(f"/api/documents/{d}")
    assert r.status_code == 200
    body = r.json()
    seqs = [v["seq"] for v in body["versions"]]
    assert seqs == sorted(seqs) and len(set(seqs)) == len(seqs)
    assert [v["kind"] for v in body["versions"]] == ["original", "sent", "signed", "final", "certificate"]
    assert set(body["versions"][0]) == {"id", "seq", "kind", "label", "sha256", "created_at"}
    signer = body["signers"][0]
    assert signer["full_name"] == "Awa Koné" and signer["status"] == "signed"
    assert not any("token" in k or "otp" in k for k in signer)
    types = [e["type"] for e in body["events"]]
    assert types[0] == "created" and types[-1] == "completed" and "signed" in types
    completed = datetime.fromisoformat(body["completed_at"])
    assert body["retention_until"] == completed.replace(year=completed.year + 10).date().isoformat()


async def test_trash_and_restore(admin_login, login_as, draft_doc):
    a = await admin_login("lesmetis"); m = await login_as(a)
    d, dm = await draft_doc(a), await draft_doc(m)
    assert (await m.delete(f"/api/documents/{d}")).status_code == 404  # not hers
    assert (await a.delete(f"/api/documents/{d}")).status_code == 204
    assert d not in [i["id"] for i in (await a.get("/api/documents")).json()["items"]]
    assert [i["id"] for i in (await a.get("/api/documents", params={"status": "trash"})).json()["items"]] == [d]
    assert (await a.delete(f"/api/documents/{d}")).status_code == 409  # already in the trash
    assert (await a.post(f"/api/documents/{d}/restore")).status_code == 204
    assert d in [i["id"] for i in (await a.get("/api/documents")).json()["items"]]
    assert (await a.post(f"/api/documents/{d}/restore")).status_code == 409
    assert (await m.delete(f"/api/documents/{dm}")).status_code == 204
    assert (await m.post(f"/api/documents/{dm}/restore")).status_code == 204
    types = [e["type"] for e in (await a.get(f"/api/documents/{d}")).json()["events"]]
    assert types[-2:] == ["trashed", "restored"]


async def test_cannot_purge_within_retention(admin_login, completed_doc):
    c = await admin_login("lesmetis"); d = await completed_doc(c)
    assert (await c.delete(f"/api/documents/{d}")).status_code == 204
    r = await c.delete(f"/api/documents/{d}?permanent=true")
    assert r.status_code == 409 and r.json()["detail"].startswith("Document conservé jusqu'au")
    completed = datetime.fromisoformat((await c.get(f"/api/documents/{d}")).json()["completed_at"])
    assert r.json()["detail"] == f"Document conservé jusqu'au {completed.replace(year=completed.year + 10):%d/%m/%Y}"


async def test_export_zip_contents(admin_login, completed_doc):
    c = await admin_login("lesmetis"); d = await completed_doc(c, folder="Contrats clients")
    folder_id = completed_doc.folder_id
    r = await c.get(f"/api/folders/{folder_id}/export")
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert any(n.endswith("/signé.pdf") for n in z.namelist()) and any(n.endswith("/journal.csv") for n in z.namelist())
    ref = (await c.get(f"/api/documents/{d}")).json()["ref"]
    prefix = f"{ref} - Contrat de prestation 2027/"
    assert sorted(z.namelist()) == sorted(prefix + n for n in ("signé.pdf", "certificat.pdf", "journal.csv"))
    assert z.read(prefix + "signé.pdf").startswith(b"%PDF")
    raw = z.read(prefix + "journal.csv")
    assert raw.startswith("﻿".encode())
    rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig")), delimiter=";"))
    assert rows[0] == ["date", "événement", "personne", "ip", "appareil"]
    signed = next(row for row in rows if row[1] == "Signature")
    assert signed[2] == "Awa Koné" and signed[0].endswith(" GMT")
    assert unquote(r.headers["content-disposition"]).endswith("Contrats clients.zip")


# --- controller additions ---

async def test_purge_is_two_step_admin_only_and_keeps_tombstone(admin_login, login_as, completed_doc, storage,
                                                                 versions_of, console_session):
    a = await admin_login("lesmetis"); m = await login_as(a)
    d = await completed_doc(m)
    keys = [v.storage_key for v in await versions_of(d)]
    r = await a.delete(f"/api/documents/{d}?permanent=true")
    assert r.status_code == 409 and r.json()["detail"] == "Placez d'abord le document dans la corbeille."
    assert (await m.delete(f"/api/documents/{d}")).status_code == 204
    assert (await m.delete(f"/api/documents/{d}?permanent=true")).status_code == 403
    await _age(console_session, d, 11)
    r = await a.delete(f"/api/documents/{d}?permanent=true")
    assert r.status_code == 204, r.text
    assert await versions_of(d) == [] and not any(storage.exists(k) for k in keys)
    assert await doc_status(d) == "purged"
    async with console_session() as s:
        events = list((await s.execute(select(Event).where(Event.document_id == uuid.UUID(d)))).scalars())
        doc = await s.get(Document, uuid.UUID(d))
    assert [e.type for e in events] == ["purged"]
    assert events[0].data == {"user_id": str(a.user.id), "versions": 5} and events[0].ip is not None
    assert doc.deleted_at is not None and doc.ref.startswith("SS-") and doc.message == ""
    assert (await a.get(f"/api/documents/{d}")).status_code == 404
    assert d not in [i["id"] for i in (await a.get("/api/documents", params={"status": "trash"})).json()["items"]]
    assert (await a.delete(f"/api/documents/{d}?permanent=true")).status_code == 404


async def test_purge_draft_needs_no_retention(admin_login, draft_doc, versions_of):
    c = await admin_login("lesmetis"); d = await draft_doc(c)
    await c.delete(f"/api/documents/{d}")
    assert (await c.delete(f"/api/documents/{d}?permanent=true")).status_code == 204
    assert await versions_of(d) == []


async def test_purge_function_guards(make_tenant, make_document, app_session):
    a, b = await make_tenant("lesmetis"), await make_tenant("autre")
    d = await make_document(b, with_version=True)
    async with app_session(b.id) as s:
        with pytest.raises(DBAPIError):
            await s.execute(text("DELETE FROM document_versions"))
    async with app_session(b.id) as s:
        await s.execute(update(Document).where(Document.id == d.id).values(deleted_at=datetime.now(UTC)))
    async with app_session(a.id) as s:  # another tenant's document, even trashed
        with pytest.raises(DBAPIError, match="introuvable"):
            await s.execute(text("SELECT purge_document(:d)"), {"d": d.id})
    async with app_session(b.id) as s:  # a completion event inside retention: refused even when called directly
        s.add(Event(tenant_id=b.id, document_id=d.id, type="completed"))
    async with app_session(b.id) as s:
        with pytest.raises(DBAPIError, match="conservé"):
            await s.execute(text("SELECT purge_document(:d)"), {"d": d.id})


async def test_app_role_cannot_bypass_retention(admin_login, completed_doc, app_session, versions_of):
    c = await admin_login("lesmetis"); d = await completed_doc(c)
    async with app_session(c.tenant.id) as s:  # what a compromised app connection could rewrite
        await s.execute(update(Document).where(Document.id == uuid.UUID(d)).values(
            status="draft", completed_at=datetime(1990, 1, 1, tzinfo=UTC), deleted_at=datetime.now(UTC)))
    async with app_session(c.tenant.id) as s:
        with pytest.raises(DBAPIError, match="conservé"):
            await s.execute(text("SELECT purge_document(:d)"), {"d": d})
    r = await c.delete(f"/api/documents/{d}?permanent=true")
    assert r.status_code == 409 and r.json()["detail"].startswith("Document conservé jusqu'au")
    assert len(await versions_of(d)) == 5
    async with app_session(c.tenant.id) as s:  # tenants (retention_years) is read-only for the app role
        with pytest.raises(DBAPIError):
            await s.execute(text("UPDATE tenants SET retention_years = 0"))


async def test_export_neutralises_formulas_and_skips_unsealed(admin_login, completed_doc, console_session, make_document):
    c = await admin_login("lesmetis")
    d = await completed_doc(c, folder="Contrats")
    async with console_session() as s:
        await s.execute(update(Event).where(Event.document_id == uuid.UUID(d), Event.type == "signed")
                        .values(user_agent='=HYPERLINK("http://x.example","clic")'))
    broken = await make_document(c.tenant, title="Sans version finale")
    async with console_session() as s:
        await s.execute(update(Document).where(Document.id == broken.id).values(
            status="completed", folder_id=uuid.UUID(completed_doc.folder_id)))
    r = await c.get(f"/api/folders/{completed_doc.folder_id}/export")
    assert r.status_code == 200
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert len({n.split("/")[0] for n in z.namelist()}) == 1  # the unsealed document is skipped, no 500
    journal = next(n for n in z.namelist() if n.endswith("journal.csv"))
    rows = list(csv.reader(io.StringIO(z.read(journal).decode("utf-8-sig")), delimiter=";"))
    signed = next(row for row in rows if row[1] == "Signature")
    assert signed[4] == "'=HYPERLINK(\"http://x.example\",\"clic\")"


def test_csv_cell_escaping():
    from app.routers.vault import _cell
    assert [_cell(v) for v in ("+225 Koffi", "-x", "@a", "\tb", "\rc", "Awa", "")] == [
        "'+225 Koffi", "'-x", "'@a", "'\tb", "'\rc", "Awa", ""]


async def test_download_redirects_with_french_filename(admin_login, login_as, completed_doc, versions_of):
    a = await admin_login("lesmetis"); d = await completed_doc(a, title='Contrat: "lot" 3/4')
    vs = {v.kind: v.id for v in await versions_of(d)}
    expected = {"original": 'Contrat lot 34.pdf', "final": "Contrat lot 34 - signé.pdf",
                "certificate": "Certificat de preuve - Contrat lot 34.pdf"}
    for kind, name in expected.items():
        r = await a.get(f"/api/versions/{vs[kind]}/download")
        assert r.status_code == 302
        f = await a.get(r.headers["location"])
        assert f.status_code == 200 and unquote(f.headers["content-disposition"]).endswith(name)
    m = await login_as(a)
    assert (await m.get(f"/api/versions/{vs['final']}/download")).status_code == 404
    assert (await a.get(f"/api/versions/{uuid.uuid4()}/download")).status_code == 404


async def test_folders_crud(admin_login, login_as, draft_doc):
    a = await admin_login("lesmetis"); m = await login_as(a)
    r = await a.post("/api/folders", json={"name": "  Clients  "})
    assert r.status_code == 201 and r.json()["name"] == "Clients" and r.json()["parent_id"] is None
    root = r.json()["id"]
    child = (await m.post("/api/folders", json={"name": "2027", "parent_id": root})).json()["id"]
    grand = (await a.post("/api/folders", json={"name": "Janvier", "parent_id": child})).json()["id"]
    assert {f["id"] for f in (await m.get("/api/folders")).json()} == {root, child, grand}  # shared in the tenant
    assert (await a.post("/api/folders", json={"name": "   "})).status_code == 422
    assert (await a.post("/api/folders", json={"name": "x" * 101})).status_code == 422
    assert (await a.post("/api/folders", json={"name": "X", "parent_id": str(uuid.uuid4())})).status_code == 404
    for parent in (root, grand):
        r = await a.patch(f"/api/folders/{root}", json={"parent_id": parent})
        assert r.status_code == 422 and r.json()["detail"] == "Un dossier ne peut pas être placé dans lui-même."
    r = await a.patch(f"/api/folders/{grand}", json={"name": "Février", "parent_id": None})
    assert r.json() == {"id": grand, "name": "Février", "parent_id": None}
    r = await a.delete(f"/api/folders/{root}")
    assert r.status_code == 409 and r.json()["detail"] == "Ce dossier n'est pas vide."
    d = await draft_doc(a)
    await a.post(f"/api/documents/{d}/send", json=send_body(["k@x.ci"], folder_id=child))
    r = await a.delete(f"/api/documents/{d}")
    assert r.status_code == 409 and r.json()["detail"] == "Annulez d'abord l'envoi du document."
    await a.post(f"/api/documents/{d}/cancel")
    await a.delete(f"/api/documents/{d}")
    assert (await a.delete(f"/api/folders/{child}")).status_code == 409  # trashed documents count
    assert (await a.delete(f"/api/folders/{grand}")).status_code == 204
    assert (await a.delete(f"/api/folders/{grand}")).status_code == 404
    assert (await a.patch(f"/api/folders/{uuid.uuid4()}", json={"name": "X"})).status_code == 404


async def test_export_member_scope_and_empty_folder(admin_login, login_as, completed_doc):
    a = await admin_login("lesmetis"); m = await login_as(a)
    await completed_doc(a, folder="Contrats", signer="a@x.ci")
    folder = completed_doc.folder_id
    sub = (await a.post("/api/folders", json={"name": "Sous", "parent_id": folder})).json()["id"]
    await completed_doc(m, signer="b@x.ci", folder_id=sub)
    names = lambda c: zipfile.ZipFile(io.BytesIO(c.content)).namelist()  # noqa: E731
    assert len({n.split("/")[0] for n in names(await a.get(f"/api/folders/{folder}/export"))}) == 2  # subtree
    assert len({n.split("/")[0] for n in names(await m.get(f"/api/folders/{folder}/export"))}) == 1  # own only
    empty = (await a.post("/api/folders", json={"name": "Vide"})).json()["id"]
    r = await a.get(f"/api/folders/{empty}/export")
    assert r.status_code == 200 and names(r) == []
    assert (await a.get(f"/api/folders/{uuid.uuid4()}/export")).status_code == 404


async def test_stats(admin_login, draft_doc, public_client, frozen_time):
    c = await admin_login("lesmetis")
    assert (await c.get("/api/documents/stats")).json() == {"pending": 0, "completed_this_month": 0,
                                                            "avg_sign_minutes": None}
    d1, d2 = await draft_doc(c), await draft_doc(c)
    urls = []
    for d in (d1, d2):
        r = await c.post(f"/api/documents/{d}/send", json=send_body(["k@x.ci"], signature_level="simple"))
        urls.append(r.json()["signers"][0]["sign_url"])
    frozen_time.tick(minutes=90)
    await sign_link(public_client, "lesmetis", urls[0])
    assert (await c.get("/api/documents/stats")).json() == {"pending": 1, "completed_this_month": 1,
                                                            "avg_sign_minutes": 90}


# --- final review fixes ---

async def test_member_cannot_act_on_colleague_document(admin_login, login_as, draft_doc):
    a = await admin_login("lesmetis"); m1 = await login_as(a); m2 = await login_as(a)
    draft, sent = await draft_doc(m1), await draft_doc(m1)
    assert (await m1.post(f"/api/documents/{sent}/send", json=send_body(["k@x.ci"]))).status_code == 200
    for path, body in ((f"{draft}/send", send_body(["k@x.ci"])), (f"{draft}/pages", {"order": [2, 1, 3, 4]}),
                       (f"{sent}/remind", None), (f"{sent}/cancel", None)):
        r = await m2.post(f"/api/documents/{path}", json=body)
        assert r.status_code == 404 and r.json()["detail"] == "Document introuvable", path
    assert (await m1.post(f"/api/documents/{sent}/remind")).status_code == 200  # the owner still can
    assert (await a.post(f"/api/documents/{sent}/cancel")).status_code == 200  # and so can an admin


async def _two_signers_one_refuses(c, draft_doc, public_client) -> str:
    d = await draft_doc(c)
    r = await c.post(f"/api/documents/{d}/send", json=send_body(["a@x.ci", "b@x.ci"], sequential=False,
                                                                 signature_level="simple"))
    first, second = (s["sign_url"].rsplit("/", 1)[1] for s in r.json()["signers"])
    await sign_link(public_client, c.tenant.slug, r.json()["signers"][0]["sign_url"])
    pc = await public_client(c.tenant.slug)
    assert (await pc.post(f"/api/sign/{second}/refuse", json={"reason": "Montant faux"})).status_code == 200
    return d


async def test_partially_signed_refused_document_is_kept(admin_login, draft_doc, public_client, versions_of,
                                                         console_session):
    c = await admin_login("lesmetis")
    d = await _two_signers_one_refuses(c, draft_doc, public_client)
    assert (await c.delete(f"/api/documents/{d}")).status_code == 204
    r = await c.delete(f"/api/documents/{d}?permanent=true")
    assert r.status_code == 409 and r.json()["detail"].startswith("Document conservé jusqu'au")
    assert "signed" in [v.kind for v in await versions_of(d)]
    past = datetime.now(UTC) - timedelta(days=366 * 11)  # retention counted from the refusal
    async with console_session() as s:
        await s.execute(update(Event).where(Event.document_id == uuid.UUID(d)).values(created_at=past))
    assert (await c.delete(f"/api/documents/{d}?permanent=true")).status_code == 204


async def test_app_role_cannot_purge_partially_signed_live_document(admin_login, draft_doc, public_client,
                                                                    app_session, versions_of):
    c = await admin_login("lesmetis"); d = await draft_doc(c)
    r = await c.post(f"/api/documents/{d}/send", json=send_body(["a@x.ci", "b@x.ci"], sequential=False,
                                                                 signature_level="simple"))
    await sign_link(public_client, "lesmetis", r.json()["signers"][0]["sign_url"])
    async with app_session(c.tenant.id) as s:  # around the API's 409 on a 'sent' document
        await s.execute(update(Document).where(Document.id == uuid.UUID(d)).values(
            status="draft", deleted_at=datetime.now(UTC)))
    async with app_session(c.tenant.id) as s:
        with pytest.raises(DBAPIError, match="encore en cours"):
            await s.execute(text("SELECT purge_document(:d)"), {"d": d})
    assert "signed" in [v.kind for v in await versions_of(d)]


async def test_move_document_between_folders(admin_login, login_as, draft_doc):
    a = await admin_login("lesmetis"); m = await login_as(a)
    f1 = (await a.post("/api/folders", json={"name": "Clients"})).json()["id"]
    f2 = (await a.post("/api/folders", json={"name": "RH"})).json()["id"]
    d = await draft_doc(a)
    before = (await a.get("/api/documents")).json()["items"][0]["updated_at"]
    r = await a.patch(f"/api/documents/{d}", json={"folder_id": f1})
    assert (await a.get("/api/documents")).json()["items"][0]["updated_at"] == before  # filing is not activity
    assert r.status_code == 200 and r.json() == {"folder_id": f1}
    assert [i["id"] for i in (await a.get(f"/api/documents?folder_id={f1}")).json()["items"]] == [d]
    assert (await a.get("/api/documents")).json()["items"][0]["folder_id"] == f1
    await a.patch(f"/api/documents/{d}", json={"folder_id": f2})
    assert (await a.get(f"/api/documents?folder_id={f1}")).json()["total"] == 0
    assert (await a.get(f"/api/documents/{d}")).json()["folder_id"] == f2
    assert (await a.patch(f"/api/documents/{d}", json={"folder_id": None})).json() == {"folder_id": None}
    journal = [e["type"] for e in (await a.get(f"/api/documents/{d}")).json()["events"]]
    assert journal.count("moved") == 3
    assert (await a.patch(f"/api/documents/{d}", json={"folder_id": str(uuid.uuid4())})).status_code == 404
    assert (await m.patch(f"/api/documents/{d}", json={"folder_id": f1})).status_code == 404  # a colleague's document
    await a.delete(f"/api/documents/{d}")
    r = await a.patch(f"/api/documents/{d}", json={"folder_id": f1})
    assert r.status_code == 409 and r.json()["detail"] == "Restaurez d'abord le document."


async def test_folder_counts_follow_what_each_user_sees(admin_login, login_as, draft_doc):
    a = await admin_login("lesmetis"); m = await login_as(a)
    f = (await a.post("/api/folders", json={"name": "Clients"})).json()["id"]
    empty = (await a.post("/api/folders", json={"name": "Vide"})).json()["id"]
    for c in (a, a, m):
        await c.patch(f"/api/documents/{await draft_doc(c)}", json={"folder_id": f})
    trashed = await draft_doc(a)
    await a.patch(f"/api/documents/{trashed}", json={"folder_id": f})
    await a.delete(f"/api/documents/{trashed}")
    counts = lambda r: {x["id"]: x["count"] for x in r.json()}  # noqa: E731
    assert counts(await a.get("/api/folders")) == {f: 3, empty: 0}
    assert counts(await m.get("/api/folders")) == {f: 1, empty: 0}
