"""Conservation des documents signés en partie ; désactivation des collaborateurs (jamais supprimés).

Revision ID: 0004
Revises: 0003
"""
import importlib.util
from pathlib import Path

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

# Same function as 0002, one rule changed: as soon as one signature exists (a 'signed', 'final' or 'certificate'
# version, or a 'completed' event as in 0002), retention runs from the document's last end event (completed,
# refused, cancelled or expired), read from the append-only events; a signed document with no end event yet is
# still live and is never purged.
# Documents without any signature keep the 0002 behaviour (no retention).
PURGE = """
CREATE OR REPLACE FUNCTION purge_document(doc_id uuid) RETURNS text[]
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
    d documents%ROWTYPE;
    years int;
    done_at timestamptz;
    signed boolean;
    keys text[];
BEGIN
    SELECT * INTO d FROM documents WHERE id = doc_id FOR UPDATE;
    IF NOT FOUND OR d.status = 'purged'
       OR d.tenant_id IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid THEN
        RAISE EXCEPTION 'Document introuvable' USING ERRCODE = 'SS404';
    END IF;
    IF d.deleted_at IS NULL THEN
        RAISE EXCEPTION 'Placez d''abord le document dans la corbeille.' USING ERRCODE = 'SS409';
    END IF;
    SELECT EXISTS (SELECT 1 FROM document_versions
                   WHERE document_id = doc_id AND kind IN ('signed', 'final', 'certificate'))
        OR EXISTS (SELECT 1 FROM events WHERE document_id = doc_id AND type = 'completed') INTO signed;
    IF signed THEN
        SELECT max(created_at) INTO done_at FROM events
        WHERE document_id = doc_id AND type IN ('completed', 'refused', 'cancelled', 'expired');
        IF done_at IS NULL THEN
            RAISE EXCEPTION 'Document signé encore en cours : suppression refusée.' USING ERRCODE = 'SS409';
        END IF;
        SELECT retention_years INTO years FROM tenants WHERE id = d.tenant_id;
        IF done_at + make_interval(years => years) > now() THEN
            RAISE EXCEPTION 'Document conservé jusqu''au %',
                to_char((done_at + make_interval(years => years)) AT TIME ZONE 'Africa/Abidjan', 'DD/MM/YYYY')
                USING ERRCODE = 'SS409';
        END IF;
    END IF;
    SELECT coalesce(array_agg(storage_key), '{}') INTO keys FROM document_versions WHERE document_id = doc_id;
    DELETE FROM events WHERE document_id = doc_id;
    DELETE FROM signers WHERE document_id = doc_id;
    DELETE FROM document_versions WHERE document_id = doc_id;
    UPDATE documents SET status = 'purged', folder_id = NULL, message = '' WHERE id = doc_id;
    RETURN keys;
END $$
"""


def upgrade() -> None:
    op.execute(PURGE)  # CREATE OR REPLACE keeps the owner and the EXECUTE grant of 0002
    op.execute("ALTER TABLE users ADD COLUMN disabled_at timestamptz")


def downgrade() -> None:
    op.execute("ALTER TABLE users DROP COLUMN disabled_at")
    spec = importlib.util.spec_from_file_location("m0002", Path(__file__).with_name("0002_purge.py"))
    m0002 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m0002)
    op.execute(m0002.PURGE.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1))
