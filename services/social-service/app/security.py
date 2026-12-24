import os
from dataclasses import dataclass

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer

JWT_SECRET = os.getenv("JWT_SECRET", "change_me")
JWT_ALGORITHM = "HS256"

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")
oauth2_optional = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


@dataclass
class CurrentUser:
    id: int
    name: str


def decode_user(token: str) -> CurrentUser:
    payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    user_id = int(payload["sub"])
    name = payload.get("name") or payload.get("email") or f"Користувач #{user_id}"
    return CurrentUser(id=user_id, name=name)


def get_current_user(token: str = Depends(oauth2_scheme)) -> CurrentUser:
    try:
        return decode_user(token)
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Недійсний або прострочений токен",
            headers={"WWW-Authenticate": "Bearer"},
        )


def get_optional_user(token: str | None = Depends(oauth2_optional)) -> CurrentUser | None:
    if not token:
        return None
    try:
        return decode_user(token)
    except (jwt.PyJWTError, KeyError, ValueError):
        return None
