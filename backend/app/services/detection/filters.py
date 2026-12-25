"""Filters: mark the reports that must not be counted, and return the others."""

from collections import defaultdict
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Event, EventBlock, Report


def drop_repeats(db: Session, block_id: int, utility: str, reports: list[Report], window: timedelta) -> list[Report]:
    """Marks a report as duplicate when its household already has a counted report less than `window` away."""
    if not reports:
        return []
    times = [r.created_at for r in reports]
    grouped = db.execute(
        select(Report.household_id, Report.created_at).where(
            Report.block_id == block_id,
            Report.kind == "outage",
            Report.utility_type == utility,
            Report.status == "grouped",
            Report.created_at.between(min(times) - window, max(times) + window),
        )
    )
    counted = defaultdict(list)
    for household_id, created_at in grouped:
        counted[household_id].append(created_at)

    kept = []
    for report in sorted(reports, key=lambda r: (r.created_at, r.id)):
        if any(abs(report.created_at - other) < window for other in counted[report.household_id]):
            report.status = "duplicate"
        else:
            counted[report.household_id].append(report.created_at)
            kept.append(report)
    return kept


def drop_late(db: Session, block_id: int, utility: str, reports: list[Report], window: timedelta) -> list[Report]:
    """Marks a report as rejected when it describes an outage that the office has already resolved.

    That is a report filed during the outage or less than `window` after its end. A resolved household fault says
    nothing about the other houses of the block, so it only rejects the reports of its own households.
    """
    if not reports:
        return []
    resolved = db.execute(
        select(Event.id, Event.scope, Event.started_at, Event.ended_at)
        .join(EventBlock, EventBlock.event_id == Event.id)
        .where(
            EventBlock.block_id == block_id,
            Event.type == "outage",
            Event.utility_type == utility,
            Event.status == "resolved",
            Event.ended_at > min(r.created_at for r in reports) - window,
        )
    ).all()
    households = defaultdict(set)
    faults = [e.id for e in resolved if e.scope == "household"]
    for event_id, household_id in db.execute(
        select(Report.event_id, Report.household_id).where(Report.event_id.in_(faults))
    ):
        households[event_id].add(household_id)

    kept = []
    for report in reports:
        if any(
            e.started_at <= report.created_at < e.ended_at + window
            and (e.scope != "household" or report.household_id in households[e.id])
            for e in resolved
        ):
            report.status = "rejected"
        else:
            kept.append(report)
    return kept
