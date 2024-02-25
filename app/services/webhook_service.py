"""Webhook handler service for processing payment provider webhooks."""

import uuid
from decimal import Decimal
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.order import OrderStatus, PaymentStatus
from app.models.payment import PaymentEventStatus, PaymentEventType, PaymentProvider
from app.repositories.order import OrderRepository
from app.repositories.payment import PaymentEventRepository, PaymentRepository


class WebhookService:
    """Service for handling payment webhook events with idempotency."""

    def __init__(self, session: AsyncSession):
        """Initialize webhook service."""
        self.session = session
        self.payment_repo = PaymentRepository(session)
        self.payment_event_repo = PaymentEventRepository(session)
        self.order_repo = OrderRepository(session)

    async def process_stripe_webhook(
        self,
        event_id: str,
        event_type: str,
        event_data: dict,
    ) -> dict:
        """
        Process Stripe webhook event with idempotency.

        Args:
            event_id: Stripe event ID
            event_type: Event type (e.g., payment_intent.succeeded)
            event_data: Event data payload

        Returns:
            Processing result dict
        """
        # Check if event already processed (idempotency)
        existing_event = await self.payment_event_repo.get_by_provider_event_id(event_id)

        if existing_event:
            # Event already processed
            if existing_event.status == PaymentEventStatus.COMPLETED:
                return {
                    "success": True,
                    "message": "Event already processed",
                    "event_id": event_id,
                    "payment_id": existing_event.payment_id,
                }

            # Event exists but failed - retry
            if existing_event.retry_count >= 3:
                return {
                    "success": False,
                    "message": "Max retries exceeded",
                    "event_id": event_id,
                }

        # Create event record
        try:
            # Map Stripe event type to our enum
            mapped_event_type = self._map_stripe_event_type(event_type)

            event_record = await self.payment_event_repo.create_event(
                provider=PaymentProvider.STRIPE,
                provider_event_id=event_id,
                event_type=mapped_event_type,
                payload=event_data,
            )

            # Process based on event type
            if event_type == "payment_intent.succeeded":
                result = await self._handle_payment_succeeded(event_data, event_record.id)
            elif event_type == "payment_intent.failed":
                result = await self._handle_payment_failed(event_data, event_record.id)
            elif event_type == "charge.refunded":
                result = await self._handle_charge_refunded(event_data, event_record.id)
            else:
                # Unsupported event type - mark as completed but no action
                await self.payment_event_repo.mark_as_processed(event_record.id)
                result = {
                    "success": True,
                    "message": f"Event type {event_type} received but not processed",
                    "event_id": event_id,
                }

            await self.session.commit()
            return result

        except Exception as e:
            await self.session.rollback()

            if existing_event:
                await self.payment_event_repo.mark_as_failed(
                    existing_event.id,
                    str(e),
                )
                await self.session.commit()

            return {
                "success": False,
                "message": f"Error processing webhook: {str(e)}",
                "event_id": event_id,
            }

    async def _handle_payment_succeeded(
        self,
        event_data: dict,
        event_id: uuid.UUID,
    ) -> dict:
        """
        Handle payment_intent.succeeded event.

        Updates order status and creates payment record.

        Args:
            event_data: Event data
            event_id: Payment event ID

        Returns:
            Processing result
        """
        payment_intent = event_data["object"]
        payment_intent_id = payment_intent["id"]
        amount = Decimal(payment_intent["amount"]) / 100
        currency = payment_intent["currency"]
        metadata = payment_intent.get("metadata", {})

        # Get order ID from metadata
        order_id_str = metadata.get("order_id")
        if not order_id_str:
            raise ValueError("No order_id in payment intent metadata")

        order_id = uuid.UUID(order_id_str)

        # Get order
        order = await self.order_repo.get(order_id)
        if not order:
            raise ValueError(f"Order {order_id} not found")

        # Create or update payment record
        payment = await self.payment_repo.get_by_provider_payment_id(payment_intent_id)

        if not payment:
            payment = await self.payment_repo.create_payment(
                order_id=order_id,
                provider=PaymentProvider.STRIPE,
                provider_payment_id=payment_intent_id,
                amount=amount,
                currency=currency,
                status="succeeded",
                metadata=metadata,
                provider_response=payment_intent,
            )
        else:
            payment.status = "succeeded"
            payment.provider_response = payment_intent

        # Update order status
        order.payment_status = PaymentStatus.PAID
        order.status = OrderStatus.CONFIRMED

        # Create status history
        await self.order_repo.update_status(
            order_id=order_id,
            new_status=OrderStatus.CONFIRMED,
            notes="Payment confirmed via webhook",
        )

        # Mark event as processed
        await self.payment_event_repo.mark_as_processed(event_id)

        return {
            "success": True,
            "message": "Payment succeeded",
            "event_id": str(event_id),
            "payment_id": payment.id,
            "order_id": order_id,
        }

    async def _handle_payment_failed(
        self,
        event_data: dict,
        event_id: uuid.UUID,
    ) -> dict:
        """
        Handle payment_intent.failed event.

        Marks order as failed and releases inventory.

        Args:
            event_data: Event data
            event_id: Payment event ID

        Returns:
            Processing result
        """
        payment_intent = event_data["object"]
        payment_intent_id = payment_intent["id"]
        metadata = payment_intent.get("metadata", {})

        # Get order ID from metadata
        order_id_str = metadata.get("order_id")
        if not order_id_str:
            raise ValueError("No order_id in payment intent metadata")

        order_id = uuid.UUID(order_id_str)

        # Get order
        order = await self.order_repo.get(order_id)
        if not order:
            raise ValueError(f"Order {order_id} not found")

        # Update payment record
        payment = await self.payment_repo.get_by_provider_payment_id(payment_intent_id)
        if payment:
            payment.status = "failed"

        # Update order status
        order.payment_status = PaymentStatus.FAILED
        order.status = OrderStatus.FAILED

        # Create status history
        await self.order_repo.update_status(
            order_id=order_id,
            new_status=OrderStatus.FAILED,
            notes="Payment failed via webhook",
        )

        # Mark event as processed
        await self.payment_event_repo.mark_as_processed(event_id)

        return {
            "success": True,
            "message": "Payment failed event processed",
            "event_id": str(event_id),
            "order_id": order_id,
        }

    async def _handle_charge_refunded(
        self,
        event_data: dict,
        event_id: uuid.UUID,
    ) -> dict:
        """
        Handle charge.refunded event.

        Updates order to refunded status.

        Args:
            event_data: Event data
            event_id: Payment event ID

        Returns:
            Processing result
        """
        charge = event_data["object"]
        payment_intent_id = charge.get("payment_intent")

        if not payment_intent_id:
            raise ValueError("No payment_intent in charge data")

        # Get payment record
        payment = await self.payment_repo.get_by_provider_payment_id(payment_intent_id)
        if not payment:
            raise ValueError(f"Payment {payment_intent_id} not found")

        # Update payment status
        refund_amount = Decimal(charge.get("amount_refunded", 0)) / 100
        total_amount = Decimal(charge.get("amount", 0)) / 100

        if refund_amount == total_amount:
            payment.status = "refunded"
        else:
            payment.status = "partially_refunded"

        # Update order
        order = await self.order_repo.get(payment.order_id)
        if order:
            order.payment_status = (
                PaymentStatus.REFUNDED
                if refund_amount == total_amount
                else PaymentStatus.PARTIALLY_REFUNDED
            )
            order.status = OrderStatus.REFUNDED

            await self.order_repo.update_status(
                order_id=order.id,
                new_status=OrderStatus.REFUNDED,
                notes=f"Refund processed: {refund_amount} {payment.currency}",
            )

        # Mark event as processed
        await self.payment_event_repo.mark_as_processed(event_id)

        return {
            "success": True,
            "message": "Refund event processed",
            "event_id": str(event_id),
            "payment_id": payment.id,
            "order_id": payment.order_id,
        }

    def _map_stripe_event_type(self, stripe_event_type: str) -> PaymentEventType:
        """
        Map Stripe event type to our enum.

        Args:
            stripe_event_type: Stripe event type string

        Returns:
            PaymentEventType enum value
        """
        mapping = {
            "payment_intent.created": PaymentEventType.PAYMENT_INTENT_CREATED,
            "payment_intent.succeeded": PaymentEventType.PAYMENT_INTENT_SUCCEEDED,
            "payment_intent.payment_failed": PaymentEventType.PAYMENT_INTENT_FAILED,
            "payment_intent.canceled": PaymentEventType.PAYMENT_INTENT_CANCELED,
            "charge.succeeded": PaymentEventType.CHARGE_SUCCEEDED,
            "charge.failed": PaymentEventType.CHARGE_FAILED,
            "charge.refunded": PaymentEventType.CHARGE_REFUNDED,
            "charge.dispute.created": PaymentEventType.CHARGE_DISPUTED,
            "refund.created": PaymentEventType.REFUND_CREATED,
            "refund.updated": PaymentEventType.REFUND_UPDATED,
            "refund.failed": PaymentEventType.REFUND_FAILED,
        }

        return mapping.get(
            stripe_event_type,
            PaymentEventType.PAYMENT_INTENT_CREATED,  # Default fallback
        )
