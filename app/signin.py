"""Checks both the invite routes and the share routes make about an email address."""
import re

from fastapi import HTTPException
from sqlalchemy.orm import Session

from . import crud, models

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def valid_email(raw: str) -> str:
    email = crud.normalize_email(raw)
    if not _EMAIL.match(email) or email == crud.LEGACY_OWNER_EMAIL:
        raise HTTPException(status_code=400, detail="That doesn't look like an email address")
    return email


def refuse_if_removed(db: Session, email: str) -> None:
    """Sharing with, or asking for, someone the administrator removed is refused
    with a reason: only the administrator can restore them (Users page)."""
    account = crud.get_account(db, email)
    if account is not None and account.status == models.USER_REMOVED:
        raise HTTPException(
            status_code=409,
            detail=f"{email}'s access to Lists was removed. Only the administrator can restore it.",
        )


def can_sign_in(db: Session, email: str) -> bool:
    """Whether this person can use the app right now: they have an active
    account here (an administrator let them in). Being able to sign in to some
    other app doesn't count - the account is per app."""
    account = crud.get_account(db, email)
    return account is not None and account.status == models.USER_ACTIVE
