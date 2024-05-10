"""Payment models for tracking payment transactions and webhook events."""

import enum
import uuid
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Enum, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel

if TYPE_CHECKING:
    from app.models.order import Order


class PaymentProvider(str, enum.Enum):
    """Payment provider enumeration."""

    STRIPE = "stripe"
    PAYPAL = "paypal"
    SQUARE = "square"
    MANUAL = "manual"


class PaymentEventType(str, enum.Enum):
    """Payment event type enumeration for webhook events."""

    PAYMENT_INTENT_CREATED = "payment_intent.created"
    PAYMENT_INTENT_SUCCEEDED = "payment_intent.succeeded"
    PAYMENT_INTENT_FAILED = "payment_intent.failed"
    PAYMENT_INTENT_CANCELED = "payment_intent.canceled"
    CHARGE_SUCCEEDED = "charge.succeeded"
    CHARGE_FAILED = "charge.failed"
    CHARGE_REFUNDED = "charge.refunded"
    CHARGE_DISPUTED = "charge.disputed"
    REFUND_CREATED = "refund.created"
    REFUND_UPDATED = "refund.updated"
    REFUND_FAILED = "refund.failed"


class PaymentEventStatus(str, enum.Enum):
    """Status of webhook event processing."""

    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    DUPLICATE = "duplicate"  # Event already processed (idempotency)


class Payment(BaseModel):
    """
    Payment record for tracking payment transactions.

    Stores payment information from payment providers (Stripe, PayPal, etc.)
    for audit trail and reconciliation.

    Attributes:
        order_id: Associated order ID
        provider: Payment provider (stripe, paypal, etc.)
        provider_payment_id: Payment ID from provider (e.g., Stripe payment_intent_id)
        amount: Payment amount
        currency: Currency code
        status: Payment status
        metadata: Additional payment metadata
        provider_response: Full provider response for audit
    """

    __tablename__ = "payments"

    # Order relationship
    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Provider information
    provider: Mapped[PaymentProvider] = mapped_column(
        Enum(PaymentProvider, native_enum=True),
        nullable=False,
        index=True,
    )

    provider_payment_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        unique=True,
        index=True,
    )

    # Amount details
    amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
    )

    currency: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
        default="usd",
    )

    # Status
    status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
    )

    # Additional data
    metadata: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    provider_response: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    # Relationships
    order: Mapped["Order"] = relationship(
        "Order",
        back_populates="payments",
        lazy="joined",
    )

    events: Mapped[list["PaymentEvent"]] = relationship(
        "PaymentEvent",
        back_populates="payment",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        """String representation."""
        return f"<Payment {self.provider_payment_id} - {self.status}>"


class PaymentEvent(BaseModel):
    """
    Payment webhook event log for audit trail and idempotency.

    Records all webhook events received from payment providers
    to ensure idempotent processing and maintain audit trail.

    Attributes:
        payment_id: Associated payment ID (nullable for initial events)
        provider: Payment provider
        provider_event_id: Unique event ID from provider
        event_type: Type of event
        status: Processing status
        payload: Full webhook payload
        error_message: Error message if processing failed
        retry_count: Number of retry attempts
    """

    __tablename__ = "payment_events"

    # Payment relationship (nullable for events before payment creation)
    payment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("payments.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    # Provider information
    provider: Mapped[PaymentProvider] = mapped_column(
        Enum(PaymentProvider, native_enum=True),
        nullable=False,
        index=True,
    )

    provider_event_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        unique=True,
        index=True,
    )

    # Event details
    event_type: Mapped[PaymentEventType] = mapped_column(
        Enum(PaymentEventType, native_enum=True),
        nullable=False,
        index=True,
    )

    status: Mapped[PaymentEventStatus] = mapped_column(
        Enum(PaymentEventStatus, native_enum=True),
        nullable=False,
        default=PaymentEventStatus.PENDING,
        index=True,
    )

    # Event data
    payload: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
    )

    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    retry_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    # Relationships
    payment: Mapped["Payment | None"] = relationship(
        "Payment",
        back_populates="events",
    )

    def __repr__(self) -> str:
        """String representation."""
        return f"<PaymentEvent {self.provider_event_id} - {self.event_type.value}>"


