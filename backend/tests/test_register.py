"""Register import: valid rows are saved, bad rows are returned with the reason."""

from sqlalchemy import select

from app.models import Household

HEADER = "house_number,block,category,owner_name,owner_email\n"


def upload(client, headers, content):
    data = content.encode() if isinstance(content, str) else content
    return client.post("admin/households/import", headers=headers, files={"file": ("register.csv", data, "text/csv")})


def test_import_saves_valid_rows_and_returns_the_rest_with_a_reason(client, staff, household, db):
    response = upload(
        client,
        staff,
        HEADER
        + "\n".join(
            [
                "14,block c,10 marla,Ali Raza,Ali@Example.com",
                "12,Block C,10 Marla,Someone Else,else@example.com",
                "14,Block C,10 Marla,Repeated,repeated@example.com",
                "15,Block Z,10 Marla,Unknown Block,a@example.com",
                "16,Block C,2 Kanal,Unknown Category,b@example.com",
                "17,Block C,10 Marla,Bad Email,not-an-email",
                "18,Block C,10 Marla,,c@example.com",
                ",,,,",
                "19,Block C",
            ]
        ),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["created"] == 1
    assert [(r["row"], r["reason"]) for r in body["rejected"]] == [
        (3, "house number is already registered"),
        (4, "house number is already registered"),
        (5, "unknown block"),
        (6, "unknown category"),
        (7, "invalid email address"),
        (8, "owner_name is empty"),
        (10, "category is empty"),
    ]
    saved = db.scalars(select(Household).where(Household.house_number == "14")).one()
    assert (saved.block_id, saved.owner_name, saved.owner_email) == (household.block_id, "Ali Raza", "ali@example.com")


def test_import_accepts_a_file_saved_by_excel(client, staff, household):
    content = b"\xef\xbb\xbf" + (HEADER + "20,Block C,10 Marla,Hina,hina@example.com\n").replace("\n", "\r\n").encode()
    assert upload(client, staff, content).json() == {"created": 1, "rejected": []}


def test_import_refuses_a_file_that_is_not_the_register(client, staff):
    missing = upload(client, staff, "house_number,block\n1,A\n")
    assert missing.status_code == 400
    assert missing.json()["message"] == "Missing columns: category, owner_name, owner_email"
    assert upload(client, staff, b"\xff\xfe\x00\x01").json()["code"] == "invalid_file"
    assert upload(client, staff, "").status_code == 400


def test_blocks_get_a_topic_and_a_unique_name(client, staff, household):
    created = client.post("admin/blocks", headers=staff, json={"name": "Block D"})
    assert created.status_code == 201 and created.json()["fcm_topic"] == "block-d"
    assert client.post("admin/blocks", headers=staff, json={"name": "block d"}).status_code == 409
    counts = {b["name"]: b["household_count"] for b in client.get("admin/blocks", headers=staff).json()}
    assert counts == {"Block C": 1, "Block D": 0}


def test_household_list_is_searched_and_paged(client, staff, household):
    upload(client, staff, HEADER + "".join(f"{n},Block C,10 Marla,Owner {n},o{n}@example.com\n" for n in range(30, 35)))
    page = client.get("admin/households", headers=staff, params={"size": 2, "page": 2}).json()
    assert page["total"] == 6 and len(page["items"]) == 2
    found = client.get("admin/households", headers=staff, params={"search": "sara"}).json()
    assert [h["house_number"] for h in found["items"]] == ["12"]
    assert client.get("admin/households", headers=staff, params={"search": "%"}).json()["total"] == 0
