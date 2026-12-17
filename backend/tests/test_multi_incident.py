"""Multi-incident management: shared incident filters, the list prepared for the central
decision agent, and safe handling of missing or incomplete analyses. No database: services are
called with no session (they fail before any query) or monkeypatched. The SQL itself is covered
by tests/integration/test_multi_incident.py."""

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql

from app.auth.dependencies import get_current_user
from app.core.exceptions import PermissionDeniedError, UnprocessableError
from app.db.session import get_db
from app.intelligence import service as intelligence
from app.models.enums import (
    DepartmentCode,
    IncidentLifecycle,
    IncidentStatus,
    RoleCode,
    Severity,
)
from app.services import incident_service, multi_incident_service, urban_state
from app.services.incident_service import (
    LIFECYCLE_STATUSES,
    IncidentFilters,
    filter_clauses,
    lifecycle_of,
    time_bound,
)
from app.services.multi_incident_service import Related, analysis_snapshot, assemble
from tests.auth_helpers import ELECTRICITY_ID, WATER_ID, make_user
from tests.test_intelligence_automatic import fake_incident

L = IncidentLifecycle
S = IncidentStatus
NOW = datetime(2026, 12, 17, 10, 0, tzinfo=UTC)
LIST = "/api/v1/decision-agent/incidents"


def incident(**overrides: Any) -> SimpleNamespace:
    return fake_incident(**{"id": uuid.uuid4(), **overrides})


def complete_result(**overrides: Any) -> dict[str, Any]:
    result: dict[str, Any] = {
        "detected_category": "PIPELINE_LEAKAGE",
        "primary_department": "WATER",
        "affected_departments": [
            {"department": "WATER", "status": "CONFIRMED"},
            {"department": "ELECTRICITY", "status": "POTENTIAL"},
            {"department": "ROADS_TRAFFIC", "status": "UNKNOWN"},
        ],
        "risk_level": "HIGH",
        "confidence_level": "MEDIUM",
        "requires_immediate_human_review": True,
        "ai_interpretation": {"status": "SUCCEEDED"},
    }
    result.update(overrides)
    return result


def analysis(
    incident_id: uuid.UUID, result: Any = None, created_at: datetime = NOW
) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid.uuid4(),
        incident_id=incident_id,
        analysis_result=complete_result() if result is None else result,
        analysis_status="COMPLETED",
        review_status="PENDING_REVIEW",
        created_at=created_at,
    )


# ------------------------------------------------------------------- lifecycle groups


def test_every_status_is_in_exactly_one_lifecycle_group() -> None:
    groups = [LIFECYCLE_STATUSES[g] for g in (L.PENDING, L.ACTIVE, L.CLOSED)]
    for status in IncidentStatus:
        assert sum(status in group for group in groups) == 1, status
    assert LIFECYCLE_STATUSES[L.UNRESOLVED] == groups[0] | groups[1]
    assert LIFECYCLE_STATUSES[L.ALL] == frozenset(IncidentStatus)


def test_closed_lifecycle_matches_what_the_urban_state_treats_as_closed() -> None:
    assert LIFECYCLE_STATUSES[L.CLOSED] == urban_state.CLOSED_INCIDENT


@pytest.mark.parametrize(
    ("status", "lifecycle"),
    [(S.REPORTED, L.PENDING), (S.UNDER_REVIEW, L.PENDING), (S.IN_PROGRESS, L.ACTIVE)]
    + [(S.VERIFIED, L.ACTIVE), (S.RESOLVED, L.CLOSED), (S.REJECTED, L.CLOSED)],
)
def test_lifecycle_of(status: IncidentStatus, lifecycle: IncidentLifecycle) -> None:
    assert lifecycle_of(status) is lifecycle


# --------------------------------------------------------------------------- filters


@pytest.mark.parametrize(
    ("kwargs", "code"),
    [
        (
            {"reported_from": NOW, "reported_to": NOW - timedelta(days=1)},
            "invalid_date_range",
        ),
        ({"lifecycle": L.CLOSED, "statuses": [S.REPORTED]}, "status_outside_lifecycle"),
        ({"lifecycle": L.UNRESOLVED, "statuses": [S.RESOLVED]}, "status_outside_lifecycle"),
        ({"latitude": 13.0}, "incomplete_location_filter"),
        ({"latitude": 13.0, "longitude": 80.2}, "incomplete_location_filter"),
        ({"latitude": 95.0, "longitude": 80.2, "radius_m": 100}, "invalid_location"),
        ({"latitude": 13.0, "longitude": 190.0, "radius_m": 100}, "invalid_location"),
        ({"latitude": 13.0, "longitude": 80.2, "radius_m": 0}, "invalid_radius"),
        ({"latitude": 13.0, "longitude": 80.2, "radius_m": 20_001}, "invalid_radius"),
        (
            {"latitude": 13.0, "longitude": 80.2, "radius_m": 100, "bbox": "80,13,81,14"},
            "conflicting_location_filters",
        ),
        ({"bbox": "80,13,81"}, "invalid_bbox"),
        ({"bbox": "81,13,80,14"}, "invalid_bbox"),
        ({"bbox": "a,b,c,d"}, "invalid_bbox"),
    ],
)
def test_invalid_filters_are_rejected(kwargs: dict[str, Any], code: str) -> None:
    with pytest.raises(UnprocessableError) as caught:
        IncidentFilters.build(**kwargs)
    assert caught.value.code == code
    assert caught.value.message


def test_filters_are_normalised_and_echoed() -> None:
    filters = IncidentFilters.build(
        lifecycle=L.UNRESOLVED,
        statuses=[S.VERIFIED, S.REPORTED, S.VERIFIED],
        departments=[DepartmentCode.WATER, DepartmentCode.WATER],
        severities=[Severity.HIGH],
        reported_from=datetime(2026, 12, 1),  # naive: UTC
        latitude=13.0,
        longitude=80.2,
        radius_m=500,
    )
    assert filters.statuses == (S.VERIFIED, S.REPORTED)
    assert filters.departments == (DepartmentCode.WATER,)
    assert filters.reported_from == datetime(2026, 12, 1, tzinfo=UTC)
    echoed = filters.as_dict()
    assert echoed["statuses"] == [S.REPORTED, S.VERIFIED]
    assert echoed["near"] == {"latitude": 13.0, "longitude": 80.2, "radius_m": 500}
    assert echoed["bbox"] is None
    # Without explicit statuses, the lifecycle's statuses are echoed.
    pending = IncidentFilters.build(lifecycle=L.PENDING).as_dict()
    assert pending["statuses"] == sorted(LIFECYCLE_STATUSES[L.PENDING])
    assert IncidentFilters.build(bbox="80.2,13.0,80.3,13.1").as_dict()["bbox"] == [
        80.2,
        13.0,
        80.3,
        13.1,
    ]


def sql(user_role: RoleCode, filters: IncidentFilters) -> str:
    user = make_user(user_role)
    return " AND ".join(
        str(clause.compile(dialect=postgresql.dialect()))
        for clause in filter_clauses(user, filters)
    )


def test_filter_clauses_always_limit_to_the_callers_scope() -> None:
    assert "incidents.department_id = " in sql(RoleCode.DEPARTMENT_ADMIN, IncidentFilters())
    assert "incidents.reported_by = " in sql(RoleCode.FIELD_WORKER, IncidentFilters())
    # Central administrators: the whole city, and no status clause for ALL.
    assert sql(RoleCode.CENTRAL_ADMIN, IncidentFilters()) == "true"


def test_filter_clauses_translate_every_filter() -> None:
    text = sql(
        RoleCode.CENTRAL_ADMIN,
        IncidentFilters.build(
            lifecycle=L.UNRESOLVED,
            department_ids=[WATER_ID],
            departments=[DepartmentCode.ELECTRICITY],
            severities=[Severity.CRITICAL],
            reported_from=NOW - timedelta(days=7),
            reported_to=NOW,
            latitude=13.0,
            longitude=80.2,
            radius_m=250,
        ),
    )
    assert "incidents.status IN" in text
    assert "incidents.department_id IN" in text
    assert "departments.code IN" in text
    assert "incidents.severity IN" in text
    assert "incidents.reported_at >=" in text and "incidents.reported_at <=" in text
    assert "ST_DWithin" in text and "coalesce(incidents.geometry, incidents.location)" in text
    box = sql(RoleCode.CENTRAL_ADMIN, IncidentFilters.build(bbox="80.2,13.0,80.3,13.1"))
    assert "ST_Intersects" in box


@pytest.mark.parametrize(
    ("value", "end_of_day", "expected"),
    [
        ("2026-12-17", False, datetime(2026, 12, 17, tzinfo=UTC)),
        ("2026-12-17", True, datetime(2026, 12, 17, 23, 59, 59, 999999, tzinfo=UTC)),
        ("2026-12-17T06:30:00Z", True, datetime(2026, 12, 17, 6, 30, tzinfo=UTC)),
        ("2026-12-17T06:30:00", False, datetime(2026, 12, 17, 6, 30, tzinfo=UTC)),
        (
            "2026-12-17T12:00:00+05:30",
            False,
            datetime(2026, 12, 17, 6, 30, tzinfo=UTC),
        ),
    ],
)
def test_time_bound(value: str, end_of_day: bool, expected: datetime) -> None:
    assert time_bound(value, name="reported_to", end_of_day=end_of_day) == expected


@pytest.mark.parametrize("value", ["yesterday", "2026-13-01", "17-12-2026", ""])
def test_time_bound_rejects_other_text(value: str) -> None:
    with pytest.raises(UnprocessableError) as caught:
        time_bound(value, name="reported_from", end_of_day=False)
    assert caught.value.code == "invalid_date"
    assert "reported_from" in caught.value.message


# ------------------------------------------------------------- analysis snapshot (safe)


def test_complete_analysis_has_no_issues() -> None:
    row = analysis(uuid.uuid4())
    snapshot, issues = analysis_snapshot(row, NOW - timedelta(minutes=5))  # type: ignore[arg-type]
    assert issues == []
    assert snapshot["detected_category"] == "PIPELINE_LEAKAGE"
    assert snapshot["primary_department"] is DepartmentCode.WATER
    # Departments with an UNKNOWN impact are not listed as affected.
    assert snapshot["affected_departments"] == [DepartmentCode.WATER, DepartmentCode.ELECTRICITY]
    assert snapshot["requires_immediate_human_review"] is True
    assert snapshot["ai_status"] == "SUCCEEDED"
    assert snapshot["stale"] is False


def test_unknown_category_is_a_valid_outcome() -> None:
    row = analysis(uuid.uuid4(), complete_result(detected_category="UNKNOWN"))
    snapshot, issues = analysis_snapshot(row, None)  # type: ignore[arg-type]
    assert issues == [] and snapshot["detected_category"] == "UNKNOWN"


def test_analysis_older_than_the_incident_is_stale() -> None:
    row = analysis(uuid.uuid4(), created_at=NOW - timedelta(hours=1))
    snapshot, issues = analysis_snapshot(row, NOW)  # type: ignore[arg-type]
    assert snapshot["stale"] is True and issues == []


@pytest.mark.parametrize(
    ("result", "issue"),
    [
        ({}, "empty"),
        ("not a dict", "empty"),
        (["a", "list"], "empty"),
        ({"detected_category": "PIPELINE_LEAKAGE"}, "lacks: primary_department, risk_level"),
        (complete_result(risk_level="APOCALYPTIC"), "unknown risk_level"),
        (complete_result(primary_department="PARKS"), "unknown primary_department"),
        (complete_result(confidence_level=7), "unknown confidence_level"),
        (complete_result(detected_category="ALIENS"), "unknown detected_category"),
        (complete_result(affected_departments="WATER"), "malformed affected_departments"),
        (complete_result(requires_immediate_human_review=None), "lacks"),
    ],
)
def test_malformed_analysis_never_raises_and_is_reported(result: Any, issue: str) -> None:
    row = analysis(uuid.uuid4(), result)
    snapshot, issues = analysis_snapshot(row, NOW)  # type: ignore[arg-type]
    assert any(issue in text for text in issues), issues
    assert snapshot["analysis_id"] == row.id


def test_malformed_department_entries_are_skipped() -> None:
    result = complete_result(
        affected_departments=[
            "WATER",
            {"department": "PARKS", "status": "CONFIRMED"},
            {"status": "CONFIRMED"},
            {"department": "WASTE_MANAGEMENT", "status": "POTENTIAL"},
            {"department": "WASTE_MANAGEMENT", "status": "CONFIRMED"},
        ]
    )
    snapshot, _ = analysis_snapshot(analysis(uuid.uuid4(), result), NOW)  # type: ignore[arg-type]
    assert snapshot["affected_departments"] == [DepartmentCode.WASTE_MANAGEMENT]


# ------------------------------------------------------------------------ assembly


def event(action: str, seconds_ago: int = 10) -> tuple[str, datetime]:
    return action, NOW - timedelta(seconds=seconds_ago)


def test_each_incident_appears_once_and_every_analysis_state_is_handled() -> None:
    done, broken, stale = incident(), incident(), incident(updated_at=NOW)
    running, failed, none, hidden = incident(), incident(), incident(), incident()
    related = Related(
        analyses={
            done.id: analysis(done.id),
            broken.id: analysis(broken.id, {"risk_level": "HIGH"}),
            stale.id: analysis(stale.id, created_at=NOW - timedelta(days=1)),
        },
        any_analysis={hidden.id},
        events={
            running.id: event(intelligence.SCHEDULED),
            failed.id: event(intelligence.FAILED),
        },
    )
    rows = [(done, None), (done, None), (broken, None), (stale, None)]
    rows += [(running, None), (failed, None), (none, None), (hidden, None), (running, None)]
    items = assemble(rows, related, now=NOW)  # type: ignore[arg-type]

    assert [i["incident"].id for i in items] == [
        done.id,
        broken.id,
        stale.id,
        running.id,
        failed.id,
        none.id,
        hidden.id,
    ]
    by_id = {i["incident"].id: i for i in items}
    assert by_id[done.id]["analysis_state"] == "COMPLETED"
    assert by_id[done.id]["ready_for_decision"] is True
    assert by_id[done.id]["readiness_notes"] == []

    assert by_id[broken.id]["analysis_state"] == "INCOMPLETE"
    assert by_id[broken.id]["analysis"]["risk_level"] == "HIGH"
    assert by_id[broken.id]["analysis_issues"]
    assert by_id[broken.id]["ready_for_decision"] is False

    assert by_id[stale.id]["analysis_state"] == "COMPLETED"
    assert by_id[stale.id]["ready_for_decision"] is False
    assert "out of date" in by_id[stale.id]["readiness_notes"][0]

    for item_id, state in [
        (running.id, "PENDING"),
        (failed.id, "FAILED"),
        (none.id, "NOT_ANALYSED"),
        (hidden.id, "RESTRICTED"),
    ]:
        item = by_id[item_id]
        assert item["analysis_state"] == state
        assert item["analysis"] is None
        assert item["ready_for_decision"] is False and item["readiness_notes"]
        assert item["lifecycle"] is L.PENDING
        assert item["possible_duplicates"] == [] and item["latest_decision"] is None


def test_rejected_analysis_is_not_ready_for_decision() -> None:
    leak = incident()
    row = analysis(leak.id)
    row.review_status = "REJECTED"
    item = assemble([(leak, None)], Related(analyses={leak.id: row}), now=NOW)[0]  # type: ignore[list-item,dict-item]
    assert item["analysis_state"] == "COMPLETED"
    assert item["ready_for_decision"] is False
    assert item["readiness_notes"] == ["An administrator rejected the latest analysis."]


def test_latest_decision_and_duplicates_are_attached() -> None:
    leak, other = incident(), incident()
    decision = SimpleNamespace(
        id=uuid.uuid4(),
        created_at=NOW,
        risk_level="HIGH",
        immediate_review_required=True,
        review_status="PENDING",
        decision_result={"recommended_actions": [{}, {}, {}]},
    )
    duplicate = {
        "incident_id": other.id,
        "incident_number": "INC-000043",
        "title": "Leak at bus stand",
        "status": "REPORTED",
        "reported_at": NOW,
        "distance_m": 12.3,
    }
    items = assemble(
        [(leak, 42.04)],
        Related(decisions={leak.id: decision}, duplicates={leak.id: [duplicate]}),  # type: ignore[dict-item]
        now=NOW,
    )
    assert items[0]["distance_m"] == 42.0
    assert items[0]["latest_decision"]["actions"] == 3
    assert items[0]["possible_duplicates"] == [duplicate]


def test_assembled_items_validate_against_the_response_schema() -> None:
    from app.schemas.multi_incident import MultiIncidentItem

    leak = incident()
    broken = incident()
    related = Related(
        analyses={leak.id: analysis(leak.id), broken.id: analysis(broken.id, "garbage")}
    )
    for item in assemble([(leak, None), (broken, None)], related, now=NOW):  # type: ignore[arg-type]
        parsed = MultiIncidentItem.model_validate(item)
        assert parsed.incident.id == item["incident"].id


# ------------------------------------------------------------------ service rules


def test_field_workers_cannot_read_the_decision_list() -> None:
    with pytest.raises(PermissionDeniedError):
        multi_incident_service.incident_list(
            None,  # type: ignore[arg-type]
            make_user(RoleCode.FIELD_WORKER),
            IncidentFilters(),
        )


def test_distance_sort_needs_a_location() -> None:
    with pytest.raises(UnprocessableError) as caught:
        multi_incident_service.incident_list(
            None,  # type: ignore[arg-type]
            make_user(RoleCode.CENTRAL_ADMIN),
            IncidentFilters(),
            sort="distance",
        )
    assert caught.value.code == "distance_sort_needs_location"


def test_severity_sort_puts_critical_first() -> None:
    order = multi_incident_service._order("severity", None)
    text = str(order[0].compile(dialect=postgresql.dialect()))
    assert text.startswith("CASE WHEN (incidents.severity =")
    assert multi_incident_service.SEVERITY_RANK[Severity.CRITICAL] == 0


# ------------------------------------------------------------------------- endpoints


def as_user(app: FastAPI, role: RoleCode, **kw: Any) -> None:
    app.dependency_overrides[get_current_user] = lambda: make_user(role, **kw)
    app.dependency_overrides[get_db] = lambda: None


@pytest.mark.parametrize("path", [LIST, "/api/v1/incidents"])
def test_lists_require_authentication(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 401


def test_field_workers_are_refused_the_decision_list(app: FastAPI, client: TestClient) -> None:
    as_user(app, RoleCode.FIELD_WORKER)
    response = client.get(LIST)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


@pytest.mark.parametrize(
    ("params", "code"),
    [
        ({"reported_from": "2026-12-10", "reported_to": "2026-12-01"}, "invalid_date_range"),
        ({"reported_from": "last week"}, "invalid_date"),
        ({"lifecycle": "CLOSED", "status": "REPORTED"}, "status_outside_lifecycle"),
        ({"latitude": 13.0, "longitude": 80.2}, "incomplete_location_filter"),
        (
            {"latitude": 13.0, "longitude": 80.2, "radius_m": 50, "bbox": "80,13,81,14"},
            "conflicting_location_filters",
        ),
        ({"bbox": "80,13"}, "invalid_bbox"),
        ({"sort": "distance"}, "distance_sort_needs_location"),
        ({"status": "LOST"}, "validation_error"),
        ({"department": "PARKS"}, "validation_error"),
        ({"lifecycle": "SOMETIMES"}, "validation_error"),
        ({"radius_m": 50_000, "latitude": 13.0, "longitude": 80.2}, "validation_error"),
        ({"sort": "random"}, "validation_error"),
        ({"limit": 0}, "validation_error"),
    ],
)
def test_decision_list_rejects_invalid_filters(
    app: FastAPI, client: TestClient, params: dict[str, Any], code: str
) -> None:
    as_user(app, RoleCode.CENTRAL_ADMIN)
    response = client.get(LIST, params=params)
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == code


def captured_list(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    seen: dict[str, Any] = {}
    leak = incident()

    def fake(session: Any, user: Any, filters: IncidentFilters, **kw: Any) -> dict[str, Any]:
        seen.update(filters=filters, user=user, **kw)
        related = Related(analyses={leak.id: analysis(leak.id)})
        return {
            "items": assemble([(leak, None)], related, now=NOW),  # type: ignore[list-item]
            "total": 1,
            "limit": kw["limit"],
            "offset": kw["offset"],
            "sort": kw["sort"],
            "filters": filters.as_dict(),
            "summary": {
                "by_status": {"REPORTED": 1},
                "by_department": {"WATER": 1},
                "by_lifecycle": {"PENDING": 1},
            },
            "generated_at": NOW,
            "notes": multi_incident_service.NOTES,
        }

    monkeypatch.setattr(multi_incident_service, "incident_list", fake)
    return seen


def test_decision_list_defaults_to_unresolved_incidents(
    app: FastAPI, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = captured_list(monkeypatch)
    as_user(app, RoleCode.DEPARTMENT_ADMIN, department_id=ELECTRICITY_ID)
    response = client.get(LIST)
    assert response.status_code == 200, response.text
    body = response.json()
    assert seen["filters"].lifecycle is L.UNRESOLVED
    assert seen["sort"] == "newest" and seen["limit"] == 50 and seen["offset"] == 0
    assert body["filters"]["lifecycle"] == "UNRESOLVED"
    assert set(body["filters"]["statuses"]) == set(LIFECYCLE_STATUSES[L.UNRESOLVED])
    item = body["items"][0]
    assert item["incident"]["incident_number"] == "INC-000042"
    assert item["incident"]["latitude"] == 11.0168  # the IncidentOut shape
    assert item["analysis_state"] == "COMPLETED" and item["ready_for_decision"] is True
    assert item["analysis"]["affected_departments"] == ["WATER", "ELECTRICITY"]
    assert body["summary"]["by_lifecycle"] == {"PENDING": 1}
    assert body["notes"]


def test_decision_list_passes_every_filter(
    app: FastAPI, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = captured_list(monkeypatch)
    as_user(app, RoleCode.CENTRAL_ADMIN)
    response = client.get(
        LIST
        + "?status=REPORTED&status=VERIFIED&department=WATER&department=ROADS_TRAFFIC"
        + f"&department_id={WATER_ID}&severity=CRITICAL&severity=HIGH"
        + "&reported_from=2026-12-01&reported_to=2026-12-17"
        + "&latitude=13.05&longitude=80.25&radius_m=750&sort=distance&limit=10&offset=20"
    )
    assert response.status_code == 200, response.text
    filters: IncidentFilters = seen["filters"]
    # Explicit statuses without a lifecycle: the statuses alone decide.
    assert filters.lifecycle is L.ALL
    assert filters.statuses == (S.REPORTED, S.VERIFIED)
    assert filters.departments == (DepartmentCode.WATER, DepartmentCode.ROADS_TRAFFIC)
    assert filters.department_ids == (WATER_ID,)
    assert filters.severities == (Severity.CRITICAL, Severity.HIGH)
    assert filters.reported_from == datetime(2026, 12, 1, tzinfo=UTC)
    assert filters.reported_to == datetime(2026, 12, 17, 23, 59, 59, 999999, tzinfo=UTC)
    assert filters.near is not None and filters.near.radius_m == 750
    assert (seen["sort"], seen["limit"], seen["offset"]) == ("distance", 10, 20)
    assert response.json()["filters"]["near"]["latitude"] == 13.05


def captured_incidents(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    seen: dict[str, Any] = {}

    def fake(session: Any, user: Any, **kw: Any) -> tuple[list[Any], int]:
        seen.update(kw)
        return [incident()], 1

    monkeypatch.setattr(incident_service, "list_visible", fake)
    return seen


def test_incident_list_keeps_its_old_parameters(
    app: FastAPI, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = captured_incidents(monkeypatch)
    as_user(app, RoleCode.FIELD_WORKER)
    response = client.get(f"/api/v1/incidents?status=REPORTED&department_id={WATER_ID}")
    assert response.status_code == 200, response.text
    assert response.json()["total"] == 1
    filters: IncidentFilters = seen["filters"]
    assert filters.statuses == (S.REPORTED,) and filters.department_ids == (WATER_ID,)
    assert filters.lifecycle is L.ALL
    assert (seen["limit"], seen["offset"]) == (50, 0)


def test_incident_list_accepts_the_new_filters(
    app: FastAPI, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = captured_incidents(monkeypatch)
    as_user(app, RoleCode.DEPARTMENT_ADMIN)
    response = client.get(
        "/api/v1/incidents",
        params={
            "lifecycle": "ACTIVE",
            "department": "WATER",
            "severity": "HIGH",
            "reported_to": "2026-12-17T08:00:00Z",
            "bbox": "80.2,13.0,80.3,13.1",
        },
    )
    assert response.status_code == 200, response.text
    filters: IncidentFilters = seen["filters"]
    assert filters.lifecycle is L.ACTIVE and filters.statuses == ()
    assert filters.departments == (DepartmentCode.WATER,)
    assert filters.reported_to == datetime(2026, 12, 17, 8, tzinfo=UTC)
    assert filters.bbox is not None and filters.bbox.as_list() == [80.2, 13.0, 80.3, 13.1]
    # Without filters: every status (the decision list defaults to unresolved ones).
    assert client.get("/api/v1/incidents").status_code == 200
    assert seen["filters"].lifecycle is L.ALL and seen["filters"].statuses == ()


def test_incident_list_rejects_invalid_filters(app: FastAPI, client: TestClient) -> None:
    as_user(app, RoleCode.CENTRAL_ADMIN)
    response = client.get("/api/v1/incidents", params={"lifecycle": "PENDING", "status": "CLOSED"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "status_outside_lifecycle"
