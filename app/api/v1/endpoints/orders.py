"""Order API endpoints."""

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_active_user, require_admin
from app.models.order import OrderStatus
from app.models.user import User
from app.schemas.order import (
    CancelOrderRequest,
    CheckoutRequest,
    CheckoutResponse,
    ConfirmPaymentRequest,
    OrderListResponse,
    OrderResponse,
    OrderStats,
    OrderSummary,
    RefundOrderRequest,
    UpdateOrderStatusRequest,
    UpdateTrackingNumberRequest,
)
from app.services.order_service import OrderService

router = APIRouter(prefix="/orders", tags=["orders"])


def get_order_service(db: AsyncSession = Depends(get_db)) -> OrderService:
    """Get order service dependency."""
    return OrderService(db)


@router.post("/checkout", response_model=CheckoutResponse, status_code=status.HTTP_201_CREATED)
async def checkout(
    request: CheckoutRequest,
    current_user: User = Depends(get_current_active_user),
    order_service: OrderService = Depends(get_order_service),
) -> CheckoutResponse:
    """
    Checkout - convert cart to order.

    Creates order, reserves inventory, and creates Stripe payment intent if needed.
    """
    try:
        order, payment_client_secret = await order_service.checkout(
            user_id=current_user.id,
            payment_method=request.payment_method,
            shipping_address_id=request.shipping_address_id,
            billing_address_id=request.billing_address_id,
            notes=request.notes,
            discount_code=request.discount_code,
        )

        return CheckoutResponse(
            order=OrderResponse.model_validate(order),
            payment_client_secret=payment_client_secret,
            requires_action=payment_client_secret is not None,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.post("/confirm-payment", response_model=OrderResponse)
async def confirm_payment(
    request: ConfirmPaymentRequest,
    current_user: User = Depends(get_current_active_user),
    order_service: OrderService = Depends(get_order_service),
) -> OrderResponse:
    """
    Confirm payment for an order.

    Called after successful Stripe payment to update order status.
    """
    try:
        order = await order_service.confirm_payment(
            order_id=request.order_id,
            payment_intent_id=request.payment_intent_id,
        )

        return OrderResponse.model_validate(order)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.get("/", response_model=OrderListResponse)
async def get_my_orders(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: Optional[OrderStatus] = Query(None),
    current_user: User = Depends(get_current_active_user),
    order_service: OrderService = Depends(get_order_service),
) -> OrderListResponse:
    """
    Get current user's orders with pagination.

    Query parameters:
    - page: Page number (1-indexed)
    - page_size: Items per page (max 100)
    - status: Optional filter by status
    """
    orders, total = await order_service.get_user_orders(
        user_id=current_user.id,
        page=page,
        page_size=page_size,
        status=status,
    )

    total_pages = (total + page_size - 1) // page_size

    return OrderListResponse(
        orders=[OrderSummary.model_validate(order) for order in orders],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get("/{order_id}", response_model=OrderResponse)
async def get_order(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    order_service: OrderService = Depends(get_order_service),
) -> OrderResponse:
    """Get order details by ID."""
    order = await order_service.order_repo.get_by_id_with_details(order_id)

    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found",
        )

    # Verify ownership (or admin)
    if order.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to view this order",
        )

    return OrderResponse.model_validate(order)


@router.post("/{order_id}/cancel", response_model=OrderResponse)
async def cancel_order(
    order_id: uuid.UUID,
    request: CancelOrderRequest,
    current_user: User = Depends(get_current_active_user),
    order_service: OrderService = Depends(get_order_service),
) -> OrderResponse:
    """Cancel an order."""
    # Check ownership
    order = await order_service.order_repo.get(order_id)
    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found",
        )

    if order.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to cancel this order",
        )

    try:
        cancelled_order = await order_service.cancel_order(
            order_id=order_id,
            reason=request.reason,
            cancelled_by=current_user.id,
        )

        return OrderResponse.model_validate(cancelled_order)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


# ==================== Admin Endpoints ====================


@router.put("/{order_id}/status", response_model=OrderResponse)
async def update_order_status(
    order_id: uuid.UUID,
    request: UpdateOrderStatusRequest,
    current_user: User = Depends(require_admin),
    order_service: OrderService = Depends(get_order_service),
) -> OrderResponse:
    """
    Update order status (admin only).

    Allows manual status updates for order management.
    """
    try:
        order = await order_service.update_order_status(
            order_id=order_id,
            new_status=request.status,
            notes=request.notes,
            changed_by=current_user.id,
        )

        return OrderResponse.model_validate(order)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.put("/{order_id}/tracking", response_model=OrderResponse)
async def update_tracking_number(
    order_id: uuid.UUID,
    request: UpdateTrackingNumberRequest,
    current_user: User = Depends(require_admin),
    order_service: OrderService = Depends(get_order_service),
) -> OrderResponse:
    """Update order tracking number (admin only)."""
    order = await order_service.order_repo.get_by_id_with_details(order_id)

    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found",
        )

    order.tracking_number = request.tracking_number

    # Update status to shipped if not already
    if order.status in (OrderStatus.CONFIRMED, OrderStatus.PROCESSING):
        await order_service.update_order_status(
            order_id=order_id,
            new_status=OrderStatus.SHIPPED,
            notes=f"Tracking number added: {request.tracking_number}",
            changed_by=current_user.id,
        )

    await order_service.session.commit()

    order = await order_service.order_repo.get_by_id_with_details(order_id)
    if not order:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)

    return OrderResponse.model_validate(order)


@router.post("/{order_id}/refund", response_model=OrderResponse)
async def refund_order(
    order_id: uuid.UUID,
    request: RefundOrderRequest,
    current_user: User = Depends(require_admin),
    order_service: OrderService = Depends(get_order_service),
) -> OrderResponse:
    """Issue refund for an order (admin only)."""
    try:
        order = await order_service.refund_order(
            order_id=order_id,
            reason=request.reason,
            amount=request.amount,
            refunded_by=current_user.id,
        )

        return OrderResponse.model_validate(order)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.get("/admin/recent", response_model=list[OrderSummary])
async def get_recent_orders(
    limit: int = Query(10, ge=1, le=50),
    status: Optional[OrderStatus] = Query(None),
    current_user: User = Depends(require_admin),
    order_service: OrderService = Depends(get_order_service),
) -> list[OrderSummary]:
    """Get recent orders (admin only)."""
    orders = await order_service.order_repo.get_recent_orders(
        limit=limit,
        status=status,
    )

    return [OrderSummary.model_validate(order) for order in orders]




