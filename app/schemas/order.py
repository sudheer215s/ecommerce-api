"""Order Pydantic schemas."""

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.order import OrderStatus, PaymentMethod, PaymentStatus
from app.schemas.user import AddressResponse


# ==================== Order Item Schemas ====================


class OrderItemBase(BaseModel):
    """Base order item schema."""

    variant_id: uuid.UUID
    product_name: str
    variant_name: str
    quantity: int = Field(..., ge=1)
    price_snapshot: Decimal
    tax: Decimal = Decimal("0.00")


class OrderItemResponse(OrderItemBase):
    """Schema for order item response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_id: uuid.UUID
    subtotal: Decimal
    total: Decimal
    created_at: datetime


# ==================== Order Status History ====================


class OrderStatusHistoryResponse(BaseModel):
    """Schema for order status history response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: OrderStatus
    notes: str | None
    changed_by: uuid.UUID | None
    created_at: datetime


# ==================== Order Schemas ====================


class OrderBase(BaseModel):
    """Base order schema."""

    payment_method: PaymentMethod
    shipping_address_id: uuid.UUID
    billing_address_id: uuid.UUID | None = None
    notes: str | None = None


class OrderCreate(BaseModel):
    """Schema for creating an order from cart."""

    payment_method: PaymentMethod
    shipping_address_id: uuid.UUID
    billing_address_id: uuid.UUID | None = None
    notes: str | None = None
    # Optional: Apply discount code
    discount_code: str | None = None


class OrderResponse(OrderBase):
    """Schema for order response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    order_number: str
    status: OrderStatus
    payment_status: PaymentStatus
    subtotal: Decimal
    tax: Decimal
    shipping_cost: Decimal
    discount: Decimal
    total: Decimal
    tracking_number: str | None
    items: list[OrderItemResponse]
    shipping_address: AddressResponse
    billing_address: AddressResponse | None
    status_history: list[OrderStatusHistoryResponse]
    total_items: int
    can_cancel: bool
    can_refund: bool
    created_at: datetime
    updated_at: datetime


class OrderSummary(BaseModel):
    """Lightweight order summary for list views."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_number: str
    status: OrderStatus
    payment_status: PaymentStatus
    total: Decimal
    total_items: int
    created_at: datetime


class OrderListResponse(BaseModel):
    """Schema for paginated order list."""

    orders: list[OrderSummary]
    total: int
    page: int
    page_size: int
    total_pages: int


# ==================== Order Actions ====================


class UpdateOrderStatusRequest(BaseModel):
    """Request to update order status."""

    status: OrderStatus
    notes: str | None = None


class UpdateTrackingNumberRequest(BaseModel):
    """Request to update tracking number."""

    tracking_number: str = Field(..., min_length=1, max_length=100)


class RefundOrderRequest(BaseModel):
    """Request to refund an order."""

    reason: str = Field(..., min_length=1)
    amount: Decimal | None = None  # None = full refund


class CancelOrderRequest(BaseModel):
    """Request to cancel an order."""

    reason: str = Field(..., min_length=1)


# ==================== Checkout ====================


class CheckoutRequest(BaseModel):
    """Request to checkout and create order."""

    payment_method: PaymentMethod
    shipping_address_id: uuid.UUID
    billing_address_id: uuid.UUID | None = None
    notes: str | None = None
    discount_code: str | None = None


class CheckoutResponse(BaseModel):
    """Response from checkout with order and payment details."""

    order: OrderResponse
    payment_client_secret: str | None = None  # For Stripe payment
    requires_action: bool = False  # For 3D Secure, etc.


# ==================== Payment ====================


class PaymentIntentCreate(BaseModel):
    """Schema for creating Stripe payment intent."""

    amount: Decimal = Field(..., ge=0)
    currency: str = Field(default="usd", pattern="^[a-z]{3}$")
    order_id: uuid.UUID


class PaymentIntentResponse(BaseModel):
    """Schema for payment intent response."""

    client_secret: str
    payment_intent_id: str


class ConfirmPaymentRequest(BaseModel):
    """Request to confirm payment."""

    payment_intent_id: str
    order_id: uuid.UUID


# ==================== Order Statistics ====================


class OrderStats(BaseModel):
    """Order statistics for admin dashboard."""

    total_orders: int
    pending_orders: int
    confirmed_orders: int
    shipped_orders: int
    delivered_orders: int
    cancelled_orders: int
    total_revenue: Decimal
    average_order_value: Decimal
