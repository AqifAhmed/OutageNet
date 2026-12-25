from typing import Annotated

from fastapi import APIRouter, Depends, Query, UploadFile

from app.api.deps import Db, require_role
from app.core.errors import BadRequest
from app.models import Household
from app.schemas import register as s
from app.services.auth.invitations import create_invitation
from app.services.households import register
from app.workers.tasks import send_account_email

MAX_IMPORT_BYTES = 2 * 1024 * 1024

router = APIRouter(prefix="/admin", tags=["Household register (office)"], dependencies=[Depends(require_role("staff"))])


@router.get("/blocks")
def list_blocks(db: Db) -> list[s.BlockOut]:
    return register.list_blocks(db)


@router.post("/blocks", status_code=201)
def create_block(body: s.BlockIn, db: Db) -> s.BlockOut:
    block = register.create_block(db, body.name)
    db.commit()
    return s.BlockOut(id=block.id, name=block.name, fcm_topic=block.fcm_topic, household_count=0)


@router.post("/households/import")
def import_households(file: UploadFile, db: Db) -> s.ImportOut:
    content = file.file.read(MAX_IMPORT_BYTES + 1)
    if len(content) > MAX_IMPORT_BYTES:
        raise BadRequest("The file is larger than 2 MB", "invalid_file")
    result = register.import_register(db, content)
    db.commit()
    return s.ImportOut(created=result.created, rejected=result.rejected)


@router.get("/households")
def list_households(
    db: Db,
    block_id: int | None = None,
    search: Annotated[str | None, Query(max_length=100, pattern=r"^[^\x00]*$")] = None,
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> s.HouseholdPage:
    items, total = register.list_households(db, block_id, search, page, size)
    return s.HouseholdPage(items=items, total=total, page=page)


@router.post("/households/{household_id}/invitations", status_code=201)
def invite_owner(household_id: int, db: Db) -> s.InvitationOut:
    invitation, token = create_invitation(db, household_id)
    name = db.get(Household, household_id).owner_name
    db.commit()  # the email is queued only once the invitation is saved
    send_account_email.delay("invitation", invitation.email, name, token)
    return s.InvitationOut.model_validate(invitation)
