"""Coordinated action plans (Phases 06-07 of the Urban ATC backend plan).

A plan turns one central-agent decision (schemas.decision_agent.DecisionResult) into an
ordered, scheduled set of department actions for human approval. It is built deterministically
from that decision, the incident's priority and the subject's schedule, then validated here
before it is stored. AI-written text appears only where it is labelled (`generation.ai_summary`,
risks with `source: "AI"`).

Nothing in a plan is executed by generating it: it starts PENDING_APPROVAL, and only an
administrator's approval lets tasks be created from it.
"""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.models.enums import (
    ActionPlanStatus,
    ApprovalDecision,
    ConfidenceLevel,
    DepartmentCode,
    PlanChangeType,
    PlanPrioritySource,
    PriorityLevel,
    RiskLevel,
    ScheduleTiming,
)
from app.schemas.decision_agent import (
    ActionKind,
    ActionOwner,
    ActionPriority,
    DataReliabilityOut,
    EvidenceItem,
    MissingItem,
)

PLAN_SCHEMA_VERSION = "1.0"


class PlanSubject(BaseModel):
    type: Literal["INCIDENT", "PLANNED_WORK"]
    id: uuid.UUID
    reference: str
    title: str
    department: DepartmentCode
    planned_start: datetime | None = None
    planned_end: datetime | None = None


class RecommendedPriority(BaseModel):
    level: PriorityLevel
    source: PlanPrioritySource = Field(
        description="OVERRIDE (administrator), PRIORITISATION (multi-incident ranking) or "
        "DECISION_RISK (not ranked yet: mapped from the agent decision's risk level)"
    )
    rank: int | None = Field(default=None, description="Rank in the prioritisation run")
    score: float | None = Field(
        default=None, description="Relative ordering score 0-100; not a probability"
    )
    prioritisation_run_id: uuid.UUID | None = None
    override_reason: str | None = None
    emergency: bool = Field(description="Escalated, or flagged for immediate review")
    escalation_level: str | None = None
    reasons: list[str]


class ActionSchedule(BaseModel):
    timing: ScheduleTiming
    not_before: datetime | None = None
    target_by: datetime | None = None
    after_actions: list[str] = Field(default_factory=list)
    basis: str


class PlanAction(BaseModel):
    action_id: str = Field(min_length=1, max_length=20)
    sequence: int = Field(ge=1, description="Suggested execution order, 1 first")
    stage: int = Field(
        ge=1, description="Dependency stage: actions in the same stage can run in parallel"
    )
    department: ActionOwner = Field(description="Responsible department")
    kind: ActionKind
    description: str = Field(min_length=1, max_length=2000)
    reason: str
    priority: ActionPriority
    depends_on: list[str] = Field(default_factory=list)
    verification_required: bool
    verification_requirement: str | None = None
    supporting_evidence: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    schedule: ActionSchedule
    executable: bool = Field(
        description="Can become a field task for the department (not central coordination)"
    )
    instructions: str | None = Field(default=None, description="Administrator instructions")
    source: Literal["AGENT", "ADMINISTRATOR"] = "AGENT"


class ParticipatingDepartment(BaseModel):
    department: DepartmentCode
    role: Literal["PRIMARY", "COORDINATING", "VERIFY_ONLY"]
    reason: str
    action_ids: list[str]


class PlanAlternative(BaseModel):
    alternative_id: str
    conflict_id: str
    description: str
    protects: list[str]
    compromises: list[str]
    recommended: bool


class PlanRisk(BaseModel):
    risk_id: str
    description: str
    precaution: str | None = None
    source: Literal["RULE", "AI"] = "RULE"


class ProposedSchedule(BaseModel):
    basis: Literal["POLICY_RESPONSE_TARGET", "PLANNED_WORK_WINDOW"]
    response_target_hours: int | None = None
    starts_at: datetime | None = None
    respond_by: datetime | None = None
    work_start: datetime | None = None
    work_end: datetime | None = None
    notes: list[str]


class ResourceStatus(BaseModel):
    status: Literal["UNKNOWN"] = "UNKNOWN"
    note: str


class PlanGeneration(BaseModel):
    agent: dict[str, str]
    decision_id: uuid.UUID
    decision_generated_at: datetime
    ai_status: str
    ai_summary: str | None = Field(
        default=None, description="The central agent's AI explanation (AI-generated)"
    )
    generated_at: datetime


class PlanValidation(BaseModel):
    valid: bool
    errors: list[str]
    warnings: list[str]
    validated_at: datetime


class PlanDocument(BaseModel):
    """What is stored in action_plans.plan_content and action_plan_versions.content."""

    schema_version: Literal["1.0"] = PLAN_SCHEMA_VERSION
    subject: PlanSubject
    title: str = Field(max_length=200)
    incident_summary: str
    problem_statement: str
    recommended_priority: RecommendedPriority
    priority_explanation: str
    risk_level: RiskLevel
    confidence_level: ConfidenceLevel
    participating_departments: list[ParticipatingDepartment]
    actions: list[PlanAction]
    execution_order: list[str]
    proposed_schedule: ProposedSchedule
    alternatives: list[PlanAlternative]
    risks_and_precautions: list[PlanRisk]
    supporting_evidence: list[EvidenceItem]
    missing_information: list[MissingItem]
    data_reliability: DataReliabilityOut
    resources: ResourceStatus
    administrator_instructions: list[str] = Field(default_factory=list)
    generation: PlanGeneration
    validation: PlanValidation
    human_approval_required: Literal[True] = True


# ------------------------------------------------------------------------------- API


class GenerateRequest(BaseModel):
    incident_id: uuid.UUID | None = None
    planned_work_id: uuid.UUID | None = None
    decision_id: uuid.UUID | None = Field(
        default=None,
        description="Build from this stored agent decision instead of running the central "
        "agent again. It must be about the same incident or planned work.",
    )

    @model_validator(mode="after")
    def _one_subject(self) -> "GenerateRequest":
        if (self.incident_id is None) == (self.planned_work_id is None):
            raise ValueError("Give exactly one of incident_id or planned_work_id.")
        return self


class ApprovalOut(BaseModel):
    approval_id: uuid.UUID
    decision: ApprovalDecision
    reviewed_by: uuid.UUID | None
    comments: str | None
    created_at: datetime
    reviewed_at: datetime | None


class PlanOut(BaseModel):
    plan_id: uuid.UUID
    plan_number: str
    status: ActionPlanStatus
    version: int
    incident_id: uuid.UUID | None
    planned_work_id: uuid.UUID | None
    priority_level: PriorityLevel | None
    participating_departments: list[DepartmentCode]
    source_decision_id: uuid.UUID | None
    created_by: uuid.UUID | None
    approved_by: uuid.UUID | None
    approved_at: datetime | None
    generated_at: datetime
    updated_at: datetime
    plan: PlanDocument


class PlanSummary(BaseModel):
    plan_id: uuid.UUID
    plan_number: str
    status: ActionPlanStatus
    version: int
    title: str
    subject: PlanSubject
    priority_level: PriorityLevel | None
    emergency: bool
    participating_departments: list[DepartmentCode]
    actions: int
    valid: bool
    warnings: int
    generated_at: datetime
    updated_at: datetime


class PlanList(BaseModel):
    items: list[PlanSummary]
    total: int
    limit: int
    offset: int


class PlanVersionOut(BaseModel):
    version: int
    change_type: PlanChangeType
    created_by: uuid.UUID | None
    reason: str | None
    source_decision_id: uuid.UUID | None
    created_at: datetime
    content: PlanDocument


class PlanHistoryOut(BaseModel):
    plan_id: uuid.UUID
    plan_number: str
    current_version: int
    status: ActionPlanStatus
    versions: list[PlanVersionOut] = Field(description="Oldest first; version 1 is the original")
    approvals: list[ApprovalOut]


# ---------------------------------------------------------------- administrator decisions


class ApproveRequest(BaseModel):
    comments: str | None = Field(default=None, max_length=2000, description="Optional note")


class RejectRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=2000, description="Why the plan is rejected")


class ActionEdit(BaseModel):
    """Changes to one action. Omitted fields stay as they are."""

    action_id: str = Field(min_length=1, max_length=20)
    description: str | None = Field(default=None, min_length=1, max_length=2000)
    department: ActionOwner | None = None
    priority: ActionPriority | None = None
    instructions: str | None = Field(default=None, max_length=2000)
    remove: bool = False


class ModifyRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=2000, description="Why the plan is changed")
    actions: list[ActionEdit] = Field(min_length=1, max_length=50)
