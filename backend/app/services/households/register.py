"""Household register of the colony office: blocks, households and the CSV importer."""

import csv
import io
import re
from dataclasses import dataclass, field

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import BadRequest, Conflict
from app.models import Block, HouseCategory, Household

COLUMNS = ("house_number", "block", "category", "owner_name", "owner_email")
MAX_LENGTH = {"house_number": 20, "owner_name": 100, "owner_email": 255}
_email = TypeAdapter(EmailStr)


@dataclass
class ImportResult:
    created: int = 0
    rejected: list[dict] = field(default_factory=list)


def create_block(db: Session, name: str) -> Block:
    if db.scalar(select(Block.id).where(func.lower(Block.name) == name.lower())):
        raise Conflict("A block with this name exists")
    topic = "block-" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-").removeprefix("block-")
    if topic == "block-" or db.scalar(select(Block.id).where(Block.fcm_topic == topic)):
        raise Conflict("The block name is too similar to an existing one or has no letters or digits")
    block = Block(name=name, fcm_topic=topic)
    db.add(block)
    db.flush()
    return block


def list_blocks(db: Session) -> list[dict]:
    rows = db.execute(
        select(Block, func.count(Household.id))
        .outerjoin(Household, Household.block_id == Block.id)
        .group_by(Block.id)
        .order_by(Block.name)
    )
    return [{"id": b.id, "name": b.name, "fcm_topic": b.fcm_topic, "household_count": n} for b, n in rows]


def list_households(db: Session, block_id: int | None, search: str | None, page: int, size: int):
    query = select(Household)
    if block_id is not None:
        query = query.where(Household.block_id == block_id)
    if search:
        query = query.where(
            or_(
                *(
                    c.icontains(search, autoescape=True)
                    for c in (Household.house_number, Household.owner_name, Household.owner_email)
                )
            )
        )
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    items = db.scalars(query.order_by(Household.house_number).offset((page - 1) * size).limit(size)).all()
    return items, total


def _read_rows(content: bytes) -> csv.DictReader:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as err:
        raise BadRequest("The file is not a UTF-8 CSV file", "invalid_file") from err
    reader = csv.DictReader(io.StringIO(text, newline=""), restval="")
    reader.fieldnames = [(name or "").strip().lower() for name in reader.fieldnames or []]
    missing = [c for c in COLUMNS if c not in reader.fieldnames]
    if missing:
        raise BadRequest("Missing columns: " + ", ".join(missing), "invalid_file")
    return reader


def import_register(db: Session, content: bytes) -> ImportResult:
    """Creates a household from every valid row; a row that fails is returned with the reason."""
    reader = _read_rows(content)
    blocks = {name.lower(): id_ for id_, name in db.execute(select(Block.id, Block.name))}
    categories = {name.lower(): id_ for id_, name in db.execute(select(HouseCategory.id, HouseCategory.name))}
    taken = {number.lower() for number in db.scalars(select(Household.house_number))}
    result = ImportResult()
    try:
        for row in reader:
            values = {c: row[c].strip() for c in COLUMNS}
            if not any(values.values()):
                continue
            reason = _problem(values, blocks, categories, taken)
            if reason:
                result.rejected.append(
                    {"row": reader.line_num, "house_number": values["house_number"], "reason": reason}
                )
                continue
            taken.add(values["house_number"].lower())
            db.add(
                Household(
                    house_number=values["house_number"],
                    block_id=blocks[values["block"].lower()],
                    category_id=categories[values["category"].lower()],
                    owner_name=values["owner_name"],
                    owner_email=values["owner_email"].lower(),
                )
            )
            result.created += 1
    except csv.Error as err:
        raise BadRequest("The file is not a valid CSV file", "invalid_file") from err
    db.flush()
    return result


def _problem(values: dict, blocks: dict, categories: dict, taken: set) -> str | None:
    for column in COLUMNS:
        if not values[column]:
            return f"{column} is empty"
        if len(values[column]) > MAX_LENGTH.get(column, 50):
            return f"{column} is too long"
        if "\x00" in values[column]:
            return f"{column} has an invalid character"
    if values["house_number"].lower() in taken:
        return "house number is already registered"
    if values["block"].lower() not in blocks:
        return "unknown block"
    if values["category"].lower() not in categories:
        return "unknown category"
    try:
        _email.validate_python(values["owner_email"])
    except ValidationError:
        return "invalid email address"
    return None
