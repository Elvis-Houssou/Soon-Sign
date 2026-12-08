import pytest

from app.config import Settings
from app.main import create_app
from app.mailer import render


async def test_login_sets_cookie_and_me(tenant_client, make_user):
    c = await tenant_client("lesmetis"); await make_user(c.tenant, "aicha@lesmetis.ci", "motdepasse-123")
    r = await c.post("/api/auth/login", json={"email": "aicha@lesmetis.ci", "password": "motdepasse-123"})
    assert r.status_code == 204 and "ss_session" in r.cookies
    assert (await c.get("/api/auth/me")).json()["email"] == "aicha@lesmetis.ci"


async def test_cookie_attributes(tenant_client, make_user):
    c = await tenant_client("lesmetis"); await make_user(c.tenant, "a@x.ci", "motdepasse-123")
    r = await c.post("/api/auth/login", json={"email": "a@x.ci", "password": "motdepasse-123"})
    cookie = r.headers["set-cookie"].lower()
    for attr in ("httponly", "secure", "samesite=lax", "path=/"):
        assert attr in cookie


async def test_wrong_password(tenant_client, make_user):
    c = await tenant_client("lesmetis"); await make_user(c.tenant, "a@x.ci", "motdepasse-123")
    r = await c.post("/api/auth/login", json={"email": "a@x.ci", "password": "faux"})
    assert r.status_code == 401 and r.json()["detail"] == "Email ou mot de passe incorrect"


async def test_unknown_email_same_answer(tenant_client):
    c = await tenant_client("lesmetis")
    r = await c.post("/api/auth/login", json={"email": "personne@x.ci", "password": "motdepasse-123"})
    assert r.status_code == 401 and r.json()["detail"] == "Email ou mot de passe incorrect"


async def test_me_requires_session(tenant_client):
    c = await tenant_client("lesmetis")
    assert (await c.get("/api/auth/me")).status_code == 401


async def test_session_from_other_tenant_rejected(tenant_client, make_user):  # Review Focus 5
    a = await tenant_client("lesmetis"); b = await tenant_client("kone")
    await make_user(a.tenant, "a@x.ci", "motdepasse-123")
    await a.post("/api/auth/login", json={"email": "a@x.ci", "password": "motdepasse-123"})
    r = await b.get("/api/auth/me", cookies={"ss_session": a.cookies["ss_session"]})
    assert r.status_code == 401


async def test_session_expires(tenant_client, make_user, frozen_time):
    c = await tenant_client("lesmetis"); await make_user(c.tenant, "a@x.ci", "motdepasse-123")
    await c.post("/api/auth/login", json={"email": "a@x.ci", "password": "motdepasse-123"})
    frozen_time.tick(hours=11)
    assert (await c.get("/api/auth/me")).status_code == 200
    frozen_time.tick(hours=2)
    assert (await c.get("/api/auth/me")).status_code == 401


async def test_logout(member_login):
    c = await member_login("lesmetis")
    assert (await c.post("/api/auth/logout")).status_code == 204
    assert (await c.get("/api/auth/me")).status_code == 401


async def test_invite_then_set_password(tenant_client, admin_login, outbox):
    c = await admin_login("lesmetis")
    await c.post("/api/team/invite", json={"email": "koffi@x.ci", "full_name": "Koffi Yao", "role": "member"})
    token = outbox[-1].link_token
    assert (await c.post("/api/auth/set-password", json={"token": token, "password": "un-bon-mdp-1"})).status_code == 204
    assert (await c.post("/api/auth/set-password", json={"token": token, "password": "un-bon-mdp-1"})).status_code == 400


async def test_invite_email_and_login(admin_login, outbox):
    c = await admin_login("lesmetis")
    r = await c.post("/api/team/invite", json={"email": "koffi@x.ci", "full_name": "Koffi Yao", "role": "member"})
    assert r.status_code == 201
    msg = outbox[-1]
    assert msg.to == "koffi@x.ci" and f"https://lesmetis.soonsign.ci/invitation/{msg.link_token}" in msg.html
    await c.post("/api/auth/set-password", json={"token": msg.link_token, "password": "un-bon-mdp-1"})
    r = await c.post("/api/auth/login", json={"email": "koffi@x.ci", "password": "un-bon-mdp-1"})
    assert r.status_code == 204
    assert (await c.get("/api/auth/me")).json()["full_name"] == "Koffi Yao"


async def test_invite_expires_after_7_days(admin_login, outbox, frozen_time):
    c = await admin_login("lesmetis")
    await c.post("/api/team/invite", json={"email": "koffi@x.ci", "full_name": "Koffi Yao", "role": "member"})
    frozen_time.tick(days=7, seconds=1)
    r = await c.post("/api/auth/set-password", json={"token": outbox[-1].link_token, "password": "un-bon-mdp-1"})
    assert r.status_code == 400 and r.json()["detail"] == "Lien expiré"


async def test_invite_duplicate_email(admin_login):
    c = await admin_login("lesmetis")
    body = {"email": "koffi@x.ci", "full_name": "Koffi Yao", "role": "member"}
    await c.post("/api/team/invite", json=body)
    assert (await c.post("/api/team/invite", json=body)).status_code == 409


async def test_short_password_rejected(admin_login, outbox):
    c = await admin_login("lesmetis")
    await c.post("/api/team/invite", json={"email": "koffi@x.ci", "full_name": "Koffi Yao", "role": "member"})
    r = await c.post("/api/auth/set-password", json={"token": outbox[-1].link_token, "password": "court"})
    assert r.status_code == 400


async def test_team_routes_require_admin(member_login):
    c = await member_login("lesmetis")
    assert (await c.get("/api/team")).status_code == 403
    r = await c.post("/api/team/invite", json={"email": "k@x.ci", "full_name": "K", "role": "member"})
    assert r.status_code == 403


async def test_team_list_and_delete(admin_login, make_user):
    c = await admin_login("lesmetis")
    other = await make_user(c.tenant, "b@x.ci", "motdepasse-123", full_name="Bintou")
    await c.post("/api/team/invite", json={"email": "koffi@x.ci", "full_name": "Koffi Yao", "role": "admin"})
    team = {m["email"]: m for m in (await c.get("/api/team")).json()}
    assert team["koffi@x.ci"]["invited"] is True and team["koffi@x.ci"]["role"] == "admin"
    assert team["b@x.ci"] == {"id": str(other.id), "email": "b@x.ci", "full_name": "Bintou",
                              "role": "member", "invited": False}
    assert (await c.delete(f"/api/team/{other.id}")).status_code == 204
    assert "b@x.ci" not in {m["email"] for m in (await c.get("/api/team")).json()}


async def test_cannot_delete_self(admin_login):
    c = await admin_login("lesmetis")
    me = (await c.get("/api/auth/me")).json()
    assert (await c.delete(f"/api/team/{me['id']}")).status_code == 409


async def test_forgot_password(tenant_client, make_user, outbox, frozen_time):
    c = await tenant_client("lesmetis"); await make_user(c.tenant, "a@x.ci", "motdepasse-123")
    assert (await c.post("/api/auth/forgot", json={"email": "inconnu@x.ci"})).status_code == 204
    assert outbox == []
    assert (await c.post("/api/auth/forgot", json={"email": "a@x.ci"})).status_code == 204
    msg = outbox[-1]
    assert f"https://lesmetis.soonsign.ci/reinitialiser/{msg.link_token}" in msg.html
    r = await c.post("/api/auth/set-password", json={"token": msg.link_token, "password": "nouveau-mdp-1"})
    assert r.status_code == 204
    r = await c.post("/api/auth/login", json={"email": "a@x.ci", "password": "nouveau-mdp-1"})
    assert r.status_code == 204


async def test_reset_link_expires_after_1_hour(tenant_client, make_user, outbox, frozen_time):
    c = await tenant_client("lesmetis"); await make_user(c.tenant, "a@x.ci", "motdepasse-123")
    await c.post("/api/auth/forgot", json={"email": "a@x.ci"})
    frozen_time.tick(hours=1, seconds=1)
    r = await c.post("/api/auth/set-password", json={"token": outbox[-1].link_token, "password": "nouveau-mdp-1"})
    assert r.status_code == 400 and r.json()["detail"] == "Lien expiré"


async def test_token_from_other_tenant_rejected(tenant_client, make_user, outbox):
    a = await tenant_client("lesmetis"); b = await tenant_client("kone")
    await make_user(a.tenant, "a@x.ci", "motdepasse-123")
    await a.post("/api/auth/forgot", json={"email": "a@x.ci"})
    r = await b.post("/api/auth/set-password", json={"token": outbox[-1].link_token, "password": "nouveau-mdp-1"})
    assert r.status_code == 400


async def test_mail_branding(make_tenant):
    t = await make_tenant("lesmetis", app_name="Les Métis Sign", color="#0F6B4F")
    html = render("invitation", tenant=t, full_name="Koffi <Yao>", link="https://x/invitation/abc")
    assert "#0F6B4F" in html and "Les Métis Sign" in html and "avec Soon Sign" in html
    assert "Koffi &lt;Yao&gt;" in html
    ent = await make_tenant("kone", plan="enterprise")
    assert "avec Soon Sign" not in render("invitation", tenant=ent, full_name="K", link="https://x")


def test_default_secret_refused_in_prod():
    with pytest.raises(RuntimeError):
        create_app(Settings(_env_file=None, env="prod"))
    create_app(Settings(_env_file=None, env="test"))
    create_app(Settings(_env_file=None, env="prod", jwt_secret="un-vrai-secret"))
