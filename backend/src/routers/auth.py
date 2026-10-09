"""User authentication and session management.

POST /api/auth/register  create an account and sign in
POST /api/auth/login     sign in
POST /api/auth/refresh   swap the refresh cookie for a new access token
POST /api/auth/logout    end the session
GET  /api/auth/me        the signed-in user
"""

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Cookie, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .. import models
from ..config import settings
from ..deps import CurrentUser, DbSession
from ..schemas import AuthResponse, LoginRequest, RegisterRequest, UserOut, user_out
from ..security import (as_utc, create_access_token, hash_password, hash_refresh_token,
                        new_refresh_token, now, verify_password)

router = APIRouter(prefix="/api/auth", tags=["Auth"])

REFRESH_COOKIE = "refresh_token"
# the cookie is only ever sent to the auth endpoints, never with ordinary API calls
COOKIE_PATH = "/api/auth"
# verified when the email is unknown, so a login attempt takes the same time either way
DUMMY_HASH = hash_password("not a real password")

RefreshCookie = Annotated[str | None, Cookie(alias=REFRESH_COOKIE)]


def _set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        REFRESH_COOKIE, token,
        max_age=settings.refresh_token_days * 24 * 3600,
        path=COOKIE_PATH,
        httponly=True,  # not readable from JavaScript
        secure=settings.cookie_secure,
        samesite="lax",
    )


def _auth_response(user: models.User, login: models.Session) -> AuthResponse:
    return AuthResponse(
        access_token=create_access_token(user.id, login.id),
        expires_in=settings.access_token_minutes * 60,
        user=user_out(user),
    )


def _sign_in(session: DbSession, user: models.User, response: Response) -> AuthResponse:
    """Open a new session for the user and hand back both tokens."""
    token = new_refresh_token()
    login = models.Session(
        user_id=user.id,
        refresh_token_hash=hash_refresh_token(token),
        expires_at=now() + timedelta(days=settings.refresh_token_days),
    )
    session.add(login)
    session.commit()
    _set_refresh_cookie(response, token)
    return _auth_response(user, login)


@router.post("/register", response_model=AuthResponse, status_code=201)
def register(payload: RegisterRequest, session: DbSession, response: Response):
    user = models.User(
        email=payload.email.strip().lower(),
        name=payload.name.strip(),
        password_hash=hash_password(payload.password),
    )
    session.add(user)
    try:
        session.flush()
    except IntegrityError:
        raise HTTPException(status_code=409, detail="Email is already registered") from None
    return _sign_in(session, user, response)


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, session: DbSession, response: Response):
    email = payload.email.strip().lower()
    user = session.scalar(select(models.User).where(models.User.email == email))
    valid = verify_password(payload.password, user.password_hash if user else DUMMY_HASH)
    if user is None or not valid:
        # one message for both cases, so the response does not reveal which emails exist
        raise HTTPException(status_code=401, detail="Incorrect email or password")
    return _sign_in(session, user, response)


@router.post("/refresh", response_model=AuthResponse)
def refresh(session: DbSession, response: Response, refresh_token: RefreshCookie = None):
    """Issue a new access token and rotate the refresh token.

    Rotation means each refresh token works once: a stolen copy stops working as soon
    as the real browser refreshes (or the other way round, which the user will notice).
    """
    login = None
    if refresh_token:
        login = session.scalar(select(models.Session).where(
            models.Session.refresh_token_hash == hash_refresh_token(refresh_token)))
    if login is None or login.revoked_at is not None or as_utc(login.expires_at) <= now():
        raise HTTPException(status_code=401, detail="Session expired, please sign in again")

    token = new_refresh_token()
    login.refresh_token_hash = hash_refresh_token(token)
    session.commit()
    _set_refresh_cookie(response, token)
    return _auth_response(session.get(models.User, login.user_id), login)


@router.post("/logout", status_code=204)
def logout(session: DbSession, response: Response, refresh_token: RefreshCookie = None):
    """Revoke the session and clear the cookie. Safe to call when already signed out."""
    if refresh_token:
        login = session.scalar(select(models.Session).where(
            models.Session.refresh_token_hash == hash_refresh_token(refresh_token)))
        if login is not None and login.revoked_at is None:
            login.revoked_at = now()
            session.commit()
    response.delete_cookie(REFRESH_COOKIE, path=COOKIE_PATH)


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    return user_out(user)
