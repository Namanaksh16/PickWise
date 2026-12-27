"""Comparison endpoints."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import check_csrf, get_optional_user
from app.core.errors import bad_request, not_found
from app.core.security import generate_token
from app.database.session import get_db
from app.models import Comparison, ComparisonItem, User
from app.schemas import CompareIn
from app.services.compare_service import MAX_COMPARE, compare_products
from app.services.nlp import parse_query

router = APIRouter(prefix="/compare", tags=["compare"])


@router.post("")
def compare(payload: CompareIn, db: Session = Depends(get_db), user: User | None = Depends(get_optional_user),
            _csrf: None = Depends(check_csrf)) -> dict[str, Any]:
    ids = list(dict.fromkeys(payload.product_ids))
    if len(ids) > MAX_COMPARE:
        raise bad_request(f"You can compare up to {MAX_COMPARE} products", code="too_many_products")
    parsed = parse_query(payload.query or "", None, None).to_dict() if payload.query else None
    result = compare_products(db, ids, parsed)
    saved = None
    if payload.save:
        if not user:
            raise bad_request("Sign in to save a comparison", code="auth_required")
        comp = Comparison(user_id=user.id, share_token=generate_token(18), title=payload.title or "Product comparison")
        db.add(comp)
        db.flush()
        for idx, pid in enumerate(ids):
            db.add(ComparisonItem(comparison_id=comp.id, product_id=pid, position=idx))
        db.commit()
        saved = {"id": comp.id, "share_token": comp.share_token, "title": comp.title}
    return {"saved": saved, **result}


@router.get("/{comparison_ref}")
def get_comparison(comparison_ref: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    comp = db.query(Comparison).filter(Comparison.share_token == comparison_ref).first()
    if not comp and comparison_ref.isdigit():
        comp = db.get(Comparison, int(comparison_ref))
    if not comp:
        raise not_found("Comparison not found")
    ids = [item.product_id for item in sorted(comp.items, key=lambda i: i.position)]
    result = compare_products(db, ids, None)
    return {
        "saved": {"id": comp.id, "share_token": comp.share_token, "title": comp.title,
                  "created_at": comp.created_at.isoformat() if comp.created_at else None},
        "share_path": f"/compare?ids={','.join(str(i) for i in ids)}&saved={comp.share_token}",
        **result,
    }
