"""Authentication, /api/eval/token (exact M1 contract), profile, and address routes."""
from __future__ import annotations

import secrets
import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from ..core.constants import get_city_center, normalize_allergens, normalize_city, normalize_diet
from ..core.database import get_db
from ..core.errors import AuthError, ConflictError, NotFoundError
from ..core.security import create_access_token, hash_password, utcnow, verify_password
from ..models.entities import Cart, User, UserAddress, UserProfile
from ..schemas.contracts import (
    AddressCreateRequest,
    EvalTokenRequest,
    EvalTokenResponse,
    LoginRequest,
    ProfileUpdateRequest,
    SignupRequest,
)
from .deps import get_current_user_and_profile

router = APIRouter(tags=["Auth & Profile"])


def _serialize_user(db: Session, user: User, profile: UserProfile) -> dict:
    addresses = db.query(UserAddress).filter(UserAddress.user_id == user.id).order_by(UserAddress.is_default.desc(), UserAddress.created_at.asc()).all()
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "is_eval_user": bool(user.is_eval_user),
        "profile": {
            "diet": profile.diet,
            "allergens": profile.allergens or [],
            "city": profile.city,
            "default_budget": float(profile.default_budget) if profile.default_budget is not None else None,
            "preferred_spice_level": profile.preferred_spice_level,
            "language": profile.language,
        },
        "addresses": [
            {
                "id": a.id,
                "label": a.label,
                "address_line": a.address_line,
                "city": a.city,
                "pincode": a.pincode,
                "lat": float(a.lat),
                "lng": float(a.lng),
                "is_default": bool(a.is_default),
            }
            for a in addresses
        ],
    }


def _create_user_with_defaults(
    db: Session,
    *,
    email: str,
    password: str,
    full_name: str,
    diet: str,
    allergens: list[str],
    city: str,
    budget: float | None,
    is_eval: bool = False,
) -> tuple[User, UserProfile]:
    norm_city = normalize_city(city)
    norm_diet = normalize_diet(diet)
    norm_allergens = normalize_allergens(allergens)
    lat, lng = get_city_center(norm_city)

    user = User(
        email=email.strip().lower(),
        password_hash=hash_password(password),
        full_name=full_name,
        is_eval_user=is_eval,
        is_active=True,
    )
    db.add(user)
    db.flush()

    profile = UserProfile(
        user_id=user.id,
        diet=norm_diet,
        allergens=norm_allergens,
        city=norm_city,
        default_budget=budget,
    )
    db.add(profile)

    db.add(UserAddress(
        user_id=user.id,
        label="Default",
        address_line=f"MG Road, Central {norm_city}",
        city=norm_city,
        pincode="560001" if norm_city == "Bengaluru" else "400001",
        lat=lat,
        lng=lng,
        is_default=True,
    ))
    db.add(Cart(user_id=user.id))
    db.commit()
    db.refresh(user)
    db.refresh(profile)
    return user, profile


@router.post("/api/eval/token", response_model=EvalTokenResponse, status_code=status.HTTP_200_OK)
def create_eval_token(body: EvalTokenRequest, db: Session = Depends(get_db)) -> EvalTokenResponse:
    """EXACT assignment contract: creates a fresh eval user every request and returns {"token": "..."}."""
    unique_id = uuid.uuid4().hex[:12]
    email = f"eval_{unique_id}@eval.twiggy.local"
    random_pw = secrets.token_urlsafe(24)
    user, _profile = _create_user_with_defaults(
        db,
        email=email,
        password=random_pw,
        full_name=f"Eval User ({body.diet}, {body.city})",
        diet=body.diet,
        allergens=body.allergens,
        city=body.city,
        budget=float(body.budget),
        is_eval=True,
    )
    token = create_access_token(user.id, user.email, is_eval=True)
    return EvalTokenResponse(token=token)


@router.post("/api/auth/signup", status_code=status.HTTP_201_CREATED)
def signup(body: SignupRequest, db: Session = Depends(get_db)) -> dict:
    existing = db.query(User).filter(User.email == body.email.strip().lower()).first()
    if existing:
        raise ConflictError("An account with this email already exists.", code="EMAIL_EXISTS")
    user, profile = _create_user_with_defaults(
        db,
        email=body.email,
        password=body.password,
        full_name=body.full_name,
        diet=body.diet,
        allergens=body.allergens,
        city=body.city,
        budget=body.default_budget,
        is_eval=False,
    )
    token = create_access_token(user.id, user.email, is_eval=False)
    return {"token": token, "user": _serialize_user(db, user, profile)}


@router.post("/api/auth/login")
def login(body: LoginRequest, db: Session = Depends(get_db)) -> dict:
    user = db.query(User).filter(User.email == body.email.strip().lower(), User.is_active.is_(True)).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise AuthError("Invalid email or password.", code="INVALID_CREDENTIALS")
    profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    if not profile:
        profile = UserProfile(user_id=user.id, diet="veg", allergens=[], city="Bengaluru")
        db.add(profile)
        db.commit()
        db.refresh(profile)
    token = create_access_token(user.id, user.email, is_eval=bool(user.is_eval_user))
    return {"token": token, "user": _serialize_user(db, user, profile)}


@router.post("/api/auth/logout")
def logout() -> dict:
    # Stateless JWT logout; client clears token. Short expiry + server checks protect sensitive ops.
    return {"ok": True, "message": "Signed out successfully."}


@router.get("/api/profile")
def get_profile(
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, profile = ctx
    return _serialize_user(db, user, profile)


@router.put("/api/profile")
def update_profile(
    body: ProfileUpdateRequest,
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, profile = ctx
    if body.full_name is not None:
        user.full_name = body.full_name
        user.updated_at = utcnow()
    if body.diet is not None:
        profile.diet = body.diet
    if body.allergens is not None:
        profile.allergens = body.allergens
    if body.city is not None:
        profile.city = body.city
    if body.default_budget is not None:
        profile.default_budget = body.default_budget
    if body.preferred_spice_level is not None:
        profile.preferred_spice_level = body.preferred_spice_level
    if body.language is not None:
        profile.language = body.language
    profile.updated_at = utcnow()
    db.commit()
    db.refresh(user)
    db.refresh(profile)
    return _serialize_user(db, user, profile)


@router.get("/api/addresses")
def list_addresses(
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> list[dict]:
    user, _ = ctx
    rows = db.query(UserAddress).filter(UserAddress.user_id == user.id).order_by(UserAddress.is_default.desc()).all()
    return [
        {
            "id": a.id,
            "label": a.label,
            "address_line": a.address_line,
            "city": a.city,
            "pincode": a.pincode,
            "lat": float(a.lat),
            "lng": float(a.lng),
            "is_default": bool(a.is_default),
        }
        for a in rows
    ]


@router.post("/api/addresses", status_code=status.HTTP_201_CREATED)
def add_address(
    body: AddressCreateRequest,
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, _ = ctx
    if body.is_default:
        db.query(UserAddress).filter(UserAddress.user_id == user.id).update({UserAddress.is_default: False})
    default_lat, default_lng = get_city_center(body.city)
    addr = UserAddress(
        user_id=user.id,
        label=body.label,
        address_line=body.address_line,
        city=body.city,
        pincode=body.pincode,
        lat=body.lat if body.lat is not None else default_lat,
        lng=body.lng if body.lng is not None else default_lng,
        is_default=body.is_default,
    )
    db.add(addr)
    db.commit()
    db.refresh(addr)
    return {
        "id": addr.id,
        "label": addr.label,
        "address_line": addr.address_line,
        "city": addr.city,
        "pincode": addr.pincode,
        "lat": float(addr.lat),
        "lng": float(addr.lng),
        "is_default": bool(addr.is_default),
    }


@router.delete("/api/addresses/{address_id}")
def delete_address(
    address_id: str,
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, _ = ctx
    addr = db.query(UserAddress).filter(UserAddress.id == address_id, UserAddress.user_id == user.id).first()
    if not addr:
        raise NotFoundError("Address not found.")
    db.delete(addr)
    db.commit()
    return {"deleted": True, "id": address_id}
