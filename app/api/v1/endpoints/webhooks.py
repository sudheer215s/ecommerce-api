"""Webhook endpoints for payment provider callbacks."""

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.payment import WebhookProcessingResult
from app.services.stripe_service import stripe_service
from app.services.webhook_service import WebhookService

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


def get_webhook_service(db: AsyncSession = Depends(get_db)) -> WebhookService:
    """Get webhook service dependency."""
    return WebhookService(db)


@router.post("/stripe", response_model=WebhookProcessingResult)
async def stripe_webhook(
    request: Request,
    stripe_signature: str = Header(..., alias="stripe-signature"),
    webhook_service: WebhookService = Depends(get_webhook_service),
) -> WebhookProcessingResult:
    """
    Stripe webhook endpoint.

    Receives and processes webhook events from Stripe with signature verification.

    Security:
    - Verifies webhook signature to ensure authenticity
    - Implements idempotency to prevent duplicate processing
    - Automatic retry logic for failed events

    Events handled:
    - payment_intent.succeeded: Payment confirmed
    - payment_intent.failed: Payment failed
    - charge.refunded: Refund processed
    """
    # Get raw body for signature verification
    body = await request.body()

    # Verify webhook signature
    try:
        event = stripe_service.verify_webhook_signature(
            payload=body,
            signature=stripe_signature,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid webhook signature: {str(e)}",
        )

    # Extract event data
    event_id = event["id"]
    event_type = event["type"]
    event_data = event["data"]

    # Process webhook
    try:
        result = await webhook_service.process_stripe_webhook(
            event_id=event_id,
            event_type=event_type,
            event_data=event_data,
        )

        return WebhookProcessingResult(
            success=result["success"],
            message=result["message"],
            event_id=result["event_id"],
            payment_id=result.get("payment_id"),
            order_id=result.get("order_id"),
        )

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error processing webhook: {str(e)}",
        )


@router.get("/health")
async def webhook_health() -> dict:
    """Health check endpoint for webhook service."""
    return {
        "status": "healthy",
        "service": "webhooks",
    }

