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


def downgrade() -> None:
    op.execute("REVOKE UPDATE (app_name, color, mono, logo_key) ON tenants FROM soonsign_app")
