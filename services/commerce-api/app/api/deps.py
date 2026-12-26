"""Shared FastAPI dependencies for authentication and user isolation."""
from __future__ import annotations

from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session, joinedload

from ..core.database import get_db
from ..core.errors import AuthError
from ..core.security import SlidingWindowRateLimiter, decode_access_token
from ..models.entities import User, UserProfile

rate_limiter = SlidingWindowRateLimiter(max_requests=240, window_seconds=60)


def extract_bearer_token(authorization: str | None) -> str:
    if not authorization:
        raise AuthError("Authorization header missing. Provide 'Authorization: Bearer <token>'.")
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise AuthError("Malformed Authorization header. Expected 'Bearer <token>'.")
    return parts[1].strip()


def resolve_user_from_token(db: Session, token: str) -> tuple[User, UserProfile]:
    payload = decode_access_token(token)
    user_id = payload["sub"]
    user = db.query(User).options(joinedload(User.profile)).filter(User.id == user_id, User.is_active.is_(True)).first()
    if not user:
        raise AuthError("User account not found or inactive.", code="USER_NOT_FOUND")
    profile = user.profile
    if not profile:
        profile = UserProfile(user_id=user.id, diet="veg", allergens=[], city="Bengaluru")
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return user, profile


def get_current_user_and_profile(
    request: Request,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> tuple[User, UserProfile]:
    token = extract_bearer_token(authorization)
    client_ip = request.client.host if request.client else "unknown"
    if not rate_limiter.allow(f"{client_ip}:{token[:16]}"):
        from fastapi import HTTPException
        raise HTTPException(status_code=429, detail="Rate limit exceeded. Please try again shortly.")
    return resolve_user_from_token(db, token)


def get_optional_user_and_profile(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> tuple[User, UserProfile] | None:
    if not authorization:
        return None
    try:
        token = extract_bearer_token(authorization)
        return resolve_user_from_token(db, token)
    except Exception:
        return None
