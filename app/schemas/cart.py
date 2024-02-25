"""Shopping cart Pydantic schemas."""

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.cart import CartStatus
from app.schemas.product import ProductVariantResponse


# ==================== Cart Item Schemas ====================


class CartItemBase(BaseModel):
    """Base cart item schema."""

    variant_id: uuid.UUID
    quantity: int = Field(..., ge=1, le=100)


class CartItemCreate(CartItemBase):
    """Schema for adding item to cart."""

    pass


class CartItemUpdate(BaseModel):
    """Schema for updating cart item quantity."""

    quantity: int = Field(..., ge=1, le=100)


class CartItemResponse(CartItemBase):
    """Schema for cart item response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    cart_id: uuid.UUID
    price_snapshot: Decimal
    variant: ProductVariantResponse
    total: Decimal
    has_price_changed: bool
    current_price: Decimal | None
    created_at: datetime


# ==================== Cart Schemas ====================


class CartBase(BaseModel):
    """Base cart schema."""

    status: CartStatus = CartStatus.ACTIVE


class CartResponse(CartBase):
    """Schema for cart response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID | None
    session_id: str | None
    items: list[CartItemResponse] = []
    total_items: int
    subtotal: Decimal
    created_at: datetime
    updated_at: datetime


class CartSummary(BaseModel):
    """Lightweight cart summary (for headers/badges)."""

    total_items: int
    subtotal: Decimal
    items_count: int  # Distinct items (not total quantity)


# ==================== Cart Actions ====================


class AddToCartRequest(BaseModel):
    """Request to add item to cart."""

    variant_id: uuid.UUID
    quantity: int = Field(default=1, ge=1, le=100)


class UpdateCartItemRequest(BaseModel):
    """Request to update cart item quantity."""

    quantity: int = Field(..., ge=0, le=100)  # 0 = remove


class MergeCartsRequest(BaseModel):
    """Request to merge guest cart into user cart."""

    session_id: str


# ==================== Cart Validation ====================


class CartValidationResult(BaseModel):
    """Result of cart validation."""

    is_valid: bool
    errors: list[str] = []
    warnings: list[str] = []
    total_issues: int = 0


class CartItemValidation(BaseModel):
    """Validation result for individual cart item."""

    item_id: uuid.UUID
    variant_id: uuid.UUID
    is_available: bool
    has_sufficient_stock: bool
    requested_quantity: int
    available_quantity: int
    price_changed: bool
    old_price: Decimal | None = None
    new_price: Decimal | None = None


# ==================== Redis Cart Data ====================


class RedisCartItem(BaseModel):
    """Cart item structure for Redis storage."""

    variant_id: str  # UUID as string
    quantity: int
    price_snapshot: str  # Decimal as string
    added_at: str  # ISO format timestamp

    @field_validator("variant_id")
    @classmethod
    def validate_variant_id(cls, v: str) -> str:
        """Validate variant_id is valid UUID."""
        try:
            uuid.UUID(v)
            return v
        except ValueError as e:
            raise ValueError("Invalid variant_id UUID") from e


class RedisCart(BaseModel):
    """Complete cart structure for Redis."""

    items: dict[str, RedisCartItem]  # Key: variant_id
    updated_at: str  # ISO format timestamp
    user_id: str | None = None
    session_id: str | None = None


