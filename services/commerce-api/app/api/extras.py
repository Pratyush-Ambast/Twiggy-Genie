"""Bonus API routes: Preferences (G2), Group Orders (G6), Contextual Recommendations (G7), Polish (G8), Eval Reports."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..core.errors import NotFoundError
from ..models.entities import (
    EvaluationResult,
    EvaluationRun,
    Favourite,
    RecentSearch,
    Restaurant,
    Review,
    User,
    UserProfile,
)
from ..schemas.contracts import (
    GroupCreateRequest,
    GroupFinalizeRequest,
    GroupItemAddRequest,
    GroupJoinRequest,
    PreferenceUpdateRequest,
    ReviewCreateRequest,
)
from ..services.context_service import get_contextual_recommendations
from ..services.group_order_service import (
    add_group_item,
    create_group_order,
    finalize_group_order,
    get_group_order,
    join_group_order,
    list_user_groups,
    remove_group_item,
)
from ..services.preference_service import (
    delete_preferences,
    edit_preferences,
    get_or_create_preferences,
    serialize_preferences,
)
from .deps import get_current_user_and_profile

router = APIRouter(tags=["Preferences, Groups & Recommendations"])


# --- Preference Memory (Bonus G2) ---
@router.get("/api/preferences")
def read_preferences(
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, _ = ctx
    return serialize_preferences(get_or_create_preferences(db, user.id))


@router.put("/api/preferences")
def update_preferences(
    body: PreferenceUpdateRequest,
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, _ = ctx
    return edit_preferences(
        db,
        user.id,
        preferred_cuisines=body.preferred_cuisines,
        spice_preference=body.spice_preference,
        common_modifications=body.common_modifications,
    )


@router.delete("/api/preferences")
def wipe_preferences(
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, _ = ctx
    return delete_preferences(db, user.id)


# --- Group Orders (Bonus G6) ---
@router.get("/api/groups")
def list_groups(
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, _ = ctx
    groups = list_user_groups(db, user.id)
    return {"count": len(groups), "groups": groups}


@router.post("/api/groups")
def create_group(
    body: GroupCreateRequest,
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, profile = ctx
    return create_group_order(
        db,
        user,
        profile,
        title=body.title,
        restaurant_id=body.restaurant_id.upper() if body.restaurant_id else None,
        city=body.city,
        expires_hours=body.expires_hours,
    )


@router.post("/api/groups/join")
def join_group(
    body: GroupJoinRequest,
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, profile = ctx
    return join_group_order(db, user, profile, invite_token=body.invite_token, display_name=body.display_name)


@router.get("/api/groups/{group_id}")
def get_group(
    group_id: str,
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, _ = ctx
    return get_group_order(db, user.id, group_id)


@router.post("/api/groups/{group_id}/items")
def add_item_group(
    group_id: str,
    body: GroupItemAddRequest,
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, _ = ctx
    return add_group_item(db, user.id, group_id, dish_id=body.dish_id.upper(), quantity=body.quantity)


@router.delete("/api/groups/{group_id}/items/{item_id}")
def remove_item_group(
    group_id: str,
    item_id: str,
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, _ = ctx
    return remove_group_item(db, user.id, group_id, item_id)


@router.post("/api/groups/{group_id}/finalize")
def finalize_group(
    group_id: str,
    body: GroupFinalizeRequest = GroupFinalizeRequest(),
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, _ = ctx
    return finalize_group_order(
        db,
        user.id,
        group_id,
        confirmation_id=body.confirmation_id,
        confirm_high_value=body.confirm_high_value,
    )


# --- Contextual Time + Weather Recommendations (Bonus G7) ---
@router.get("/api/recommendations")
async def contextual_recs(
    city: str | None = Query(default=None),
    limit: int = Query(default=6, ge=1, le=20),
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    _, profile = ctx
    return await get_contextual_recommendations(db, profile, city=city, limit=limit)


# --- Product Polish (Bonus G8): Reviews, Favourites, Recent Searches ---
@router.post("/api/restaurants/{restaurant_id}/reviews")
def add_review(
    restaurant_id: str,
    body: ReviewCreateRequest,
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, _ = ctx
    rest = db.query(Restaurant).filter(Restaurant.id == restaurant_id.upper()).first()
    if not rest:
        raise NotFoundError("Restaurant not found.")
    rev = Review(restaurant_id=rest.id, user_id=user.id, rating=body.rating, comment=body.comment)
    db.add(rev)
    db.commit()
    db.refresh(rev)
    return {"id": rev.id, "restaurant_id": rev.restaurant_id, "rating": rev.rating, "comment": rev.comment, "created_at": rev.created_at.isoformat()}


@router.get("/api/favourites")
def list_favourites(
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, _ = ctx
    favs = db.query(Favourite).filter(Favourite.user_id == user.id).all()
    ids = [f.restaurant_id for f in favs]
    restaurants = db.query(Restaurant).filter(Restaurant.id.in_(ids)).all() if ids else []
    return {
        "favourites": [
            {"id": r.id, "name": r.name, "city": r.city, "cuisine": r.cuisine, "rating": float(r.rating), "is_open": bool(r.is_open)}
            for r in restaurants
        ]
    }


@router.post("/api/favourites/{restaurant_id}")
def toggle_favourite(
    restaurant_id: str,
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, _ = ctx
    rid = restaurant_id.upper()
    rest = db.query(Restaurant).filter(Restaurant.id == rid).first()
    if not rest:
        raise NotFoundError("Restaurant not found.")
    existing = db.query(Favourite).filter(Favourite.user_id == user.id, Favourite.restaurant_id == rid).first()
    if existing:
        db.delete(existing)
        db.commit()
        return {"restaurant_id": rid, "is_favourite": False}
    db.add(Favourite(user_id=user.id, restaurant_id=rid))
    db.commit()
    return {"restaurant_id": rid, "is_favourite": True}


@router.get("/api/recent-searches")
def get_recent_searches(
    ctx: tuple[User, UserProfile] = Depends(get_current_user_and_profile),
    db: Session = Depends(get_db),
) -> dict:
    user, _ = ctx
    rows = (
        db.query(RecentSearch)
        .filter(RecentSearch.user_id == user.id)
        .order_by(RecentSearch.created_at.desc())
        .limit(10)
        .all()
    )
    seen = []
    for r in rows:
        if r.query not in seen:
            seen.append(r.query)
    return {"searches": seen}


@router.get("/api/evals/latest")
def get_latest_eval(db: Session = Depends(get_db)) -> dict:
    run = db.query(EvaluationRun).order_by(EvaluationRun.created_at.desc()).first()
    if not run:
        return {"available": False, "run": None}
    results = db.query(EvaluationResult).filter(EvaluationResult.run_id == run.id).order_by(EvaluationResult.intent_id.asc()).all()
    return {
        "available": True,
        "run": {
            "id": run.id,
            "provider": run.provider,
            "model_name": run.model_name,
            "total_intents": run.total_intents,
            "passed_intents": run.passed_intents,
            "failed_intents": run.failed_intents,
            "allergen_violations": run.allergen_violations,
            "dietary_violations": run.dietary_violations,
            "budget_violations": run.budget_violations,
            "eta_violations": run.eta_violations,
            "confirmation_compliance_rate": float(run.confirmation_compliance_rate),
            "avg_mcp_calls": float(run.avg_mcp_calls),
            "avg_latency_ms": float(run.avg_latency_ms),
            "total_duration_ms": float(run.total_duration_ms),
            "total_tokens": run.total_tokens,
            "estimated_cost_usd": float(run.estimated_cost_usd) if run.estimated_cost_usd is not None else None,
            "created_at": run.created_at.isoformat(),
        },
        "results": [
            {
                "intent_id": r.intent_id,
                "intent_text": r.intent_text,
                "passed": r.passed,
                "failure_reason": r.failure_reason,
                "mcp_calls_count": r.mcp_calls_count,
                "latency_ms": float(r.latency_ms),
            }
            for r in results
        ],
    }
