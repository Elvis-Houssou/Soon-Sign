import httpx
import pytest
from sqlalchemy import select, update

from app import clock
from app.domains import CloudflareDomains, make_domains
from app.jobs import run_daily
from app.models import Tenant
from tests.test_send import send_body

URL = "/api/branding/domain"
HOST = "signe.emetis.com"


async def _claim(c, host=HOST):
    r = await c.post(URL, json={"domain": host})
    assert r.status_code == 200, r.text
    return r.json()


async def _sign_url(c, draft_doc):
    r = await c.post(f"/api/documents/{await draft_doc(c)}/send", json=send_body(["koffi@x.ci"]))
    assert r.status_code == 200, r.text
    return r.json()["signers"][0]["sign_url"]


async def test_links_use_own_address_once_active(admin_login, draft_doc, client, console_session, outbox):
    c = await admin_login("lesmetis")
    first = await _claim(c, " https://Signe.Emetis.com/ ")
    assert (first["domain"], first["status"], first["platform_host"]) == (HOST, "pending", "lesmetis.soonsign.com")
    assert first["record"] == {"type": "CNAME", "name": "signe", "value": "clients.soonsign.com"}
    assert (await _sign_url(c, draft_doc)).startswith("https://lesmetis.soonsign.com/s/")  # nothing changes meanwhile
    assert (await c.post(f"{URL}/check")).json()["status"] == "active"
    url = await _sign_url(c, draft_doc)
    assert url.startswith(f"https://{HOST}/s/")
    api = f"/api/sign/{url.rsplit('/', 1)[1]}"
    assert (await client.get("/api/tenant", headers={"Host": f"{HOST}:443"})).json()["slug"] == "lesmetis"
    assert (await client.get(api, headers={"Host": HOST})).status_code == 200
    assert (await client.get(api, headers={"Host": "lesmetis.soonsign.com"})).status_code == 200  # both keep working
    async with console_session() as s:
        await s.execute(update(Tenant).where(Tenant.id == c.tenant.id).values(plan="starter"))
    assert (await client.get(api, headers={"Host": HOST})).status_code == 200  # downgraded: links already sent still open
    assert (await c.post("/api/auth/forgot", json={"email": c.user.email})).status_code == 204
    assert "https://lesmetis.soonsign.com/" in outbox[-1].html
    assert (await c.post(URL, json={"domain": "a.b.ci"})).status_code == 403


async def test_remove(admin_login, client):
    c = await admin_login("lesmetis")
    await _claim(c)
    assert (await c.post(URL, json={"domain": "autre.emetis.com"})).status_code == 409
    r = await c.delete(URL)
    assert (r.json()["domain"], r.json()["status"], r.json()["record"]) == (None, "none", None)
    assert (await client.get("/api/tenant", headers={"Host": HOST})).status_code == 404
    assert (await c.post(f"{URL}/check")).status_code == 409


@pytest.mark.parametrize("domain", ["", "emetis", "emetis.com", "emetis.co.ci", "www.emetis.com", "a b.emetis.com",
                                    "signe.emetis.com:80", "signe.soonsign.com", "soonsign.com", "1.2.3.4", "-x.emetis.com",
                                    "emetis.localhost"])
async def test_invalid_address(admin_login, domain):
    assert (await (await admin_login("lesmetis")).post(URL, json={"domain": domain})).status_code == 422


async def test_one_organisation_per_address(admin_login):
    await _claim(await admin_login("lesmetis"))
    assert (await (await admin_login("palmiers")).post(URL, json={"domain": HOST})).status_code == 409


async def test_member_forbidden(member_login):
    c = await member_login("lesmetis")
    for method, path in (("get", URL), ("post", f"{URL}/check"), ("delete", URL)):
        assert (await getattr(c, method)(path)).status_code == 403
    assert (await c.post(URL, json={"domain": HOST})).status_code == 403


async def test_suggestion_from_the_organisation_email(admin_login):
    c = await admin_login("lesmetis")
    for email, expected in (("contact@emetis.com", "signe.emetis.com"), ("emetis@gmail.com", None)):
        await c.put("/api/branding/email", json={"email": email})
        assert (await c.get(URL)).json()["suggestion"] == expected


async def test_provider_down_claims_nothing(admin_login, app, monkeypatch):
    c = await admin_login("lesmetis")

    async def down(*a, **k):
        raise httpx.ConnectError("hors ligne")

    monkeypatch.setattr(app.state.domains, "create", down)
    assert (await c.post(URL, json={"domain": HOST})).status_code == 502
    assert (await c.get(URL)).json()["status"] == "none"


async def test_not_open_without_provider_in_production(admin_login, app, settings):
    assert make_domains(settings.model_copy(update={"env": "prod"})) is None
    app.state.domains = None
    c = await admin_login("lesmetis")
    assert (await c.get(URL)).json()["open"] is False
    assert (await c.post(URL, json={"domain": HOST})).status_code == 409


async def test_daily_job_follows_the_address(admin_login, app, settings, storage, console_session, monkeypatch):
    c = await admin_login("lesmetis")
    await _claim(c)
    for expected in (True, False):
        async def answer(domain_id, *, verify=False, expected=expected):
            return expected
        monkeypatch.setattr(app.state.domains, "active", answer)
        await run_daily(clock.now(), settings=settings, mailer=app.state.mailer, storage=storage, domains=app.state.domains)
        async with console_session() as s:
            assert (await s.execute(select(Tenant.custom_domain_ok).where(Tenant.id == c.tenant.id))).scalar_one() is expected


async def test_cloudflare_calls(monkeypatch):
    calls, ssl = [], ["validation_timed_out"]

    async def request(self, method, url, json=None, headers=None):
        calls.append((method, url.rsplit("/custom_hostnames", 1)[1], json))
        body = {"result": {"id": "h1", "status": "active", "ssl": {"status": ssl[0]}}}
        return httpx.Response(200, json=body, request=httpx.Request(method, url))

    monkeypatch.setattr(httpx.AsyncClient, "request", request)
    d, cert = CloudflareDomains("jeton", "zone"), {"ssl": {"method": "http", "type": "dv"}}
    assert await d.create(HOST) == "h1"
    assert await d.active("h1", verify=True) is False  # the certificate counts too; checks are started again
    ssl[0] = "active"
    assert await d.active("h1") is True
    await d.delete("h1")
    assert calls == [("POST", "", {"hostname": HOST, **cert}), ("GET", "/h1", None), ("PATCH", "/h1", cert),
                     ("GET", "/h1", None), ("DELETE", "/h1", None)]
