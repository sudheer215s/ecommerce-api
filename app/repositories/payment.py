"""Payment repository for database operations."""

import uuid
from typing import Optional

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.models.payment import (
    Payment,
    PaymentEvent,
    PaymentEventStatus,
    PaymentProvider,
)
from app.repositories.base import BaseRepository


class PaymentRepository(BaseRepository[Payment]):
    """Repository for Payment model."""

    def __init__(self, session: AsyncSession):
        """Initialize repository."""
        super().__init__(Payment, session)

    async def get_by_provider_payment_id(
        self,
        provider_payment_id: str,
    ) -> Optional[Payment]:
        """
        Get payment by provider payment ID.

        Args:
            provider_payment_id: Provider payment ID (e.g., Stripe payment_intent_id)

        Returns:
            Payment or None
        """
        query = (
            select(Payment)
            .where(
                and_(
                    Payment.provider_payment_id == provider_payment_id,
                    Payment.is_deleted.is_(False),
                )
            )
            .options(joinedload(Payment.order))
        )

        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_order_id(
        self,
        order_id: uuid.UUID,
    ) -> list[Payment]:
        """
        Get all payments for an order.

        Args:
            order_id: Order ID

        Returns:
            List of payments
        """
        query = (
            select(Payment)
            .where(and_(Payment.order_id == order_id, Payment.is_deleted.is_(False)))
            .options(joinedload(Payment.order))
        )

        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def create_payment(
        self,
        order_id: uuid.UUID,
        provider: PaymentProvider,
        provider_payment_id: str,
        amount: float,
        currency: str,
        status: str,
        metadata: Optional[dict] = None,
        provider_response: Optional[dict] = None,
    ) -> Payment:
        """
        Create a new payment record.

        Args:
            order_id: Order ID
            provider: Payment provider
            provider_payment_id: Provider payment ID
            amount: Payment amount
            currency: Currency code
            status: Payment status
            metadata: Additional metadata
            provider_response: Full provider response

        Returns:
            Created payment
        """
        payment = Payment(
            order_id=order_id,
            provider=provider,
            provider_payment_id=provider_payment_id,
            amount=amount,
            currency=currency,
            status=status,
            metadata=metadata,
            provider_response=provider_response,
        )

        self.session.add(payment)
        await self.session.flush()
        await self.session.refresh(payment)

        return payment


class PaymentEventRepository(BaseRepository[PaymentEvent]):
    """Repository for PaymentEvent model."""

    def __init__(self, session: AsyncSession):
        """Initialize repository."""
        super().__init__(PaymentEvent, session)

    async def get_by_provider_event_id(
        self,
        provider_event_id: str,
    ) -> Optional[PaymentEvent]:
        """
        Get payment event by provider event ID (for idempotency).

        Args:
            provider_event_id: Provider event ID (e.g., Stripe event ID)

        Returns:
            PaymentEvent or None
        """
        query = select(PaymentEvent).where(
            and_(
                PaymentEvent.provider_event_id == provider_event_id,
                PaymentEvent.is_deleted.is_(False),
            )
        )

        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def create_event(
        self,
        provider: PaymentProvider,
        provider_event_id: str,
        event_type: str,
        payload: dict,
        payment_id: Optional[uuid.UUID] = None,
    ) -> PaymentEvent:
        """
        Create a new payment event record.

        Args:
            provider: Payment provider
            provider_event_id: Provider event ID
            event_type: Event type
            payload: Event payload
            payment_id: Associated payment ID (optional)

        Returns:
            Created payment event
        """
        event = PaymentEvent(
            payment_id=payment_id,
            provider=provider,
            provider_event_id=provider_event_id,
            event_type=event_type,
            payload=payload,
            status=PaymentEventStatus.PENDING,
        )

        self.session.add(event)
        await self.session.flush()
        await self.session.refresh(event)

        return event

    async def mark_as_processed(
        self,
        event_id: uuid.UUID,
    ) -> bool:
        """
        Mark event as successfully processed.

        Args:
            event_id: Event ID

        Returns:
            True if successful
        """
        event = await self.get(event_id)
        if not event:
            return False

        event.status = PaymentEventStatus.COMPLETED
        await self.session.flush()
        return True

    async def mark_as_failed(
        self,
        event_id: uuid.UUID,
        error_message: str,
    ) -> bool:
        """
        Mark event as failed.

        Args:
            event_id: Event ID
            error_message: Error message

        Returns:
            True if successful
        """
        event = await self.get(event_id)
        if not event:
            return False

        event.status = PaymentEventStatus.FAILED
        event.error_message = error_message
        event.retry_count += 1
        await self.session.flush()
        return True

    async def mark_as_duplicate(
        self,
        event_id: uuid.UUID,
    ) -> bool:
        """
        Mark event as duplicate (already processed).

        Args:
            event_id: Event ID

        Returns:
            True if successful
        """
        event = await self.get(event_id)
        if not event:
            return False

        event.status = PaymentEventStatus.DUPLICATE
        await self.session.flush()
        return True
