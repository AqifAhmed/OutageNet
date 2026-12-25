"""Outage reports: the user chooses only the utility; household, block and time are recorded automatically."""

from datetime import UTC, datetime, timedelta

import pytest
from kombu.exceptions import OperationalError
from sqlalchemy import select

from app.cli import create_account
from app.models import Report
from app.workers import tasks
from tests.conftest import PASSWORD, bearer, log_in


@pytest.fixture
def jobs(monkeypatch):
    """Blocks for which a detection job was queued."""
    queued = []
    monkeypatch.setattr(tasks.run_detection, "apply_async", lambda args, **_: queued.append(*args))
    return queued


def report(client, token, **body):
    return client.post("reports", headers=bearer(token), json={"kind": "outage", "utility_type": "electricity", **body})


@pytest.mark.parametrize("utility", ["electricity", "water", "gas"])
def test_a_report_is_stored_with_household_block_and_time(client, owner, household, jobs, db, utility):
    response = report(client, owner["access_token"], utility_type=utility)
    assert response.status_code == 201
    saved = db.scalars(select(Report)).one()
    assert (saved.kind, saved.utility_type, saved.status) == ("outage", utility, "pending")
    assert (saved.user_id, saved.household_id, saved.block_id) == (
        owner["user"]["id"],
        household.id,
        household.block_id,
    )
    assert abs(datetime.now(UTC) - saved.created_at) < timedelta(seconds=10)
    assert saved.event_id is None
    body = response.json()
    assert (body["id"], body["status"]) == (saved.id, "pending")
    assert datetime.fromisoformat(body["created_at"]) == saved.created_at


def test_one_detection_job_is_queued_for_each_report(client, owner, household, jobs):
    report(client, owner["access_token"])
    assert jobs == [household.block_id]
    report(client, owner["access_token"], utility_type="water")
    assert jobs == [household.block_id] * 2


@pytest.mark.parametrize(
    "changes",
    [{"utility_type": "internet"}, {"utility_type": None}, {"kind": "party"}, {"block_id": 99}, {"household_id": 99}],
)
def test_an_invalid_report_is_refused_and_not_stored(client, owner, jobs, db, changes):
    response = report(client, owner["access_token"], **changes)
    assert response.status_code == 422
    assert response.json()["errors"][0]["field"] in changes
    assert db.scalars(select(Report)).all() == [] and jobs == []


def test_a_missing_utility_is_refused(client, owner, jobs):
    response = client.post("reports", headers=bearer(owner["access_token"]), json={"kind": "outage"})
    assert response.status_code == 422 and jobs == []


def test_only_a_member_of_a_household_reports_an_outage(client, staff, jobs, db):
    create_account(db, "guard", "Gate", "gate@example.com", PASSWORD)
    db.commit()
    guard = log_in(client, "gate@example.com").json()["access_token"]
    assert report(client, guard).status_code == 403
    outage = {"kind": "outage", "utility_type": "gas"}
    assert client.post("reports", headers=staff, json=outage).status_code == 403
    assert client.post("reports", json=outage).status_code == 401
    assert db.scalars(select(Report)).all() == [] and jobs == []


def test_a_report_is_kept_when_the_job_queue_is_down(client, owner, monkeypatch, db):
    def down(*_, **__):
        raise OperationalError("queue is down")

    monkeypatch.setattr(tasks.run_detection, "apply_async", down)
    assert report(client, owner["access_token"]).status_code == 201
    assert len(db.scalars(select(Report)).all()) == 1
