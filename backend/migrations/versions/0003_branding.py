"""Marque de l'entreprise : l'application peut modifier la marque, jamais la conservation, le slug ni l'offre.

Revision ID: 0003
Revises: 0002
"""
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Column-level grant: retention_years (Task 11 relies on it), slug, plan and status stay console-only.
    op.execute("GRANT UPDATE (app_name, color, mono, logo_key) ON tenants TO soonsign_app")
    # tenants had no RLS: without it the app role could rewrite every tenant's brand. No FORCE: the owner
    # (migrations) and soonsign_console (BYPASSRLS) are unaffected. Host resolution reads with no app.tenant_id.
    op.execute("ALTER TABLE tenants ENABLE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY tenants_read ON tenants FOR SELECT TO soonsign_app USING (true)")
    mine = "id = nullif(current_setting('app.tenant_id', true), '')::uuid"
    op.execute(f"CREATE POLICY tenants_brand ON tenants FOR UPDATE TO soonsign_app USING ({mine}) WITH CHECK ({mine})")


def downgrade() -> None:
    op.execute("DROP POLICY tenants_brand ON tenants")
    op.execute("DROP POLICY tenants_read ON tenants")
    op.execute("ALTER TABLE tenants DISABLE ROW LEVEL SECURITY")
    op.execute("REVOKE UPDATE (app_name, color, mono, logo_key) ON tenants FROM soonsign_app")
