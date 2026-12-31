"""Adresse personnalisée de l'espace (signe.client.com) et codes de vérification par SMS.

Revision ID: 0007
Revises: 0006
"""
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

COLUMNS = "custom_domain, custom_domain_id, custom_domain_ok"


def upgrade() -> None:
    op.execute("ALTER TABLE tenants ADD COLUMN custom_domain text UNIQUE, "
               "ADD COLUMN custom_domain_id text, "
               "ADD COLUMN custom_domain_ok boolean NOT NULL DEFAULT false")
    op.execute(f"GRANT UPDATE ({COLUMNS}) ON tenants TO soonsign_app")
    op.execute("ALTER TABLE documents ADD COLUMN sms_code boolean NOT NULL DEFAULT false")


def downgrade() -> None:
    op.execute("ALTER TABLE documents DROP COLUMN sms_code")
    op.execute(f"REVOKE UPDATE ({COLUMNS}) ON tenants FROM soonsign_app")
    op.execute("ALTER TABLE tenants DROP COLUMN custom_domain, DROP COLUMN custom_domain_id, DROP COLUMN custom_domain_ok")
