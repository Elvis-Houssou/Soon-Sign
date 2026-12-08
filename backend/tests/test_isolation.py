import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.models import Document, Folder, Signer


async def test_rls_hides_other_tenant_documents(make_tenant, make_document, app_session):
    a, b = await make_tenant("lesmetis"), await make_tenant("kone")
    await make_document(a, title="Contrat A")
    async with app_session(b.id) as s:
        assert (await s.execute(select(Document))).scalars().all() == []
    async with app_session(a.id) as s:
        assert [d.title for d in (await s.execute(select(Document))).scalars()] == ["Contrat A"]


async def test_no_tenant_set_sees_nothing(make_tenant, make_document, app_session):
    await make_document(await make_tenant("lesmetis"))
    async with app_session(None) as s:
        assert (await s.execute(select(Document))).scalars().all() == []


async def test_cannot_insert_for_other_tenant(make_tenant, app_session):
    a, b = await make_tenant("lesmetis"), await make_tenant("kone")
    async with app_session(a.id) as s:
        s.add(Folder(tenant_id=b.id, name="Intrus"))
        with pytest.raises(DBAPIError):
            await s.flush()


async def test_versions_and_events_are_immutable(make_tenant, make_document, app_session):
    t = await make_tenant("lesmetis"); d = await make_document(t, with_version=True)
    async with app_session(t.id) as s:
        with pytest.raises(DBAPIError):
            await s.execute(text("UPDATE document_versions SET sha256 = repeat('0',64)"))
    async with app_session(t.id) as s:
        with pytest.raises(DBAPIError):
            await s.execute(text("DELETE FROM events"))


async def test_app_role_cannot_read_platform_admins(app_session):
    async with app_session(None) as s:
        with pytest.raises(DBAPIError):
            await s.execute(text("SELECT 1 FROM platform_admins"))


async def test_app_role_does_not_bypass_rls(app_session):
    async with app_session(None) as s:
        row = (await s.execute(text(
            "SELECT rolbypassrls FROM pg_roles WHERE rolname = current_user"))).one()
    assert row == (False,)


async def test_own_tenant_insert_and_no_setting_leak(make_tenant, app_session):
    t = await make_tenant("lesmetis")
    async with app_session(t.id) as s:
        s.add(Folder(tenant_id=t.id, name="Contrats"))
    async with app_session(None) as s:  # same pooled connection, transaction-local setting gone
        assert (await s.execute(select(Folder))).scalars().all() == []
    async with app_session(t.id) as s:
        assert [f.name for f in (await s.execute(select(Folder))).scalars()] == ["Contrats"]


async def test_cannot_reference_other_tenant_rows(make_tenant, make_document, app_session):
    a, b = await make_tenant("lesmetis"), await make_tenant("kone")
    doc_b = await make_document(b)
    async with app_session(a.id) as s:
        s.add(Signer(tenant_id=a.id, document_id=doc_b.id, position=1, full_name="Intrus",
                     email="intrus@exemple.ci", token_hash="t-intrus"))
        with pytest.raises(DBAPIError):
            await s.flush()
