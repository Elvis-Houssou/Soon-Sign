import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ARRAY, CHAR, DateTime, ForeignKey, Integer, func
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Schema source of truth is migrations/versions/*.py; keep these mappings in sync.


class Base(DeclarativeBase):
    __mapper_args__ = {"eager_defaults": True}  # fetch server defaults via RETURNING
    type_annotation_map = {datetime: DateTime(timezone=True)}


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
    email: Mapped[str]
    full_name: Mapped[str]
    password_hash: Mapped[str | None]
    role: Mapped[str]  # admin | member
    invite_token_hash: Mapped[str | None]
    invite_expires_at: Mapped[datetime | None]


class Folder(TenantScoped, Entity):
    __tablename__ = "folders"
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("folders.id"))
    name: Mapped[str]


class Document(TenantScoped, Entity):
    __tablename__ = "documents"
    folder_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("folders.id"))
    ref: Mapped[str] = mapped_column(unique=True)
    title: Mapped[str]
    status: Mapped[str] = mapped_column(server_default="draft")
    signature_level: Mapped[str] = mapped_column(server_default="advanced")  # simple | advanced
    placement: Mapped[str] = mapped_column(server_default="auto")  # auto | manual
    sequential: Mapped[bool] = mapped_column(server_default="false")
    initials_each_page: Mapped[bool] = mapped_column(server_default="false")
    message: Mapped[str] = mapped_column(server_default="")
    expires_at: Mapped[datetime | None]
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    sent_at: Mapped[datetime | None]
    completed_at: Mapped[datetime | None]
    deleted_at: Mapped[datetime | None]
    last_reminder_at: Mapped[datetime | None]


class DocumentVersion(TenantScoped, Entity):
    __tablename__ = "document_versions"
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id"))
    seq: Mapped[int]
    kind: Mapped[str]  # original | sent | signed | final | certificate
    storage_key: Mapped[str]
    sha256: Mapped[str] = mapped_column(CHAR(64))
    page_count: Mapped[int]
    label: Mapped[str] = mapped_column(server_default="")


class Signer(TenantScoped, Entity):
    __tablename__ = "signers"
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id"))
    position: Mapped[int]
    full_name: Mapped[str]
    email: Mapped[str]
    phone: Mapped[str | None]
    role: Mapped[str] = mapped_column(server_default="signer")  # signer | cc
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


class Event(TenantScoped, Entity):
    __tablename__ = "events"
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id"))
    signer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("signers.id"))
    type: Mapped[str]
    ip: Mapped[str | None] = mapped_column(INET)
    user_agent: Mapped[str | None]
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")


class RefCounter(Base):
    __tablename__ = "ref_counter"
    year: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    last: Mapped[int]
