"""Email de l'organisation : adresse de réponse, puis d'envoi une fois son domaine validé.

Revision ID: 0006
Revises: 0005
"""
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

COLUMNS = "org_email, mail_domain, mail_domain_id, mail_verified, mail_from_staff"


def upgrade() -> None:
    op.execute("ALTER TABLE tenants ADD COLUMN org_email text, "
               "ADD COLUMN mail_domain text UNIQUE, "  # one organisation per domain: nobody else can send as it
               "ADD COLUMN mail_domain_id text, "
               "ADD COLUMN mail_verified boolean NOT NULL DEFAULT false, "
               "ADD COLUMN mail_from_staff boolean NOT NULL DEFAULT false")
    op.execute(f"GRANT UPDATE ({COLUMNS}) ON tenants TO soonsign_app")


def downgrade() -> None:
    op.execute(f"REVOKE UPDATE ({COLUMNS}) ON tenants FROM soonsign_app")
    op.execute("ALTER TABLE tenants DROP COLUMN org_email, DROP COLUMN mail_domain, "
               "DROP COLUMN mail_domain_id, DROP COLUMN mail_verified, DROP COLUMN mail_from_staff")
