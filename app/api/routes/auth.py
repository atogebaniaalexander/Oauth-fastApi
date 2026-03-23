from datetime import timedelta
import hashlib
import secrets

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.oauth import (
    OAuthProvider,
    build_authorization_url,
    exchange_code_for_access_token,
    fetch_userinfo,
)
from app.core.security import (
    create_access_token,
    create_oauth_state,
    get_current_active_user,
    get_password_hash,
    verify_oauth_state,
    verify_password,
)
from app.db.session import get_db
from app.models.user import User
from app.schemas.user import UserCreate, UserPublic


router = APIRouter(prefix="/auth", tags=["auth"])

SUPPORTED_OAUTH_PROVIDERS = {"google", "github"}


def _build_provider(provider: str) -> OAuthProvider:
    callback_url = f"{settings.app_base_url.rstrip('/')}/auth/oauth/{provider}/callback"

    if provider == "google":
        if not settings.google_client_id or not settings.google_client_secret:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Google OAuth is not configured",
            )
        return OAuthProvider(
            name="google",
            client_id=settings.google_client_id,
            client_secret=settings.google_client_secret,
            authorize_url="https://accounts.google.com/o/oauth2/v2/auth",
            token_url="https://oauth2.googleapis.com/token",
            userinfo_url="https://openidconnect.googleapis.com/v1/userinfo",
            scope="openid email profile",
            redirect_uri=callback_url,
        )

    if provider == "github":
        if not settings.github_client_id or not settings.github_client_secret:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="GitHub OAuth is not configured",
            )
        return OAuthProvider(
            name="github",
            client_id=settings.github_client_id,
            client_secret=settings.github_client_secret,
            authorize_url="https://github.com/login/oauth/authorize",
            token_url="https://github.com/login/oauth/access_token",
            userinfo_url="https://api.github.com/user",
            scope="read:user user:email",
            redirect_uri=callback_url,
        )

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Unsupported OAuth provider '{provider}'",
    )


def _subject_from_userinfo(provider: str, userinfo: dict) -> str:
    if provider == "google":
        subject = userinfo.get("sub")
    elif provider == "github":
        subject = userinfo.get("id")
    else:
        subject = None

    if not subject:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OAuth provider response missing subject identifier",
        )

    return str(subject)


def _local_username(provider: str, subject: str) -> str:
    base = f"{provider}_{subject}"
    if len(base) <= 64:
        return base
    digest = hashlib.sha256(subject.encode("utf-8")).hexdigest()[:24]
    return f"{provider}_{digest}"


def _sync_oauth_user(db: Session, provider: str, subject: str, userinfo: dict) -> User:
    username = _local_username(provider, subject)
    user = db.query(User).filter(User.username == username).first()
    display_name = userinfo.get("name") or userinfo.get("login")

    if user:
        if display_name and user.full_name != display_name:
            user.full_name = display_name
            db.commit()
            db.refresh(user)
        return user

    random_password = secrets.token_urlsafe(32)
    user = User(
        username=username,
        full_name=display_name,
        hashed_password=get_password_hash(random_password),
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.post("/register", response_model=UserPublic, status_code=status.HTTP_201_CREATED)
async def register_user(payload: UserCreate, db: Session = Depends(get_db)) -> UserPublic:
    existing_user = db.query(User).filter(User.username == payload.username).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already registered",
        )

    user = User(
        username=payload.username,
        full_name=payload.full_name,
        hashed_password=get_password_hash(payload.password),
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    return UserPublic(username=user.username, full_name=user.full_name, is_active=user.is_active)


@router.post("/token")
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    user = db.query(User).filter(User.username == form_data.username).first()

    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token_expires = timedelta(minutes=settings.access_token_expire_minutes)
    access_token = create_access_token(
        data={"sub": user.username},
        expires_delta=access_token_expires,
    )

    return {"access_token": access_token, "token_type": "bearer"}


@router.get("/oauth/providers")
async def oauth_providers() -> dict[str, list[str]]:
    providers = sorted(SUPPORTED_OAUTH_PROVIDERS)
    return {"providers": providers}


@router.get("/oauth/{provider}/login")
async def oauth_login(provider: str) -> RedirectResponse:
    provider = provider.lower()
    oauth_provider = _build_provider(provider)
    state = create_oauth_state(provider)
    authorization_url = build_authorization_url(oauth_provider, state)
    return RedirectResponse(url=authorization_url, status_code=status.HTTP_302_FOUND)


@router.get("/oauth/{provider}/callback")
async def oauth_callback(
    provider: str,
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    error_description: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    provider = provider.lower()
    if error:
        message = error_description or error
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=message)

    if not code or not state:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing OAuth code or state",
        )

    verify_oauth_state(state, provider)
    oauth_provider = _build_provider(provider)
    access_token = await exchange_code_for_access_token(oauth_provider, code)
    userinfo = await fetch_userinfo(oauth_provider, access_token)
    subject = _subject_from_userinfo(provider, userinfo)
    user = _sync_oauth_user(db, provider, subject, userinfo)

    app_access_token = create_access_token(data={"sub": user.username, "provider": provider})
    return {
        "access_token": app_access_token,
        "token_type": "bearer",
        "provider": provider,
    }


@router.get("/me")
async def read_me(current_user: User = Depends(get_current_active_user)) -> UserPublic:
    return UserPublic(
        username=current_user.username,
        full_name=current_user.full_name,
        is_active=current_user.is_active,
    )
