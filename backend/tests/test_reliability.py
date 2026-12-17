"""Reliability classification rules (no database)."""

from datetime import UTC, datetime, timedelta

from app.gis import sources
from app.models.enums import AssetVerificationStatus, ReliabilityStatus
from app.services.reliability import (
    ASSET_MAX_AGE,
    INCIDENT_MAX_AGE,
    classify,
)

NOW = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
RECENT = NOW - timedelta(days=1)
R = ReliabilityStatus


def test_simulated_always_wins_even_when_marked_verified() -> None:
    result = classify(
        data_source=sources.SIMULATED,
        updated_at=RECENT,
        has_location=True,
        verified_at=RECENT,
        asset_verification=AssetVerificationStatus.VERIFIED,
        now=NOW,
    )
    assert result.status is R.SIMULATED
    assert result.simulated is True
    assert "Not real infrastructure" in result.reasons[0]


def test_simulated_without_location_is_still_simulated() -> None:
    result = classify(data_source=sources.SIMULATED, updated_at=None, has_location=False, now=NOW)
    assert result.status is R.SIMULATED


def test_missing_information_is_unknown() -> None:
    for kwargs, missing in (
        ({"data_source": None, "updated_at": RECENT, "has_location": True}, "data source"),
        ({"data_source": "X", "updated_at": None, "has_location": True}, "timestamp"),
        ({"data_source": "X", "updated_at": RECENT, "has_location": False}, "GPS location"),
    ):
        result = classify(now=NOW, **kwargs)  # type: ignore[arg-type]
        assert result.status is R.UNKNOWN
        assert result.simulated is False
        assert missing in result.reasons[0]


def test_field_report_is_never_verified_by_itself() -> None:
    result = classify(
        data_source=sources.FIELD_REPORT, updated_at=RECENT, has_location=True, now=NOW
    )
    assert result.status is R.UNVERIFIED
    assert result.reasons == ["Field report; not yet verified."]


def test_verified_requires_supporting_verification() -> None:
    backed = classify(
        data_source=sources.FIELD_REPORT,
        updated_at=RECENT,
        has_location=True,
        verified_at=RECENT,
        now=NOW,
    )
    assert backed.status is R.VERIFIED
    assert backed.verified_at == RECENT

    # An asset marked VERIFIED needs its verification time; without it, it is not verified.
    no_timestamp = classify(
        data_source="OFFICIAL:CMWSSB",
        updated_at=RECENT,
        has_location=True,
        verified_at=None,
        asset_verification=AssetVerificationStatus.VERIFIED,
        now=NOW,
    )
    assert no_timestamp.status is R.UNVERIFIED


def test_asset_statuses() -> None:
    def asset(status: AssetVerificationStatus, verified_at: datetime | None = None) -> R:
        return classify(
            data_source="OFFICIAL:TNEB",
            updated_at=RECENT,
            has_location=True,
            verified_at=verified_at,
            asset_verification=status,
            max_age=ASSET_MAX_AGE,
            now=NOW,
        ).status

    assert asset(AssetVerificationStatus.VERIFIED, RECENT) is R.VERIFIED
    assert asset(AssetVerificationStatus.UNVERIFIED) is R.UNVERIFIED
    assert asset(AssetVerificationStatus.DISPUTED) is R.UNVERIFIED
    assert asset(AssetVerificationStatus.OUTDATED) is R.OUTDATED
    # Verified, but more than a year ago.
    old = NOW - ASSET_MAX_AGE - timedelta(days=1)
    assert asset(AssetVerificationStatus.VERIFIED, old) is R.OUTDATED


def test_openstreetmap_is_unverified_public_data() -> None:
    result = classify(
        data_source=sources.OPENSTREETMAP,
        updated_at=RECENT,
        has_location=True,
        asset_verification=AssetVerificationStatus.UNVERIFIED,
        now=NOW,
    )
    assert result.status is R.UNVERIFIED
    assert "OpenStreetMap" in result.reasons[0]


def test_stale_open_record_is_outdated_but_closed_record_is_not() -> None:
    stale = NOW - INCIDENT_MAX_AGE - timedelta(hours=1)
    kwargs = {
        "data_source": sources.FIELD_REPORT,
        "updated_at": stale,
        "has_location": True,
        "max_age": INCIDENT_MAX_AGE,
        "now": NOW,
    }
    assert classify(is_active=True, **kwargs).status is R.OUTDATED  # type: ignore[arg-type]
    assert classify(is_active=False, **kwargs).status is R.UNVERIFIED  # type: ignore[arg-type]


def test_open_work_past_its_planned_end_is_outdated() -> None:
    result = classify(
        data_source=sources.DEPARTMENT_SUBMISSION,
        updated_at=RECENT,
        has_location=True,
        past_schedule=True,
        now=NOW,
    )
    assert result.status is R.OUTDATED
    assert "planned end" in result.reasons[0]


def test_result_carries_source_and_timestamps() -> None:
    result = classify(
        data_source=sources.FIELD_REPORT,
        updated_at=RECENT,
        has_location=True,
        verified_at=RECENT,
        now=NOW,
    ).as_dict()
    assert result == {
        "status": R.VERIFIED,
        "simulated": False,
        "reasons": ["Backed by a recorded verification."],
        "data_source": sources.FIELD_REPORT,
        "source_timestamp": RECENT,
        "verified_at": RECENT,
    }
