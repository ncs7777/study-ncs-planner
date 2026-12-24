from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, EmailStr, Field, StringConstraints

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class RegisterRequest(BaseModel):
    email: EmailStr
    name: Name
    password: str = Field(min_length=6, max_length=72)


class ProfileUpdate(BaseModel):
    name: Name | None = None
    about: str | None = Field(default=None, max_length=300)


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=6, max_length=72)


class AccountDelete(BaseModel):
    password: str


class UserOut(BaseModel):
    id: int
    email: EmailStr
    name: str
    about: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class ProfileOut(BaseModel):
    user: UserOut
    access_token: str


class InternalUser(BaseModel):
    id: int
    email: str
    name: str

    model_config = {"from_attributes": True}
