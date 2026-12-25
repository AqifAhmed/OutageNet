"""Invitations: stored as a hash, valid for 72 hours, usable once."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.security import hash_token
from app.models import Invitation, User
from tests.conftest import PASSWORD


def invite(client, staff, household):
    return client.post(f"admin/households/{household.id}/invitations", headers=staff)


def redeem(client, token, **changes):
    return client.post(
        "auth/invitations/redeem", json={"token": token, "full_name": "Sara Khan", "password": PASSWORD, **changes}
    )


def test_only_the_hash_of_the_token_is_stored(client, staff, household, outbox, db):
    response = invite(client, staff, household)
    assert response.status_code == 201
    assert outbox[0]["To"] == "sara@example.com"
    token = outbox.token()
    assert token not in response.text
    stored = db.scalars(select(Invitation)).one()
    assert stored.token_hash == hash_token(token) != token
    remaining = stored.expires_at - datetime.now(UTC)
    assert timedelta(hours=71, minutes=59) < remaining <= timedelta(hours=72)


def test_redeeming_creates_the_owner_linked_to_the_household(client, owner, household, db):
    assert owner["user"]["role"] == "owner"
    assert owner["user"]["household_id"] == household.id
    user = db.get(User, owner["user"]["id"])
    assert user.email == "sara@example.com"
    assert user.password_hash.startswith("$2") and PASSWORD not in user.password_hash


def test_an_invitation_works_once(client, owner, outbox):
    again = redeem(client, outbox.token())
    assert again.status_code == 400 and again.json()["code"] == "invalid_invitation"


def test_two_redemptions_at_the_same_time_create_one_account(client, staff, household, outbox, db):
    invite(client, staff, household)
    with ThreadPoolExecutor(4) as pool:
        codes = sorted(r.status_code for r in pool.map(lambda _: redeem(client, outbox.token()), range(4)))
    assert codes == [201, 400, 400, 400]
    assert len(db.scalars(select(User).where(User.household_id == household.id)).all()) == 1


def test_an_expired_or_unknown_invitation_is_refused(client, staff, household, outbox, db):
    invite(client, staff, household)
    db.scalars(select(Invitation)).one().expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.commit()
    assert redeem(client, outbox.token()).status_code == 400
    assert redeem(client, "made-up-token").status_code == 400


def test_a_new_invitation_replaces_the_open_one(client, staff, household, outbox):
    invite(client, staff, household)
    invite(client, staff, household)
    assert redeem(client, outbox.token(0)).status_code == 400
    assert redeem(client, outbox.token(1)).status_code == 201


def test_a_later_account_of_the_household_is_a_resident(client, owner, household, db):
    db.add(
        Invitation(
            household_id=household.id,
            email="bilal@example.com",
            token_hash=hash_token("member"),
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
    )
    db.commit()
    assert redeem(client, "member", full_name="Bilal Khan").json()["user"]["role"] == "resident"


def test_who_cannot_be_invited(client, staff, owner, household, db):
    assert invite(client, staff, household).status_code == 409  # the owner has an account
    assert client.post("admin/households/999/invitations", headers=staff).status_code == 404


def test_a_deactivated_household_cannot_join(client, staff, household, outbox, db):
    invite(client, staff, household)
    household.is_active = False
    db.commit()
    assert redeem(client, outbox.token()).status_code == 400
    assert invite(client, staff, household).status_code == 409


@pytest.mark.parametrize(
    "changes",
    [
        {"password": "short"},
        {"password": "x" * 73},
        {"full_name": "   "},
        {"token": ""},
    ],
)
def test_invalid_input_is_refused_without_repeating_it(client, changes):
    response = redeem(client, **{"token": "some-token", **changes})
    assert response.status_code == 422
    assert response.json()["code"] == "invalid_input" and response.json()["errors"][0]["field"] in changes
    assert "x" * 73 not in response.text
