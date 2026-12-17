"""Cross-department impact coordination: a stored analysis of which departments an incident may
concern, and every finding with its supporting evidence (app.intelligence.cross_department).

Each run is a new row (history). The findings are kept one per row so they can be read and
filtered by class and department; the database itself refuses a VERIFIED_DEPENDENCY that is not
CONFIRMED between real assets, a connection claimed by any other class, and a SUPPORTED
possible impact resting on simulated data.
"""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import (
    DepartmentCode,
    ImpactFindingClass,
    ImpactUnknownReason,
    RelationshipBasis,
)
from app.models.types import enum_column, utc_now_column, uuid_pk

if TYPE_CHECKING:
    from app.models.incident import Incident
    from app.models.user import User

DATA_BASES = ("REAL", "SIMULATED", "MIXED", "NONE")
SUPPORT_LEVELS = ("SUPPORTED", "UNVERIFIED")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class ImpactCoordination(Base):
    """One cross-department impact analysis of an incident, run by the central agent."""

    __tablename__ = "impact_coordinations"
    __table_args__ = (
        CheckConstraint(
            "verified_dependencies >= 0 AND spatial_proximities >= 0 "
            "AND possible_impacts >= 0 AND unknowns >= 0",
            name="counts_not_negative",
        ),
        # An incident's analyses, newest first.
        Index("ix_impact_coordinations_incident_id_created_at", "incident_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    incident_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("incidents.id", ondelete="RESTRICT"))
    # Null when Urban ATC ran it without a request.
    requested_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    primary_department: Mapped[DepartmentCode] = mapped_column(
        enum_column(DepartmentCode, "primary_department")
    )
    # Other departments the evidence makes potentially relevant, strongest first.
    relevant_departments: Mapped[list[str]] = mapped_column(JSONB)
    verified_dependencies: Mapped[int] = mapped_column(Integer)
    spatial_proximities: Mapped[int] = mapped_column(Integer)
    possible_impacts: Mapped[int] = mapped_column(Integer)
    unknowns: Mapped[int] = mapped_column(Integer)
    location_available: Mapped[bool] = mapped_column(Boolean)
    uses_simulated_data: Mapped[bool] = mapped_column(Boolean)
    # The analysis without its findings (departments, facilities, search, notes, summary).
    result: Mapped[dict[str, Any]] = mapped_column(JSONB)
    rules_version: Mapped[str] = mapped_column(String(10))
    # Whose data it was built from: CITY or DEPARTMENT:<uuid> (as incident analyses).
    visibility: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[datetime] = utc_now_column()

    incident: Mapped["Incident"] = relationship()
    requester: Mapped["User | None"] = relationship()
    findings: Mapped[list["ImpactFinding"]] = relationship(
        back_populates="coordination", order_by="ImpactFinding.finding_code"
    )

    def __repr__(self) -> str:
        return f"ImpactCoordination(id={self.id!s}, incident_id={self.incident_id!s})"


class ImpactFinding(Base):
    """One finding of a coordination analysis, with its evidence."""

    __tablename__ = "impact_findings"
    __table_args__ = (
        UniqueConstraint("coordination_id", "finding_code"),
        CheckConstraint(
            "finding_class <> 'VERIFIED_DEPENDENCY' "
            "OR (relationship_basis = 'CONFIRMED' AND data_basis = 'REAL')",
            name="verified_dependency_is_real",
        ),
        CheckConstraint(
            "connection_established = (finding_class = 'VERIFIED_DEPENDENCY')",
            name="only_verified_is_connected",
        ),
        CheckConstraint(
            "finding_class <> 'SPATIAL_PROXIMITY' "
            "OR (relationship_basis = 'SPATIAL' AND distance_m IS NOT NULL)",
            name="proximity_is_measured",
        ),
        CheckConstraint(
            "(finding_class = 'UNKNOWN') = (unknown_reason IS NOT NULL)",
            name="unknown_has_reason",
        ),
        CheckConstraint(
            "(finding_class = 'POSSIBLE_IMPACT') = (support_level IS NOT NULL)",
            name="support_level_for_possible_impact",
        ),
        CheckConstraint(
            f"support_level IS NULL OR {_in('support_level', SUPPORT_LEVELS)}",
            name="support_level_values",
        ),
        CheckConstraint(
            "support_level IS DISTINCT FROM 'SUPPORTED' OR data_basis = 'REAL'",
            name="simulated_not_supported",
        ),
        CheckConstraint(_in("data_basis", DATA_BASES), name="data_basis_values"),
        CheckConstraint("distance_m IS NULL OR distance_m >= 0", name="distance_not_negative"),
        # Findings by class and department, across analyses.
        Index("ix_impact_findings_department_finding_class", "department", "finding_class"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    coordination_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("impact_coordinations.id", ondelete="RESTRICT")
    )
    finding_code: Mapped[str] = mapped_column(String(8))  # F001, F002...
    finding_class: Mapped[ImpactFindingClass] = mapped_column(
        enum_column(ImpactFindingClass, "finding_class")
    )
    # The department concerned first (dependent asset, rule target, asset owner); all of them
    # in `departments`.
    department: Mapped[DepartmentCode | None] = mapped_column(
        enum_column(DepartmentCode, "department")
    )
    departments: Mapped[list[str]] = mapped_column(JSONB)
    unknown_reason: Mapped[ImpactUnknownReason | None] = mapped_column(
        enum_column(ImpactUnknownReason, "unknown_reason")
    )
    support_level: Mapped[str | None] = mapped_column(String(20))
    # Asset or place the finding is about, and the other end of a dependency.
    entity_type: Mapped[str | None] = mapped_column(String(30))
    entity_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    entity_reference: Mapped[str | None] = mapped_column(String(100))
    related_entity_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    related_reference: Mapped[str | None] = mapped_column(String(100))
    relationship_basis: Mapped[RelationshipBasis | None] = mapped_column(
        enum_column(RelationshipBasis, "relationship_basis")
    )
    distance_m: Mapped[float | None] = mapped_column(Float)
    connection_established: Mapped[bool] = mapped_column(Boolean)
    data_basis: Mapped[str] = mapped_column(String(10))
    critical_facility: Mapped[bool] = mapped_column(Boolean)
    statement: Mapped[str] = mapped_column(Text)
    # [{kind, detail, source}]: what the finding rests on.
    evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    # subject, related, relationship, supporting finding ids, verification action...
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = utc_now_column()

    coordination: Mapped[ImpactCoordination] = relationship(back_populates="findings")

    def __repr__(self) -> str:
        return f"ImpactFinding(code={self.finding_code!r}, class={self.finding_class!s})"
