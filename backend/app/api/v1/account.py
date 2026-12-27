"""Account, profile, preferences, history, notifications, export and deletion."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.orm import Session

from app.core.deps import check_csrf, get_current_user, get_optional_user, get_session_id
from app.core.errors import not_found
from app.core.security import clear_session_cookies
from app.database.session import get_db
from app.models import (
    Comparison,
    ComparisonItem,
    Notification,
    PriceAlert,
    Product,
    SearchHistory,
    User,
    UserProductView,
    Wishlist,
    WishlistItem,
)
from app.models.user import utcnow
from app.schemas import PreferencesUpdateIn, ProfileUpdateIn
from app.services.catalog import product_card_quick

router = APIRouter(prefix="/account", tags=["account"])


def _product_card(db: Session, product_id: int, extra: dict[str, Any] | None = None) -> dict[str, Any] | None:
    product = db.get(Product, product_id)
    if not product:
        return None
    card = product_card_quick(db, product)
    if extra:
        card.update(extra)
    return card


@router.get("/summary")
def account_summary(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict[str, Any]:
    profile = user.profile
    pref = user.preferences
    wishlist = db.query(Wishlist).filter(Wishlist.user_id == user.id).first()
    wishlist_count = db.query(WishlistItem).filter(WishlistItem.wishlist_id == wishlist.id).count() if wishlist else 0
    return {
        "user": {
            "id": user.id, "email": user.email, "role": user.role, "email_verified": user.email_verified,
            "full_name": profile.full_name if profile else None, "avatar_url": profile.avatar_url if profile else None,
            "bio": profile.bio if profile else None, "has_password": bool(user.password_hash),
            "created_at": user.created_at.isoformat() if user.created_at else None,
            "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
        },
        "preferences": {
            "preferred_brands": pref.preferred_brands if pref else [], "preferred_retailers": pref.preferred_retailers if pref else [],
            "sizes": pref.sizes if pref else {}, "budget_min": pref.budget_min if pref else None,
            "budget_max": pref.budget_max if pref else None, "currency": pref.currency if pref else "INR",
            "country": pref.country if pref else "IN", "notify_email_alerts": pref.notify_email_alerts if pref else True,
            "notify_price_drops": pref.notify_price_drops if pref else True,
            "notify_product_updates": pref.notify_product_updates if pref else False,
            "notify_marketing": pref.notify_marketing if pref else False,
        },
        "counts": {
            "wishlist": wishlist_count,
            "alerts": db.query(PriceAlert).filter(PriceAlert.user_id == user.id, PriceAlert.is_active.is_(True)).count(),
            "comparisons": db.query(Comparison).filter(Comparison.user_id == user.id).count(),
            "searches": db.query(SearchHistory).filter(SearchHistory.user_id == user.id).count(),
            "unread_notifications": db.query(Notification).filter(Notification.user_id == user.id, Notification.read_at.is_(None)).count(),
        },
    }


@router.patch("/profile")
def update_profile(payload: ProfileUpdateIn, db: Session = Depends(get_db), user: User = Depends(get_current_user),
                   _csrf: None = Depends(check_csrf)) -> dict[str, Any]:
    profile = user.profile
    if profile:
        if payload.full_name is not None:
            profile.full_name = payload.full_name.strip()[:120] or None
        if payload.avatar_url is not None:
            profile.avatar_url = payload.avatar_url.strip()[:500] or None
        if payload.bio is not None:
            profile.bio = payload.bio.strip()[:500] or None
    db.commit()
    return {"message": "Profile updated"}


@router.patch("/preferences")
def update_preferences(payload: PreferencesUpdateIn, db: Session = Depends(get_db), user: User = Depends(get_current_user),
                       _csrf: None = Depends(check_csrf)) -> dict[str, Any]:
    pref = user.preferences
    if not pref:
        from app.models import UserPreference

        pref = UserPreference(user_id=user.id)
        db.add(pref)
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        if value is not None:
            setattr(pref, key, value)
    if pref.budget_min is not None and pref.budget_max is not None and pref.budget_min > pref.budget_max:
        pref.budget_min, pref.budget_max = pref.budget_max, pref.budget_min
    db.commit()
    return {"message": "Preferences updated"}


@router.get("/searches")
def recent_searches(limit: int = Query(default=20, ge=1, le=100), db: Session = Depends(get_db),
                    user: User | None = Depends(get_optional_user), session_id: str = Depends(get_session_id)) -> dict[str, Any]:
    q = db.query(SearchHistory)
    q = q.filter(SearchHistory.user_id == user.id) if user else q.filter(SearchHistory.session_id == session_id, SearchHistory.user_id.is_(None))
    rows = q.order_by(SearchHistory.created_at.desc()).limit(limit * 3).all()
    seen: set[str] = set()
    unique: list[dict[str, Any]] = []
    for row in rows:
        key = row.query_text.strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        unique.append({
            "id": row.id, "query": row.query_text, "results_count": row.results_count, "parsed": row.parsed,
            "data_mode": row.data_mode, "created_at": row.created_at.isoformat() if row.created_at else None,
        })
        if len(unique) >= limit:
            break
    return {"searches": unique, "authenticated": bool(user)}


@router.delete("/searches")
def clear_searches(db: Session = Depends(get_db), user: User = Depends(get_current_user), _csrf: None = Depends(check_csrf)) -> dict[str, Any]:
    db.query(SearchHistory).filter(SearchHistory.user_id == user.id).delete()
    db.commit()
    return {"message": "Search history cleared"}


@router.get("/recently-viewed")
def recently_viewed(limit: int = Query(default=12, ge=1, le=30), db: Session = Depends(get_db),
                    user: User | None = Depends(get_optional_user), session_id: str = Depends(get_session_id)) -> dict[str, Any]:
    q = db.query(UserProductView).order_by(UserProductView.viewed_at.desc())
    q = q.filter(UserProductView.user_id == user.id) if user else q.filter(UserProductView.session_id == session_id, UserProductView.user_id.is_(None))
    rows = q.limit(80).all()
    seen: set[int] = set()
    items: list[dict[str, Any]] = []
    for row in rows:
        if row.product_id in seen:
            continue
        seen.add(row.product_id)
        card = _product_card(db, row.product_id, {"viewed_at": row.viewed_at.isoformat()})
        if card:
            items.append(card)
        if len(items) >= limit:
            break
    return {"items": items, "total": len(items)}


@router.post("/viewed/{product_id}")
def record_view(product_id: int, db: Session = Depends(get_db), user: User | None = Depends(get_optional_user),
                session_id: str = Depends(get_session_id), _csrf: None = Depends(check_csrf)) -> dict[str, Any]:
    if not db.get(Product, product_id):
        raise not_found("Product not found")
    db.add(UserProductView(user_id=user.id if user else None, session_id=None if user else session_id, product_id=product_id))
    db.commit()
    return {"message": "View recorded"}


@router.get("/comparisons")
def saved_comparisons(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict[str, Any]:
    comps = db.query(Comparison).filter(Comparison.user_id == user.id).order_by(Comparison.created_at.desc()).all()
    out = []
    for c in comps:
        items = []
        for item in sorted(c.items, key=lambda i: i.position):
            p = db.get(Product, item.product_id)
            if p:
                items.append({"product_id": p.id, "name": p.name, "slug": p.slug, "image_url": p.image_url})
        out.append({
            "id": c.id, "title": c.title, "share_token": c.share_token, "created_at": c.created_at.isoformat() if c.created_at else None,
            "items": items, "compare_path": f"/compare?ids={','.join(str(i['product_id']) for i in items)}&saved={c.share_token}",
        })
    return {"comparisons": out, "total": len(out)}


@router.delete("/comparisons/{comparison_id}")
def delete_comparison(comparison_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user),
                      _csrf: None = Depends(check_csrf)) -> dict[str, Any]:
    comp = db.get(Comparison, comparison_id)
    if not comp or comp.user_id != user.id:
        raise not_found("Comparison not found")
    db.delete(comp)
    db.commit()
    return {"message": "Comparison deleted"}


@router.get("/notifications")
def list_notifications(unread_only: bool = Query(default=False), db: Session = Depends(get_db),
                       user: User = Depends(get_current_user)) -> dict[str, Any]:
    q = db.query(Notification).filter(Notification.user_id == user.id).order_by(Notification.created_at.desc())
    if unread_only:
        q = q.filter(Notification.read_at.is_(None))
    rows = q.limit(50).all()
    return {
        "notifications": [
            {"id": n.id, "type": n.type, "title": n.title, "body": n.body, "data": n.data,
             "read": n.read_at is not None, "created_at": n.created_at.isoformat() if n.created_at else None}
            for n in rows
        ],
        "unread": db.query(Notification).filter(Notification.user_id == user.id, Notification.read_at.is_(None)).count(),
    }


@router.patch("/notifications/{notification_id}/read")
def mark_notification_read(notification_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user),
                           _csrf: None = Depends(check_csrf)) -> dict[str, Any]:
    n = db.get(Notification, notification_id)
    if not n or n.user_id != user.id:
        raise not_found("Notification not found")
    if not n.read_at:
        n.read_at = utcnow()
        db.commit()
    return {"message": "Notification marked as read"}


@router.post("/notifications/read-all")
def mark_all_read(db: Session = Depends(get_db), user: User = Depends(get_current_user), _csrf: None = Depends(check_csrf)) -> dict[str, Any]:
    db.query(Notification).filter(Notification.user_id == user.id, Notification.read_at.is_(None)).update({"read_at": utcnow()})
    db.commit()
    return {"message": "All notifications marked as read"}


@router.get("/export")
def export_data(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict[str, Any]:
    """GDPR-style export of the authenticated user's personal data."""
    wishlist = db.query(Wishlist).filter(Wishlist.user_id == user.id).first()
    wishlist_ids = [i.product_id for i in wishlist.items] if wishlist else []
    comps = []
    for c in db.query(Comparison).filter(Comparison.user_id == user.id).all():
        comps.append({"id": c.id, "title": c.title, "share_token": c.share_token,
                      "created_at": c.created_at.isoformat() if c.created_at else None,
                      "product_ids": [i.product_id for i in c.items]})
    profile = user.profile
    pref = user.preferences
    return {
        "exported_at": utcnow().isoformat(),
        "user": {"id": user.id, "email": user.email, "role": user.role, "email_verified": user.email_verified,
                 "created_at": user.created_at.isoformat() if user.created_at else None,
                 "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None},
        "profile": {"full_name": profile.full_name if profile else None, "bio": profile.bio if profile else None,
                    "avatar_url": profile.avatar_url if profile else None},
        "preferences": {
            "preferred_brands": pref.preferred_brands if pref else [], "preferred_retailers": pref.preferred_retailers if pref else [],
            "sizes": pref.sizes if pref else {}, "budget_min": pref.budget_min if pref else None,
            "budget_max": pref.budget_max if pref else None, "notify_email_alerts": pref.notify_email_alerts if pref else None,
            "notify_price_drops": pref.notify_price_drops if pref else None,
            "notify_product_updates": pref.notify_product_updates if pref else None,
            "notify_marketing": pref.notify_marketing if pref else None,
        },
        "wishlist_product_ids": wishlist_ids,
        "comparisons": comps,
        "price_alerts": [
            {"product_id": a.product_id, "target_price": float(a.target_price), "is_active": a.is_active,
             "created_at": a.created_at.isoformat() if a.created_at else None}
            for a in db.query(PriceAlert).filter(PriceAlert.user_id == user.id).all()
        ],
        "search_history": [
            {"query": s.query_text, "parsed": s.parsed, "results_count": s.results_count, "created_at": s.created_at.isoformat() if s.created_at else None}
            for s in db.query(SearchHistory).filter(SearchHistory.user_id == user.id).order_by(SearchHistory.created_at.desc()).limit(500).all()
        ],
        "notifications": [
            {"type": n.type, "title": n.title, "body": n.body, "read": n.read_at is not None,
             "created_at": n.created_at.isoformat() if n.created_at else None}
            for n in db.query(Notification).filter(Notification.user_id == user.id).all()
        ],
    }


@router.delete("")
def delete_account(request: Request, response: Response, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user), _csrf: None = Depends(check_csrf)) -> dict[str, Any]:
    """Permanently delete the account and all associated personal data."""
    db.query(Comparison).filter(Comparison.user_id == user.id).update({"user_id": None})
    db.delete(user)
    db.commit()
    clear_session_cookies(response)
    return {"message": "Account and personal data deleted"}
