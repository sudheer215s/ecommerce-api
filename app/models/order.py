"""Order models with state machine for order processing."""

import enum
import uuid
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel

if TYPE_CHECKING:
    from app.models.payment import Payment
    from app.models.product import ProductVariant
    from app.models.user import Address, User


class OrderStatus(str, enum.Enum):
    """Order status enumeration with state machine."""

    # Order created but payment not yet confirmed
    PENDING = "pending"

    # Payment confirmed, waiting for fulfillment
    CONFIRMED = "confirmed"

    # Order is being prepared/packaged
    PROCESSING = "processing"

    # Order has been shipped
    SHIPPED = "shipped"

    # Order delivered to customer
    DELIVERED = "delivered"

    # Order cancelled (by customer or admin)
    CANCELLED = "cancelled"

    # Payment failed or order could not be fulfilled
    FAILED = "failed"

    # Order returned by customer
    RETURNED = "returned"

    # Refund issued
    REFUNDED = "refunded"


class PaymentStatus(str, enum.Enum):
    """Payment status enumeration."""

    PENDING = "pending"
    AUTHORIZED = "authorized"  # Payment authorized but not captured
    PAID = "paid"  # Payment captured/completed
    FAILED = "failed"
    REFUNDED = "refunded"
    PARTIALLY_REFUNDED = "partially_refunded"


class PaymentMethod(str, enum.Enum):
    """Payment method enumeration."""

    CREDIT_CARD = "credit_card"
    DEBIT_CARD = "debit_card"
    STRIPE = "stripe"
    PAYPAL = "paypal"
    BANK_TRANSFER = "bank_transfer"
    CASH_ON_DELIVERY = "cash_on_delivery"


class Order(BaseModel):
    """
    Order model with state machine for tracking order lifecycle.

    State machine flow:
    PENDING -> CONFIRMED -> PROCESSING -> SHIPPED -> DELIVERED
                  ↓
              CANCELLED / FAILED

    After DELIVERED:
    DELIVERED -> RETURNED -> REFUNDED

    Attributes:
        user_id: Customer user ID
        order_number: Human-readable order number
        status: Current order status
        payment_status: Payment status
        payment_method: Payment method used
        subtotal: Sum of all item prices
        tax: Tax amount
        shipping_cost: Shipping cost
        total: Final total (subtotal + tax + shipping)
        shipping_address_id: Foreign key to shipping address
        billing_address_id: Foreign key to billing address
        tracking_number: Shipping tracking number
        notes: Internal notes
        metadata: Additional data (Stripe payment intent, etc.)
    """

    __tablename__ = "orders"

    # Customer
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    # Order identification
    order_number: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        unique=True,
        index=True,
    )

    # Status tracking
    status: Mapped[OrderStatus] = mapped_column(
        Enum(OrderStatus, native_enum=True),
        default=OrderStatus.PENDING,
        nullable=False,
        index=True,
    )

    payment_status: Mapped[PaymentStatus] = mapped_column(
        Enum(PaymentStatus, native_enum=True),
        default=PaymentStatus.PENDING,
        nullable=False,
        index=True,
    )

    payment_method: Mapped[PaymentMethod] = mapped_column(
        Enum(PaymentMethod, native_enum=True),
        nullable=False,
    )

    # Financial details
    subtotal: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
    )

    tax: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        default=Decimal("0.00"),
    )

    shipping_cost: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        default=Decimal("0.00"),
    )

    discount: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        default=Decimal("0.00"),
    )

    total: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
    )

    # Addresses
    shipping_address_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("addresses.id", ondelete="RESTRICT"),
        nullable=False,
    )

    billing_address_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("addresses.id", ondelete="RESTRICT"),
        nullable=True,
    )

    # Shipping
    tracking_number: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    # Additional info
    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    metadata: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    # Relationships
    user: Mapped["User"] = relationship(
        "User",
        back_populates="orders",
        lazy="joined",
    )

    items: Mapped[list["OrderItem"]] = relationship(
        "OrderItem",
        back_populates="order",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    shipping_address: Mapped["Address"] = relationship(
        "Address",
        foreign_keys=[shipping_address_id],
        lazy="joined",
    )

    billing_address: Mapped["Address | None"] = relationship(
        "Address",
        foreign_keys=[billing_address_id],
        lazy="joined",
    )

    status_history: Mapped[list["OrderStatusHistory"]] = relationship(
        "OrderStatusHistory",
        back_populates="order",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="OrderStatusHistory.created_at",
    )

    payments: Mapped[list["Payment"]] = relationship(
        "Payment",
        back_populates="order",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    __table_args__ = (
        CheckConstraint("subtotal >= 0", name="check_positive_subtotal"),
        CheckConstraint("tax >= 0", name="check_positive_tax"),
        CheckConstraint("shipping_cost >= 0", name="check_positive_shipping"),
        CheckConstraint("discount >= 0", name="check_positive_discount"),
        CheckConstraint("total >= 0", name="check_positive_total"),
    )

    def __repr__(self) -> str:
        """String representation."""
        return f"<Order {self.order_number} - {self.status.value}>"

    @property
    def total_items(self) -> int:
        """Calculate total number of items in order."""
        return sum(item.quantity for item in self.items)

    @property
    def can_cancel(self) -> bool:
        """Check if order can be cancelled."""
        return self.status in (OrderStatus.PENDING, OrderStatus.CONFIRMED)

    @property
    def can_refund(self) -> bool:
        """Check if order can be refunded."""
        return self.status in (
            OrderStatus.CONFIRMED,
            OrderStatus.PROCESSING,
            OrderStatus.SHIPPED,
            OrderStatus.DELIVERED,
        ) and self.payment_status == PaymentStatus.PAID

    def calculate_total(self) -> Decimal:
        """Calculate order total."""
        return self.subtotal + self.tax + self.shipping_cost - self.discount


class OrderItem(BaseModel):
    """
    Order item model.

    Stores snapshot of product details at time of order.

    Attributes:
        order_id: Order foreign key
        variant_id: Product variant foreign key
        product_name: Product name snapshot
        variant_name: Variant name snapshot
        quantity: Quantity ordered
        price_snapshot: Price at time of order
        tax: Tax for this item
    """

    __tablename__ = "order_items"

    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    variant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("product_variants.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    # Product snapshots (in case product is deleted/modified later)
    product_name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    variant_name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
    )

    price_snapshot: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
    )

    tax: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        default=Decimal("0.00"),
    )

    # Relationships
    order: Mapped["Order"] = relationship(
        "Order",
        back_populates="items",
    )

    variant: Mapped["ProductVariant"] = relationship(
        "ProductVariant",
        lazy="joined",
    )

    __table_args__ = (
        CheckConstraint("quantity > 0", name="check_positive_quantity"),
        CheckConstraint("price_snapshot >= 0", name="check_positive_price"),
        CheckConstraint("tax >= 0", name="check_positive_item_tax"),
    )

    def __repr__(self) -> str:
        """String representation."""
        return f"<OrderItem {self.product_name} x{self.quantity}>"

    @property
    def subtotal(self) -> Decimal:
        """Calculate subtotal for this item (price * quantity)."""
        return self.price_snapshot * self.quantity

    @property
    def total(self) -> Decimal:
        """Calculate total for this item (subtotal + tax)."""
        return self.subtotal + self.tax


class OrderStatusHistory(BaseModel):
    """
    Order status history for audit trail.

    Tracks all status changes with timestamps and optional notes.

    Attributes:
        order_id: Order foreign key
        status: Status at this point
        notes: Optional notes about status change
        changed_by: User who changed the status (nullable for system changes)
    """

    __tablename__ = "order_status_history"

    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    status: Mapped[OrderStatus] = mapped_column(
        Enum(OrderStatus, native_enum=True),
        nullable=False,
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    changed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Relationships
    order: Mapped["Order"] = relationship(
        "Order",
        back_populates="status_history",
    )

    def __repr__(self) -> str:
        """String representation."""
        return f"<OrderStatusHistory {self.status.value} at {self.created_at}>"



