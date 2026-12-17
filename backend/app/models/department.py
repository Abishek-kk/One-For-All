import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import DepartmentCode
from app.models.types import TimestampMixin, enum_column, uuid_pk

if TYPE_CHECKING:
    from app.models.asset import InfrastructureAsset
    from app.models.user import User


class Department(TimestampMixin, Base):
    """One of the four city departments Urban ATC coordinates. Seeded by migration."""

    __tablename__ = "departments"

    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[DepartmentCode] = mapped_column(
        enum_column(DepartmentCode, "department_code"), unique=True
    )
    name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"), default=True)

    users: Mapped[list["User"]] = relationship(back_populates="department", passive_deletes="all")
    assets: Mapped[list["InfrastructureAsset"]] = relationship(
        back_populates="department", passive_deletes="all"
    )

    def __repr__(self) -> str:
        return f"Department(code={self.code!s})"
