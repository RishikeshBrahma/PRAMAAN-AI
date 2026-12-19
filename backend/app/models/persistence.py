from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

SCHEMA = 'pramaan'


class Base(DeclarativeBase):
    pass


class ProfileRow(Base):
    __tablename__ = 'profiles'
    __table_args__ = (CheckConstraint("role IN ('admin','supervisor','worker','expert')", name='ck_profile_role'), {'schema': SCHEMA})
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    role: Mapped[str] = mapped_column(String(20))
    display_name: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TemplateRow(Base):
    __tablename__ = 'task_templates'
    __table_args__ = {'schema': SCHEMA}
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    version: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(200))
    simulated: Mapped[bool] = mapped_column(Boolean)
    approved: Mapped[bool] = mapped_column(Boolean, default=False)
    fields: Mapped[list] = mapped_column(JSONB)
    rules: Mapped[list] = mapped_column(JSONB)
    actions: Mapped[list] = mapped_column(JSONB)


class OrderRow(Base):
    __tablename__ = 'work_orders'
    __table_args__ = (CheckConstraint("priority IN ('low','medium','high')", name='ck_order_priority'),
                      CheckConstraint('revision > 0', name='ck_order_revision'), {'schema': SCHEMA})
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    template_id: Mapped[UUID] = mapped_column(ForeignKey('pramaan.task_templates.id'))
    created_by: Mapped[UUID] = mapped_column(ForeignKey('pramaan.profiles.id'))
    reviewer_id: Mapped[UUID | None] = mapped_column(ForeignKey('pramaan.profiles.id'))
    site: Mapped[str] = mapped_column(String(200))
    priority: Mapped[str] = mapped_column(String(20))
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(30))
    revision: Mapped[int] = mapped_column(Integer)


class AssignmentRow(Base):
    __tablename__ = 'task_assignments'
    __table_args__ = (Index('uq_active_assignment', 'order_id', unique=True, postgresql_where=text('active')),
                      Index('ix_assignment_worker_active', 'worker_id', 'active'), {'schema': SCHEMA})
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    order_id: Mapped[UUID] = mapped_column(ForeignKey('pramaan.work_orders.id'))
    worker_id: Mapped[UUID] = mapped_column(ForeignKey('pramaan.profiles.id'))
    assigned_by: Mapped[UUID] = mapped_column(ForeignKey('pramaan.profiles.id'))
    active: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SessionRow(Base):
    __tablename__ = 'task_sessions'
    __table_args__ = (UniqueConstraint('order_id'), {'schema': SCHEMA})
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    order_id: Mapped[UUID] = mapped_column(ForeignKey('pramaan.work_orders.id'))
    worker_id: Mapped[UUID] = mapped_column(ForeignKey('pramaan.profiles.id'))
    status: Mapped[str] = mapped_column(String(30))
    revision: Mapped[int] = mapped_column(Integer)
    completed: Mapped[int] = mapped_column(Integer)
    required: Mapped[int] = mapped_column(Integer)
    next_action: Mapped[dict | None] = mapped_column(JSONB)
    issues: Mapped[list] = mapped_column(JSONB)


class EvidenceRow(Base):
    __tablename__ = 'evidence'
    __table_args__ = (Index('ix_evidence_session_id', 'session_id'), UniqueConstraint('session_id', 'idempotency_key', name='uq_evidence_request'),
                      CheckConstraint('size_bytes > 0', name='ck_evidence_size'), {'schema': SCHEMA})
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    session_id: Mapped[UUID] = mapped_column(ForeignKey('pramaan.task_sessions.id'))
    actor_id: Mapped[UUID] = mapped_column(ForeignKey('pramaan.profiles.id'))
    modality: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20))
    object_key: Mapped[str] = mapped_column(Text, unique=True)
    sha256: Mapped[str] = mapped_column(String(64))
    mime: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    idempotency_key: Mapped[str] = mapped_column(String(200))
    quality: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class IdempotencyRow(Base):
    __tablename__ = 'idempotency_keys'
    __table_args__ = {'schema': SCHEMA}
    actor_id: Mapped[UUID] = mapped_column(ForeignKey('pramaan.profiles.id'), primary_key=True)
    operation: Mapped[str] = mapped_column(String(80), primary_key=True)
    key: Mapped[str] = mapped_column(String(200), primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    response: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AuditRow(Base):
    __tablename__ = 'audit_events'
    __table_args__ = (Index('ix_pramaan_audit_created_at', 'created_at'), {'schema': SCHEMA})
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey('pramaan.profiles.id'))
    action: Mapped[str] = mapped_column(String(80))
    references: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ObservationRow(Base):
    __tablename__ = 'observations'
    __table_args__ = (UniqueConstraint('session_id', 'field_key', 'revision', name='uq_observation_revision'),
                      CheckConstraint('revision > 0', name='ck_observation_revision'), {'schema': SCHEMA})
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    session_id: Mapped[UUID] = mapped_column(ForeignKey('pramaan.task_sessions.id'))
    field_key: Mapped[str] = mapped_column(String(100))
    revision: Mapped[int] = mapped_column(Integer)
    supersedes_id: Mapped[UUID | None] = mapped_column(ForeignKey('pramaan.observations.id'))
    payload: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SnapshotRow(Base):
    __tablename__ = 'intelligence_snapshots'
    __table_args__ = (CheckConstraint('revision > 0', name='ck_snapshot_revision'), {'schema': SCHEMA})
    session_id: Mapped[UUID] = mapped_column(ForeignKey('pramaan.task_sessions.id'), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    payload: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ReportRow(Base):
    __tablename__ = 'reports'
    __table_args__ = (UniqueConstraint('session_id', 'version'), CheckConstraint('version > 0'), {'schema': SCHEMA})
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    session_id: Mapped[UUID] = mapped_column(ForeignKey('pramaan.task_sessions.id'))
    version: Mapped[int] = mapped_column(Integer)
    payload: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ReviewRow(Base):
    __tablename__ = 'expert_reviews'
    __table_args__ = (UniqueConstraint('report_id'), {'schema': SCHEMA})
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    report_id: Mapped[UUID] = mapped_column(ForeignKey('pramaan.reports.id'))
    session_id: Mapped[UUID] = mapped_column(ForeignKey('pramaan.task_sessions.id'))
    reviewer_id: Mapped[UUID] = mapped_column(ForeignKey('pramaan.profiles.id'))
    payload: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ProviderHealthRow(Base):
    __tablename__ = 'provider_health'
    __table_args__ = (CheckConstraint("status IN ('AVAILABLE','RATE_LIMITED','QUOTA_EXHAUSTED','DEGRADED','AUTH_FAILED','DISABLED')", name='ck_provider_status'),
                      CheckConstraint('consecutive_failures >= 0 AND generation >= 0', name='ck_provider_generation'),
                      {'schema': SCHEMA})
    provider: Mapped[str] = mapped_column(String(20), primary_key=True)
    model: Mapped[str] = mapped_column(String(80), primary_key=True)
    capability: Mapped[str] = mapped_column(String(20), primary_key=True)
    status: Mapped[str] = mapped_column(String(24))
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_failure_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0)
    failure_reason: Mapped[str | None] = mapped_column(String(40))
    cooldown_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    generation: Mapped[int] = mapped_column(Integer, default=0)
    probe_token: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True))
    probe_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProviderHealthEventRow(Base):
    __tablename__ = 'provider_health_events'
    __table_args__ = (Index('ix_provider_health_events_scope', 'provider', 'model', 'capability', 'created_at'), {'schema': SCHEMA})
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    provider: Mapped[str] = mapped_column(String(20))
    model: Mapped[str] = mapped_column(String(80))
    capability: Mapped[str] = mapped_column(String(20))
    previous_status: Mapped[str] = mapped_column(String(24))
    status: Mapped[str] = mapped_column(String(24))
    event: Mapped[str] = mapped_column(String(40))
    reason: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
