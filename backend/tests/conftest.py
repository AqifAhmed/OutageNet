"""Tests run against a real PostgreSQL and Redis; only the email gateway is replaced by a fake."""

import re
from urllib.parse import parse_qs, urlparse

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.cli import create_account
from app.core.config import get_settings
from app.core.redis import get_redis
from app.db.session import get_engine
from app.main import app
from app.models import Base, Block, HouseCategory, Household, User
from app.workers import email
from app.workers.celery_app import celery

PASSWORD = "a-good-password"


@pytest.fixture(scope="session", autouse=True)
def schema():
    # every test empties the database, so never run against another one
    assert make_url(get_settings().database_url).database.endswith("_test")
    assert get_settings().redis_url.endswith("/15")
    command.upgrade(Config("alembic.ini"), "head")
    celery.conf.update(task_always_eager=True, task_eager_propagates=True)


@pytest.fixture(autouse=True)
def clean_state(schema):
    with get_engine().begin() as connection:
        tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
        connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    get_redis().flushdb()


@pytest.fixture
def redis():
    return get_redis()


@pytest.fixture
def db():
    with Session(get_engine(), expire_on_commit=False) as session:
        yield session


class Outbox(list):
    def token(self, index: int = -1) -> str:
        link = re.search(r"https?://\S+", self[index].get_content()).group()
        return parse_qs(urlparse(link).query)["token"][0]


@pytest.fixture(autouse=True)
def outbox(monkeypatch):
    sent = Outbox()
    monkeypatch.setattr(email, "send_email", sent.append)
    return sent


@pytest.fixture
def client():
    with TestClient(app, base_url="http://test/api/v1/") as test_client:
        yield test_client


@pytest.fixture
def household(db):
    """House 12 in Block C, as the office would have loaded it."""
    block = Block(name="Block C", fcm_topic="block-c")
    category = HouseCategory(name="10 Marla", monthly_fee=5000)
    db.add_all([block, category])
    db.flush()
    house = Household(
        house_number="12",
        block_id=block.id,
        category_id=category.id,
        owner_name="Sara Khan",
        owner_email="sara@example.com",
    )
    db.add(house)
    db.commit()
    return house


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


def log_in(client, address, password=PASSWORD):
    return client.post("auth/login", json={"email": address, "password": password})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def staff(client, db):
    """Headers of a logged-in member of the office."""
    create_account(db, "staff", "Office", "office@example.com", PASSWORD)
    db.commit()
    return bearer(log_in(client, "office@example.com").json()["access_token"])


@pytest.fixture
def owner(client, staff, household, outbox):
    """The owner of House 12 after redeeming the invitation: the response body of the redemption."""
    assert client.post(f"admin/households/{household.id}/invitations", headers=staff).status_code == 201
    response = client.post(
        "auth/invitations/redeem", json={"token": outbox.token(), "full_name": "Sara Khan", "password": PASSWORD}
    )
    assert response.status_code == 201
    return response.json()
