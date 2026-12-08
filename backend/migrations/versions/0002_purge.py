"""Purge définitive d'un document échu (seule exception à l'immuabilité des versions et du journal).

Revision ID: 0002
Revises: 0001
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

STATUSES = "'draft', 'sent', 'completed', 'refused', 'expired', 'cancelled'"

# SECURITY DEFINER runs as the migration role (owner, which bypasses RLS): every guard is explicit here,
# so soonsign_app keeps no DELETE on document_versions/events and can only purge through this function.
# The document row stays as a tombstone (status 'purged'): its ref stays unique and the 'purged' event hangs off it.
PURGE = """
CREATE FUNCTION purge_document(doc_id uuid) RETURNS text[]
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
    d documents%ROWTYPE;
    years int;
    keys text[];
BEGIN
    SELECT * INTO d FROM documents WHERE id = doc_id FOR UPDATE;
    IF NOT FOUND OR d.tenant_id IS DISTINCT FROM nullif(current_setting('app.tenant_id', true), '')::uuid THEN
        RAISE EXCEPTION 'purge_document: document introuvable' USING ERRCODE = 'no_data_found';
    END IF;
    IF d.deleted_at IS NULL OR d.status = 'purged' THEN
        RAISE EXCEPTION 'purge_document: document hors corbeille' USING ERRCODE = 'check_violation';
    END IF;
    SELECT retention_years INTO years FROM tenants WHERE id = d.tenant_id;
    IF d.status = 'completed' AND d.completed_at + make_interval(years => years) > now() THEN
        RAISE EXCEPTION 'purge_document: durée de conservation non échue' USING ERRCODE = 'check_violation';
    END IF;
    SELECT coalesce(array_agg(storage_key), '{}') INTO keys FROM document_versions WHERE document_id = doc_id;
    DELETE FROM events WHERE document_id = doc_id;
    DELETE FROM signers WHERE document_id = doc_id;
    DELETE FROM document_versions WHERE document_id = doc_id;
    UPDATE documents SET status = 'purged', folder_id = NULL WHERE id = doc_id;  -- the folder can be deleted later
    RETURN keys;
END $$
"""


def upgrade() -> None:
    op.execute("ALTER TABLE documents DROP CONSTRAINT documents_status_check")
    op.execute(f"ALTER TABLE documents ADD CONSTRAINT documents_status_check CHECK (status IN ({STATUSES}, 'purged'))")
    op.execute(PURGE)
    op.execute("REVOKE ALL ON FUNCTION purge_document(uuid) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION purge_document(uuid) TO soonsign_app")


def downgrade() -> None:
    op.execute("DROP FUNCTION purge_document(uuid)")
    # Fails on purpose while 'purged' tombstones exist: relabelling them would falsify the record.
    op.execute("ALTER TABLE documents DROP CONSTRAINT documents_status_check")
    op.execute(f"ALTER TABLE documents ADD CONSTRAINT documents_status_check CHECK (status IN ({STATUSES}))")
