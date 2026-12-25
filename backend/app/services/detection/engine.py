"""Detection engine: turns pending outage reports into household faults, block outages and colony-wide outages.

A run depends only on what is stored and on the time, so it can be repeated without opening a second event.
"""

import logging
from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Block, Report
from app.models.incidents import UTILITIES
from app.services.detection import events
from app.services.detection.clusterer import group_by_time
from app.services.detection.config import DetectionConfig
from app.services.detection.filters import drop_late, drop_repeats

log = logging.getLogger("outagenet.detection")


def blocks_with_pending_reports(db: Session) -> list[int]:
    pending = select(Report.block_id).where(Report.status == "pending", Report.kind == "outage")
    return list(db.scalars(pending.distinct().order_by(Report.block_id)))


def run_detection(db: Session, block_id: int, config: DetectionConfig, now: datetime | None = None) -> None:
    """Filters, groups and classifies the pending reports of one block. `now` is the database's time by default."""
    # one run at a time for each block; this kind of lock does not hold up new reports of the block
    db.execute(select(Block.id).where(Block.id == block_id).with_for_update(key_share=True))
    now = now or db.scalar(select(func.now()))
    pending = db.scalars(
        select(Report).where(Report.block_id == block_id, Report.status == "pending", Report.kind == "outage")
    )
    by_utility = defaultdict(list)
    for report in pending:
        by_utility[report.utility_type].append(report)
    for utility, reports in by_utility.items():
        _detect(db, block_id, utility, reports, config, now)
    db.flush()


def _detect(
    db: Session, block_id: int, utility: str, reports: list[Report], config: DetectionConfig, now: datetime
) -> None:
    window = timedelta(minutes=config.time_window_minutes)
    duplicate_window = timedelta(minutes=config.duplicate_window_minutes)
    reports = drop_repeats(db, block_id, utility, reports, duplicate_window)
    reports = drop_late(db, block_id, utility, reports, duplicate_window)

    outage = events.open_outage(db, block_id, utility)
    if outage is None:
        for group in group_by_time(reports, window):
            if len(_households(group)) >= config.block_threshold:
                outage = events.start(db, block_id, utility, "block", group[0].created_at)
                log.info("event %s: %s outage in block %s", outage.id, utility, block_id)
                break
    if outage is not None:
        # an older report that was never confirmed does not belong to this outage
        since = outage.started_at - window
        events.add_reports(outage, [r for r in reports if r.created_at >= since])
        reports = [r for r in reports if r.created_at < since]

    for group in group_by_time(reports, window):
        if now - group[-1].created_at <= window:
            continue  # the window is still open: the reports stay pending
        fault = events.open_fault(db, _households(group), utility)
        if fault is None:
            fault = events.start(db, block_id, utility, "household", group[0].created_at)
            log.info("event %s: %s household fault in block %s", fault.id, utility, block_id)
        events.add_reports(fault, group)
        db.flush()


def merge_colony_outages(db: Session, config: DetectionConfig) -> None:
    """Merges the block outages of a utility into one colony-wide outage once enough blocks are affected.

    Call it after the runs of the blocks are committed, in a transaction of its own: it locks every block, so it
    never waits for a run that waits for it, and the last of several workers sees the outages of all of them.
    """
    if not any(events.is_colony_wide(db, utility, config.colony_block_ratio) for utility in UTILITIES):
        return
    db.execute(select(Block.id).order_by(Block.id).with_for_update(key_share=True))
    for utility in UTILITIES:
        if events.is_colony_wide(db, utility, config.colony_block_ratio):
            event = events.merge(db, utility)
            log.info("event %s: colony-wide %s outage", event.id, utility)
    db.flush()


def _households(reports: list[Report]) -> set[int]:
    return {r.household_id for r in reports}
