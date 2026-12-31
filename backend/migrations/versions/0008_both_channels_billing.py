"""Envoi par email et WhatsApp à la fois, codes par WhatsApp ; essai en libre-service et suivi des paiements.

Revision ID: 0008
Revises: 0007
"""
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE signers DROP CONSTRAINT signers_channel_check")
    op.execute("ALTER TABLE signers ADD CONSTRAINT signers_channel_check CHECK (channel IN ('email', 'link', 'both'))")
    op.execute("ALTER TABLE documents RENAME COLUMN sms_code TO phone_code")
    op.execute("ALTER TABLE documents ADD COLUMN phone_via text CHECK (phone_via IN ('sms', 'whatsapp'))")
    op.execute("UPDATE documents SET phone_via = 'sms' WHERE phone_code")

    op.execute("ALTER TABLE tenants ADD COLUMN free boolean NOT NULL DEFAULT false, "
               "ADD COLUMN monthly_price integer CHECK (monthly_price > 0), "
               "ADD COLUMN contact_phone text, "
               "ADD COLUMN signup_ip inet")
    # Console only: no grant to soonsign_app, and RLS without a policy hides the rows even if one is given by mistake.
    op.execute("""
CREATE TABLE payments (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at timestamptz NOT NULL DEFAULT now(),
    tenant_id uuid NOT NULL REFERENCES tenants (id),
    amount integer NOT NULL CHECK (amount > 0),
    method text NOT NULL CHECK (method IN ('mobile_money', 'card', 'transfer', 'cash', 'cheque')),
    reference text NOT NULL DEFAULT '',
    paid_on date NOT NULL,
    months integer NOT NULL CHECK (months BETWEEN 1 AND 36),
    covers_from date NOT NULL,
    covers_until date NOT NULL,
    recorded_by uuid NOT NULL REFERENCES platform_admins (id)
)""")
    op.execute("CREATE INDEX payments_tenant ON payments (tenant_id, covers_until)")
    op.execute("ALTER TABLE payments ENABLE ROW LEVEL SECURITY")
    op.execute("GRANT ALL ON payments TO soonsign_console")


def downgrade() -> None:
    op.execute("DROP TABLE payments")
    op.execute("ALTER TABLE tenants DROP COLUMN free, DROP COLUMN monthly_price, DROP COLUMN contact_phone, "
               "DROP COLUMN signup_ip")
    op.execute("ALTER TABLE documents DROP COLUMN phone_via")
    op.execute("ALTER TABLE documents RENAME COLUMN phone_code TO sms_code")
    op.execute("UPDATE signers SET channel = 'link' WHERE channel = 'both'")
    op.execute("ALTER TABLE signers DROP CONSTRAINT signers_channel_check")
    op.execute("ALTER TABLE signers ADD CONSTRAINT signers_channel_check CHECK (channel IN ('email', 'link'))")
