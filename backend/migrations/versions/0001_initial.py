"""Schéma initial, rôles et cloisonnement RLS.

Revision ID: 0001
Revises:
"""
import sqlalchemy as sa
from alembic import context, op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TENANT_TABLES = ("users", "folders", "documents", "document_versions", "signers", "events")
APPEND_ONLY = ("document_versions", "events")  # immuables : pas d'UPDATE/DELETE pour l'app

# Tenant references are composite FKs on (tenant_id, id): FK checks bypass RLS, so a single-column
# FK would let tenant A point at (and probe for) tenant B's rows. MATCH SIMPLE: NULL refs allowed.
SCHEMA = """
CREATE TABLE tenants (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at timestamptz NOT NULL DEFAULT now(),
    slug text NOT NULL UNIQUE,
    name text NOT NULL,
    app_name text NOT NULL,
    color text NOT NULL,
    mono text NOT NULL,
    logo_key text,
    plan text NOT NULL CHECK (plan IN ('starter', 'business', 'enterprise')),
    status text NOT NULL CHECK (status IN ('trial', 'active', 'suspended')),
    retention_years int NOT NULL DEFAULT 10,
    trial_ends_at timestamptz
);

CREATE TABLE platform_admins (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at timestamptz NOT NULL DEFAULT now(),
    email text NOT NULL UNIQUE,
    password_hash text NOT NULL
);

CREATE TABLE users (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at timestamptz NOT NULL DEFAULT now(),
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    email text NOT NULL,
    full_name text NOT NULL,
    password_hash text,
    role text NOT NULL CHECK (role IN ('admin', 'member')),
    invite_token_hash text,
    invite_expires_at timestamptz,
    UNIQUE (tenant_id, email),
    UNIQUE (tenant_id, id)
);

CREATE TABLE folders (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at timestamptz NOT NULL DEFAULT now(),
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    parent_id uuid,
    name text NOT NULL,
    UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, parent_id) REFERENCES folders(tenant_id, id)
);

CREATE TABLE documents (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at timestamptz NOT NULL DEFAULT now(),
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    folder_id uuid,
    ref text NOT NULL UNIQUE,
    title text NOT NULL,
    status text NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'sent', 'completed', 'refused', 'expired', 'cancelled')),
    signature_level text NOT NULL DEFAULT 'advanced' CHECK (signature_level IN ('simple', 'advanced')),
    placement text NOT NULL DEFAULT 'auto' CHECK (placement IN ('auto', 'manual')),
    sequential boolean NOT NULL DEFAULT false,
    initials_each_page boolean NOT NULL DEFAULT false,
    message text NOT NULL DEFAULT '',
    expires_at timestamptz,
    created_by uuid NOT NULL,
    sent_at timestamptz,
    completed_at timestamptz,
    deleted_at timestamptz,
    last_reminder_at timestamptz,
    UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, folder_id) REFERENCES folders(tenant_id, id),
    FOREIGN KEY (tenant_id, created_by) REFERENCES users(tenant_id, id)
);

CREATE TABLE document_versions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at timestamptz NOT NULL DEFAULT now(),
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    document_id uuid NOT NULL,
    seq int NOT NULL,
    kind text NOT NULL CHECK (kind IN ('original', 'sent', 'signed', 'final', 'certificate')),
    storage_key text NOT NULL,
    sha256 char(64) NOT NULL,
    page_count int NOT NULL,
    label text NOT NULL DEFAULT '',
    UNIQUE (document_id, seq),
    FOREIGN KEY (tenant_id, document_id) REFERENCES documents(tenant_id, id)
);

CREATE TABLE signers (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at timestamptz NOT NULL DEFAULT now(),
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    document_id uuid NOT NULL,
    position int NOT NULL,
    full_name text NOT NULL,
    email text NOT NULL,
    phone text,
    role text NOT NULL DEFAULT 'signer' CHECK (role IN ('signer', 'cc')),
    status text NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'notified', 'opened', 'signed', 'refused')),
    token_hash text NOT NULL UNIQUE,
    otp_hash text,
    otp_expires_at timestamptz,
    otp_attempts int NOT NULL DEFAULT 0,
    field_page int,
    field_x double precision,
    field_y double precision,
    field_w double precision,
    field_h double precision,
    pages_viewed int[] NOT NULL DEFAULT '{}',
    signed_at timestamptz,
    refuse_reason text,
    UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, document_id) REFERENCES documents(tenant_id, id)
);

CREATE TABLE events (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at timestamptz NOT NULL DEFAULT now(),
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    document_id uuid NOT NULL,
    signer_id uuid,
    type text NOT NULL,
    ip inet,
    user_agent text,
    data jsonb NOT NULL DEFAULT '{}',
    FOREIGN KEY (tenant_id, document_id) REFERENCES documents(tenant_id, id),
    FOREIGN KEY (tenant_id, signer_id) REFERENCES signers(tenant_id, id)
);

CREATE TABLE ref_counter (
    year int PRIMARY KEY,
    last int NOT NULL
);
"""


def _create_role(bind, name: str, attrs: str, password: str) -> None:
    # Roles are cluster-wide: create only if absent so re-runs (and the test DB) are safe.
    if bind.execute(sa.text("SELECT 1 FROM pg_roles WHERE rolname = :n"), {"n": name}).scalar():
        return
    # format(%L) lets Postgres quote the password; exec_driver_sql avoids ':' bind parsing.
    ddl = bind.execute(sa.text(f"SELECT format('CREATE ROLE {name} {attrs} PASSWORD %L', CAST(:pw AS text))"),
                       {"pw": password}).scalar()
    bind.exec_driver_sql(ddl)


def upgrade() -> None:
    bind = op.get_bind()
    for stmt in SCHEMA.split(";"):
        if stmt.strip():
            op.execute(stmt)

    attrs = context.config.attributes
    _create_role(bind, "soonsign_app", "LOGIN NOBYPASSRLS", attrs["app_db_password"])
    _create_role(bind, "soonsign_console", "LOGIN BYPASSRLS", attrs["console_db_password"])

    for t in TENANT_TABLES:
        op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {t} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {t} "
            "USING (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid) "
            "WITH CHECK (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid)"
        )
        privs = "SELECT, INSERT" if t in APPEND_ONLY else "SELECT, INSERT, UPDATE, DELETE"
        op.execute(f"GRANT {privs} ON {t} TO soonsign_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON ref_counter TO soonsign_app")
    op.execute("GRANT SELECT ON tenants TO soonsign_app")
    # platform_admins: deliberately no grant to soonsign_app.
    op.execute(f"GRANT ALL ON tenants, platform_admins, ref_counter, {', '.join(TENANT_TABLES)} TO soonsign_console")


def downgrade() -> None:
    # Roles are cluster-wide and may serve other databases: left in place.
    op.execute("DROP TABLE events, signers, document_versions, documents, folders, users, "
               "platform_admins, tenants, ref_counter")
