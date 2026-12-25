"""Password reset: the link works once, for an hour, and ends earlier sessions."""

from tests.conftest import PASSWORD, log_in

NEW = "another-good-password"


def ask(client, address):
    return client.post("auth/password-reset", json={"email": address})


def confirm(client, token, password=NEW):
    return client.post("auth/password-reset/confirm", json={"token": token, "new_password": password})


def test_reset_changes_the_password_and_ends_earlier_sessions(client, owner, outbox):
    ask(client, "sara@example.com")
    assert outbox[-1]["To"] == "sara@example.com"
    assert confirm(client, outbox.token()).status_code == 204
    assert log_in(client, "sara@example.com", PASSWORD).status_code == 401
    new_session = log_in(client, "sara@example.com", NEW)
    assert new_session.status_code == 200
    assert client.post("auth/refresh", json={"refresh_token": owner["refresh_token"]}).status_code == 401
    assert client.post("auth/refresh", json={"refresh_token": new_session.json()["refresh_token"]}).status_code == 200


def test_the_link_works_once(client, owner, outbox):
    ask(client, "sara@example.com")
    assert confirm(client, outbox.token()).status_code == 204
    assert confirm(client, outbox.token(), "a-third-password").status_code == 400
    assert log_in(client, "sara@example.com", NEW).status_code == 200


def test_a_password_that_is_too_short_does_not_use_up_the_link(client, owner, outbox):
    ask(client, "sara@example.com")
    assert confirm(client, outbox.token(), "short").status_code == 422
    assert confirm(client, outbox.token()).status_code == 204


def test_the_link_is_stored_as_a_hash_and_expires_after_an_hour(client, owner, outbox, redis):
    ask(client, "sara@example.com")
    (key,) = redis.keys("password-reset:*")
    assert outbox.token() not in key
    assert 3590 < redis.ttl(key) <= 3600
    redis.pexpire(key, 1)
    while redis.exists(key):
        pass
    assert confirm(client, outbox.token()).status_code == 400


def test_an_unknown_address_gets_the_same_answer_and_no_email(client, owner, outbox):
    before = len(outbox)
    unknown = ask(client, "nobody@example.com")
    assert len(outbox) == before
    known = ask(client, "sara@example.com")
    assert (unknown.status_code, unknown.json()) == (known.status_code, known.json())
    assert known.status_code == 202
