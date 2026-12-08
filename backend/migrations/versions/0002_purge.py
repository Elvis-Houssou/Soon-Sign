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
# Completion is read from append-only data (events, versions) and retention from tenants, none of which the app
# role can UPDATE: rewriting documents.status/completed_at never shortens the retention period.
# The document row stays as a tombstone (status 'purged'): its ref stays unique and the 'purged' event hangs off it.
# SQLSTATE SS404 / SS409 carry a French message the API returns as is.
PURGE = """
CREATE FUNCTION purge_document(doc_id uuid) RETURNS text[]
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
    d documents%ROWTYPE;
    years int;
    done_at timestamptz;
    sealed boolean;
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
    SELECT max(created_at) INTO done_at FROM events WHERE document_id = doc_id AND type = 'completed';
    SELECT EXISTS (SELECT 1 FROM document_versions WHERE document_id = doc_id AND kind IN ('final', 'certificate'))
        INTO sealed;
    IF sealed AND done_at IS NULL THEN
        RAISE EXCEPTION 'Document scellé sans date de finalisation : suppression refusée.' USING ERRCODE = 'SS409';
    END IF;
    SELECT retention_years INTO years FROM tenants WHERE id = d.tenant_id;
    IF done_at + make_interval(years => years) > now() THEN
        RAISE EXCEPTION 'Document conservé jusqu''au %',
            to_char((done_at + make_interval(years => years)) AT TIME ZONE 'Africa/Abidjan', 'DD/MM/YYYY')
            USING ERRCODE = 'SS409';
    END IF;
    SELECT coalesce(array_agg(storage_key), '{}') INTO keys FROM document_versions WHERE document_id = doc_id;
    DELETE FROM events WHERE document_id = doc_id;
    DELETE FROM signers WHERE document_id = doc_id;
    DELETE FROM document_versions WHERE document_id = doc_id;
    -- folder cleared so the folder can be deleted later; message is free text sent to signers.
    -- created_by stays: the column is NOT NULL.
    UPDATE documents SET status = 'purged', folder_id = NULL, message = '' WHERE id = doc_id;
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
