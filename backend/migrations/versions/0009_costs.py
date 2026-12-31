"""Consommation par entreprise, factures des fournisseurs et tarifs, pour suivre la rentabilité.

Revision ID: 0009
Revises: 0008
"""
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE document_versions ADD COLUMN size_bytes bigint NOT NULL DEFAULT 0 CHECK (size_bytes >= 0)")
    op.execute("""
CREATE TABLE usage_counters (
    tenant_id uuid NOT NULL REFERENCES tenants (id),
    month date NOT NULL CHECK (extract(day FROM month) = 1),
    kind text NOT NULL CHECK (kind IN ('email', 'sms', 'whatsapp')),
    quantity bigint NOT NULL DEFAULT 0,
    PRIMARY KEY (tenant_id, month, kind)
)""")
    op.execute("ALTER TABLE usage_counters ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE usage_counters FORCE ROW LEVEL SECURITY")
    mine = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"
    op.execute(f"CREATE POLICY tenant_isolation ON usage_counters USING ({mine}) WITH CHECK ({mine})")
    op.execute("GRANT SELECT, INSERT, UPDATE ON usage_counters TO soonsign_app")
    # Console only, like payments: no grant to soonsign_app, and RLS without a policy as a second lock.
    op.execute("""
CREATE TABLE expenses (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at timestamptz NOT NULL DEFAULT now(),
    service text NOT NULL,
    month date NOT NULL CHECK (extract(day FROM month) = 1),
    months integer NOT NULL CHECK (months BETWEEN 1 AND 36),
    amount numeric(14, 2) NOT NULL CHECK (amount > 0),
    currency text NOT NULL CHECK (currency IN ('XOF', 'EUR', 'USD')),
    amount_xof integer NOT NULL CHECK (amount_xof > 0),
    note text NOT NULL DEFAULT '',
    recorded_by uuid NOT NULL REFERENCES platform_admins (id)
)""")
    op.execute("""
CREATE TABLE cost_settings (
    id boolean PRIMARY KEY DEFAULT true CHECK (id),
    data jsonb NOT NULL,
    updated_by uuid NOT NULL REFERENCES platform_admins (id)
)""")
    for t in ("expenses", "cost_settings"):
        op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
    op.execute("GRANT ALL ON usage_counters, expenses, cost_settings TO soonsign_console")


def downgrade() -> None:
    op.execute("DROP TABLE cost_settings, expenses, usage_counters")
    op.execute("ALTER TABLE document_versions DROP COLUMN size_bytes")
