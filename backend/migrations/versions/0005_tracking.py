"""Mode de signature, canal d'envoi par destinataire, vérification à l'ouverture, collègues en suivi.

Revision ID: 0005
Revises: 0004
"""
import importlib.util
from pathlib import Path

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

WATCHERS = """
CREATE TABLE document_watchers (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL REFERENCES tenants(id),
    document_id uuid NOT NULL,
    user_id uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (document_id, user_id),
    FOREIGN KEY (tenant_id, document_id) REFERENCES documents(tenant_id, id),
    FOREIGN KEY (tenant_id, user_id) REFERENCES users(tenant_id, id)
)
"""


def _purge(name: str) -> str:
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.PURGE


def upgrade() -> None:
    op.execute("ALTER TABLE documents ADD COLUMN mode text NOT NULL DEFAULT 'approval' "
               "CHECK (mode IN ('approval', 'read_required', 'receipt'))")
    op.execute("ALTER TABLE signers ADD COLUMN channel text NOT NULL DEFAULT 'email' CHECK (channel IN ('email', 'link'))")
    op.execute("ALTER TABLE signers ADD COLUMN verify_attempts int NOT NULL DEFAULT 0")
    op.execute("ALTER TABLE signers ALTER COLUMN email DROP NOT NULL")
    op.execute(WATCHERS)
    op.execute("ALTER TABLE document_watchers ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE document_watchers FORCE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY tenant_isolation ON document_watchers "
               "USING (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid) "
               "WITH CHECK (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid)")
    op.execute("GRANT SELECT, INSERT, DELETE ON document_watchers TO soonsign_app")
    op.execute("GRANT ALL ON document_watchers TO soonsign_console")
    # purge must drop the watchers before the document's other rows (foreign key)
    purge = _purge("0004_retention_disable").replace(
        "    DELETE FROM events WHERE document_id = doc_id;",
        "    DELETE FROM document_watchers WHERE document_id = doc_id;\n    DELETE FROM events WHERE document_id = doc_id;", 1)
    assert "document_watchers" in purge
    op.execute(purge)


def downgrade() -> None:
    op.execute(_purge("0004_retention_disable"))
    op.execute("DROP TABLE document_watchers")
    op.execute("UPDATE signers SET email = '' WHERE email IS NULL")
    op.execute("ALTER TABLE signers ALTER COLUMN email SET NOT NULL")
    op.execute("ALTER TABLE signers DROP COLUMN verify_attempts")
    op.execute("ALTER TABLE signers DROP COLUMN channel")
    op.execute("ALTER TABLE documents DROP COLUMN mode")
