"""Payment Pydantic schemas."""

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.models.payment import PaymentEventStatus, PaymentEventType, PaymentProvider


# ==================== Payment Schemas ====================


class PaymentBase(BaseModel):
    """Base payment schema."""

    order_id: uuid.UUID
    provider: PaymentProvider
    provider_payment_id: str
    amount: Decimal
    currency: str = "usd"
    status: str


class PaymentResponse(PaymentBase):
    """Schema for payment response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    metadata: dict | None
    created_at: datetime
    updated_at: datetime


# ==================== Payment Event Schemas ====================


class PaymentEventBase(BaseModel):
    """Base payment event schema."""

    provider: PaymentProvider
    provider_event_id: str
    event_type: PaymentEventType
    status: PaymentEventStatus
    payload: dict


class PaymentEventResponse(PaymentEventBase):
    """Schema for payment event response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    payment_id: uuid.UUID | None
    error_message: str | None
    retry_count: int
    created_at: datetime


class PaymentEventCreate(BaseModel):
    """Schema for creating a payment event."""

    provider: PaymentProvider
    provider_event_id: str
    event_type: PaymentEventType
    payload: dict


# ==================== Webhook Schemas ====================


class StripeWebhookEvent(BaseModel):
    """Schema for Stripe webhook event."""

    id: str
    type: str
    data: dict
    livemode: bool
    created: int


class WebhookProcessingResult(BaseModel):
    """Result of webhook processing."""

    success: bool
    message: str
    event_id: str
    payment_id: uuid.UUID | None = None
    order_id: uuid.UUID | None = None

