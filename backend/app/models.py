import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ARRAY, CHAR, DateTime, ForeignKey, ForeignKeyConstraint, Integer, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Schema source of truth is migrations/versions/*.py; keep these mappings in sync.
# Tenant references are composite (tenant_id, x_id) FKs: FK checks bypass RLS.


def _ref(col: str, table: str) -> ForeignKeyConstraint:
    return ForeignKeyConstraint(["tenant_id", col], [f"{table}.tenant_id", f"{table}.id"])


class Base(DeclarativeBase):
    __mapper_args__ = {"eager_defaults": True}  # fetch server defaults via RETURNING
    type_annotation_map = {datetime: DateTime(timezone=True), str: Text}


class Entity(Base):
    __abstract__ = True
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class TenantScoped:
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id"))


class Tenant(Entity):
    __tablename__ = "tenants"
    slug: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    app_name: Mapped[str]
    color: Mapped[str]
    mono: Mapped[str]
    logo_key: Mapped[str | None]
    plan: Mapped[str]  # starter | business | enterprise
    status: Mapped[str]  # trial | active | suspended
    retention_years: Mapped[int] = mapped_column(server_default="10")
    trial_ends_at: Mapped[datetime | None]


class PlatformAdmin(Entity):
    __tablename__ = "platform_admins"
    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]


class User(TenantScoped, Entity):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("tenant_id", "email"), UniqueConstraint("tenant_id", "id"))
    email: Mapped[str]
    full_name: Mapped[str]
    password_hash: Mapped[str | None]
    role: Mapped[str]  # admin | member
    invite_token_hash: Mapped[str | None]
    invite_expires_at: Mapped[datetime | None]
    disabled_at: Mapped[datetime | None]  # set by DELETE /api/team/{id}: users are never deleted (evidence)


class Folder(TenantScoped, Entity):
    __tablename__ = "folders"
    __table_args__ = (UniqueConstraint("tenant_id", "id"), _ref("parent_id", "folders"))
    parent_id: Mapped[uuid.UUID | None]
    name: Mapped[str]


class Document(TenantScoped, Entity):
    __tablename__ = "documents"
    __table_args__ = (UniqueConstraint("tenant_id", "id"), _ref("folder_id", "folders"), _ref("created_by", "users"))
    folder_id: Mapped[uuid.UUID | None]
    ref: Mapped[str] = mapped_column(unique=True)
    title: Mapped[str]
    status: Mapped[str] = mapped_column(server_default="draft")
    signature_level: Mapped[str] = mapped_column(server_default="advanced")  # simple | advanced
    placement: Mapped[str] = mapped_column(server_default="auto")  # auto | manual
    mode: Mapped[str] = mapped_column(server_default="approval")  # approval | read_required | receipt
    sequential: Mapped[bool] = mapped_column(server_default="false")
    initials_each_page: Mapped[bool] = mapped_column(server_default="false")
    message: Mapped[str] = mapped_column(server_default="")
    expires_at: Mapped[datetime | None]
    created_by: Mapped[uuid.UUID]
    sent_at: Mapped[datetime | None]
    completed_at: Mapped[datetime | None]
    deleted_at: Mapped[datetime | None]
    last_reminder_at: Mapped[datetime | None]


class DocumentVersion(TenantScoped, Entity):
    __tablename__ = "document_versions"
    __table_args__ = (UniqueConstraint("document_id", "seq"), _ref("document_id", "documents"))
    document_id: Mapped[uuid.UUID]
    seq: Mapped[int]
    kind: Mapped[str]  # original | sent | signed | final | certificate
    storage_key: Mapped[str]
    sha256: Mapped[str] = mapped_column(CHAR(64))
    page_count: Mapped[int]
    label: Mapped[str] = mapped_column(server_default="")


class Signer(TenantScoped, Entity):
    __tablename__ = "signers"
    __table_args__ = (UniqueConstraint("tenant_id", "id"), _ref("document_id", "documents"))
    document_id: Mapped[uuid.UUID]
    position: Mapped[int]
    full_name: Mapped[str]
    email: Mapped[str | None]  # None only for a 'link' signer
    phone: Mapped[str | None]
    role: Mapped[str] = mapped_column(server_default="signer")  # signer | cc
    channel: Mapped[str] = mapped_column(server_default="email")  # email | link (shared by the sender, e.g. WhatsApp)
    verify_attempts: Mapped[int] = mapped_column(server_default="0")  # wrong phone numbers; reset by a reminder
    status: Mapped[str] = mapped_column(server_default="pending")
    token_hash: Mapped[str] = mapped_column(unique=True)
    otp_hash: Mapped[str | None]
    otp_expires_at: Mapped[datetime | None]
    otp_attempts: Mapped[int] = mapped_column(server_default="0")
    # Field box as page fractions (0..1), origin top-left of the displayed page.
    field_page: Mapped[int | None]
    field_x: Mapped[float | None]
    field_y: Mapped[float | None]
    field_w: Mapped[float | None]
    field_h: Mapped[float | None]
    pages_viewed: Mapped[list[int]] = mapped_column(ARRAY(Integer), server_default="{}")
    signed_at: Mapped[datetime | None]
    refuse_reason: Mapped[str | None]


class DocumentWatcher(TenantScoped, Entity):
    """A colleague following a document: read-only access and notifications."""
    __tablename__ = "document_watchers"
    __table_args__ = (UniqueConstraint("document_id", "user_id"), _ref("document_id", "documents"),
                      _ref("user_id", "users"))
    document_id: Mapped[uuid.UUID]
    user_id: Mapped[uuid.UUID]


class Event(TenantScoped, Entity):
    __tablename__ = "events"
    __table_args__ = (_ref("document_id", "documents"), _ref("signer_id", "signers"))
    document_id: Mapped[uuid.UUID]
    signer_id: Mapped[uuid.UUID | None]
    type: Mapped[str]
    ip: Mapped[str | None] = mapped_column(INET)
    user_agent: Mapped[str | None]
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")


class RefCounter(Base):
    __tablename__ = "ref_counter"
    year: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    last: Mapped[int]
