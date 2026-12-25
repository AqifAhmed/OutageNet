"""Login, access tokens, refresh tokens and logout."""

import time

import jwt
import pytest

from app.core.config import get_settings
from tests.conftest import bearer, log_in


def me(client, token):
    return client.get("auth/me", headers=bearer(token))


def refresh(client, token):
    return client.post("auth/refresh", json={"refresh_token": token})


def signed(claims, secret=None, algorithm="HS256"):
    return jwt.encode(claims, secret if secret is not None else get_settings().jwt_secret, algorithm)


def test_login_and_profile(client, owner):
    response = log_in(client, "SARA@example.com")
    assert response.status_code == 200
    profile = me(client, response.json()["access_token"]).json()
    assert profile["role"] == "owner"
    assert profile["household"]["house_number"] == "12" and profile["block"]["name"] == "Block C"
    claims = jwt.decode(response.json()["access_token"], options={"verify_signature": False})
    assert claims["block_id"] == profile["block"]["id"]
    assert 895 <= claims["exp"] - claims["iat"] <= 900


def test_a_wrong_password_and_an_unknown_email_look_the_same(client, owner):
    wrong, unknown = log_in(client, "sara@example.com", "wrong-password"), log_in(client, "nobody@example.com")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_expired_and_forged_tokens_are_refused(client, owner):
    now = int(time.time())
    claims = {"sub": str(owner["user"]["id"]), "type": "access", "role": "owner", "iat": now, "exp": now + 60}
    assert me(client, signed(claims)).status_code == 200
    assert me(client, signed({**claims, "exp": now - 1})).status_code == 401
    assert me(client, signed(claims, secret="another-secret-another-secret-00")).status_code == 401
    assert me(client, signed(claims, secret="", algorithm="none")).status_code == 401
    assert me(client, "not-a-token").status_code == 401
    assert client.get("auth/me").status_code == 401


def test_a_token_is_accepted_only_for_its_own_purpose(client, owner):
    assert me(client, owner["refresh_token"]).status_code == 401
    assert refresh(client, owner["access_token"]).status_code == 401


def test_refresh_gives_a_new_access_token(client, owner):
    response = refresh(client, owner["refresh_token"])
    assert response.status_code == 200
    assert me(client, response.json()["access_token"]).status_code == 200


def test_logout_revokes_only_that_refresh_token(client, owner):
    other = log_in(client, "sara@example.com").json()
    assert client.post("auth/logout", json={"refresh_token": owner["refresh_token"]}).status_code == 204
    assert refresh(client, owner["refresh_token"]).status_code == 401
    assert refresh(client, other["refresh_token"]).status_code == 200


def test_deactivating_the_household_stops_its_accounts(client, owner, household, db):
    household.is_active = False
    db.commit()
    assert me(client, owner["access_token"]).status_code == 401
    assert refresh(client, owner["refresh_token"]).status_code == 401
    assert log_in(client, "sara@example.com").status_code == 401


@pytest.mark.parametrize(
    "method, path",
    [
        ("GET", "admin/blocks"),
        ("POST", "admin/blocks"),
        ("GET", "admin/households"),
        ("POST", "admin/households/import"),
        ("POST", "admin/households/1/invitations"),
    ],
)
def test_only_staff_reach_the_office_endpoints(client, owner, staff, method, path):
    assert client.request(method, path).status_code == 401
    assert client.request(method, path, headers=bearer(owner["access_token"])).status_code == 403
    assert client.request(method, path, headers=staff).status_code not in (401, 403)
