"""Group Orders service (Bonus G6): expiring invites, item ownership, combined diet/allergen safety, owner finalization."""
from __future__ import annotations

from collections import defaultdict
from datetime import timedelta
from typing import Any

from sqlalchemy.orm import Session, joinedload

from ..core.constants import HIGH_VALUE_ORDER_THRESHOLD_INR, get_city_center, normalize_allergens
from ..core.errors import ConflictError, ForbiddenError, GuardrailError, NotFoundError
from ..core.security import ensure_utc, generate_confirmation_id, generate_invite_token, generate_order_number, hash_snapshot, utcnow
from ..models.entities import (
    DeliveryTracking,
    Dish,
    GroupInvitation,
    GroupOrder,
    GroupOrderItem,
    GroupOrderMember,
    Order,
    OrderConfirmation,
    OrderItem,
    OrderStatusHistory,
    Restaurant,
    User,
    UserProfile,
)
from .cart_service import calculate_totals
from .eta import estimate_delivery_eta
from .guardrails import is_dish_allergen_safe, is_dish_diet_compatible, validate_restaurant_open


def _serialize_group(db: Session, group: GroupOrder, requester_user_id: str) -> dict[str, Any]:
    members_map = {m.user_id: m for m in group.members}
    is_member = requester_user_id in members_map or group.owner_user_id == requester_user_id
    if not is_member:
        raise ForbiddenError("You are not a member of this group order.")

    # Never leak private emails/addresses of other members
    members_out = [
        {
            "display_name": m.display_name,
            "role": m.role,
            "diet": m.diet,
            "allergens": m.allergens or [],
            "is_you": m.user_id == requester_user_id,
        }
        for m in group.members
    ]

    contrib: dict[str, float] = defaultdict(float)
    items_out = []
    subtotal = 0.0
    for it in group.items:
        line = round(float(it.unit_price) * int(it.quantity), 2)
        subtotal += line
        owner = members_map.get(it.member_user_id)
        label = owner.display_name if owner else "Member"
        contrib[label] += line
        items_out.append({
            "id": it.id,
            "dish_id": it.dish_id,
            "dish_name": it.dish_name,
            "quantity": int(it.quantity),
            "unit_price": float(it.unit_price),
            "line_total": line,
            "owner_display_name": label,
            "owned_by_you": it.member_user_id == requester_user_id,
        })

    totals = calculate_totals(subtotal)
    # Allocate fees proportionally across members
    n_members = max(1, len(contrib))
    extra_per_person = round((totals["tax_amount"] + totals["delivery_fee"]) / n_members, 2)
    contributions_out = [
        {
            "display_name": name,
            "items_subtotal": round(amt, 2),
            "estimated_share_with_fees": round(amt + extra_per_person, 2),
        }
        for name, amt in contrib.items()
    ]

    restaurant = db.query(Restaurant).filter(Restaurant.id == group.restaurant_id).first() if group.restaurant_id else None
    active_invite = next(
        (inv for inv in group.invitations if inv.revoked_at is None and (ensure_utc(inv.expires_at) or utcnow()) > utcnow()),
        None,
    )
    return {
        "id": group.id,
        "title": group.title,
        "city": group.city,
        "status": group.status,
        "is_owner": group.owner_user_id == requester_user_id,
        "restaurant": {
            "id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "is_open": bool(restaurant.is_open),
        } if restaurant else None,
        "members": members_out,
        "items": items_out,
        "contributions": contributions_out,
        **totals,
        "combined_allergens": sorted({a for m in group.members for a in normalize_allergens(m.allergens)}),
        "final_order_id": group.final_order_id,
        "invite_token": active_invite.invite_token if active_invite and group.owner_user_id == requester_user_id else None,
        "expires_at": group.expires_at.isoformat(),
    }


def create_group_order(
    db: Session,
    user: User,
    profile: UserProfile,
    title: str,
    restaurant_id: str | None = None,
    city: str | None = None,
    expires_hours: int = 6,
) -> dict[str, Any]:
    if restaurant_id:
        rest = db.query(Restaurant).filter(Restaurant.id == restaurant_id).first()
        if not rest:
            raise NotFoundError(f"Restaurant '{restaurant_id}' not found.")
        validate_restaurant_open(rest)
        city = rest.city

    now = utcnow()
    expires_at = now + timedelta(hours=expires_hours)
    group = GroupOrder(
        title=title,
        owner_user_id=user.id,
        restaurant_id=restaurant_id,
        city=city or profile.city,
        status="OPEN",
        expires_at=expires_at,
    )
    db.add(group)
    db.flush()

    db.add(GroupOrderMember(
        group_order_id=group.id,
        user_id=user.id,
        display_name=user.full_name or "Host",
        diet=profile.diet,
        allergens=normalize_allergens(profile.allergens),
        role="owner",
    ))
    db.add(GroupInvitation(
        group_order_id=group.id,
        invite_token=generate_invite_token(),
        created_by=user.id,
        expires_at=expires_at,
    ))
    db.commit()
    return get_group_order(db, user.id, group.id)


def list_user_groups(db: Session, user_id: str) -> list[dict[str, Any]]:
    member_gids = [
        row[0] for row in db.query(GroupOrderMember.group_order_id).filter(GroupOrderMember.user_id == user_id).all()
    ]
    if not member_gids:
        return []
    groups = (
        db.query(GroupOrder)
        .options(joinedload(GroupOrder.members), joinedload(GroupOrder.items), joinedload(GroupOrder.invitations))
        .filter(GroupOrder.id.in_(member_gids))
        .order_by(GroupOrder.created_at.desc())
        .all()
    )
    return [_serialize_group(db, g, user_id) for g in groups]


def get_group_order(db: Session, user_id: str, group_id: str) -> dict[str, Any]:
    group = (
        db.query(GroupOrder)
        .options(joinedload(GroupOrder.members), joinedload(GroupOrder.items), joinedload(GroupOrder.invitations))
        .filter(GroupOrder.id == group_id)
        .first()
    )
    if not group:
        raise NotFoundError("Group order not found.")
    return _serialize_group(db, group, user_id)


def join_group_order(db: Session, user: User, profile: UserProfile, invite_token: str, display_name: str | None = None) -> dict[str, Any]:
    inv = db.query(GroupInvitation).filter(GroupInvitation.invite_token == invite_token).first()
    if not inv:
        raise NotFoundError("Invalid invitation link.", code="INVALID_INVITE")
    if inv.revoked_at is not None:
        raise ConflictError("Invitation has been revoked.", code="INVITE_REVOKED")
    if (ensure_utc(inv.expires_at) or utcnow()) < utcnow():
        raise ConflictError("Invitation link has expired.", code="INVITE_EXPIRED")
    if inv.uses_count >= inv.max_uses:
        raise ConflictError("Invitation has reached its participant limit.", code="INVITE_EXHAUSTED")

    group = db.query(GroupOrder).filter(GroupOrder.id == inv.group_order_id).first()
    if not group or group.status != "OPEN":
        raise ConflictError("Group order is no longer open for joining.")

    existing = (
        db.query(GroupOrderMember)
        .filter(GroupOrderMember.group_order_id == group.id, GroupOrderMember.user_id == user.id)
        .first()
    )
    if not existing:
        db.add(GroupOrderMember(
            group_order_id=group.id,
            user_id=user.id,
            display_name=display_name or user.full_name or "Guest",
            diet=profile.diet,
            allergens=normalize_allergens(profile.allergens),
            role="member",
        ))
        inv.uses_count += 1
        db.commit()
    return get_group_order(db, user.id, group.id)


def add_group_item(db: Session, user_id: str, group_id: str, dish_id: str, quantity: int = 1) -> dict[str, Any]:
    group = (
        db.query(GroupOrder)
        .options(joinedload(GroupOrder.members), joinedload(GroupOrder.items))
        .filter(GroupOrder.id == group_id)
        .first()
    )
    if not group:
        raise NotFoundError("Group order not found.")
    if group.status != "OPEN":
        raise ConflictError("Group order is locked or completed.")

    member = next((m for m in group.members if m.user_id == user_id), None)
    if not member:
        raise ForbiddenError("Only group members can add items.")

    dish = db.query(Dish).options(joinedload(Dish.restaurant)).filter(Dish.id == dish_id).first()
    if not dish:
        raise NotFoundError(f"Dish '{dish_id}' not found.")
    validate_restaurant_open(dish.restaurant)

    if group.restaurant_id and group.restaurant_id != dish.restaurant_id:
        raise ConflictError(f"Group order is locked to restaurant {group.restaurant_id}.")
    group.restaurant_id = dish.restaurant_id

    # Respect the adding member's dietary restriction AND combined allergen restrictions?
    # Note: strictly enforce the member's own diet & allergen rules, and block severe shared-table
    # allergens for all participants if any participant declares them to keep the group safe!
    diet_ok, diet_reason = is_dish_diet_compatible(dish, member.diet)
    if not diet_ok:
        raise GuardrailError(diet_reason or "Diet violation for participant.", code="GROUP_DIET_VIOLATION")

    for m in group.members:
        ok, reason = is_dish_allergen_safe(dish, m.allergens)
        if not ok:
            raise GuardrailError(
                f"Blocked for group safety ({m.display_name}): {reason}",
                code="GROUP_ALLERGEN_VIOLATION",
            )

    existing = next((it for it in group.items if it.member_user_id == user_id and it.dish_id == dish_id), None)
    if existing:
        existing.quantity = min(20, existing.quantity + quantity)
        existing.unit_price = float(dish.price)
    else:
        db.add(GroupOrderItem(
            group_order_id=group.id,
            member_user_id=user_id,
            dish_id=dish.id,
            dish_name=dish.name,
            quantity=quantity,
            unit_price=float(dish.price),
        ))
    db.commit()
    return get_group_order(db, user_id, group.id)


def remove_group_item(db: Session, user_id: str, group_id: str, item_id: str) -> dict[str, Any]:
    group = db.query(GroupOrder).filter(GroupOrder.id == group_id).first()
    if not group:
        raise NotFoundError("Group order not found.")
    if group.status != "OPEN":
        raise ConflictError("Group order is no longer editable.")
    item = db.query(GroupOrderItem).filter(GroupOrderItem.id == item_id, GroupOrderItem.group_order_id == group_id).first()
    if not item:
        raise NotFoundError("Group item not found.")
    if item.member_user_id != user_id and group.owner_user_id != user_id:
        raise ForbiddenError("You can only remove your own items unless you are the group owner.")
    db.delete(item)
    db.commit()
    return get_group_order(db, user_id, group_id)


def finalize_group_order(
    db: Session,
    owner_user_id: str,
    group_id: str,
    confirmation_id: str | None = None,
    confirm_high_value: bool = False,
) -> dict[str, Any]:
    group = (
        db.query(GroupOrder)
        .options(joinedload(GroupOrder.members), joinedload(GroupOrder.items))
        .filter(GroupOrder.id == group_id)
        .first()
    )
    if not group:
        raise NotFoundError("Group order not found.")
    if group.owner_user_id != owner_user_id:
        raise ForbiddenError("Only the group order owner can finalize and place the order.")
    if group.status != "OPEN":
        raise ConflictError(f"Group order is already '{group.status}'.")
    if not group.items or not group.restaurant_id:
        raise ConflictError("Group order has no items.")

    restaurant = db.query(Restaurant).filter(Restaurant.id == group.restaurant_id).first()
    if not restaurant:
        raise NotFoundError("Restaurant not found.")
    validate_restaurant_open(restaurant)

    subtotal = round(sum(float(it.unit_price) * it.quantity for it in group.items), 2)
    totals = calculate_totals(subtotal)
    requires_hv = totals["total_amount"] > HIGH_VALUE_ORDER_THRESHOLD_INR

    # Step 1: if no confirmation_id supplied, return preview + confirmation_id
    if not confirmation_id:
        conf_id = generate_confirmation_id()
        expires_at = utcnow() + timedelta(minutes=10)
        snap = hash_snapshot(f"{group.id}:{totals['total_amount']:.2f}:{len(group.items)}")
        db.add(OrderConfirmation(
            confirmation_id=conf_id,
            user_id=owner_user_id,
            restaurant_id=restaurant.id,
            cart_snapshot_hash=snap,
            snapshot_json={"group_order_id": group.id, "totals": totals},
            expected_total=totals["total_amount"],
            requires_high_value_confirm=requires_hv,
            expires_at=expires_at,
        ))
        db.commit()
        return {
            "status": "CONFIRMATION_REQUIRED",
            "confirmation_id": conf_id,
            "requires_high_value_confirm": requires_hv,
            "totals": totals,
            "expires_at": expires_at.isoformat(),
        }

    # Step 2: verify confirmation and create final order
    conf = db.query(OrderConfirmation).filter(OrderConfirmation.confirmation_id == confirmation_id).first()
    if not conf or conf.user_id != owner_user_id or conf.consumed_at is not None:
        raise ForbiddenError("Invalid or already consumed group confirmation ID.")
    if requires_hv and not confirm_high_value:
        raise GuardrailError(
            f"Group total exceeds ₹{HIGH_VALUE_ORDER_THRESHOLD_INR:.0f}. Explicit high-value confirmation required.",
            code="HIGH_VALUE_CONFIRMATION_REQUIRED",
        )

    lat, lng = get_city_center(group.city)
    eta = estimate_delivery_eta(restaurant.lat, restaurant.lng, lat, lng, prep_minutes=20)
    now = utcnow()
    order = Order(
        order_number=generate_order_number(),
        user_id=owner_user_id,
        restaurant_id=restaurant.id,
        group_order_id=group.id,
        confirmation_id=confirmation_id,
        status="PLACED",
        subtotal=totals["subtotal"],
        tax_amount=totals["tax_amount"],
        delivery_fee=totals["delivery_fee"],
        total_amount=totals["total_amount"],
        eta_minutes=eta["eta_minutes"],
        eta_is_simulated=True,
        distance_km=eta["distance_km"],
        delivery_address=f"Group Dropoff — {group.city}",
        delivery_lat=lat,
        delivery_lng=lng,
        notes=f"Group Order: {group.title}",
    )
    db.add(order)
    db.flush()

    for it in group.items:
        dish = db.query(Dish).filter(Dish.id == it.dish_id).first()
        db.add(OrderItem(
            order_id=order.id,
            dish_id=it.dish_id,
            dish_name=it.dish_name,
            veg_type=dish.veg_type if dish else "veg",
            jain_friendly=bool(dish.jain_friendly) if dish else False,
            allergens=(dish.allergens if dish else []) or [],
            quantity=it.quantity,
            unit_price=float(it.unit_price),
            line_total=round(float(it.unit_price) * it.quantity, 2),
        ))

    db.add(OrderStatusHistory(order_id=order.id, status="PLACED", note="Group order placed by host", actor=owner_user_id))
    db.add(DeliveryTracking(
        order_id=order.id,
        current_status="PLACED",
        remaining_minutes=eta["eta_minutes"],
        driver_name="Group Express",
        current_lat=restaurant.lat,
        current_lng=restaurant.lng,
        progress_percent=15,
        estimated_delivery_at=now + timedelta(minutes=eta["eta_minutes"]),
    ))

    conf.consumed_at = now
    conf.order_id = order.id
    group.status = "ORDERED"
    group.final_order_id = order.id
    group.updated_at = now
    db.commit()
    return {"status": "ORDERED", "order_id": order.id, "order_number": order.order_number, "totals": totals}
