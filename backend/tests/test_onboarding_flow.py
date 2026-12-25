"""Integration: auth, data access, PostgreSQL and email in one onboarding flow."""

from tests.conftest import PASSWORD, bearer


def test_from_the_register_to_logout(client, staff, household, outbox):
    register = "house_number,block,category,owner_name,owner_email\n21,Block C,10 Marla,Omar Farooq,omar@example.com\n"
    imported = client.post(
        "admin/households/import", headers=staff, files={"file": ("register.csv", register.encode())}
    )
    assert imported.json() == {"created": 1, "rejected": []}
    house = client.get("admin/households", headers=staff, params={"search": "omar"}).json()["items"][0]
    assert client.post(f"admin/households/{house['id']}/invitations", headers=staff).status_code == 201

    assert (
        client.post(
            "auth/invitations/redeem", json={"token": outbox.token(), "full_name": "Omar Farooq", "password": PASSWORD}
        ).status_code
        == 201
    )
    session = client.post("auth/login", json={"email": "omar@example.com", "password": PASSWORD}).json()
    profile = client.get("auth/me", headers=bearer(session["access_token"])).json()
    assert profile["household"] == {"id": house["id"], "house_number": "21"}
    assert profile["block"]["id"] == household.block_id

    refresh = {"refresh_token": session["refresh_token"]}
    renewed = client.post("auth/refresh", json=refresh).json()["access_token"]
    assert client.get("auth/me", headers=bearer(renewed)).status_code == 200
    assert client.post("auth/logout", json=refresh).status_code == 204
    assert client.post("auth/refresh", json=refresh).status_code == 401
