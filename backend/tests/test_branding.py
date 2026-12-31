import io

import asyncpg
import httpx
import pytest
from PIL import Image

from tests.conftest import TEST_DB, _pg_dsn

PNG_SIG = bytes.fromhex("89504e470d0a1a0a")
SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><circle cx="5" cy="5" r="4"/></svg>'


def png(size=(512, 512)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, "#0F6B4F").save(buf, "PNG")
    return buf.getvalue()


def svg_file(data: bytes):
    return {"file": ("l.svg", data, "image/svg+xml")}


async def test_update_color_and_name(admin_login, client):
    c = await admin_login("lesmetis")
    r = await c.patch("/api/branding", json={"color": "#0f6b4f", "app_name": " Les Métis Sign ", "mono": "LM"})
    assert r.status_code == 200
    t = (await c.get("/api/tenant")).json()
    assert (t["color"], t["app_name"], t["mono"]) == ("#0F6B4F", "Les Métis Sign", "LM")


async def test_light_color_rejected(admin_login):
    r = await (await admin_login("lesmetis")).patch("/api/branding", json={"color": "#F5C518"})
    assert r.status_code == 422 and r.json()["detail"] == "Couleur trop claire pour du texte blanc"


@pytest.mark.parametrize("body", [{}, {"color": "red"}, {"color": "#12345"}, {"mono": "lm"}, {"mono": "ABCD"},
                                  {"mono": "ABC\n"}, {"color": "#0F6B4F\n"},
                                  {"mono": ""}, {"app_name": "A"}, {"app_name": "x" * 61}, {"app_name": "  "}])
async def test_invalid_brand_rejected(admin_login, body):
    assert (await (await admin_login("lesmetis")).patch("/api/branding", json=body)).status_code == 422


async def test_member_cannot_change_brand(member_login):
    assert (await (await member_login("lesmetis")).patch("/api/branding", json={"mono": "LM"})).status_code == 403


async def test_member_cannot_upload_logo(member_login):
    r = await (await member_login("lesmetis")).post("/api/branding/logo", files=svg_file(SVG))
    assert r.status_code == 403


@pytest.mark.parametrize("svg", [
    b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
    b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"/>',
    b'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"><a xlink:href="javascript:alert(1)"/></svg>',
    b'<svg xmlns="http://www.w3.org/2000/svg"><image href="https://evil.example/x.png"/></svg>',
    b'<svg xmlns="http://www.w3.org/2000/svg"><foreignObject/></svg>',
    b'<svg xmlns="http://www.w3.org/2000/svg" style="fill:url(https://evil.example/x)"/>',
    b'<!DOCTYPE svg [<!ENTITY a "aaaa">]><svg xmlns="http://www.w3.org/2000/svg">&a;</svg>',
    b'<svg xmlns="http://www.w3.org/2000/svg"><set attributeName="href" to="x"/></svg>',
    b'<html xmlns="http://www.w3.org/1999/xhtml"><svg/></html>',
])
async def test_unsafe_svg_rejected(admin_login, svg):
    r = await (await admin_login("lesmetis")).post("/api/branding/logo", files=svg_file(svg))
    assert r.status_code == 422, svg


async def test_svg_with_script_rejected_message(admin_login):
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    r = await (await admin_login("lesmetis")).post("/api/branding/logo", files=svg_file(svg))
    assert r.json()["detail"] == "Logo refusé : fichier SVG non sûr."


async def test_small_png_and_oversize_rejected(admin_login):
    c = await admin_login("lesmetis")
    assert (await c.post("/api/branding/logo", files={"file": ("l.png", png((100, 100)), "image/png")})).status_code == 422
    assert (await c.post("/api/branding/logo", files={"file": ("l.png", png((4097, 512)), "image/png")})).status_code == 422
    assert (await c.post("/api/branding/logo", files={"file": ("l.png", b"x" * 1_000_001, "image/png")})).status_code == 413
    assert (await c.post("/api/branding/logo", files={"file": ("l.png", b"GIF89a....", "image/png")})).status_code == 422


async def test_valid_png_served_publicly(admin_login, public_client, storage):
    c = await admin_login("lesmetis")
    r = await c.post("/api/branding/logo", files={"file": ("l.png", png(), "image/png")})
    assert r.status_code == 200, r.text
    assert r.json()["logo_key"].startswith(f"{c.tenant.id}/branding/logo-") and r.json()["logo_key"].endswith(".png")
    url = (await c.get("/api/tenant")).json()["logo_url"]
    assert url.startswith("/api/branding/logo?v=")
    r = await (await public_client("lesmetis")).get(url)
    assert r.status_code == 200 and r.content == png()
    assert r.headers["content-type"] == "image/png"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["content-security-policy"] == "default-src 'none'; style-src 'unsafe-inline'; sandbox"
    assert r.headers["cache-control"] == "max-age=300"


async def test_valid_svg_accepted_and_type_from_content(admin_login, public_client, storage):
    c = await admin_login("lesmetis")
    r = await c.post("/api/branding/logo", files={"file": ("l.png", SVG, "image/png")})  # lying content type
    assert r.status_code == 200 and r.json()["logo_key"].endswith(".svg")
    r = await (await public_client("lesmetis")).get("/api/branding/logo")
    assert r.headers["content-type"] == "image/svg+xml"


async def test_no_logo_404(tenant_client):
    assert (await (await tenant_client("lesmetis")).get("/api/branding/logo")).status_code == 404


async def test_signing_page_exposes_logo_url_after_upload(sent_doc, app, make_user, console_session, storage):
    from sqlalchemy import select

    from app.models import Tenant

    token, _ = await sent_doc()  # creates tenant lesmetis
    async with console_session() as s:
        tenant = (await s.execute(select(Tenant).where(Tenant.slug == "lesmetis"))).scalar_one()
    await make_user(tenant, "chef@lesmetis.ci", "motdepasse-test", role="admin")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://lesmetis.soonsign.com") as c:
        assert (await c.get(f"/api/sign/{token}")).json()["tenant"]["logo_url"] is None
        assert (await c.post("/api/auth/login", json={"email": "chef@lesmetis.ci", "password": "motdepasse-test"})
                ).status_code == 204
        assert (await c.post("/api/branding/logo", files=svg_file(SVG))).status_code == 200
        url = (await c.get(f"/api/sign/{token}")).json()["tenant"]["logo_url"]
        assert url.startswith("/api/branding/logo?v=")
        assert (await c.get(url)).status_code == 200


async def test_forged_huge_png_rejected(admin_login):
    import struct
    import zlib

    ihdr = struct.pack(">IIBBBBB", 60000, 60000, 8, 2, 0, 0, 0)
    data = PNG_SIG + struct.pack(">I", 13) + b"IHDR" + ihdr + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr))
    r = await (await admin_login("lesmetis")).post("/api/branding/logo", files={"file": ("l.png", data, "image/png")})
    assert r.status_code == 422


async def test_app_role_cannot_update_another_tenant(admin_login, make_tenant, settings):
    await admin_login("lesmetis")
    await make_tenant("autre")
    conn = await asyncpg.connect(_pg_dsn(settings.database_url, TEST_DB))
    try:
        async with conn.transaction():
            mine = await conn.fetchval("SELECT id FROM tenants WHERE slug = 'lesmetis'")
            await conn.execute("SELECT set_config('app.tenant_id', $1, true)", str(mine))
            assert await conn.execute("UPDATE tenants SET color = '#000000' WHERE slug = 'autre'") == "UPDATE 0"
            assert await conn.execute("UPDATE tenants SET color = '#000000' WHERE slug = 'lesmetis'") == "UPDATE 1"
    finally:
        await conn.close()


async def test_app_role_cannot_update_protected_columns(admin_login, settings):
    c = await admin_login("lesmetis")
    conn = await asyncpg.connect(_pg_dsn(settings.database_url, TEST_DB))
    try:
        for col, val in (("retention_years", "1"), ("slug", "'x'"), ("plan", "'enterprise'")):
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await conn.execute(f"UPDATE tenants SET {col} = {val}")
        await conn.execute("UPDATE tenants SET mono = mono")  # branding columns stay allowed
    finally:
        await conn.close()
