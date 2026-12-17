"""UrbanATCDecisionAgent: the single central decision agent of Urban ATC (Phase 11).

One agent for all four departments (Water, Roads & Traffic, Electricity, Waste). It does not
replace the incident intelligence of Phases 09-10; it builds on it:

    incident  ->  incident intelligence (classification, Gemini reading of the report,
                  GIS + dependency + rule cascade, confidence, risk)          existing, reused
              +   overlapping planned works and active incidents nearby       PostGIS
              +   dataset coverage per department                             shared state
              ->  decision engine (department playbooks, involvement, conflicts,
                  priority rules)                                             deterministic
              ->  Gemini explanation of that decision                         AI, optional
              ->  stored AgentDecision (history), audited                     PostgreSQL

    planned work -> dependency graph around the work zone, important places, overlapping works
                    and incidents in its time window, coordination requirements -> the same
                    engine, explanation and storage. It never approves or rejects the work.

    all open incidents -> stored analyses and decisions (reused, nothing re-run) -> transparent
                    weighted priority score, safety rules and ranking (priority_rules)
                    -> stored PriorityRun. Deterministic; no AI call. It never changes an
                    incident.
                    -> deterministic escalation rules (escalation_rules), human safety first;
                    escalations stored, audited and notified to administrators. Also checked
                    for one incident right after its automatic analysis.

    one incident's priority -> deterministic explanation (factors, rules, data issues, override,
                    escalation) -> optional Gemini explanation of that evidence (it cannot
                    change the priority or an escalation)

    cross-department impacts -> the same first-order search (PostGIS) and cascade (declared
                    dependency chains, rules) -> findings classed VERIFIED_DEPENDENCY /
                    SPATIAL_PROXIMITY / POSSIBLE_IMPACT / UNKNOWN and the relevance of each of
                    the four departments (cross_department) -> stored ImpactCoordination with
                    its findings and evidence. Run on request, and as part of every incident
                    decision, which carries its summary. Proximity never counts as a
                    connection; no AI is involved.

    action plan -> this agent's decision (new run or stored) + the incident's current priority
                    (override > prioritisation > risk level) -> plan_rules: ordered dependency
                    stages, policy response targets or the work's recorded window, alternatives,
                    risks, validation -> stored ActionPlan PENDING_APPROVAL with every version
                    kept. Never approved or executed by the agent.

The agent recommends; it never executes anything. Every decision starts PENDING review and is
marked execution_status NOT_EXECUTED. Gemini only interprets report text (existing step) and
explains the finished decision; it cannot add actions, impacts or facts.

Visibility follows the incident analyses: the agent sees what the caller may see, and a
decision is stored with the caller's visibility (CITY or DEPARTMENT:<id>), so department staff
never read a decision built from records outside their access.
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import cast, func, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.core.logging import get_logger
from app.core.security import (
    AccessScope,
    AuthenticatedUser,
    Permission,
    ensure_record_access,
    scope_filter,
)
from app.gis import queries
from app.gis.dependencies import Dependency
from app.gis.queries import asset_visibility
from app.intelligence import (
    decision_explainer,
    decision_rules,
    impact_coordination,
    prioritisation,
    service,
)
from app.intelligence.decision_explainer import DecisionExplainer
from app.intelligence.gemini import IncidentInterpreter
from app.intelligence.priority_rules import PriorityConfig
from app.models import (
    ActionPlan,
    AgentDecision,
    AuditLog,
    Department,
    EscalationEvent,
    ImpactCoordination,
    Incident,
    InfrastructureAsset,
    PlannedWork,
    PriorityRun,
)
from app.models.enums import (
    ApprovalDecision,
    DecisionType,
    EntityType,
    EscalationTrigger,
    RelationshipType,
)
from app.models.types import SRID
from app.schemas.decision_agent import DecisionResult
from app.services import (
    dependency_graph,
    impact_service,
    incident_service,
    planned_work_service,
    urban_state,
)
from app.services.incident_service import IncidentFilters

logger = get_logger(__name__)

_GEOGRAPHY = Geography(srid=SRID)
GENERATED = "AGENT_DECISION_GENERATED"
RULE_BASED_ONLY = "RULE_BASED_ONLY"
MAX_ACTIVITIES = 25
DETERMINISTIC_FIELDS = [
    "summary",
    "primary_department",
    "involved_departments",
    "incident_understanding (except ai_detected_problem)",
    "identified_impacts and the status lists",
    "overlapping_activities",
    "recommended_actions",
    "action_reasons",
    "supporting_evidence",
    "data_reliability",
    "conflicts",
    "priority_rules",
    "risk_level",
    "confidence_level",
    "missing_information items with source RULE",
    "human_review_reasons",
    "cross_department (from the stored cross-department impact analysis)",
]
AI_FIELDS = [
    "ai_explanation",
    "incident_understanding.ai_detected_problem (from the incident analysis)",
    "missing_information items with source AI (from the incident analysis)",
]


class UrbanATCDecisionAgent:
    """The central agent. One instance serves every department; built once at startup."""

    NAME = "UrbanATCDecisionAgent"
    VERSION = "1.0"
    DEPARTMENTS = tuple(decision_rules.DEPARTMENT_NAMES)

    def __init__(
        self,
        *,
        interpreter: IncidentInterpreter | None,
        explainer: DecisionExplainer | None,
        radius_m: float = 200,
        place_radius_m: float = 500,
        activity_horizon: timedelta = timedelta(days=7),
        priority_config: PriorityConfig | None = None,
    ) -> None:
        self.interpreter = interpreter
        self.explainer = explainer
        self.priority_config = priority_config or PriorityConfig()
        self.radius_m = radius_m
        self.place_radius_m = place_radius_m
        self.activity_horizon = activity_horizon

    @property
    def signature(self) -> dict[str, str]:
        return {"name": self.NAME, "version": self.VERSION}

    @property
    def identity(self) -> dict[str, str]:
        return {
            "name": self.NAME,
            "version": self.VERSION,
            "departments": ", ".join(self.DEPARTMENTS),
            "role": "Analyses and recommends. Never executes operational actions.",
        }

    # ------------------------------------------------------------------------ incidents

    def decide_incident(
        self,
        session: Session,
        user: AuthenticatedUser,
        incident_id: uuid.UUID,
        *,
        dependencies: Sequence[Dependency],
    ) -> AgentDecision:
        """Coordinated response recommendation for an incident (SUBMISSION_REVIEW)."""
        # The existing incident intelligence: permission checks, cascade, risk, confidence and
        # the Gemini interpretation of the report (reused when the report is unchanged).
        analysis_row = service.analyze(
            session,
            user,
            incident_id,
            interpreter=self.interpreter,
            dependencies=dependencies,
            radius_m=self.radius_m,
            place_radius_m=self.place_radius_m,
        )
        analysis = analysis_row.analysis_result
        now = datetime.now(UTC)
        coverage = dataset_coverage(session, user)
        # Cross-department impacts (verified dependencies vs proximity), stored with the
        # decision that cites them.
        coordination = impact_coordination.coordinate(
            session,
            user,
            incident_id,
            dependencies=dependencies,
            coverage=coverage,
            radius_m=self.radius_m,
            place_radius_m=self.place_radius_m,
            agent=self.signature,
            now=now,
        )
        _, geometry = dependency_graph.load_center(session, user, incident_id)
        activities = nearby_activities(
            session,
            user,
            geometry,
            radius_m=self.radius_m,
            start=now,
            end=now + self.activity_horizon,
            exclude=[incident_id],
        )
        content = decision_rules.build_incident_decision(
            decision_rules.IncidentContext(
                analysis=analysis,
                activities=activities,
                coverage=coverage,
                access_limited=user.scope is not AccessScope.CITY,
            )
        )
        ai_result = analysis["ai_interpretation"].get("result") or {}
        content["incident_understanding"]["ai_detected_problem"] = ai_result.get("detected_problem")
        content["cross_department"] = impact_coordination.decision_block(coordination)
        return self._store(
            session,
            user,
            decision_type=DecisionType.INCIDENT_RESPONSE,
            subject_id=incident_id,
            analysis_id=analysis_row.id,
            content=content,
            now=now,
            sources={
                "incident_analysis_id": str(analysis_row.id),
                "incident_analysis_ai_status": analysis["ai_interpretation"]["status"],
                "impact_coordination_id": str(coordination.id),
                "cascade_rules_evaluated": analysis["sources_used"]["rules_evaluated"],
                "dependency_config_entries": len(dependencies),
                "asset_radius_m": self.radius_m,
                "place_radius_m": self.place_radius_m,
                "activity_window": [now.isoformat(), (now + self.activity_horizon).isoformat()],
            },
        )

    def coordinate_departments(
        self,
        session: Session,
        user: AuthenticatedUser,
        incident_id: uuid.UUID,
        *,
        dependencies: Sequence[Dependency],
        now: datetime | None = None,
    ) -> ImpactCoordination:
        """Cross-department impact analysis of an incident (SUBMISSION_REVIEW): which of the
        four departments it may concern, separating verified dependencies from proximity,
        possible impacts and unknowns, each with its evidence. Stored; nothing is executed."""
        row = impact_coordination.coordinate(
            session,
            user,
            incident_id,
            dependencies=dependencies,
            coverage=dataset_coverage(session, user),
            radius_m=self.radius_m,
            place_radius_m=self.place_radius_m,
            agent=self.signature,
            now=now,
        )
        session.commit()
        return row

    # --------------------------------------------------------------------- planned work

    def analyze_planned_work(
        self,
        session: Session,
        user: AuthenticatedUser,
        work_id: uuid.UUID,
        *,
        dependencies: Sequence[Dependency],
    ) -> AgentDecision:
        """Preflight coordination of planned work (SUBMISSION_REVIEW). Never an approval."""
        work = planned_work_service.get_visible(session, user, work_id)
        ensure_record_access(user, Permission.SUBMISSION_REVIEW, department_id=work.department_id)
        now = datetime.now(UTC)

        result = dependency_graph.entity_graph(
            session, user, work.id, radius_m=self.radius_m, dependencies=dependencies
        )
        graph, center = result.graph, result.center
        nearby = [
            {**graph.nodes[target], "distance_meters": edge["distance_m"]}
            for _, target, edge in graph.out_edges(work.id, data=True)
            if edge["relationship_type"] == RelationshipType.SPATIAL_PROXIMITY
        ]
        nearby.sort(key=lambda a: (a["distance_meters"], str(a["reference"])))
        dependents, seen = [], set()
        for asset in nearby:
            for dependent_id, edge in dependency_graph.dependents_of(graph, asset["entity_id"]):
                if (dependent_id, asset["entity_id"]) in seen:
                    continue
                seen.add((dependent_id, asset["entity_id"]))
                dependents.append(
                    {
                        "entity": graph.nodes[dependent_id],
                        "via": asset,
                        "basis": str(edge["basis"]),
                        "explanation": edge["explanation"],
                    }
                )

        places = []
        if center["location"] is not None:
            for place in queries.nearby_places(
                session,
                latitude=center["location"]["latitude"],
                longitude=center["location"]["longitude"],
                radius_m=self.place_radius_m,
                categories=impact_service.IMPORTANT_PLACES,
                limit=20,
            ):
                places.append(
                    {
                        **impact_service.place_record(place, now),
                        "distance_meters": place["distance_m"],
                    }
                )

        _, geometry = dependency_graph.load_center(session, user, work.id)
        activities = nearby_activities(
            session,
            user,
            geometry,
            radius_m=self.radius_m,
            start=work.planned_start,
            end=work.planned_end,
            exclude=[work.id],
        )
        content = decision_rules.build_planned_work_decision(
            decision_rules.WorkContext(
                work={
                    **center,
                    "description": work.description,
                    "coordination_requirements": list(work.coordination_requirements),
                    "location_description": work.location_description,
                },
                nearby_assets=nearby,
                dependents=dependents,
                places=places,
                activities=activities,
                coverage=dataset_coverage(session, user),
                access_limited=user.scope is not AccessScope.CITY,
                radius_m=self.radius_m,
                now=now,
            )
        )
        return self._store(
            session,
            user,
            decision_type=DecisionType.PLANNED_WORK_PREFLIGHT,
            subject_id=work.id,
            analysis_id=None,
            content=content,
            now=now,
            sources={
                "dependency_config_entries": len(dependencies),
                "omitted_relationships": result.omitted_relationships,
                "asset_radius_m": self.radius_m,
                "place_radius_m": self.place_radius_m,
                "activity_window": [
                    work.planned_start.isoformat(),
                    work.planned_end.isoformat(),
                ],
            },
        )

    # ----------------------------------------------------------------- prioritisation

    def prioritise_incidents(
        self,
        session: Session,
        user: AuthenticatedUser,
        filters: IncidentFilters,
        *,
        now: datetime | None = None,
    ) -> PriorityRun:
        """Evaluate every open incident in scope together and rank them (SUBMISSION_REVIEW).
        Reuses the stored analyses and decisions; runs no analysis and calls no AI."""
        return prioritisation.prioritise(
            session, user, filters, config=self.priority_config, now=now
        )

    # ---------------------------------------------------------------- action plans

    def generate_action_plan(
        self,
        session: Session,
        user: AuthenticatedUser,
        *,
        incident_id: uuid.UUID | None = None,
        planned_work_id: uuid.UUID | None = None,
        decision_id: uuid.UUID | None = None,
        dependencies: Sequence[Dependency],
        now: datetime | None = None,
    ) -> ActionPlan:
        """One coordinated action plan for an incident or planned work: this agent's decision
        (a new run, or the stored `decision_id`) plus the incident's current priority, turned
        into ordered, scheduled, validated department actions (plan_rules). Stored
        PENDING_APPROVAL with its version history; never approved or executed here."""
        from app.services import action_plan_service  # imports this module

        return action_plan_service.generate(
            session,
            user,
            self,
            incident_id=incident_id,
            planned_work_id=planned_work_id,
            decision_id=decision_id,
            dependencies=dependencies,
            now=now,
        )

    # ------------------------------------------------------- escalation and explanation

    def check_escalation(
        self,
        session: Session,
        incident_id: uuid.UUID,
        *,
        trigger: EscalationTrigger = EscalationTrigger.ANALYSIS,
        now: datetime | None = None,
    ) -> list[EscalationEvent]:
        """Check one incident against the deterministic escalation rules at once (after its
        automatic analysis, or at submission) and record any escalation. No AI is involved."""
        return prioritisation.check_incident(
            session, incident_id, config=self.priority_config, trigger=trigger, now=now
        )

    def explain_priority(
        self,
        session: Session,
        user: AuthenticatedUser,
        incident_id: uuid.UUID,
        *,
        include_ai: bool = True,
        now: datetime | None = None,
    ) -> prioritisation.Explanation:
        """Why the incident has its priority (deterministic), with the agent's AI explanation
        of that evidence when Gemini is configured; the AI part cannot change anything."""
        return prioritisation.explain(
            session,
            user,
            incident_id,
            explainer=self.explainer,
            include_ai=include_ai,
            now=now,
        )

    # -------------------------------------------------------------------------- storage

    def _store(
        self,
        session: Session,
        user: AuthenticatedUser,
        *,
        decision_type: DecisionType,
        subject_id: uuid.UUID,
        analysis_id: uuid.UUID | None,
        content: dict[str, Any],
        now: datetime,
        sources: dict[str, Any],
    ) -> AgentDecision:
        ai = decision_explainer.explain(self.explainer, content)
        decision_id = uuid.uuid4()
        incident = decision_type is DecisionType.INCIDENT_RESPONSE
        result = {
            **content,
            "decision_id": decision_id,
            "decision_type": decision_type,
            "agent": self.signature,
            "incident_id": subject_id if incident else None,
            "planned_work_id": None if incident else subject_id,
            "source_analysis_id": analysis_id,
            "human_review_required": True,
            "execution_status": "NOT_EXECUTED",
            "ai_explanation": ai,
            "result_sources": {"deterministic": DETERMINISTIC_FIELDS, "ai_generated": AI_FIELDS},
            "sources_used": {
                **sources,
                "explanation_model": self.explainer.model_name if self.explainer else None,
                "visibility": service.visibility_of(user),
            },
            "generated_at": now,
        }
        stored = DecisionResult.model_validate(result).model_dump(mode="json")
        row = AgentDecision(
            id=decision_id,
            decision_type=decision_type,
            incident_id=subject_id if incident else None,
            planned_work_id=None if incident else subject_id,
            source_analysis_id=analysis_id,
            requested_by=user.user_id,
            decision_result=stored,
            risk_level=content["risk_level"],
            immediate_review_required=content["immediate_review_required"],
            model_name=ai["model_name"] if ai["status"] == "SUCCEEDED" else RULE_BASED_ONLY,
            ai_status=ai["status"],
            visibility=service.visibility_of(user),
            # Waits for an administrator; the approval workflow (next phase) records it.
            review_status=ApprovalDecision.PENDING,
        )
        session.add(row)
        session.add(
            AuditLog(
                actor_id=user.user_id,
                action=GENERATED,
                entity_type=EntityType.INCIDENT if incident else EntityType.PLANNED_WORK,
                entity_id=subject_id,
                new_values={
                    "decision_id": str(decision_id),
                    "decision_type": decision_type.value,
                    "risk_level": str(content["risk_level"]),
                    "actions": len(content["recommended_actions"]),
                    "conflicts": len(content["conflicts"]),
                    "ai_status": ai["status"],
                    "executed": False,
                },
            )
        )
        session.commit()
        return row


def build_agent(
    interpreter: IncidentInterpreter | None,
    explainer: DecisionExplainer | None,
    priority_config: PriorityConfig | None = None,
) -> UrbanATCDecisionAgent:
    return UrbanATCDecisionAgent(
        interpreter=interpreter, explainer=explainer, priority_config=priority_config
    )


# ------------------------------------------------------------------------ data gathering


def dataset_coverage(session: Session, user: AuthenticatedUser) -> dict[str, dict[str, int]]:
    """Visible infrastructure records per department and data source, city-wide."""
    rows = session.execute(
        select(Department.code, InfrastructureAsset.data_source, func.count())
        .join(Department, InfrastructureAsset.department_id == Department.id)
        .where(asset_visibility(user))
        .group_by(Department.code, InfrastructureAsset.data_source)
    )
    coverage: dict[str, dict[str, int]] = {}
    for code, source, count in rows:
        coverage.setdefault(str(code), {})[source] = count
    return coverage


def nearby_activities(
    session: Session,
    user: AuthenticatedUser,
    geometry: Any,
    *,
    radius_m: float,
    start: datetime,
    end: datetime,
    exclude: Sequence[uuid.UUID],
) -> list[dict[str, Any]]:
    """Planned works (not closed) whose schedule overlaps [start, end], and active incidents,
    within `radius_m` of `geometry`. Only records the user may see."""
    center = cast(geometry, _GEOGRAPHY)
    work_geometry = cast(func.coalesce(PlannedWork.geometry, PlannedWork.location), _GEOGRAPHY)
    incident_geometry = cast(func.coalesce(Incident.geometry, Incident.location), _GEOGRAPHY)
    works = dict(
        session.execute(
            select(PlannedWork.id, func.ST_Distance(work_geometry, center))
            .where(
                scope_filter(
                    user,
                    department_column=PlannedWork.department_id,
                    owner_columns=[PlannedWork.submitted_by],
                ),
                PlannedWork.id.not_in(exclude),
                PlannedWork.status.not_in(urban_state.CLOSED_WORK),
                PlannedWork.planned_start <= end,
                PlannedWork.planned_end >= start,
                func.ST_DWithin(work_geometry, center, radius_m),
            )
            .limit(MAX_ACTIVITIES)
        ).all()
    )
    incidents = dict(
        session.execute(
            select(Incident.id, func.ST_Distance(incident_geometry, center))
            .where(
                scope_filter(
                    user,
                    department_column=Incident.department_id,
                    owner_columns=[Incident.reported_by],
                ),
                Incident.id.not_in(exclude),
                Incident.status.not_in(urban_state.CLOSED_INCIDENT),
                func.ST_DWithin(incident_geometry, center, radius_m),
            )
            .limit(MAX_ACTIVITIES)
        ).all()
    )
    activities = []
    for entity_type, distances, column in (
        (EntityType.PLANNED_WORK, works, PlannedWork.id),
        (EntityType.INCIDENT, incidents, Incident.id),
    ):
        if not distances:
            continue
        for record in urban_state.records_for(
            session, user, entity_type, [column.in_(sorted(distances))]
        ):
            activities.append(
                {
                    "entity_type": entity_type.value,
                    "entity_id": record["entity_id"],
                    "reference": record["reference"],
                    "title": record["name"],
                    "category": str(record["category"]),
                    "department": str(record["department"]["code"]),
                    "status": str(record["status"]),
                    "severity": str(record["severity"]) if record.get("severity") else None,
                    "distance_meters": round(float(distances[record["entity_id"]]), 1),
                    "planned_start": record.get("planned_start"),
                    "planned_end": record.get("planned_end"),
                    "reliability_status": str(record["reliability"]["status"]),
                }
            )
    activities.sort(key=lambda a: (a["distance_meters"], a["reference"]))
    return activities


# ----------------------------------------------------------------------- reading history


def _visible(user: AuthenticatedUser) -> Any:
    if user.scope is AccessScope.CITY:
        return None
    return AgentDecision.visibility == service.visibility_of(user)


def _subject_department(session: Session, row: AgentDecision) -> uuid.UUID:
    if row.incident_id is not None:
        subject = session.get(Incident, row.incident_id)
    else:
        subject = session.get(PlannedWork, row.planned_work_id)
    assert subject is not None  # noqa: S101 (foreign key)
    return subject.department_id


def get_decision(
    session: Session, user: AuthenticatedUser, decision_id: uuid.UUID
) -> AgentDecision:
    row = session.get(AgentDecision, decision_id)
    if row is None:
        raise NotFoundError("Decision not found.")
    ensure_record_access(
        user, Permission.SUBMISSION_REVIEW, department_id=_subject_department(session, row)
    )
    if user.scope is not AccessScope.CITY and row.visibility != service.visibility_of(user):
        # Built from data outside the caller's visibility: do not reveal it.
        raise NotFoundError("Decision not found.")
    return row


def history(
    session: Session,
    user: AuthenticatedUser,
    *,
    incident_id: uuid.UUID | None = None,
    planned_work_id: uuid.UUID | None = None,
    limit: int,
    offset: int,
) -> tuple[list[AgentDecision], int]:
    if incident_id is not None:
        subject: Any = incident_service.get_visible(session, user, incident_id)
        filters = [AgentDecision.incident_id == subject.id]
    else:
        assert planned_work_id is not None  # noqa: S101
        subject = planned_work_service.get_visible(session, user, planned_work_id)
        filters = [AgentDecision.planned_work_id == subject.id]
    ensure_record_access(user, Permission.SUBMISSION_REVIEW, department_id=subject.department_id)
    if (clause := _visible(user)) is not None:
        filters.append(clause)
    total = session.scalar(select(func.count()).select_from(AgentDecision).where(*filters))
    rows = session.scalars(
        select(AgentDecision)
        .where(*filters)
        .order_by(AgentDecision.created_at.desc(), AgentDecision.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return list(rows), total or 0
