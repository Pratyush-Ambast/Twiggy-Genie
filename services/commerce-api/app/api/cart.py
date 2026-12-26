"""Cart routes (authenticated, user-isolated, server-side calculations & guardrails)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..models.entities import User, UserProfile
from ..schemas.contracts import CartAddRequest, CartUpdateRequest
from ..services.cart_service import (
    add_item_to_cart,
    clear_cart,
    remove_cart_item,
    serialize_cart,
    update_cart_item,
)
from .deps import get_current_user_and_profile

router = APIRouter(prefix="/api/cart", tags=["Cart"])


@router.get("")
def get_cart(
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, profile = ctx
    return serialize_cart(db, user.id, profile)


@router.post("/items")
def add_to_cart(
    body: CartAddRequest,
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, profile = ctx
    return add_item_to_cart(
        db,
        user.id,
        profile,
        dish_id=body.dish_id.upper(),
        quantity=body.quantity,
        replace_restaurant=body.replace_restaurant,
    )


@router.patch("/items/{dish_id}")
def update_item(
    dish_id: str,
    body: CartUpdateRequest,
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, profile = ctx
    return update_cart_item(db, user.id, profile, dish_id=dish_id.upper(), quantity=body.quantity)


@router.delete("/items/{dish_id}")
def delete_item(
    dish_id: str,
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, profile = ctx
    return remove_cart_item(db, user.id, profile, dish_id=dish_id.upper())


@router.delete("")
def empty_cart(
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, profile = ctx
    return clear_cart(db, user.id, profile)
