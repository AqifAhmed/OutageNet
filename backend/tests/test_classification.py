"""Scope classification and report filters of the detection engine, tested with synthetic streams of reports."""

import random
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.session import get_engine
from app.models import Block, Comment, Event, EventBlock, Household, Report, User
from app.services.detection import engine
from app.services.detection.config import KEY
from app.workers.tasks import run_detection
from tests.test_detection import CONFIG, START, events, statuses, stream


def at(minute):
    return START + timedelta(minutes=minute)


def detect(db, minute, config=CONFIG):
    """What the detection job does, as if it ran `minute` minutes after the start."""
    for block_id in engine.blocks_with_pending_reports(db):
        engine.run_detection(db, block_id, config, at(minute))
        db.commit()
    engine.merge_colony_outages(db, config)
    db.commit()


def resolve(db, event, minute):
    event.status, event.ended_at = "resolved", at(minute)
    db.commit()


def scopes(db):
    return [e.scope for e in events(db)]


@pytest.fixture
def blocks(db, colony):
    """Two more blocks, E and F, without houses: the colony has four."""
    db.add_all([Block(name=f"Block {n}", fcm_topic=f"block-{n.lower()}") for n in "EF"])
    db.commit()
    return db.scalars(select(Block.id).order_by(Block.id)).all()


# ---------------------------------------------------------------- household fault


def test_a_lone_report_becomes_a_household_fault_when_its_window_closes(db, colony):
    (report,) = stream(db, colony, ("C0", 0))
    detect(db, 15)
    assert events(db) == [] and report.status == "pending"
    detect(db, 16)
    (event,) = events(db)
    assert (event.scope, event.status, event.started_at) == ("household", "active", START)
    assert (report.status, report.event_id) == ("grouped", event.id)


def test_a_group_below_the_threshold_becomes_one_household_fault(db, colony):
    stream(db, colony, ("C0", 0), ("C1", 10))
    detect(db, 20)  # the second report keeps the window open
    assert events(db) == []
    detect(db, 26)
    assert scopes(db) == ["household"]


def test_a_repeated_household_fault_joins_the_open_one(db, colony):
    stream(db, colony, ("C0", 0))
    detect(db, 16)
    (again,) = stream(db, colony, ("C0", 60))
    (neighbour,) = stream(db, colony, ("C1", 100))
    detect(db, 120)
    first, second = events(db)
    assert again.event_id == first.id and neighbour.event_id == second.id


def test_a_household_fault_does_not_hide_a_later_block_outage(db, colony):
    stream(db, colony, ("C0", 0))
    detect(db, 16)
    outage = stream(db, colony, ("C0", 100), ("C1", 101), ("C2", 102))
    detect(db, 102)
    assert scopes(db) == ["household", "block"]
    assert {r.event_id for r in outage} == {events(db)[1].id}


def test_an_old_lone_report_becomes_a_household_fault_beside_the_outage(db, colony):
    stream(db, colony, ("C5", 0), ("C0", 100), ("C1", 101), ("C2", 102))
    detect(db, 102)
    assert sorted(scopes(db)) == ["block", "household"]


# ---------------------------------------------------------------- colony-wide outage


def test_outages_in_enough_blocks_become_one_colony_wide_event(db, colony, blocks):
    first = stream(db, colony, ("C0", 0), ("C1", 1), ("C2", 2))
    detect(db, 2)
    assert scopes(db) == ["block"]  # one block of four
    second = stream(db, colony, ("D0", 5), ("D1", 6), ("D2", 7))
    detect(db, 7)
    (event,) = events(db)  # two of four
    assert (event.scope, event.started_at) == ("colony", START)
    assert {r.event_id for r in first + second} == {event.id}
    assert sorted(db.scalars(select(EventBlock.block_id))) == blocks


def test_outages_in_too_few_blocks_stay_separate(db, colony, blocks):
    stream(db, colony, *[(f"{block}{n}", n) for block in "CD" for n in range(3)])
    detect(db, 3, CONFIG.model_copy(update={"colony_block_ratio": 0.75}))
    assert scopes(db) == ["block", "block"]


def test_outages_of_different_utilities_are_not_merged(db, colony):
    stream(db, colony, ("C0", 0), ("C1", 1), ("C2", 2))
    stream(db, colony, ("D0", 0), ("D1", 1), ("D2", 2), utility="gas")
    detect(db, 3)
    assert scopes(db) == ["block", "block"]


def test_household_faults_do_not_make_an_outage_colony_wide(db, colony):
    stream(db, colony, ("C0", 0), ("C1", 1), ("C2", 2), ("D0", 0))
    detect(db, 30)
    assert sorted(scopes(db)) == ["block", "household"]


def test_a_single_block_is_never_colony_wide(db, colony):
    stream(db, colony, ("C0", 0), ("C1", 1), ("C2", 2))
    detect(db, 3)
    assert scopes(db) == ["block"]  # although one block of two is half the colony


def test_a_merge_keeps_comments_and_what_the_office_published(db, colony):
    stream(db, colony, ("C0", 0), ("C1", 1), ("C2", 2))
    detect(db, 2)
    stream(db, colony, ("D0", 3), ("D1", 4), ("D2", 5))
    for block_id in engine.blocks_with_pending_reports(db):
        engine.run_detection(db, block_id, CONFIG, at(5))
    second = events(db)[1]
    second.cause = "Transformer fault"
    db.add(Comment(event_id=second.id, user_id=colony["D0"].id, body="Still out"))
    db.commit()
    detect(db, 6)
    db.expire_all()
    (event,) = events(db)
    assert event.cause == "Transformer fault"
    assert db.scalars(select(Comment.event_id)).all() == [event.id]


def test_any_block_joins_the_colony_wide_event(db, colony):
    stream(db, colony, *[(f"{block}{n}", n) for block in "CD" for n in range(3)])
    detect(db, 3)
    (late,) = stream(db, colony, ("D5", 40))
    detect(db, 40)
    detect(db, 41)
    (event,) = events(db)
    assert event.scope == "colony" and late.event_id == event.id


def test_blocks_detected_at_the_same_time_are_still_merged(db, colony):
    stream(db, colony, *[(f"{block}{n}", n) for block in "CD" for n in range(6)])
    block_ids = engine.blocks_with_pending_reports(db)

    def work(block_id):
        with Session(get_engine()) as session:
            engine.run_detection(session, block_id, CONFIG)
            session.commit()
            engine.merge_colony_outages(session, CONFIG)
            session.commit()

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(work, block_ids * 3))
    assert scopes(db) == ["colony"]
    assert db.scalar(select(func.count()).where(Report.event_id == events(db)[0].id)) == 12


def test_a_merge_waits_for_a_run_that_is_adding_reports(db, colony):
    stream(db, colony, *[(f"{block}{n}", n) for block in "CD" for n in range(3)])
    block_ids = engine.blocks_with_pending_reports(db)
    for block_id in block_ids:
        engine.run_detection(db, block_id, CONFIG, at(3))
        db.commit()
    stream(db, colony, ("D3", 4))

    def merge():
        with Session(get_engine()) as session:
            engine.merge_colony_outages(session, CONFIG)
            session.commit()

    with ThreadPoolExecutor(1) as pool:
        engine.run_detection(db, block_ids[1], CONFIG, at(4))  # not committed yet
        merging = pool.submit(merge)
        time.sleep(0.5)
        waited = not merging.done()
        db.commit()
        merging.result(timeout=10)
    assert waited
    (event,) = events(db)
    assert event.scope == "colony"
    assert db.scalar(select(func.count()).where(Report.event_id == event.id)) == 7


# ---------------------------------------------------------------- filters


def test_repeated_reports_of_a_household_count_once(db, colony):
    rows = stream(db, colony, ("C0", 0), ("C0", 1), ("C0", 2), ("C1", 3))
    detect(db, 3)
    assert events(db) == [] and statuses(rows) == ["pending", "duplicate", "duplicate", "pending"]


def test_a_repeat_is_recognised_after_the_first_report_was_grouped(db, colony):
    stream(db, colony, ("C0", 0), ("C1", 1), ("C2", 2))
    detect(db, 2)
    repeat, after_the_window = stream(db, colony, ("C0", 29), ("C0", 30))
    detect(db, 30)
    assert (repeat.status, repeat.event_id) == ("duplicate", None)
    assert after_the_window.status == "grouped"


def test_the_same_household_can_report_another_utility(db, colony):
    stream(db, colony, ("C0", 0))
    (water,) = stream(db, colony, ("C0", 1), utility="water")
    detect(db, 1)
    assert water.status == "pending"


def test_two_members_of_one_household_count_once(db, colony):
    house = colony["C0"].household_id
    db.add(User(household_id=house, full_name="B", email="b@example.com", password_hash="x", role="resident"))
    db.commit()
    member = db.scalar(select(User).where(User.email == "b@example.com"))
    rows = stream(db, {**colony, "C0b": member}, ("C0", 0), ("C0b", 1), ("C1", 2))
    detect(db, 2)
    assert events(db) == [] and statuses(rows) == ["pending", "duplicate", "pending"]


def test_a_report_after_the_resolution_is_rejected(db, colony):
    stream(db, colony, ("C0", 0), ("C1", 1), ("C2", 2))
    detect(db, 2)
    resolve(db, events(db)[0], 60)
    during, late, new = stream(db, colony, ("C3", 59), ("C4", 89), ("C5", 90))
    other_block, *_ = stream(db, colony, ("D0", 61))
    detect(db, 90)
    assert statuses([during, late, new, other_block]) == ["rejected", "rejected", "pending", "grouped"]
    assert late.event_id is None


def test_a_resolved_household_fault_does_not_reject_the_neighbours(db, colony):
    stream(db, colony, ("C0", 0))
    detect(db, 16)
    resolve(db, events(db)[0], 40)
    own, *outage = stream(db, colony, ("C0", 45), ("C1", 46), ("C2", 47), ("C3", 48))
    detect(db, 48)
    assert own.status == "rejected" and statuses(outage) == ["grouped"] * 3


def test_running_again_changes_nothing(db, colony, blocks):
    stream(db, colony, *[(f"{block}{n}", n) for block in "CD" for n in range(4)], ("C0", 5), ("C5", 60))
    stream(db, colony, ("C0", 0), ("D0", 0), ("D0", 9), utility="gas")

    def state():
        db.expire_all()
        reports = db.execute(select(Report.id, Report.status, Report.event_id).order_by(Report.id)).all()
        return (
            reports,
            [(e.id, e.scope, e.started_at) for e in events(db)],
            db.scalars(select(EventBlock.block_id)).all(),
        )

    detect(db, 90)
    before = state()
    detect(db, 90)
    assert state() == before and len(before[1]) == 3


# ---------------------------------------------------------------- configuration, jobs and accuracy


def test_all_four_thresholds_come_from_the_configuration(db, colony, redis):
    redis.hset(
        KEY,
        mapping={
            "time_window_minutes": 5,
            "block_threshold": 2,
            "colony_block_ratio": 1,
            "duplicate_window_minutes": 1,
        },
    )
    stream(db, colony, ("C0", 0), ("C1", 4), ("C0", 5))
    run_detection()
    assert scopes(db) == ["block"]
    assert db.scalar(select(func.count()).where(Report.status == "grouped")) == 3
    stream(db, colony, ("D0", 0), ("D1", 4))
    run_detection()
    db.expire_all()
    assert scopes(db) == ["colony"]


def test_the_scheduled_job_closes_expired_windows(db, colony):
    (report,) = stream(db, colony, ("C0", 0))
    report.created_at = db.scalar(select(func.now())) - timedelta(minutes=16)
    db.commit()
    run_detection()
    db.expire_all()
    assert scopes(db) == ["household"]


def test_false_block_confirmations_stay_below_ten_percent(db, household):
    """Fourteen simulated days: 8 blocks of 40 houses, real block outages, and lone faults all the time.

    Every house reports a fault of its own once in ten days on average. Block outages last one to three hours, start
    about once in three days in each block, and 30% of the houses report one, on average ten minutes after it starts.
    """
    rng = random.Random(5)
    minutes = 14 * 24 * 60
    user = User(household_id=household.id, full_name="O", email="o@example.com", password_hash="x", role="owner")
    blocks = [Block(name=f"Block {n}", fcm_topic=f"block-{n}") for n in range(8)]
    db.add_all([user, *blocks])
    db.flush()
    houses = {
        block.id: [
            Household(
                house_number=f"{block.id}-{n}",
                block_id=block.id,
                category_id=household.category_id,
                owner_name="O",
                owner_email=f"h{block.id}-{n}@example.com",
            )
            for n in range(40)
        ]
        for block in blocks
    }
    db.add_all([house for group in houses.values() for house in group])
    db.flush()

    timeline, outages = [], []  # (minute, order, block, household or the outage that ends)
    for block_id, group in houses.items():
        for house in group:
            minute = rng.expovariate(1 / (10 * 24 * 60))
            while minute < minutes:
                timeline.append((minute, 0, block_id, house.id))
                minute += rng.expovariate(1 / (10 * 24 * 60))
        start = rng.expovariate(1 / (3 * 24 * 60))
        while start < minutes:
            end = start + rng.uniform(60, 180)
            outages.append((block_id, start, end))
            for house in rng.sample(group, 12):
                if (minute := start + rng.expovariate(1 / 10)) < end:
                    timeline.append((minute, 0, block_id, house.id))
            timeline.append((end, 1, block_id, None))
            start = end + rng.expovariate(1 / (3 * 24 * 60))

    for minute, _, block_id, house_id in sorted(timeline, key=lambda t: t[:3]):
        if house_id is None:  # the office resolves the outage
            for event in db.scalars(
                select(Event).join(EventBlock).where(EventBlock.block_id == block_id, Event.status == "active")
            ):
                event.status, event.ended_at = "resolved", at(minute)
        else:
            db.add(
                Report(
                    user_id=user.id,
                    household_id=house_id,
                    block_id=block_id,
                    kind="outage",
                    utility_type="electricity",
                    created_at=at(minute),
                )
            )
            db.flush()
            engine.run_detection(db, block_id, CONFIG, at(minute))
        db.commit()

    confirmed = db.execute(
        select(EventBlock.block_id, Event.started_at).join(Event).where(Event.scope == "block")
    ).all()
    # an event is right when it begins during a real outage, or at most one window before it with a lone report
    found = {
        outage: [e for e in confirmed if e.block_id == outage[0] and at(outage[1] - 15) <= e.started_at < at(outage[2])]
        for outage in outages
    }
    right = {e for matches in found.values() for e in matches}
    false = len(confirmed) - len(right)
    detected = sum(bool(matches) for matches in found.values())
    print(
        f"\n{len(timeline)} steps, {len(outages)} outages, {detected} detected, {len(confirmed)} events, {false} false"
    )
    assert len(outages) >= 25 and detected / len(outages) >= 0.85
    assert false / len(confirmed) < 0.10
