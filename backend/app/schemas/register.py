from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints


class BlockIn(BaseModel):
    name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50, pattern=r"^[^\x00-\x1f]+$")
    ]


class BlockOut(BaseModel):
    id: int
    name: str
    fcm_topic: str
    household_count: int


class RejectedRow(BaseModel):
    row: int
    house_number: str
    reason: str


class ImportOut(BaseModel):
    created: int
    rejected: list[RejectedRow]


class HouseholdOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    house_number: str
    block_id: int
    category_id: int
    owner_name: str
    owner_email: str
    is_active: bool


class HouseholdPage(BaseModel):
    items: list[HouseholdOut]
    total: int
    page: int


class InvitationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    expires_at: datetime
