import hashlib
import io
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from pypdf import PdfReader

from app.config import Settings
from app.main import create_app
from app.models import Document, Event, Signer, Tenant
from app.services import signing
from app.services.certificate import certificate_pdf
from app.services.seal import seal
from tests.pdf_helpers import append_incremental_text, validate_first_signature
from tests.test_send import send_body
from tests.test_signing import doc_status, last_event


@pytest.fixture
def make_signed_case():
    """make_signed_case(pages_viewed, page_count, **doc_overrides) -> kwargs of certificate_pdf, built in memory."""
    def make(pages_viewed=(1, 2, 3, 4), page_count=4, title="Contrat de prestation 2027", level="advanced"):
        tid, did, sid = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
        t0 = datetime(2026, 12, 8, 9, 30, tzinfo=UTC)
        tenant = Tenant(id=tid, name="Les Métis", app_name="Les Métis Sign", slug="lesmetis")
        doc = Document(id=did, tenant_id=tid, ref="SS-2026-04813", title=title, signature_level=level)
        signer = Signer(id=sid, tenant_id=tid, document_id=did, position=0, full_name="Koffi Yao", email="koffi@x.ci",
                        role="signer", status="signed")
        ev = lambda type_, minutes, **kw: Event(tenant_id=tid, document_id=did, signer_id=sid, type=type_,  # noqa: E731
                                               created_at=t0 + timedelta(minutes=minutes), **kw)
        events = [Event(tenant_id=tid, document_id=did, type="sent", created_at=t0, data={}),
                  ev("opened", 1, ip="41.66.10.5", user_agent="Mozilla/5.0 Test", data={}),
                  ev("otp_verified", 3, ip="41.66.10.5", user_agent="Mozilla/5.0 Test", data={"email": "k***@x.ci"}),
                  ev("signed", 4, ip="41.66.10.5", user_agent="Mozilla/5.0 Test",
                     data={"pages_viewed": list(pages_viewed), "page_count": page_count,
                           "skipped_reading": len(pages_viewed) < page_count, "level": level,
                           "full_name": "Koffi A. Yao", "place": "Bouaké"}),
                  Event(tenant_id=tid, document_id=did, type="completed", created_at=t0 + timedelta(minutes=5), data={})]
        return {"document": doc, "signers": [signer], "events": events, "final_sha256": "ab" * 32, "tenant": tenant,
                "sent_sha256": "cd" * 32}

    return make


def _text(pdf: bytes) -> str:
    return "".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf)).pages)


# --- brief ---

async def test_finalize_after_last_signature(sent_doc, public_client, outbox, versions_of):
    t, doc = await sent_doc(level="simple", signers=["a@x.ci"])
    await (await public_client("lesmetis")).post(f"/api/sign/{t}/sign", json={"approved": True, "full_name": "A", "place": "Abidjan", "typed_name": "A"})
    kinds = [v.kind for v in await versions_of(doc)]
    assert kinds == ["original", "sent", "signed", "final", "certificate"]
    assert (await doc_status(doc)) == "completed"
    assert {name for name, _ in outbox[-1].attachments} == {"Contrat de prestation 2027 - signé.pdf", "Certificat de preuve.pdf"}


def test_sealed_pdf_validates_and_detects_tampering(fixture_bytes, dev_seal):
    sealed = seal(fixture_bytes("portrait_4p.pdf"), p12=dev_seal.p12, password=dev_seal.password)
    status = validate_first_signature(sealed, trust=dev_seal.cert)
    assert status.intact and status.valid
    tampered = append_incremental_text(sealed, "modifié")
    assert not validate_first_signature(tampered, trust=dev_seal.cert).docmdp_ok


def test_certificate_mentions_skipped_reading(make_signed_case):
    pdf = certificate_pdf(**make_signed_case(pages_viewed=[1], page_count=4))
    txt = _text(pdf)
    assert "Certificat de preuve" in txt and "a signé sans lire toutes les pages (1 sur 4)" in txt


# --- controller additions ---

async def test_finalize_versions_event_and_copies(member_login, draft_doc, public_client, outbox, versions_of, storage):
    c = await member_login("lesmetis")
    doc = await draft_doc(c, 'Bail: "lot" 3/4')
    body = send_body(["a@x.ci", "cc@x.ci"], signature_level="simple")
    body["signers"][1]["role"] = "cc"
    t = (await c.post(f"/api/documents/{doc}/send", json=body)).json()["signers"][0]["sign_url"].rsplit("/", 1)[1]
    n = len(outbox)
    r = await (await public_client("lesmetis")).post(f"/api/sign/{t}/sign", json={"approved": True, "full_name": "Awa", "place": "Abidjan", "typed_name": "Awa"})
    assert r.json() == {"status": "signed", "document_status": "completed"}
    final, cert = (await versions_of(doc))[-2:]
    assert (final.seq, final.label, final.page_count) == (4, "Version finale scellée", 4)
    assert (cert.seq, cert.label) == (5, "Certificat de preuve")
    sealed = storage.get(final.storage_key)
    assert sealed.startswith(b"%PDF") and b"/ByteRange" in sealed
    assert hashlib.sha256(sealed).hexdigest() == final.sha256
    cert_txt = _text(storage.get(cert.storage_key))
    assert final.sha256 in cert_txt and (await versions_of(doc))[1].sha256 in cert_txt  # sent version's hash too
    assert "Nom déclaré : Awa — Lieu : Abidjan" in cert_txt
    assert (await last_event(doc, "completed")).type == "completed"
    copies = [m for m in outbox[n:] if m.attachments]
    assert sorted(m.to for m in copies) == ["a@x.ci", "cc@x.ci", "member@lesmetis.ci"]
    assert len(outbox) - n == 3  # the sender gets the completion email only, not also "Awa a signé"
    m = copies[0]
    assert m.subject == '« Bail: "lot" 3/4 » est signé par tous'
    assert dict(m.attachments) == {"Bail lot 34 - signé.pdf": sealed, "Certificat de preuve.pdf": storage.get(cert.storage_key)}


FINAL_FAIL = "La finalisation a échoué. Réessayez dans quelques instants."


async def test_missing_seal_returns_503_and_rolls_back(sent_doc, public_client, app, tmp_path, versions_of):
    t, doc = await sent_doc(level="simple", signers=["a@x.ci"])
    good = app.state.settings
    app.state.settings = good.model_copy(update={"seal_p12_path": tmp_path / "absent.p12"})
    c = await public_client("lesmetis")
    r = await c.post(f"/api/sign/{t}/sign", json={"approved": True, "full_name": "A", "place": "A", "typed_name": "A"})
    assert r.status_code == 503 and r.json()["detail"] == FINAL_FAIL
    assert await doc_status(doc) == "sent" and [v.kind for v in await versions_of(doc)] == ["original", "sent"]
    app.state.settings = good
    r = await c.post(f"/api/sign/{t}/sign", json={"approved": True, "full_name": "A", "place": "A", "typed_name": "A"})
    assert r.json()["document_status"] == "completed"


async def test_seal_failure_once_then_retry(sent_doc, public_client, versions_of, outbox, monkeypatch):
    t, doc = await sent_doc(level="advanced", signers=["a@x.ci"])
    c = await public_client("lesmetis")
    real, calls = signing.seal, []

    def flaky(*a, **kw):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("panne")
        return real(*a, **kw)

    monkeypatch.setattr(signing, "seal", flaky)
    await c.post(f"/api/sign/{t}/otp")
    assert (await c.post(f"/api/sign/{t}/verify", json={"code": outbox[-1].otp_code})).status_code == 204
    body = {"approved": True, "full_name": "A", "place": "A", "typed_name": "A"}
    r = await c.post(f"/api/sign/{t}/sign", json=body)
    assert r.status_code == 503 and r.json()["detail"] == FINAL_FAIL
    assert [v.kind for v in await versions_of(doc)] == ["original", "sent"]
    assert (await c.get(f"/api/sign/{t}")).status_code == 200  # still signable, identity still verified
    r = await c.post(f"/api/sign/{t}/sign", json=body)
    assert r.status_code == 200 and r.json()["document_status"] == "completed"
    assert [v.kind for v in await versions_of(doc)] == ["original", "sent", "signed", "final", "certificate"]
    assert (await last_event(doc, "otp_sent")).data == {"email": "a***@x.ci"}  # where the code went, in the log
    assert (await last_event(doc, "identity_verified")).data == {"method": "email_code", "target": "a***@x.ci"}


def test_prod_seal_checks(tmp_path, dev_seal, prod_seal):
    prod = dict(_env_file=None, env="prod", jwt_secret="x" * 32)
    cases = [({"seal_p12_path": tmp_path / "absent.p12"}, "introuvable"),
             ({"seal_p12_path": prod_seal.path}, "mot de passe"),  # dev default password
             ({"seal_p12_path": prod_seal.path, "seal_p12_password": "faux"}, "illisible"),
             ({"seal_p12_path": dev_seal.path, "seal_p12_password": dev_seal.password}, "développement")]
    for overrides, msg in cases:
        with pytest.raises(RuntimeError, match=msg):
            create_app(Settings(**prod, **overrides))
    create_app(Settings(**prod, seal_p12_path=prod_seal.path, seal_p12_password=prod_seal.password))


def test_certificate_contents(make_signed_case):
    case = make_signed_case()
    txt = _text(certificate_pdf(**case))
    for needle in ("Contrat de prestation 2027", "SS-2026-04813", "Les Métis", "Koffi Yao", "k***@x.ci",
                   "a lu les 4 pages", "08/12/2026 09:34 GMT", "08/12/2026 09:33 GMT", "41.66.10.5",
                   "Mozilla/5.0 Test", "ab" * 32, "Finalisé le : 08/12/2026 09:35 GMT", "Signé le 08/12/2026 09:34 GMT",
                   "Empreinte SHA-256 du document envoyé pour signature", "cd" * 32,
                   "Nom déclaré : Koffi A. Yao — Lieu : Bouaké", "(code envoyé à k***@x.ci)"):
        assert needle in txt, needle
    assert txt.index("Envoi") < txt.index("Ouverture") < txt.index("Signature –") < txt.index("Document finalisé")


def test_certificate_survives_unencodable_text_and_long_logs(make_signed_case):
    case = make_signed_case(title="合同 ✓ Ελληνικά")
    case["events"] = case["events"][:1] + case["events"][1:2] * 120 + case["events"][2:]
    pdf = certificate_pdf(**case)
    assert len(PdfReader(io.BytesIO(pdf)).pages) > 1


def test_free_production_seal(tmp_path, monkeypatch, fixture_bytes):
    """Accepted at startup, and any change after sealing is detected."""
    from cryptography.hazmat.primitives.serialization import pkcs12
    from app.config import Settings
    from app.main import _check_seal
    from app.services.seal import seal
    from scripts.make_seal import make_p12
    from tests.pdf_helpers import validate_first_signature

    password = "mot-de-passe-du-sceau"
    p12, path = make_p12(password, "SOON"), tmp_path / "seal.p12"
    path.write_bytes(p12)
    _check_seal(Settings(seal_p12_path=path, seal_p12_password=password))
    authority = pkcs12.load_key_and_certificates(p12, password.encode())[2][0]
    status = validate_first_signature(seal(fixture_bytes("portrait_4p.pdf"), p12=p12, password=password), trust=authority)
    assert status.intact and status.valid and status.trusted
