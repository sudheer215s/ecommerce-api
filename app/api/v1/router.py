"""API v1 main router."""

from fastapi import APIRouter

from app.api.v1.endpoints import auth, cart, categories, orders, products, webhooks

api_router = APIRouter()

# Include authentication routes
api_router.include_router(auth.router)

# Include product catalog routes
api_router.include_router(products.router)
api_router.include_router(categories.router)

# Include cart routes
api_router.include_router(cart.router)

# Include order routes
api_router.include_router(orders.router)

# Include webhook routes
api_router.include_router(webhooks.router)
