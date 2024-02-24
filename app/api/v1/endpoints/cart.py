"""Cart API endpoints."""

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user, get_optional_current_user, get_session_id
from app.models.user import User
from app.schemas.cart import (
    AddToCartRequest,
    CartResponse,
    CartSummary,
    MergeCartsRequest,
    UpdateCartItemRequest,
)
from app.services.cart_service import CartService

router = APIRouter(prefix="/cart", tags=["cart"])


def get_cart_service(db: AsyncSession = Depends(get_db)) -> CartService:
    """Get cart service dependency."""
    return CartService(db)


@router.get("/", response_model=CartResponse)
async def get_cart(
    current_user: Optional[User] = Depends(get_optional_current_user),
    session_id: Optional[str] = Depends(get_session_id),
    cart_service: CartService = Depends(get_cart_service),
) -> CartResponse:
    """
    Get current cart.

    Works for both authenticated users and guests.
    """
    try:
        user_id = current_user.id if current_user else None
        cart = await cart_service.get_cart(user_id=user_id, session_id=session_id)
        return CartResponse.model_validate(cart)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.get("/summary", response_model=CartSummary)
async def get_cart_summary(
    current_user: Optional[User] = Depends(get_optional_current_user),
    session_id: Optional[str] = Depends(get_session_id),
    cart_service: CartService = Depends(get_cart_service),
) -> CartSummary:
    """
    Get lightweight cart summary.

    Useful for header badges showing cart count.
    """
    try:
        user_id = current_user.id if current_user else None
        cart = await cart_service.get_cart(user_id=user_id, session_id=session_id)

        return CartSummary(
            total_items=cart.total_items,
            subtotal=cart.subtotal,
            items_count=len([item for item in cart.items if not item.is_deleted]),
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.post("/items", response_model=CartResponse, status_code=status.HTTP_201_CREATED)
async def add_to_cart(
    request: AddToCartRequest,
    current_user: Optional[User] = Depends(get_optional_current_user),
    session_id: Optional[str] = Depends(get_session_id),
    cart_service: CartService = Depends(get_cart_service),
) -> CartResponse:
    """
    Add item to cart.

    Works for both authenticated users and guests.
    """
    try:
        user_id = current_user.id if current_user else None
        cart = await cart_service.add_item(
            variant_id=request.variant_id,
            quantity=request.quantity,
            user_id=user_id,
            session_id=session_id,
        )
        return CartResponse.model_validate(cart)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.put("/items/{variant_id}", response_model=CartResponse)
async def update_cart_item(
    variant_id: uuid.UUID,
    request: UpdateCartItemRequest,
    current_user: Optional[User] = Depends(get_optional_current_user),
    session_id: Optional[str] = Depends(get_session_id),
    cart_service: CartService = Depends(get_cart_service),
) -> CartResponse:
    """
    Update cart item quantity.

    Set quantity to 0 to remove item.
    """
    try:
        user_id = current_user.id if current_user else None
        cart = await cart_service.update_item_quantity(
            variant_id=variant_id,
            quantity=request.quantity,
            user_id=user_id,
            session_id=session_id,
        )
        return CartResponse.model_validate(cart)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.delete("/items/{variant_id}", response_model=CartResponse)
async def remove_from_cart(
    variant_id: uuid.UUID,
    current_user: Optional[User] = Depends(get_optional_current_user),
    session_id: Optional[str] = Depends(get_session_id),
    cart_service: CartService = Depends(get_cart_service),
) -> CartResponse:
    """Remove item from cart."""
    try:
        user_id = current_user.id if current_user else None
        cart = await cart_service.remove_item(
            variant_id=variant_id,
            user_id=user_id,
            session_id=session_id,
        )
        return CartResponse.model_validate(cart)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.delete("/", status_code=status.HTTP_204_NO_CONTENT)
async def clear_cart(
    current_user: Optional[User] = Depends(get_optional_current_user),
    session_id: Optional[str] = Depends(get_session_id),
    cart_service: CartService = Depends(get_cart_service),
) -> None:
    """Clear all items from cart."""
    try:
        user_id = current_user.id if current_user else None
        await cart_service.clear_cart(user_id=user_id, session_id=session_id)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.post("/merge", response_model=CartResponse)
async def merge_guest_cart(
    request: MergeCartsRequest,
    current_user: User = Depends(get_current_user),
    cart_service: CartService = Depends(get_cart_service),
) -> CartResponse:
    """
    Merge guest cart into user cart.

    Called after user login to combine their guest session cart
    with their authenticated user cart.

    Requires authentication.
    """
    try:
        cart = await cart_service.merge_guest_cart_to_user(
            session_id=request.session_id,
            user_id=current_user.id,
        )
        return CartResponse.model_validate(cart)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )




