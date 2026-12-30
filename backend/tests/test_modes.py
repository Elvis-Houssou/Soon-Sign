"""Modes de signature choisis par l'expéditeur : lu et approuvé, lecture obligatoire, accusé de réception."""
import io
import uuid

from pypdf import PdfReader
from sqlalchemy import select

from app.models import DocumentVersion
from tests.test_signing import _console, last_event

SIGN = {"approved": True, "full_name": "Koffi Yao", "place": "Abidjan", "typed_name": "Koffi Yao"}


async def _pdf(doc, kind):
    async with _console() as s:
        v = (await s.execute(select(DocumentVersion).where(DocumentVersion.document_id == uuid.UUID(doc),
                                                           DocumentVersion.kind == kind))).scalars().first()
    return v


async def test_read_required_refuses_until_every_page_is_seen(sent_doc, public_client):
    t, _ = await sent_doc(level="simple", mode="read_required")
    c = await public_client("lesmetis")
    for page in (1, 2, 3):
        await c.post(f"/api/sign/{t}/viewed", json={"page": page})
    r = await c.post(f"/api/sign/{t}/sign", json=SIGN)
    assert (r.status_code, r.json()["detail"]) == (422, "Lisez toutes les pages avant de signer (3 sur 4)")
    await c.post(f"/api/sign/{t}/viewed", json={"page": 4})
    assert (await c.post(f"/api/sign/{t}/sign", json=SIGN)).status_code == 200


async def test_receipt_signs_without_reading_and_stamps_received(sent_doc, public_client, storage, frozen_time):
    t, doc = await sent_doc(level="simple", mode="receipt")
    c = await public_client("lesmetis")
    assert (await c.get(f"/api/sign/{t}")).json()["document"]["mode"] == "receipt"
    r = await c.post(f"/api/sign/{t}/sign", json=SIGN)
    assert r.status_code == 200 and r.json()["document_status"] == "completed"
    signed = await _pdf(doc, "signed")
    txt = PdfReader(io.BytesIO(storage.get(signed.storage_key))).pages[3].extract_text()
    assert "Reçu le 08/12/2026" in txt and "Lu et approuvé" not in txt
    assert (await last_event(doc, "signed")).data["mode"] == "receipt"
    cert = await _pdf(doc, "certificate")
    ctxt = "".join(p.extract_text() for p in PdfReader(io.BytesIO(storage.get(cert.storage_key))).pages)
    assert "Mode : Accusé de réception" in ctxt and "a accusé réception" in ctxt


async def test_receipt_cannot_be_refused(sent_doc, public_client):
    t, _ = await sent_doc(level="simple", mode="receipt")
    r = await (await public_client("lesmetis")).post(f"/api/sign/{t}/refuse", json={"reason": "Je refuse ce courrier"})
    assert (r.status_code, r.json()["detail"]) == (409, "Un accusé de réception ne peut pas être refusé")


async def test_receipt_confirmation_message(sent_doc, public_client):
    t, _ = await sent_doc(level="simple", mode="receipt")
    r = await (await public_client("lesmetis")).post(f"/api/sign/{t}/sign", json={**SIGN, "approved": False})
    assert (r.status_code, r.json()["detail"]) == (422, "Cochez « J'ai bien reçu ce document » pour signer")


async def test_approval_mode_keeps_read_and_approved(sent_doc, public_client, storage):
    t, doc = await sent_doc(level="simple")
    assert (await (await public_client("lesmetis")).post(f"/api/sign/{t}/sign", json=SIGN)).status_code == 200
    signed = await _pdf(doc, "signed")
    assert "Lu et approuvé" in PdfReader(io.BytesIO(storage.get(signed.storage_key))).pages[3].extract_text()
