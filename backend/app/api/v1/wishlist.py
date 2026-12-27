"""Wishlist endpoints (authentication required)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import check_csrf, get_current_user
from app.core.errors import conflict, not_found
from app.database.session import get_db
from app.models import Product, User, Wishlist, WishlistItem
from app.schemas import WishlistIn
from app.services.catalog import product_card_quick

router = APIRouter(prefix="/wishlist", tags=["wishlist"])


def _get_wishlist(db: Session, user: User) -> Wishlist:
    wishlist = db.query(Wishlist).filter(Wishlist.user_id == user.id).order_by(Wishlist.id).first()
    if not wishlist:
        wishlist = Wishlist(user_id=user.id, name="My Wishlist")
        db.add(wishlist)
        db.flush()
    return wishlist


@router.get("")
def get_wishlist(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict[str, Any]:
    wishlist = _get_wishlist(db, user)
    items = []
    for item in sorted(wishlist.items, key=lambda i: i.added_at, reverse=True):
        product = db.get(Product, item.product_id)
        if not product:
            continue
        card = product_card_quick(db, product)
        card["added_at"] = item.added_at.isoformat()
        items.append(card)
    return {"wishlist_id": wishlist.id, "name": wishlist.name, "items": items, "total": len(items)}


@router.post("", status_code=201)
def add_to_wishlist(payload: WishlistIn, db: Session = Depends(get_db), user: User = Depends(get_current_user),
                    _csrf: None = Depends(check_csrf)) -> dict[str, Any]:
    product = db.get(Product, payload.product_id)
    if not product:
        raise not_found("Product not found")
    wishlist = _get_wishlist(db, user)
    existing = db.query(WishlistItem).filter(WishlistItem.wishlist_id == wishlist.id, WishlistItem.product_id == product.id).first()
    if existing:
        raise conflict("Product is already in your wishlist", code="already_in_wishlist")
    db.add(WishlistItem(wishlist_id=wishlist.id, product_id=product.id))
    db.commit()
    return {"message": "Added to wishlist", "product_id": product.id}


@router.delete("/{product_id}")
def remove_from_wishlist(product_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user),
                         _csrf: None = Depends(check_csrf)) -> dict[str, Any]:
    wishlist = _get_wishlist(db, user)
    item = db.query(WishlistItem).filter(WishlistItem.wishlist_id == wishlist.id, WishlistItem.product_id == product_id).first()
    if not item:
        raise not_found("Product is not in your wishlist")
    db.delete(item)
    db.commit()
    return {"message": "Removed from wishlist", "product_id": product_id}
