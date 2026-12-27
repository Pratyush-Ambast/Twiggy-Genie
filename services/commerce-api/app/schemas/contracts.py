"""Pydantic v2 API request and response schemas."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from ..core.constants import normalize_allergens, normalize_city, normalize_diet


class SignupRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)
    full_name: str = Field(default="Twiggy User", min_length=1, max_length=120)
    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    default_budget: float | None = Field(default=500.0, gt=0)

    @field_validator("diet")
    @classmethod
    def _v_diet(cls, v: str) -> str:
        return normalize_diet(v)

    @field_validator("allergens")
    @classmethod
    def _v_allergens(cls, v: list[str]) -> list[str]:
        return normalize_allergens(v)

    @field_validator("city")
    @classmethod
    def _v_city(cls, v: str) -> str:
        return normalize_city(v)


class LoginRequest(BaseModel):
    email: str
    password: str


class EvalTokenRequest(BaseModel):
    """EXACT M1 contract: POST /api/eval/token -> {"token": "..."}."""
    diet: Literal["veg", "jain", "eggetarian", "nonveg"] = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    budget: float = Field(default=500, gt=0)

    @field_validator("allergens")
    @classmethod
    def _v_allergens(cls, v: list[str]) -> list[str]:
        return normalize_allergens(v)

    @field_validator("city")
    @classmethod
    def _v_city(cls, v: str) -> str:
        return normalize_city(v)


class EvalTokenResponse(BaseModel):
    token: str


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    diet: str | None = None
    allergens: list[str] | None = None
    city: str | None = None
    default_budget: float | None = Field(default=None, gt=0)
    preferred_spice_level: int | None = Field(default=None, ge=0, le=5)
    language: Literal["en", "hinglish"] | None = None

    @field_validator("diet")
    @classmethod
    def _v_diet(cls, v: str | None) -> str | None:
        return normalize_diet(v) if v is not None else None

    @field_validator("allergens")
    @classmethod
    def _v_allergens(cls, v: list[str] | None) -> list[str] | None:
        return normalize_allergens(v) if v is not None else None

    @field_validator("city")
    @classmethod
    def _v_city(cls, v: str | None) -> str | None:
        return normalize_city(v) if v is not None else None


class AddressCreateRequest(BaseModel):
    label: str = Field(default="Home", min_length=1, max_length=60)
    address_line: str = Field(..., min_length=3, max_length=300)
    city: str = "Bengaluru"
    pincode: str = ""
    lat: float | None = None
    lng: float | None = None
    is_default: bool = True

    @field_validator("city")
    @classmethod
    def _v_city(cls, v: str) -> str:
        return normalize_city(v)


class CartAddRequest(BaseModel):
    dish_id: str = Field(..., min_length=1, max_length=20)
    quantity: int = Field(default=1, ge=1, le=50)
    replace_restaurant: bool = False


class CartUpdateRequest(BaseModel):
    quantity: int = Field(..., ge=0, le=50)


class PreviewOrderRequest(BaseModel):
    address_id: str | None = None
    max_budget: float | None = Field(default=None, gt=0)
    enforce_budget: bool = False
    notes: str = ""


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(..., min_length=10, max_length=120)
    confirm_high_value: bool = False
    second_confirmation_id: str | None = Field(default=None, max_length=120)
    idempotency_key: str | None = Field(default=None, max_length=120)
    notes: str = ""


class CancelOrderRequest(BaseModel):
    reason: str = "Cancelled by user"


class AdvanceOrderRequest(BaseModel):
    target_status: str | None = None
    note: str = ""


class PreferenceUpdateRequest(BaseModel):
    preferred_cuisines: list[str] | None = None
    spice_preference: int | None = Field(default=None, ge=0, le=5)
    common_modifications: list[str] | None = None


class GroupCreateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=160)
    restaurant_id: str | None = None
    city: str | None = None
    expires_hours: int = Field(default=6, ge=1, le=48)


class GroupJoinRequest(BaseModel):
    invite_token: str = Field(..., min_length=6, max_length=120)
    display_name: str | None = Field(default=None, max_length=120)


class GroupItemAddRequest(BaseModel):
    dish_id: str = Field(..., min_length=1, max_length=20)
    quantity: int = Field(default=1, ge=1, le=20)


class GroupFinalizeRequest(BaseModel):
    confirmation_id: str | None = None
    confirm_high_value: bool = False


class ReviewCreateRequest(BaseModel):
    rating: int = Field(..., ge=1, le=5)
    comment: str = Field(default="", max_length=500)


class AgentChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    conversation_id: str | None = None
    source: Literal["text", "voice"] = "text"
    confirmation_id: str | None = None
    second_confirmation_id: str | None = None
    confirm_order: bool = False
    confirm_high_value: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)
