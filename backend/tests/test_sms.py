"""Codes de vérification par SMS ou WhatsApp (plans Business et Entreprise)."""
import re

import httpx
import pytest
from sqlalchemy import update

from app.models import Tenant
from app.sms import MetaWhatsApp, OrangeSms, TwilioSms, code_text, e164, make_sms, make_whatsapp
from tests.test_send import send_body
from tests.test_signing import last_event

KOFFI = {"full_name": "Koffi Yao", "email": "koffi@x.ci", "phone": "07 01 02 03 04", "role": "signer"}
LINK = {"full_name": "Awa Traoré", "phone": "+225 05 01 02 03 04", "role": "signer", "channel": "link"}


@pytest.mark.parametrize("raw, expected", [
    ("07 01 02 03 04", "+2250701020304"), ("+225 05-01-02-03-04", "+2250501020304"), ("00225 01 01 02 03 04", "+2250101020304"),
    ("+33 6 12 34 56 78", "+33612345678"), ("0033612345678", "+33612345678"),
    ("+225 27 22 00 00 00", None), ("06 12 34 56 78", None), ("33612345678", None), ("", None), (None, None), ("+225", None)])
def test_e164(raw, expected):
    assert e164(raw) == expected


def test_text_is_one_plain_message():
    text = code_text(Tenant(app_name="Koné & Fils Ça Sign"), "123456", 10)
    assert text.isascii() and len(text) <= 160 and "123456" in text and text.startswith("Kone & Fils Ca Sign")


@pytest.mark.parametrize("recipient, last", [(KOFFI, "+2250701020304"), (LINK, "+2250501020304")])
async def test_code_by_sms_opens_the_document(sent_doc, public_client, app, outbox, recipient, last):
    t, doc = await sent_doc(level="advanced", recipients=[recipient], phone_code=True, phone_via="sms")
    outbox.clear()
    c = await public_client("lesmetis")
    d = (await c.get(f"/api/sign/{t}")).json()
    assert d["verification"] == {"required": True, "checks": [{"method": "sms_code", "target": "•• •• •• 04"}]}
    assert (await c.post(f"/api/sign/{t}/otp")).status_code == 204
    to, text = app.state.sms.outbox[-1]
    assert to == last and not outbox  # no copy by email
    assert (await c.post(f"/api/sign/{t}/otp")).status_code == 429  # one a minute
    assert (await c.post(f"/api/sign/{t}/verify", json={"phone": recipient["phone"]})).status_code == 400  # code only
    code = re.search(r"\b\d{6}\b", text).group()
    assert (await c.post(f"/api/sign/{t}/verify", json={"code": code})).status_code == 204
    assert (await c.get(f"/api/sign/{t}/pdf")).status_code == 200
    assert (await last_event(doc, "otp_sent")).data == {"sms": "•• •• •• 04"}
    assert (await last_event(doc, "identity_verified")).data == {"method": "sms_code", "target": "•• •• •• 04"}


async def test_provider_failure_is_said_and_counted(sent_doc, public_client, app, monkeypatch):
    t, doc = await sent_doc(level="advanced", recipients=[KOFFI], phone_code=True, phone_via="sms")

    async def down(*a):
        raise httpx.ConnectError("hors ligne")

    monkeypatch.setattr(app.state.sms, "send", down)
    r = await (await public_client("lesmetis")).post(f"/api/sign/{t}/otp")
    assert r.status_code == 502 and "SMS" in r.json()["detail"]
    assert (await last_event(doc, "otp_sent")) is not None


async def _send(c, draft_doc, recipients, **over):
    body = send_body(["x@x.ci"], signature_level="advanced", phone_code=True, phone_via="sms", **over) | {"signers": recipients}
    return await c.post(f"/api/documents/{await draft_doc(c)}/send", json=body)


async def test_needs_a_mobile_a_plan_and_a_provider(admin_login, draft_doc, app, console_session):
    c = await admin_login("lesmetis")
    assert (await c.get("/api/auth/me")).json()["sms"] == "ready"
    for phone in (None, "27 22 00 00 00"):
        r = await _send(c, draft_doc, [KOFFI | {"phone": phone}])
        assert r.status_code == 422 and "Koffi Yao" in r.json()["detail"]
    copy = {"full_name": "Copie", "email": "cc@x.ci", "role": "cc"}  # a copy has nothing to prove
    assert (await _send(c, draft_doc, [KOFFI, copy])).status_code == 200
    async with console_session() as s:
        await s.execute(update(Tenant).where(Tenant.id == c.tenant.id).values(plan="starter"))
    assert (await c.get("/api/auth/me")).json()["sms"] == "plan"
    assert (await _send(c, draft_doc, [KOFFI])).status_code == 403
    app.state.sms = None
    assert (await c.get("/api/auth/me")).json()["sms"] == "off"


def test_simulated_only_outside_production(settings):
    assert make_sms(settings.model_copy(update={"env": "prod"})) is None
    assert isinstance(make_sms(settings.model_copy(update={"env": "prod", "sms_backend": "twilio"})), TwilioSms)


async def test_providers_requests(monkeypatch):
    calls = []

    async def post(self, url, **kw):
        calls.append((url, kw))
        return httpx.Response(201, json={"access_token": "jeton", "expires_in": 3600}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    orange = OrangeSms("id", "secret", "SOON SIGN")
    await orange.send("+2250701020304", "code")
    await orange.send("+2250701020304", "code")
    assert [u.split("/")[3] for u, _ in calls] == ["oauth", "smsmessaging", "smsmessaging"]  # token kept
    assert calls[1][1]["headers"] == {"Authorization": "Bearer jeton"}
    assert calls[1][1]["json"]["outboundSMSMessageRequest"] == {
        "address": "tel:+2250701020304", "senderAddress": "tel:+2250000", "senderName": "SOON SIGN",
        "outboundSMSTextMessage": {"message": "code"}}
    await TwilioSms("AC1", "cle", "secret", "SOON SIGN").send("+33612345678", "code")
    assert calls[-1] == ("https://api.twilio.com/2010-04-01/Accounts/AC1/Messages.json",
                         {"auth": ("cle", "secret"), "data": {"To": "+33612345678", "From": "SOON SIGN", "Body": "code"}})


async def test_whatsapp_code(sent_doc, public_client, app, outbox):
    t, doc = await sent_doc(level="advanced", recipients=[LINK], phone_code=True, phone_via="whatsapp")
    c = await public_client("lesmetis")
    assert (await c.get(f"/api/sign/{t}")).json()["verification"]["checks"] == [{"method": "whatsapp_code", "target": "•• •• •• 04"}]
    assert (await c.post(f"/api/sign/{t}/otp")).status_code == 204
    [(to, code)] = app.state.whatsapp.outbox
    assert to == "+2250501020304" and not app.state.sms.outbox and not outbox
    assert (await c.post(f"/api/sign/{t}/verify", json={"code": code})).status_code == 204


BOTH = KOFFI | {"channel": "both"}


async def test_both_ways_needs_both_codes(sent_doc, public_client, app, outbox):
    t, doc = await sent_doc(level="advanced", recipients=[BOTH], phone_via="whatsapp")
    assert outbox[-1].to == "koffi@x.ci"  # invited by email, and the sender has the link to share
    [s] = (await sent_doc.client.get(f"/api/documents/{doc}")).json()["signers"]
    assert s["channel"] == "both" and s["sign_url"]
    c = await public_client("lesmetis")
    checks = [{"method": "email_code", "target": "k***@x.ci"}, {"method": "whatsapp_code", "target": "•• •• •• 04"}]
    assert (await c.get(f"/api/sign/{t}")).json()["verification"]["checks"] == checks
    assert (await c.post(f"/api/sign/{t}/otp")).status_code == 204
    by_mail, by_phone = outbox[-1].otp_code, app.state.whatsapp.outbox[-1][1]
    for wrong in (by_mail, by_phone, by_mail + ("000000" if by_phone != "000000" else "111111")):
        r = await c.post(f"/api/sign/{t}/verify", json={"code": wrong})
        assert r.status_code == 400
    assert r.json()["detail"] == "Un des deux codes est incorrect"
    assert (await c.post(f"/api/sign/{t}/verify", json={"code": by_mail + by_phone})).status_code == 204
    assert (await last_event(doc, "otp_sent")).data == {"email": "k***@x.ci", "whatsapp": "•• •• •• 04"}
    events = (await sent_doc.client.get(f"/api/documents/{doc}")).json()["events"]
    proofs = [e for e in events if e["type"] == "identity_verified"]
    assert sorted(e["data"]["method"] for e in proofs) == ["email_code", "whatsapp_code"]
    assert len({e["created_at"] for e in proofs}) == 1


async def test_both_ways_without_phone_codes(sent_doc, public_client, outbox):
    """Starter, or no provider: the email code, and the number typed again."""
    t, _ = await sent_doc(level="advanced", recipients=[BOTH])
    c = await public_client("lesmetis")
    assert [k["method"] for k in (await c.get(f"/api/sign/{t}")).json()["verification"]["checks"]] == ["email_code", "phone_match"]
    assert (await c.post(f"/api/sign/{t}/otp")).status_code == 204
    code = outbox[-1].otp_code
    assert (await c.post(f"/api/sign/{t}/verify", json={"code": code})).status_code == 400
    assert (await c.post(f"/api/sign/{t}/verify", json={"code": code, "phone": "0701020309"})).status_code == 400
    assert (await c.post(f"/api/sign/{t}/verify", json={"phone": "0701020304"})).status_code == 400
    assert (await c.post(f"/api/sign/{t}/verify", json={"code": code, "phone": "0701020304"})).status_code == 204


@pytest.mark.parametrize("over, status", [({"email": None}, 422), ({"phone": None}, 422), ({}, 200)])
async def test_both_ways_needs_email_and_phone(admin_login, draft_doc, over, status):
    c = await admin_login("lesmetis")
    body = send_body(["x@x.ci"]) | {"signers": [BOTH | over]}
    assert (await c.post(f"/api/documents/{await draft_doc(c)}/send", json=body)).status_code == status


async def test_whatsapp_request(settings, monkeypatch):
    assert make_whatsapp(settings.model_copy(update={"env": "prod"})) is None
    calls = []

    async def post(self, url, **kw):
        calls.append((url, kw))
        return httpx.Response(200, json={}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    await MetaWhatsApp("42", "jeton", "code_verification").send("+2250701020304", "123456")
    [(url, kw)] = calls
    assert url.endswith("/42/messages") and kw["headers"] == {"Authorization": "Bearer jeton"}
    parts = kw["json"]["template"]["components"]
    assert [p["parameters"][0]["text"] for p in parts] == ["123456", "123456"]
