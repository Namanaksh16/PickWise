"""Price alert endpoints (authentication required)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import check_csrf, get_current_user
from app.core.errors import conflict, not_found
from app.database.session import get_db
from app.models import PriceAlert, Product, User
from app.schemas import AlertIn, AlertUpdateIn
from app.services.alerts_service import evaluate_alerts
from app.services.catalog import cheapest_offer

router = APIRouter(prefix="/alerts", tags=["alerts"])


def _serialize(alert: PriceAlert, product: Product | None) -> dict[str, Any]:
    offer = cheapest_offer(product) if product else None
    current = round(float(offer.price) + float(offer.shipping_cost or 0), 2) if offer else None
    return {
        "id": alert.id, "product_id": alert.product_id, "target_price": float(alert.target_price),
        "currency": alert.currency, "is_active": alert.is_active,
        "last_checked_price": float(alert.last_checked_price) if alert.last_checked_price is not None else None,
        "last_triggered_at": alert.last_triggered_at.isoformat() if alert.last_triggered_at else None,
        "created_at": alert.created_at.isoformat() if alert.created_at else None,
        "updated_at": alert.updated_at.isoformat() if alert.updated_at else None,
        "product": {
            "id": product.id, "name": product.name, "slug": product.slug, "image_url": product.image_url,
            "current_total": current, "in_stock": bool(offer and offer.in_stock),
            "is_synthetic": product.is_synthetic, "url": offer.url if offer else None,
        } if product else None,
        "met": bool(current is not None and current <= float(alert.target_price)),
    }


@router.get("")
def list_alerts(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict[str, Any]:
    alerts = db.query(PriceAlert).filter(PriceAlert.user_id == user.id).order_by(PriceAlert.created_at.desc()).all()
    return {"alerts": [_serialize(a, db.get(Product, a.product_id)) for a in alerts], "total": len(alerts)}


@router.post("", status_code=201)
def create_alert(payload: AlertIn, db: Session = Depends(get_db), user: User = Depends(get_current_user),
                 _csrf: None = Depends(check_csrf)) -> dict[str, Any]:
    product = db.get(Product, payload.product_id)
    if not product:
        raise not_found("Product not found")
    existing = db.query(PriceAlert).filter(PriceAlert.user_id == user.id, PriceAlert.product_id == product.id).first()
    if existing:
        raise conflict("You already have a price alert for this product. Edit the existing alert instead.", code="alert_exists")
    alert = PriceAlert(user_id=user.id, product_id=product.id, target_price=round(payload.target_price, 2), is_active=True)
    db.add(alert)
    db.commit()
    db.refresh(alert)
    check = evaluate_alerts(db, user.id)
    db.refresh(alert)
    return {"alert": _serialize(alert, product), "checked_now": check}


@router.patch("/{alert_id}")
def update_alert(alert_id: int, payload: AlertUpdateIn, db: Session = Depends(get_db), user: User = Depends(get_current_user),
                 _csrf: None = Depends(check_csrf)) -> dict[str, Any]:
    alert = db.get(PriceAlert, alert_id)
    if not alert or alert.user_id != user.id:
        raise not_found("Alert not found")
    if payload.target_price is not None:
        alert.target_price = round(payload.target_price, 2)
        alert.last_triggered_at = None  # new target can trigger again
    if payload.is_active is not None:
        alert.is_active = payload.is_active
    db.commit()
    db.refresh(alert)
    return {"alert": _serialize(alert, db.get(Product, alert.product_id))}


@router.delete("/{alert_id}")
def delete_alert(alert_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user),
                 _csrf: None = Depends(check_csrf)) -> dict[str, Any]:
    alert = db.get(PriceAlert, alert_id)
    if not alert or alert.user_id != user.id:
        raise not_found("Alert not found")
    db.delete(alert)
    db.commit()
    return {"message": "Alert deleted", "id": alert_id}
