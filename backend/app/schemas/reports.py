from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class ReportIn(BaseModel):
    # an unknown field is refused, so a client cannot believe that it chose the block itself
    model_config = ConfigDict(extra="forbid")

    kind: Literal["outage"]
    utility_type: Literal["electricity", "water", "gas"]


class ReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str
    created_at: datetime
