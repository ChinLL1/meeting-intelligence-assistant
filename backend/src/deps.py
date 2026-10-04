"""Dependencies shared by the routers: the signed-in user, their meeting, file storage."""

from functools import lru_cache
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session, sessionmaker

from . import db, models
from .config import settings
from .security import decode_access_token
from .storage import LocalStorage

# auto_error=False so a missing header gives our 401 rather than FastAPI's 403
bearer = HTTPBearer(auto_error=False)

DbSession = Annotated[Session, Depends(db.get_session)]


def get_session_factory() -> sessionmaker:
    """Background work outlives the request, so it opens its own sessions from this."""
    return db.SessionLocal


@lru_cache
def get_storage() -> LocalStorage:
    return LocalStorage(settings.storage_dir)


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    session: DbSession,
) -> models.User:
    """Resolve "Authorization: Bearer <access token>" to a user, or raise 401.

    The token's session is checked too, so logging out invalidates access tokens at once
    instead of leaving them usable until they expire.
    """
    unauthorized = HTTPException(
        status_code=401, detail="Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    claims = decode_access_token(credentials.credentials) if credentials else None
    if claims is None:
        raise unauthorized
    user_id, session_id = claims
    login = session.get(models.Session, session_id)
    if login is None or login.user_id != user_id or login.revoked_at is not None:
        raise unauthorized
    user = session.get(models.User, user_id)
    if user is None:
        raise unauthorized
    return user


CurrentUser = Annotated[models.User, Depends(get_current_user)]


def get_owned_meeting(meeting_id: int, user: CurrentUser, session: DbSession) -> models.Meeting:
    """Load a meeting the signed-in user owns.

    Someone else's meeting gives the same 404 as a missing one, so ids cannot be probed.
    """
    meeting = session.get(models.Meeting, meeting_id)
    if meeting is None or meeting.user_id != user.id:
        raise HTTPException(status_code=404, detail="Meeting not found")
    return meeting


OwnedMeeting = Annotated[models.Meeting, Depends(get_owned_meeting)]
