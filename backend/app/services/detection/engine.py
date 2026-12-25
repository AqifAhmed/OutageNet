"""Detection engine: turns the pending outage reports of a block into events.

A run depends only on what is stored, so it can be repeated at any time without opening a second event.
"""

import logging
from collections import defaultdict
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Block, Event, EventBlock, Report
from app.services.detection.clusterer import group_by_time
from app.services.detection.config import DetectionConfig

log = logging.getLogger("outagenet.detection")


def blocks_with_pending_reports(db: Session) -> list[int]:
    pending = select(Report.block_id).where(Report.status == "pending", Report.kind == "outage")
    return list(db.scalars(pending.distinct().order_by(Report.block_id)))


def run_detection(db: Session, block_id: int, config: DetectionConfig) -> None:
    # one run at a time for each block; this kind of lock does not hold up new reports of the block
    db.execute(select(Block.id).where(Block.id == block_id).with_for_update(key_share=True))
    pending = db.scalars(
        select(Report).where(Report.block_id == block_id, Report.status == "pending", Report.kind == "outage")
    )
    by_utility = defaultdict(list)
    for report in pending:
        by_utility[report.utility_type].append(report)
    for utility, reports in by_utility.items():
        _detect(db, block_id, utility, reports, config)
    db.flush()


def _detect(db: Session, block_id: int, utility: str, reports: list[Report], config: DetectionConfig) -> None:
    window = timedelta(minutes=config.time_window_minutes)
    event = _open_event(db, block_id, utility)
    if event is None:
        for group in group_by_time(reports, window):
            if len({r.household_id for r in group}) >= config.block_threshold:
                event = _start_event(db, block_id, utility, group)
                break
    if event is None:
        return  # not enough households yet: the reports stay pending

    # an older report that was never confirmed does not belong to this outage
    members = [r for r in reports if r.created_at >= event.started_at - window]
    for report in members:
        report.event_id, report.status = event.id, "grouped"
        event.started_at = min(event.started_at, report.created_at)
    log.info("event %s (%s, block %s): %s reports added", event.id, utility, block_id, len(members))


def _open_event(db: Session, block_id: int, utility: str) -> Event | None:
    return db.scalar(
        select(Event)
        .join(EventBlock, EventBlock.event_id == Event.id)
        .where(
            EventBlock.block_id == block_id,
            Event.type == "outage",
            Event.utility_type == utility,
            Event.status == "active",
        )
        .order_by(Event.started_at)
        .limit(1)
    )


def _start_event(db: Session, block_id: int, utility: str, group: list[Report]) -> Event:
    event = Event(type="outage", utility_type=utility, scope="block", status="active", started_at=group[0].created_at)
    db.add(event)
    db.flush()
    db.add(EventBlock(event_id=event.id, block_id=block_id))
    return event
