"""Reliability classification for the shared urban state.

One rule set for every record type, applied in this order (first match wins):

1. SIMULATED   the data source is SIMULATED. Always wins: simulated data is never presented
               as real, however it is labelled otherwise.
2. UNKNOWN     the data source, the last-update timestamp or the location is missing.
3. OUTDATED    the record is still active but has not been updated (or re-verified) for longer
               than its type allows, or an asset is marked OUTDATED by its department.
4. VERIFIED    a recorded verification backs it: who and when. For assets, the department
               marked it VERIFIED (the database requires last_verified_at). For incidents and
               planned works, a decided Verification record, or an admin's audited status
               change to VERIFIED / APPROVED. A field report on its own is never verified.
5. UNVERIFIED  everything else that is real: field reports, public map data, submissions.

These are categories with stated reasons, not scores: nothing here measures accuracy.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from app.gis import sources
from app.models.enums import AssetVerificationStatus, ReliabilityStatus

# How long a record may go without an update before it is flagged as possibly outdated.
ASSET_MAX_AGE = timedelta(days=365)  # since last verification (or last update)
INCIDENT_MAX_AGE = timedelta(days=7)  # an open incident with no update for a week
PLANNED_WORK_MAX_AGE = timedelta(days=30)


@dataclass(frozen=True, slots=True)
class Reliability:
    status: ReliabilityStatus
    simulated: bool
    reasons: list[str] = field(default_factory=list)
    data_source: str | None = None
    # When the information was last updated at its source.
    source_timestamp: datetime | None = None
    # When it was verified, if it was.
    verified_at: datetime | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "status": self.status,
            "simulated": self.simulated,
            "reasons": self.reasons,
            "data_source": self.data_source,
            "source_timestamp": self.source_timestamp,
            "verified_at": self.verified_at,
        }


def classify(
    *,
    data_source: str | None,
    updated_at: datetime | None,
    has_location: bool,
    verified_at: datetime | None = None,
    asset_verification: AssetVerificationStatus | str | None = None,
    is_active: bool = True,
    max_age: timedelta | None = None,
    past_schedule: bool = False,
    now: datetime | None = None,
) -> Reliability:
    """Classify one record. `verified_at` is the time of the supporting verification (None if
    there is none); `asset_verification` the asset's own status; `is_active` False for closed
    records, whose information is final and so never outdated; `past_schedule` True for work
    still open after its planned end."""
    now = now or datetime.now(UTC)
    simulated = data_source == sources.SIMULATED

    def result(status: ReliabilityStatus, *reasons: str) -> Reliability:
        return Reliability(
            status=status,
            simulated=simulated,
            reasons=list(reasons),
            data_source=data_source,
            source_timestamp=updated_at,
            verified_at=verified_at,
        )

    if simulated:
        return result(
            ReliabilityStatus.SIMULATED,
            "Synthetic sample data for the prototype. Not real infrastructure.",
        )

    missing = [
        label
        for label, absent in (
            ("data source", not data_source),
            ("last-updated timestamp", updated_at is None),
            ("GPS location", not has_location),
        )
        if absent
    ]
    if missing:
        return result(ReliabilityStatus.UNKNOWN, f"Missing {', '.join(missing)}.")
    assert updated_at is not None  # noqa: S101 (narrowed by the check above)

    if asset_verification == AssetVerificationStatus.OUTDATED:
        return result(ReliabilityStatus.OUTDATED, "The department marked this record outdated.")
    if is_active:
        if past_schedule:
            return result(
                ReliabilityStatus.OUTDATED,
                "Still open after its planned end; the status may not reflect the site.",
            )
        reference = verified_at or updated_at
        if max_age is not None and now - reference > max_age:
            what = "verified" if verified_at else "updated"
            return result(
                ReliabilityStatus.OUTDATED,
                f"Not {what} for more than {max_age.days} days.",
            )

    if verified_at is not None and asset_verification in (
        None,
        AssetVerificationStatus.VERIFIED,
    ):
        return result(ReliabilityStatus.VERIFIED, "Backed by a recorded verification.")

    if asset_verification == AssetVerificationStatus.DISPUTED:
        return result(ReliabilityStatus.UNVERIFIED, "The record is disputed.")
    reason = {
        sources.FIELD_REPORT: "Field report; not yet verified.",
        sources.AUTOMATED_SOURCE: "Raised by an automated source; not yet verified.",
        sources.DEPARTMENT_SUBMISSION: "Department submission; not yet reviewed and approved.",
        sources.OPENSTREETMAP: "Public map data (OpenStreetMap); not verified on site.",
    }.get(data_source or "", "Not verified on site.")
    return result(ReliabilityStatus.UNVERIFIED, reason)
