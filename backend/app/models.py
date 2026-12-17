"""Database models: employees, applications, roles, policies, requests, grants, audit log."""
import enum
from datetime import UTC, datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class SystemRole(enum.StrEnum):
    """RBAC roles inside the IAM tool itself."""

    EMPLOYEE = "employee"
    MANAGER = "manager"
    ADMIN = "admin"


class RequestStatus(enum.StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    PROVISIONED = "provisioned"


class Employee(Base):
    __tablename__ = "employees"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(255))
    department: Mapped[str] = mapped_column(String(100), index=True)
    job_title: Mapped[str] = mapped_column(String(150), default="")
    system_role: Mapped[str] = mapped_column(String(20), default=SystemRole.EMPLOYEE.value)
    manager_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"), nullable=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    manager: Mapped["Employee | None"] = relationship(remote_side="Employee.id", back_populates="reports")
    reports: Mapped[list["Employee"]] = relationship(back_populates="manager")
    grants: Mapped[list["AccessGrant"]] = relationship(back_populates="employee")


class Application(Base):
    __tablename__ = "applications"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(150))
    description: Mapped[str] = mapped_column(Text, default="")
    owner_department: Mapped[str] = mapped_column(String(100), default="")
    sensitivity: Mapped[str] = mapped_column(String(20), default="medium")  # low | medium | high
    aliases: Mapped[list[str]] = mapped_column(JSON, default=list)

    roles: Mapped[list["AppRole"]] = relationship(
        back_populates="application", cascade="all, delete-orphan", order_by="AppRole.privilege_level"
    )
    policies: Mapped[list["AccessPolicy"]] = relationship(
        back_populates="application", cascade="all, delete-orphan"
    )


class AppRole(Base):
    """A role that exists inside a target application (e.g. viewer / analyst / admin)."""

    __tablename__ = "app_roles"
    __table_args__ = (UniqueConstraint("application_id", "name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text, default="")
    privilege_level: Mapped[int] = mapped_column(Integer, default=1)  # higher = more privileged

    application: Mapped[Application] = relationship(back_populates="roles")


class AccessPolicy(Base):
    """Which roles a department may hold in an application. department='*' is the fallback."""

    __tablename__ = "access_policies"
    __table_args__ = (UniqueConstraint("application_id", "department"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    department: Mapped[str] = mapped_column(String(100))
    allowed_roles: Mapped[list[str]] = mapped_column(JSON, default=list)
    default_role: Mapped[str] = mapped_column(String(100))
    notes: Mapped[str] = mapped_column(Text, default="")

    application: Mapped[Application] = relationship(back_populates="policies")


class AccessRequest(Base):
    __tablename__ = "access_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    requester_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"))
    requested_role: Mapped[str | None] = mapped_column(String(100), nullable=True)
    recommended_role: Mapped[str] = mapped_column(String(100))
    granted_role: Mapped[str | None] = mapped_column(String(100), nullable=True)
    justification: Mapped[str] = mapped_column(Text, default="")
    original_text: Mapped[str] = mapped_column(Text, default="")
    ai_explanation: Mapped[str] = mapped_column(Text, default="")
    policy_reasons: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_via: Mapped[str] = mapped_column(String(20), default="form")  # form | agent
    status: Mapped[str] = mapped_column(String(20), default=RequestStatus.PENDING.value, index=True)
    approver_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"), nullable=True)
    decision_comment: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    requester: Mapped[Employee] = relationship(foreign_keys=[requester_id])
    approver: Mapped[Employee | None] = relationship(foreign_keys=[approver_id])
    application: Mapped[Application] = relationship()


class AccessGrant(Base):
    """Access that has been (simulated) provisioned in a target application."""

    __tablename__ = "access_grants"

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"))
    role_name: Mapped[str] = mapped_column(String(100))
    request_id: Mapped[int | None] = mapped_column(ForeignKey("access_requests.id"), nullable=True)
    external_account_id: Mapped[str] = mapped_column(String(100), default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    employee: Mapped[Employee] = relationship(back_populates="grants")
    application: Mapped[Application] = relationship()


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    actor_email: Mapped[str] = mapped_column(String(255))
    action: Mapped[str] = mapped_column(String(100), index=True)
    entity_type: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[str | None] = mapped_column(String(50), nullable=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
