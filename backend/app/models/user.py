import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import RoleCode
from app.models.types import TimestampMixin, enum_column, uuid_pk

if TYPE_CHECKING:
    from app.models.department import Department
    from app.models.incident import Incident
    from app.models.notification import Notification
    from app.models.task import Task


class Role(TimestampMixin, Base):
    """Access level. Seeded by migration; permissions are enforced from Phase 04."""

    __tablename__ = "roles"

    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[RoleCode] = mapped_column(enum_column(RoleCode, "role_code"), unique=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str | None] = mapped_column(Text)

    users: Mapped[list["User"]] = relationship(back_populates="role", passive_deletes="all")

    def __repr__(self) -> str:
        return f"Role(code={self.code!s})"


class User(TimestampMixin, Base):
    """A person using Urban ATC. Signs in with email or employee ID and a password, whose scrypt
    hash is stored in `password_hash`; the server then issues its own tokens. Role and department
    are read from here, never from the client or token claims. Deactivate users (is_active)
    instead of deleting them, so their reports, decisions and audit history stay attributable."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("email = lower(email)", name="email_lowercase"),
        CheckConstraint(
            "email ~ '^[^@[:space:]]+@[^@[:space:]]+[.][^@[:space:]]+$'", name="email_format"
        ),
        CheckConstraint(
            "firebase_uid IS NULL OR char_length(btrim(firebase_uid)) > 0",
            name="firebase_uid_not_blank",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    # Staff number printed on the ID card (e.g. WM-10482); the mobile app signs in with it.
    employee_id: Mapped[str] = mapped_column(String(20), unique=True)
    full_name: Mapped[str] = mapped_column(String(150))
    # Stored lower-case so the unique constraint is case-insensitive.
    email: Mapped[str] = mapped_column(String(254), unique=True)
    # Legacy external identity (no longer used to sign in).
    firebase_uid: Mapped[str | None] = mapped_column(String(128), unique=True)
    phone_number: Mapped[str | None] = mapped_column(String(20))
    # scrypt hash (app.auth.passwords). Null: the account cannot sign in yet.
    password_hash: Mapped[str | None] = mapped_column(String(255))
    # Null for central administrators, who work across departments.
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT"), index=True
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("roles.id", ondelete="RESTRICT"), index=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"), default=True)

    department: Mapped["Department | None"] = relationship(back_populates="users")
    role: Mapped["Role"] = relationship(back_populates="users")
    reported_incidents: Mapped[list["Incident"]] = relationship(
        back_populates="reporter", passive_deletes="all"
    )
    assigned_tasks: Mapped[list["Task"]] = relationship(
        back_populates="assignee", passive_deletes="all"
    )
    notifications: Mapped[list["Notification"]] = relationship(
        back_populates="recipient", passive_deletes="all"
    )

    def __repr__(self) -> str:
        return f"User(employee_id={self.employee_id!r})"
