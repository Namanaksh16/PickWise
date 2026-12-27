"""API v1 router aggregation."""
from fastapi import APIRouter

from app.api.v1 import (
    account,
    admin,
    alerts,
    auth,
    chat,
    compare,
    products,
    recommendations,
    search,
    system,
    wishlist,
)

api_router = APIRouter()
api_router.include_router(system.router)
api_router.include_router(auth.router)
api_router.include_router(search.router)
api_router.include_router(products.router)
api_router.include_router(recommendations.router)
api_router.include_router(compare.router)
api_router.include_router(chat.router)
api_router.include_router(wishlist.router)
api_router.include_router(alerts.router)
api_router.include_router(account.router)
api_router.include_router(admin.router)
