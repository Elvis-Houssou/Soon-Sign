from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import select

from app.console_admin import create_admin
from app.models import PlatformAdmin, Tenant, User
from app.security import hash_password

BODY = {"name": "Assur'Lagune", "slug": "assur-lagune", "color": "#0E7490", "plan": "business",
        "admin_email": "dg@assur.ci", "admin_name": "Mariam Traoré", "trial": True}


async def test_create_tenant_invites_admin(console_client, outbox, console_session, frozen_time):
    r = await console_client.post("/api/console/tenants", json=BODY)
    assert r.status_code == 201 and r.json()["app_name"] == "Assur'Lagune Sign"
    assert outbox[-1].to == "dg@assur.ci" and "assur-lagune.soonsign.com/invitation/" in outbox[-1].html
    async with console_session() as s:
        t = (await s.execute(select(Tenant).where(Tenant.slug == "assur-lagune"))).scalar_one()
        admin = (await s.execute(select(User).where(User.tenant_id == t.id))).scalar_one()
    assert (t.mono, t.status, t.color, t.plan) == ("AL", "trial", "#0E7490", "business")
    assert t.trial_ends_at == datetime(2027, 1, 7, 12, 0, tzinfo=UTC)
    assert (admin.email, admin.full_name, admin.role) == ("dg@assur.ci", "Mariam Traoré", "admin")


async def test_invited_admin_can_set_password_and_login(console_client, outbox, app):
    await console_client.post("/api/console/tenants", json=BODY)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://assur-lagune.soonsign.com") as c:
        r = await c.post("/api/auth/set-password", json={"token": outbox[-1].link_token, "password": "motdepasse-dg"})
        assert r.status_code == 204, r.text
        r = await c.post("/api/auth/login", json={"email": "dg@assur.ci", "password": "motdepasse-dg"})
        assert r.status_code == 204


async def test_create_without_trial_and_custom_app_name(console_client, console_session):
    r = await console_client.post("/api/console/tenants", json={
        **BODY, "trial": False, "app_name": "Lagune Signature", "name": "Les Métis de la Lagune", "slug": "lesmetis"})
    assert r.status_code == 201, r.text
    assert r.json()["app_name"] == "Lagune Signature"
    async with console_session() as s:
        t = (await s.execute(select(Tenant).where(Tenant.slug == "lesmetis"))).scalar_one()
    assert (t.status, t.trial_ends_at, t.mono) == ("active", None, "LM")


async def test_mono_fallback(console_client):
    r = await console_client.post("/api/console/tenants", json={**BODY, "name": "BT", "slug": "bt-ci"})
    assert r.json()["mono"] == "B"


@pytest.mark.parametrize("slug", ["api", "Les Metis", "a", "-x", "console", "www", "x--y", "ab", "a" * 31, "fin-", "lesmetis\n"])
async def test_bad_slugs(console_client, slug, outbox):
    r = await console_client.post("/api/console/tenants", json={**BODY, "slug": slug})
    assert r.status_code == 422 and outbox == []


async def test_duplicate_slug(console_client, make_tenant):
    await make_tenant("assur-lagune")
    r = await console_client.post("/api/console/tenants", json=BODY)
    assert r.status_code == 409 and r.json()["detail"] == "Cette adresse est déjà prise"


@pytest.mark.parametrize("field,value", [("color", "#FFEE00"), ("color", "bleu"), ("plan", "gold"),
                                         ("admin_email", "dg@assur.ci\nbcc@x.ci"), ("admin_email", "dg@assur"),
                                         ("admin_email", "dg assur@x.ci"), ("admin_name", "x" * 201),
                                         ("name", "x" * 201), ("app_name", "x" * 201)])
async def test_bad_color_or_plan(console_client, field, value, outbox, console_session):
    r = await console_client.post("/api/console/tenants", json={**BODY, field: value})
    assert r.status_code == 422 and outbox == []
    async with console_session() as s:
        assert (await s.execute(select(Tenant))).first() is None


async def test_resend_invite_and_fix_admin_email(console_client, outbox, app, console_session):
    tid = (await console_client.post("/api/console/tenants", json=BODY)).json()["id"]
    first = outbox[-1].link_token
    r = await console_client.post(f"/api/console/tenants/{tid}/resend-invite", json={})
    assert r.status_code == 200 and r.json()["email"] == "dg@assur.ci" and outbox[-1].to == "dg@assur.ci"
    assert outbox[-1].link_token != first
    r = await console_client.post(f"/api/console/tenants/{tid}/resend-invite", json={"email": "bad\n@x"})
    assert r.status_code == 422
    r = await console_client.post(f"/api/console/tenants/{tid}/resend-invite", json={"email": " DG@Assur-Lagune.ci "})
    assert r.status_code == 200 and outbox[-1].to == "dg@assur-lagune.ci"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://assur-lagune.soonsign.com") as c:
        r = await c.post("/api/auth/set-password", json={"token": first, "password": "motdepasse-dg"})
        assert r.status_code == 400  # the previous link no longer works
        r = await c.post("/api/auth/set-password", json={"token": outbox[-1].link_token, "password": "motdepasse-dg"})
        assert r.status_code == 204
        r = await c.post("/api/auth/login", json={"email": "dg@assur-lagune.ci", "password": "motdepasse-dg"})
        assert r.status_code == 204
    r = await console_client.post(f"/api/console/tenants/{tid}/resend-invite", json={})
    assert r.status_code == 409  # already activated: nothing to resend
    r = await console_client.post("/api/console/tenants/00000000-0000-0000-0000-000000000000/resend-invite", json={})
    assert r.status_code == 404


async def test_list_tenants(console_client, admin_login, make_user, sent_doc, frozen_time):
    await sent_doc()  # lesmetis: 1 member, 1 sent this month
    c = await admin_login("tbl")
    await make_user(c.tenant, "x@tbl.ci", None)
    r = await console_client.get("/api/console/tenants")
    assert r.status_code == 200
    rows = {t["slug"]: t for t in r.json()}
    assert rows["lesmetis"]["users"] == 1 and rows["lesmetis"]["sent_this_month"] == 1
    assert rows["tbl"]["users"] == 2 and rows["tbl"]["sent_this_month"] == 0
    assert rows["tbl"]["billing"] == "late" and rows["tbl"]["price"] == 75_000 and rows["tbl"]["paid_until"] is None
    assert rows["tbl"]["contact_email"] == "admin@tbl.ci" and not rows["tbl"]["never_activated"]
    assert rows["lesmetis"]["last_activity"]
    frozen_time.tick(days=30)  # 7 January 2027: the December send no longer counts
    await console_client.post("/api/console/login", json={"email": "ops@soon.ci", "password": "console-mot-de-passe"})
    rows = {t["slug"]: t for t in (await console_client.get("/api/console/tenants")).json()}
    assert rows["lesmetis"]["sent_this_month"] == 0


async def test_patch_tenant(console_client, make_tenant):
    t = await make_tenant("tbl", status="trial")
    r = await console_client.patch(f"/api/console/tenants/{t.id}",
                                   json={"status": "active", "plan": "enterprise", "retention_years": 15})
    assert r.status_code == 200, r.text
    assert (r.json()["status"], r.json()["plan"], r.json()["retention_years"]) == ("active", "enterprise", 15)


@pytest.mark.parametrize("body", [{"status": "deleted"}, {"plan": "gold"}, {"retention_years": 9},
                                  {"retention_years": 51}, {}])
async def test_patch_rejects(console_client, make_tenant, body):
    t = await make_tenant("tbl")
    assert (await console_client.patch(f"/api/console/tenants/{t.id}", json=body)).status_code == 422


async def test_patch_unknown(console_client):
    r = await console_client.patch("/api/console/tenants/00000000-0000-0000-0000-000000000000", json={"plan": "starter"})
    assert r.status_code == 404


async def test_suspended_tenant_blocked_everywhere(console_client, sent_doc, public_client):
    token, _ = await sent_doc()
    tid = (await console_client.get("/api/console/tenants")).json()[0]["id"]
    assert (await console_client.patch(f"/api/console/tenants/{tid}", json={"status": "suspended"})).status_code == 200
    r = await (await public_client("lesmetis")).get(f"/api/sign/{token}")
    assert r.status_code == 403 and r.json()["detail"] == "Ce compte est suspendu. Contactez Soon."


async def test_console_routes_not_on_tenant_host(tenant_client):
    c = await tenant_client("lesmetis")
    assert (await c.get("/api/console/tenants")).status_code == 404
    assert (await c.post("/api/console/login", json={"email": "a", "password": "b"})).status_code == 404


async def test_console_on_localhost_in_dev(client, console_session):
    r = await client.get("/api/console/tenants", headers={"Host": "console.localhost:8000"})
    assert r.status_code == 401


async def test_console_slug_is_never_a_tenant(client, make_tenant):
    await make_tenant("console")
    r = await client.get("/api/tenant", headers={"Host": "console.soonsign.com"})
    assert r.status_code == 404


async def test_console_requires_login(console_host_client):
    assert (await console_host_client.get("/api/console/tenants")).status_code == 401
    assert (await console_host_client.post("/api/console/tenants", json=BODY)).status_code == 401


async def test_tenant_admin_cookie_not_valid_on_console(admin_login, console_host_client):
    c = await admin_login("lesmetis")
    console_host_client.cookies.set("ss_console", c.cookies["ss_session"], domain="console.soonsign.com")
    assert (await console_host_client.get("/api/console/tenants")).status_code == 401


async def test_console_cookie_not_valid_on_tenant(console_client, tenant_client):
    c = await tenant_client("lesmetis")
    c.cookies.set("ss_session", console_client.cookies["ss_console"], domain="lesmetis.soonsign.com")
    assert (await c.get("/api/auth/me")).status_code == 401


async def test_login_cookie_flags(console_host_client, console_session):
    async with console_session() as s:
        s.add(PlatformAdmin(email="ops@soon.ci", password_hash=hash_password("pw-console-12")))
    r = await console_host_client.post("/api/console/login", json={"email": "OPS@soon.ci ", "password": "pw-console-12"})
    assert r.status_code == 204
    cookie = r.headers["set-cookie"].lower()
    assert all(f in cookie for f in ("ss_console=", "httponly", "secure", "samesite=strict", "path=/api/console"))


async def test_login_wrong_password_and_unknown_email_same_answer(console_client):
    console_client.cookies.clear()
    a = await console_client.post("/api/console/login", json={"email": "ops@soon.ci", "password": "faux"})
    b = await console_client.post("/api/console/login", json={"email": "inconnu@soon.ci", "password": "faux"})
    assert a.status_code == b.status_code == 401 and a.json() == b.json()


async def test_logout(console_client):
    r = await console_client.post("/api/console/logout")
    assert r.status_code == 204
    assert (await console_client.get("/api/console/tenants")).status_code == 401


async def test_console_session_expires(frozen_time, console_client):
    frozen_time.tick(hours=13)
    assert (await console_client.get("/api/console/tenants")).status_code == 401


async def test_create_admin_script(console_session):
    async with console_session() as s:
        admin = await create_admin(s, " Ops@Soon.ci ", "mot-de-passe-long")
    assert admin.email == "ops@soon.ci"
    with pytest.raises(ValueError, match="déjà"):
        async with console_session() as s:
            await create_admin(s, "ops@soon.ci", "mot-de-passe-long")
    with pytest.raises(ValueError, match="12"):
        async with console_session() as s:
            await create_admin(s, "autre@soon.ci", "court")
