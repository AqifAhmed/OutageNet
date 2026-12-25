"""Detection engine, tested with synthetic streams of reports."""

import random
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.session import get_engine
from app.models import Block, Event, EventBlock, Household, Report, User
from app.services.detection import engine
from app.services.detection.clusterer import group_by_time
from app.services.detection.config import KEY, DetectionConfig, load_config
from app.workers.tasks import run_detection
from tests.conftest import bearer

START = datetime(2027, 1, 20, 18, 0, tzinfo=UTC)
CONFIG = DetectionConfig(time_window_minutes=15, block_threshold=3)


@pytest.fixture
def colony(db, household):
    """Six houses with one resident each in Block C, and six in Block D."""
    other = Block(name="Block D", fcm_topic="block-d")
    db.add(other)
    db.flush()
    residents = {}
    for name, block_id in (("C", household.block_id), ("D", other.id)):
        for n in range(6):
            email = f"{name}{n}@example.com".lower()
            house = Household(
                house_number=f"{name}{n}",
                block_id=block_id,
                category_id=household.category_id,
                owner_name=f"Owner {name}{n}",
                owner_email=email,
            )
            db.add(house)
            db.flush()
            user = User(household_id=house.id, full_name=house.owner_name, email=email, password_hash="x", role="owner")
            db.add(user)
            residents[f"{name}{n}"] = user
    db.commit()
    return residents


def stream(db, colony, *reports, utility="electricity"):
    """Files reports given as (house, minutes after the start)."""
    rows = []
    for house, minute in reports:
        user = colony[house]
        rows.append(
            Report(
                user_id=user.id,
                household_id=user.household_id,
                block_id=user.household.block_id,
                kind="outage",
                utility_type=utility,
                created_at=START + timedelta(minutes=minute),
            )
        )
    db.add_all(rows)
    db.commit()
    return rows


def detect(db, config=CONFIG):
    for block_id in engine.blocks_with_pending_reports(db):
        engine.run_detection(db, block_id, config)
        db.commit()


def events(db):
    return db.scalars(select(Event).order_by(Event.id)).all()


def statuses(rows):
    return [r.status for r in rows]


# ---------------------------------------------------------------- grouping


def test_reports_of_one_block_inside_the_window_form_one_group(db, colony):
    rows = stream(db, colony, ("C0", 0), ("C1", 4), ("C2", 9), ("C3", 12))
    detect(db)
    (event,) = events(db)
    assert (event.type, event.utility_type, event.scope, event.status) == ("outage", "electricity", "block", "active")
    assert event.started_at == START
    assert db.scalars(select(EventBlock.block_id)).all() == [colony["C0"].household.block_id]
    assert statuses(rows) == ["grouped"] * 4 and {r.event_id for r in rows} == {event.id}


def test_a_lone_report_stays_unconfirmed(db, colony):
    rows = stream(db, colony, ("C0", 0))
    detect(db)
    assert events(db) == [] and statuses(rows) == ["pending"]


def test_reports_below_the_threshold_stay_unconfirmed(db, colony):
    rows = stream(db, colony, ("C0", 0), ("C1", 1))
    detect(db)
    assert events(db) == [] and statuses(rows) == ["pending"] * 2


def test_one_household_cannot_confirm_an_outage_alone(db, colony):
    stream(db, colony, *[("C0", minute) for minute in range(6)])
    detect(db)
    assert events(db) == []


def test_reports_far_apart_are_not_grouped(db, colony):
    stream(db, colony, ("C0", 0), ("C1", 16), ("C2", 32))
    detect(db)
    assert events(db) == []


def test_reports_of_different_blocks_are_not_grouped(db, colony):
    stream(db, colony, ("C0", 0), ("C1", 1), ("D0", 2), ("D1", 3))
    detect(db)
    assert events(db) == []


def test_reports_of_different_utilities_are_not_grouped(db, colony):
    stream(db, colony, ("C0", 0), ("C1", 1))
    stream(db, colony, ("C2", 2), ("C3", 3), utility="water")
    detect(db)
    assert events(db) == []


def test_an_old_lone_report_is_left_out_of_a_later_outage(db, colony):
    old, *outage = stream(db, colony, ("C5", 0), ("C0", 100), ("C1", 101), ("C2", 102))
    detect(db)
    assert old.status == "pending" and statuses(outage) == ["grouped"] * 3
    assert events(db)[0].started_at == START + timedelta(minutes=100)


def test_outages_of_two_blocks_open_two_events(db, colony):
    stream(db, colony, *[(f"{block}{n}", n) for block in "CD" for n in range(3)])
    detect(db)
    assert len(events(db)) == 2
    assert len(set(db.scalars(select(EventBlock.block_id)))) == 2


# ---------------------------------------------------------------- an open event


def test_later_reports_join_the_open_event(db, colony):
    stream(db, colony, ("C0", 0), ("C1", 1), ("C2", 2))
    detect(db)
    (late,) = stream(db, colony, ("C3", 50))
    detect(db)
    (event,) = events(db)
    assert late.event_id == event.id and event.started_at == START


def test_running_detection_again_changes_nothing(db, colony):
    rows = stream(db, colony, ("C0", 0), ("C1", 1), ("C2", 2), ("D0", 2))
    detect(db)
    before = [(r.status, r.event_id) for r in rows]
    detect(db)
    engine.run_detection(db, colony["C0"].household.block_id, CONFIG)
    db.commit()
    assert len(events(db)) == 1 and [(r.status, r.event_id) for r in rows] == before


def test_a_new_outage_after_the_first_is_resolved_opens_a_new_event(db, colony):
    stream(db, colony, ("C0", 0), ("C1", 1), ("C2", 2))
    detect(db)
    (first,) = events(db)
    first.status, first.ended_at = "resolved", START + timedelta(minutes=60)
    db.commit()
    stream(db, colony, ("C0", 300), ("C1", 301), ("C2", 302))
    detect(db)
    assert [e.status for e in events(db)] == ["resolved", "active"]


def test_two_workers_at_the_same_time_open_one_event(db, colony):
    stream(db, colony, *[(f"C{n}", n) for n in range(6)])
    block_id = colony["C0"].household.block_id

    def work(_):
        with Session(get_engine()) as session:
            engine.run_detection(session, block_id, CONFIG)
            session.commit()

    with ThreadPoolExecutor(5) as pool:
        list(pool.map(work, range(5)))
    assert len(events(db)) == 1


# ---------------------------------------------------------------- clustering


def reference_dbscan(minutes, eps, min_points=2):
    """DBSCAN as published: core points, reachability and noise. Returns a set of groups of indexes."""
    near = [[j for j, b in enumerate(minutes) if abs(a - b) <= eps] for a in minutes]
    label, groups = {}, []
    for i in range(len(minutes)):
        if i in label or len(near[i]) < min_points:
            continue
        group, queue = set(), [i]
        while queue:
            point = queue.pop()
            if point in label:
                continue
            label[point] = len(groups)
            group.add(point)
            if len(near[point]) >= min_points:
                queue.extend(near[point])
        groups.append(frozenset(group))
    return set(groups) | {frozenset([i]) for i in range(len(minutes)) if i not in label}


def test_grouping_gives_the_same_result_as_dbscan():
    rng = random.Random(4)
    for _ in range(300):
        minutes = [rng.randint(0, 240) for _ in range(rng.randint(0, 25))]
        reports = [Report(id=i, created_at=START + timedelta(minutes=m)) for i, m in enumerate(minutes)]
        eps = rng.randint(1, 30)
        groups = {frozenset(r.id for r in g) for g in group_by_time(reports, timedelta(minutes=eps))}
        assert groups == reference_dbscan(minutes, eps)


# ---------------------------------------------------------------- configuration and jobs


def test_the_configuration_in_redis_replaces_the_defaults(db, colony, redis):
    assert load_config(redis) == CONFIG
    redis.hset(KEY, mapping={"block_threshold": 2})
    assert load_config(redis) == DetectionConfig(time_window_minutes=15, block_threshold=2)
    stream(db, colony, ("C0", 0), ("C1", 1))
    run_detection()
    assert len(events(db)) == 1


def test_the_scheduled_run_covers_every_block(db, colony):
    stream(db, colony, *[(f"{block}{n}", n) for block in "CD" for n in range(3)])
    run_detection()
    assert len(events(db)) == 2


def test_from_the_report_endpoint_to_the_event(client, db, colony):
    for n in range(3):
        colony[f"C{n}"].password_hash = hash_password("a-good-password")
    db.commit()
    counts = []
    for n in range(3):
        login = client.post("auth/login", json={"email": f"c{n}@example.com", "password": "a-good-password"}).json()
        body = {"kind": "outage", "utility_type": "gas"}
        assert client.post("reports", headers=bearer(login["access_token"]), json=body).status_code == 201
        counts.append(len(events(db)))
    assert counts == [0, 0, 1]
