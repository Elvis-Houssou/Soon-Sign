import asyncio
import hashlib
import itertools
import os
import uuid
from collections import namedtuple
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

import asyncpg
import httpx
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select
from sqlalchemy.engine import make_url

from app import clock, db
from app.config import Settings
from app.main import create_app
from app.models import Document, DocumentVersion, Tenant, User
from app.security import hash_password
from scripts.make_dev_seal import make_p12
from tests.test_send import send_body

TEST_DB = os.environ.get("SS_TEST_DB", "soonsign_test")  # one database per process to run files in parallel


def _pg_dsn(url: str, database: str) -> str:
    return make_url(url).set(drivername="postgresql", database=database).render_as_string(hide_password=False)


DevSeal = namedtuple("DevSeal", "p12 password cert path")


@pytest.fixture(scope="session")
def dev_seal(tmp_path_factory) -> DevSeal:
    from cryptography.hazmat.primitives.serialization import pkcs12

    password = "mot-de-passe-test"
    p12 = make_p12(password)
    path = tmp_path_factory.mktemp("seal") / "dev-seal.p12"
    path.write_bytes(p12)
    return DevSeal(p12, password, pkcs12.load_key_and_certificates(p12, password.encode())[1], path)


@pytest.fixture(scope="session")
def prod_seal(tmp_path_factory) -> DevSeal:
    """A seal issued by a (test) CA, as production uses: not self-signed, not the dev CN."""
    from datetime import UTC, datetime, timedelta

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives.serialization import BestAvailableEncryption, pkcs12
    from cryptography.x509.oid import NameOID

    def name(cn):
        return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])

    now = datetime.now(UTC)
    ca_key, key = (rsa.generate_private_key(public_exponent=65537, key_size=2048) for _ in range(2))
    cert = (x509.CertificateBuilder().subject_name(name("Soon Sign Seal")).issuer_name(name("Test CA"))
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now).not_valid_after(now + timedelta(days=30)).sign(ca_key, hashes.SHA256()))
    password = "mot-de-passe-prod"
    p12 = pkcs12.serialize_key_and_certificates(b"seal", key, cert, None, BestAvailableEncryption(password.encode()))
    path = tmp_path_factory.mktemp("prod-seal") / "seal.p12"
    path.write_bytes(p12)
    return DevSeal(p12, password, cert, path)


@pytest.fixture(scope="session")
def settings(dev_seal) -> Settings:
    base = Settings(_env_file=None)
    urls = ("database_url", "console_database_url", "migrations_database_url")
    return base.model_copy(update={
        **{k: make_url(getattr(base, k)).set(database=TEST_DB).render_as_string(hide_password=False) for k in urls},
        "seal_p12_path": dev_seal.path, "seal_p12_password": dev_seal.password,
    })


@pytest.fixture(scope="session")
def migrated(settings):
    async def create_db():
        conn = await asyncpg.connect(_pg_dsn(settings.migrations_database_url, "postgres"))
        try:
            if not await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", TEST_DB):
                await conn.execute(f'CREATE DATABASE "{TEST_DB}"')
        finally:
            await conn.close()

    asyncio.run(create_db())
    cfg = Config(Path(__file__).parents[1] / "alembic.ini")
    cfg.attributes["url"] = settings.migrations_database_url
    command.upgrade(cfg, "head")


@pytest.fixture
async def database(settings, migrated):
    conn = await asyncpg.connect(_pg_dsn(settings.migrations_database_url, TEST_DB))
    try:
        await conn.execute("TRUNCATE tenants, platform_admins, ref_counter CASCADE")
    finally:
        await conn.close()
    db.configure(settings)
    yield
    await db.dispose()


@pytest.fixture
def app_session(database):
    """app_session(tenant_id | None): session on the RLS-bound app role, as the API uses it."""
    return asynccontextmanager(db.get_session)


@pytest.fixture
def console_session(database):
    return asynccontextmanager(db.console_session)


@pytest.fixture
def make_tenant(console_session):
    async def make(slug: str, **overrides) -> Tenant:
        tenant = Tenant(**{
            "slug": slug, "name": slug.capitalize(), "app_name": "Soon Sign", "color": "#6E3FA3",
            "mono": slug[:2].upper(), "plan": "business", "status": "active", **overrides,
        })
        async with console_session() as s:
            s.add(tenant)
        return tenant

    return make


_refs = itertools.count(1)


@pytest.fixture
def make_document(console_session):
    async def make(tenant: Tenant, title: str = "Contrat", with_version: bool = False) -> Document:
        async with console_session() as s:
            creator = User(tenant_id=tenant.id, email=f"auteur-{uuid.uuid4().hex[:8]}@exemple.ci",
                           full_name="Auteur Test", role="admin")
            s.add(creator)
            await s.flush()
            doc = Document(tenant_id=tenant.id, ref=f"SS-2026-{next(_refs):05d}", title=title, created_by=creator.id)
            s.add(doc)
            await s.flush()
            if with_version:
                s.add(DocumentVersion(tenant_id=tenant.id, document_id=doc.id, seq=1, kind="original",
                                      storage_key=f"test/{doc.id}.pdf", sha256=hashlib.sha256(b"").hexdigest(),
                                      page_count=1, label="Original"))
        return doc

    return make


@pytest.fixture
def app(settings):
    return create_app(settings)


@pytest.fixture
async def client(app):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture
def outbox(app):
    """Messages kept by the ConsoleMailer of this test's app (fresh app per test, so empty at start)."""
    return app.state.mailer.outbox


@pytest.fixture
async def tenant_client(app, make_tenant):
    """tenant_client(slug, **tenant_overrides): https client on slug.soonsign.ci (https so the Secure cookie is sent back)."""
    clients = []

    async def make(slug: str, **overrides) -> httpx.AsyncClient:
        c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=f"https://{slug}.soonsign.ci")
        c.tenant = await make_tenant(slug, **overrides)
        clients.append(c)
        return c

    yield make
    for c in clients:
        await c.aclose()


@pytest.fixture
def make_user(console_session):
    async def make(tenant: Tenant, email: str, password: str | None, role: str = "member",
                   full_name: str = "Collaborateur Test") -> User:
        user = User(tenant_id=tenant.id, email=email, full_name=full_name, role=role,
                    password_hash=hash_password(password) if password else None)
        async with console_session() as s:
            s.add(user)
        return user

    return make


async def _login(tenant_client, make_user, slug: str, role: str) -> httpx.AsyncClient:
    c = await tenant_client(slug)
    email, password = f"{role}@{slug}.ci", "motdepasse-test"
    c.user = await make_user(c.tenant, email, password, role=role)
    r = await c.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 204, r.text
    return c


@pytest.fixture
def admin_login(tenant_client, make_user):
    """admin_login(slug): creates the tenant and an admin, returns a logged-in client (.tenant, .user)."""
    return lambda slug: _login(tenant_client, make_user, slug, "admin")


@pytest.fixture
def member_login(tenant_client, make_user):
    return lambda slug: _login(tenant_client, make_user, slug, "member")


class FrozenTime:
    def __init__(self, start: datetime):
        self.current = start

    def tick(self, **kwargs) -> None:
        self.current += timedelta(**kwargs)


@pytest.fixture
def frozen_time(monkeypatch):
    ft = FrozenTime(datetime(2026, 12, 8, 12, 0, tzinfo=UTC))
    monkeypatch.setattr(clock, "now", lambda: ft.current)
    return ft


@pytest.fixture
def fixture_bytes():
    return lambda name: (Path(__file__).parent / "fixtures" / name).read_bytes()


@pytest.fixture
def versions_of(console_session):
    """versions_of(document_id) -> list[DocumentVersion] ordered by seq, read directly from the database."""
    async def read(document_id) -> list[DocumentVersion]:
        async with console_session() as s:
            q = select(DocumentVersion).where(DocumentVersion.document_id == uuid.UUID(str(document_id)))
            return list((await s.execute(q.order_by(DocumentVersion.seq))).scalars())

    return read


@pytest.fixture
def storage(app, tmp_path):
    from app.storage import LocalStorage, get_storage

    s = LocalStorage(tmp_path, "secret")
    app.dependency_overrides[get_storage] = lambda: s
    return s


@pytest.fixture
def draft_doc(storage, fixture_bytes):
    """draft_doc(client) -> id of a 4-page draft document created through the API."""
    async def make(c: httpx.AsyncClient, title: str = "Contrat de prestation 2027") -> str:
        r = await c.post("/api/documents", data={"title": title},
                         files=[("files", ("c.pdf", fixture_bytes("portrait_4p.pdf"), "application/pdf"))])
        assert r.status_code == 201, r.text
        return r.json()["id"]

    return make


@pytest.fixture
def sent_doc(member_login, draft_doc):
    """sent_doc(level, signers, sequential, recipients, **send_overrides) -> (first signer's link token, document id)."""
    async def make(level="advanced", signers=("koffi@x.ci",), sequential=True, recipients=None, **overrides):
        c = await member_login("lesmetis")
        d = await draft_doc(c)
        body = send_body(list(signers), sequential=sequential, signature_level=level, **overrides)
        if recipients is not None:  # full recipient dicts (channel, phone, role...) instead of emails
            body["signers"] = recipients
        r = await c.post(f"/api/documents/{d}/send", json=body)
        assert r.status_code == 200, r.text
        make.client = c  # the sender, logged in
        make.sign_urls = [s["sign_url"] for s in r.json()["signers"]]
        return make.sign_urls[0].rsplit("/", 1)[1], d

    return make


@pytest.fixture
async def public_client(app):
    """public_client(slug): anonymous client on an existing tenant's host."""
    clients = []

    async def make(slug: str) -> httpx.AsyncClient:
        c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=f"https://{slug}.soonsign.ci")
        clients.append(c)
        return c

    yield make
    for c in clients:
        await c.aclose()


async def sign_link(public_client, slug: str, sign_url: str) -> None:
    t = sign_url.rsplit("/", 1)[1]
    r = await (await public_client(slug)).post(f"/api/sign/{t}/sign", json={
        "approved": True, "full_name": "Awa Koné", "place": "Abidjan", "typed_name": "Awa Koné"})
    assert r.status_code == 200, r.text


@pytest.fixture
def completed_doc(draft_doc, public_client):
    """completed_doc(client, folder=None, title=...) -> id of a document signed through the real flow.
    With folder="name", creates that folder first; its id is left in completed_doc.folder_id."""
    async def make(c: httpx.AsyncClient, folder: str | None = None, title: str = "Contrat de prestation 2027",
                   signer: str = "awa@x.ci", folder_id: str | None = None) -> str:
        if folder:
            r = await c.post("/api/folders", json={"name": folder})
            assert r.status_code == 201, r.text
            folder_id = make.folder_id = r.json()["id"]
        d = await draft_doc(c, title)
        body = send_body([signer], signature_level="simple", folder_id=folder_id)
        body["signers"][0]["full_name"] = "Awa Koné"
        r = await c.post(f"/api/documents/{d}/send", json=body)
        assert r.status_code == 200, r.text
        await sign_link(public_client, c.tenant.slug, r.json()["signers"][0]["sign_url"])
        return d

    return make


@pytest.fixture
async def console_host_client(app, database):
    """Anonymous https client on console.soonsign.ci (https so the Secure ss_console cookie is sent back)."""
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://console.soonsign.ci") as c:
        yield c


@pytest.fixture
async def console_client(console_host_client, console_session):
    """console_host_client logged in as a PlatformAdmin (.admin)."""
    from app.models import PlatformAdmin

    admin = PlatformAdmin(email="ops@soon.ci", password_hash=hash_password("console-mot-de-passe"))
    async with console_session() as s:
        s.add(admin)
    r = await console_host_client.post("/api/console/login", json={"email": "ops@soon.ci",
                                                                     "password": "console-mot-de-passe"})
    assert r.status_code == 204, r.text
    console_host_client.admin = admin
    return console_host_client
