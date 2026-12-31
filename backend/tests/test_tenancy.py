import pytest


async def test_branding_from_subdomain(client, make_tenant):
    await make_tenant("lesmetis", app_name="Les Métis Sign", color="#0F6B4F")
    r = await client.get("/api/tenant", headers={"Host": "lesmetis.soonsign.com"})
    assert r.json() == {"name": "Lesmetis", "app_name": "Les Métis Sign", "color": "#0F6B4F",
                        "mono": "LE", "logo_url": None, "slug": "lesmetis"}


async def test_localhost_subdomain_in_dev(client, make_tenant):
    await make_tenant("lesmetis")
    r = await client.get("/api/tenant", headers={"Host": "lesmetis.localhost:3000"})
    assert r.status_code == 200


async def test_host_is_case_insensitive(client, make_tenant):
    await make_tenant("lesmetis")
    r = await client.get("/api/tenant", headers={"Host": "LesMetis.SoonSign.com:443"})
    assert r.status_code == 200


async def test_unknown_subdomain(client, database):
    r = await client.get("/api/tenant", headers={"Host": "inconnu.soonsign.com"})
    assert r.status_code == 404 and r.json()["detail"] == "Espace introuvable"


@pytest.mark.parametrize("host", ["soonsign.com", "a.b.soonsign.com", "127.0.0.1:8000", "lesmetis.example.com", "localhost"])
async def test_non_tenant_hosts(client, make_tenant, host):
    await make_tenant("lesmetis")
    r = await client.get("/api/tenant", headers={"Host": host})
    assert r.status_code == 404 and r.json()["detail"] == "Espace introuvable"


async def test_suspended_tenant(client, make_tenant):
    await make_tenant("tbl", status="suspended")
    r = await client.get("/api/tenant", headers={"Host": "tbl.soonsign.com"})
    assert r.status_code == 403 and r.json()["detail"] == "Ce compte est suspendu. Contactez Soon."
