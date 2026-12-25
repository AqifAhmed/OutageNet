"""Event manager: finds, opens and merges outage events and moves reports onto them."""

from datetime import datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Block, Comment, Event, EventBlock, Report


def open_outage(db: Session, block_id: int, utility: str) -> Event | None:
    """The open block-level or colony-wide outage that covers the block."""
    return db.scalar(
        select(Event)
        .join(EventBlock, EventBlock.event_id == Event.id)
        .where(EventBlock.block_id == block_id, Event.scope != "household", *_open(utility))
        .order_by(Event.started_at)
        .limit(1)
        .execution_options(populate_existing=True)
    )


def open_fault(db: Session, household_ids: set[int], utility: str) -> Event | None:
    """The open household fault that one of the households has already reported."""
    return db.scalar(
        select(Event)
        .join(Report, Report.event_id == Event.id)
        .where(Report.household_id.in_(household_ids), Event.scope == "household", *_open(utility))
        .order_by(Event.started_at)
        .limit(1)
        .execution_options(populate_existing=True)
    )


def start(db: Session, block_id: int, utility: str, scope: str, started_at: datetime) -> Event:
    event = Event(type="outage", utility_type=utility, scope=scope, status="active", started_at=started_at)
    db.add(event)
    db.flush()
    db.add(EventBlock(event_id=event.id, block_id=block_id))
    return event


def add_reports(event: Event, reports: list[Report]) -> None:
    for report in reports:
        report.event_id, report.status = event.id, "grouped"
        event.started_at = min(event.started_at, report.created_at)


def is_colony_wide(db: Session, utility: str, ratio: float) -> bool:
    """True when separate outages of the utility are open in enough blocks to be one colony-wide outage."""
    outages, affected = db.execute(
        select(func.count(Event.id.distinct()), func.count(EventBlock.block_id.distinct()))
        .join(EventBlock, EventBlock.event_id == Event.id)
        .where(Event.scope != "household", *_open(utility))
    ).one()
    return outages > 1 and affected / db.scalar(select(func.count(Block.id))) >= ratio


def merge(db: Session, utility: str) -> Event:
    """Merges the open outages of the utility into the oldest one, which then covers every block."""
    event, *others = db.scalars(
        select(Event)
        .where(Event.scope != "household", *_open(utility))
        .order_by(Event.started_at, Event.id)
        .execution_options(populate_existing=True)
    )
    event.scope = "colony"
    for other in others:  # keep what the office has already published
        event.cause = event.cause or other.cause
        event.est_restoration_at = event.est_restoration_at or other.est_restoration_at
    ids = [other.id for other in others]
    for model in (Report, Comment):
        db.execute(update(model).where(model.event_id.in_(ids)).values(event_id=event.id))
    db.execute(delete(Event).where(Event.id.in_(ids)))
    every_block = select(event.id, Block.id)
    db.execute(insert(EventBlock).from_select(["event_id", "block_id"], every_block).on_conflict_do_nothing())
    return event


def _open(utility: str):
    return Event.type == "outage", Event.utility_type == utility, Event.status == "active"
