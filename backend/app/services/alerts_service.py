"""Price alert evaluation and notifications."""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.mailer import send_email
from app.models import Notification, PriceAlert, Product, RetailerOffer, User, UserPreference
from app.models.user import utcnow
from app.services.catalog import cheapest_offer

logger = get_logger("pickwise.alerts")
settings = get_settings()


def evaluate_alerts(db: Session, user_id: int | None = None) -> dict[str, Any]:
    """Check active alerts against current lowest in-stock price. Creates notifications on drops."""
    query = db.query(PriceAlert).filter(PriceAlert.is_active.is_(True))
    if user_id is not None:
        query = query.filter(PriceAlert.user_id == user_id)
    alerts = query.all()
    triggered: list[dict[str, Any]] = []
    for alert in alerts:
        product = (
            db.query(Product)
            .options(selectinload(Product.offers).selectinload(RetailerOffer.retailer))
            .filter(Product.id == alert.product_id)
            .first()
        )
        if not product:
            continue
        prev_price = float(alert.last_checked_price) if alert.last_checked_price is not None else None
        offer = cheapest_offer(product)
        if not offer or not offer.in_stock:
            continue
        current_price = round(float(offer.price) + float(offer.shipping_cost or 0), 2)
        already_notified = alert.last_triggered_at is not None and prev_price is not None and prev_price <= float(alert.target_price)
        if current_price <= float(alert.target_price) and not already_notified:
            user = db.get(User, alert.user_id)
            retailer_name = offer.retailer.name if offer.retailer else "a store"
            title = f"Price drop: {product.name}"
            body = (
                f"{product.name} is now Rs {current_price:,.0f} at {retailer_name}, "
                f"at or below your target of Rs {float(alert.target_price):,.0f}."
            )
            db.add(Notification(
                user_id=alert.user_id, type="price_drop", title=title, body=body,
                data={"product_id": product.id, "product_slug": product.slug, "price": current_price,
                      "target_price": float(alert.target_price), "retailer": retailer_name, "url": offer.url},
            ))
            alert.last_triggered_at = utcnow()
            pref = db.query(UserPreference).filter(UserPreference.user_id == alert.user_id).first()
            email_result = {"sent": False}
            if user and pref and pref.notify_price_drops and pref.notify_email_alerts:
                email_result = send_email(user.email, title, body + f"\n\nView deal: {offer.url}")
            triggered.append({"alert_id": alert.id, "user_id": alert.user_id, "product_id": product.id,
                              "price": current_price, "target_price": float(alert.target_price), "email": email_result})
        alert.last_checked_price = current_price
    db.commit()
    return {"checked": len(alerts), "triggered": triggered}
