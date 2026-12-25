from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints

from app.core.security import MAX_PASSWORD_BYTES


def _fits_bcrypt(password: str) -> str:
    if len(password.encode()) > MAX_PASSWORD_BYTES:
        raise ValueError(f"The password is longer than {MAX_PASSWORD_BYTES} bytes")
    if "\x00" in password:
        raise ValueError("The password has an invalid character")
    return password


NewPassword = Annotated[str, Field(min_length=8), AfterValidator(_fits_bcrypt)]
Token = Annotated[str, Field(min_length=1, max_length=2000)]
Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100, pattern=r"^[^\x00-\x1f]+$")
]


class RedeemIn(BaseModel):
    token: Token
    full_name: Name
    password: NewPassword


class LoginIn(BaseModel):
    email: EmailStr
    password: Annotated[str, Field(min_length=1, max_length=200, pattern=r"^[^\x00]+$")]


class RefreshIn(BaseModel):
    refresh_token: Token


class PasswordResetIn(BaseModel):
    email: EmailStr


class PasswordResetConfirmIn(BaseModel):
    token: Token
    new_password: NewPassword


class _FromModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UserOut(_FromModel):
    id: int
    full_name: str
    email: str
    role: str
    household_id: int | None


class SessionOut(BaseModel):
    user: UserOut
    access_token: str
    refresh_token: str


class AccessTokenOut(BaseModel):
    access_token: str


class BlockRef(_FromModel):
    id: int
    name: str
    fcm_topic: str


class HouseholdRef(_FromModel):
    id: int
    house_number: str


class MeOut(UserOut):
    household: HouseholdRef | None
    block: BlockRef | None
