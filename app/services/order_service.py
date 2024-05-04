"""Order service for order processing and checkout."""

import uuid
from decimal import Decimal
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.cart import CartStatus
from app.models.order import (
    Order,
    OrderItem,
    OrderStatus,
    OrderStatusHistory,
    PaymentMethod,
    PaymentStatus,
)
from app.repositories.cart import CartRepository
from app.repositories.order import OrderItemRepository, OrderRepository
from app.repositories.product import ProductRepository
from app.services.cart_service import CartService
from app.services.inventory_service import InventoryService
from app.services.stripe_service import stripe_service


class OrderService:
    """Service for order operations and checkout flow."""

    TAX_RATE = Decimal("0.08")  # 8% tax rate
    FREE_SHIPPING_THRESHOLD = Decimal("50.00")
    STANDARD_SHIPPING_COST = Decimal("5.99")

    def __init__(self, session: AsyncSession):
        """Initialize order service."""
        self.session = session
        self.order_repo = OrderRepository(session)
        self.order_item_repo = OrderItemRepository(session)
        self.cart_repo = CartRepository(session)
        self.cart_service = CartService(session)
        self.product_repo = ProductRepository(session)
        self.inventory_service = InventoryService(session)

    async def checkout(
        self,
        user_id: uuid.UUID,
        payment_method: PaymentMethod,
        shipping_address_id: uuid.UUID,
        billing_address_id: Optional[uuid.UUID] = None,
        notes: Optional[str] = None,
        discount_code: Optional[str] = None,
    ) -> tuple[Order, Optional[str]]:
        """
        Process checkout - convert cart to order.

        This is an atomic operation with rollback on failure.

        Args:
            user_id: User ID
            payment_method: Payment method
            shipping_address_id: Shipping address ID
            billing_address_id: Billing address ID (optional)
            notes: Order notes
            discount_code: Discount code (optional)

        Returns:
            Tuple of (Order, payment_client_secret)

        Raises:
            ValueError: If cart is empty or validation fails
        """
        # Get user's cart
        cart = await self.cart_repo.get_by_user(user_id, load_items=True)
        if not cart or not cart.items:
            raise ValueError("Cart is empty")

        # Validate cart items and check inventory
        for cart_item in cart.items:
            if cart_item.is_deleted:
                continue

            # Check variant availability
            variant = await self.product_repo.get_variant(cart_item.variant_id)
            if not variant or not variant.is_available:
                raise ValueError(f"Product variant {cart_item.variant_id} is not available")

            # Check inventory
            if not variant.inventory or variant.inventory.quantity < cart_item.quantity:
                raise ValueError(
                    f"Insufficient stock for {variant.name}. "
                    f"Available: {variant.inventory.quantity if variant.inventory else 0}"
                )

        # Calculate order totals
        subtotal = sum(
            item.price_snapshot * item.quantity
            for item in cart.items
            if not item.is_deleted
        )

        # Calculate tax
        tax = subtotal * self.TAX_RATE

        # Calculate shipping
        shipping_cost = (
            Decimal("0.00")
            if subtotal >= self.FREE_SHIPPING_THRESHOLD
            else self.STANDARD_SHIPPING_COST
        )

        # Apply discount (placeholder - implement discount logic)
        discount = Decimal("0.00")
        if discount_code:
            # TODO: Implement discount code validation and calculation
            pass

        # Calculate total
        total = subtotal + tax + shipping_cost - discount

        # Generate order number
        order_number = await self.order_repo.generate_order_number()

        # Create order
        order = Order(
            user_id=user_id,
            order_number=order_number,
            status=OrderStatus.PENDING,
            payment_status=PaymentStatus.PENDING,
            payment_method=payment_method,
            subtotal=subtotal,
            tax=tax,
            shipping_cost=shipping_cost,
            discount=discount,
            total=total,
            shipping_address_id=shipping_address_id,
            billing_address_id=billing_address_id or shipping_address_id,
            notes=notes,
            metadata={},
        )

        self.session.add(order)
        await self.session.flush()

        # Create order items
        for cart_item in cart.items:
            if cart_item.is_deleted:
                continue

            variant = await self.product_repo.get_variant(cart_item.variant_id)
            if not variant:
                continue

            # Calculate item tax
            item_subtotal = cart_item.price_snapshot * cart_item.quantity
            item_tax = item_subtotal * self.TAX_RATE

            order_item = OrderItem(
                order_id=order.id,
                variant_id=cart_item.variant_id,
                product_name=variant.product.name if variant.product else "Unknown",
                variant_name=variant.name,
                quantity=cart_item.quantity,
                price_snapshot=cart_item.price_snapshot,
                tax=item_tax,
            )

            self.session.add(order_item)

            # Reserve inventory
            await self.inventory_service.reserve(
                variant_id=cart_item.variant_id,
                quantity=cart_item.quantity,
            )

        # Create initial status history
        history = OrderStatusHistory(
            order_id=order.id,
            status=OrderStatus.PENDING,
            notes="Order created",
        )
        self.session.add(history)

        # Mark cart as converted
        await self.cart_repo.mark_as_converted(cart.id)

        # Commit transaction
        await self.session.commit()

        # Reload order with relationships
        order = await self.order_repo.get_by_id_with_details(order.id)
        if not order:
            raise ValueError("Failed to create order")

        # Create Stripe payment intent if using Stripe
        payment_client_secret = None
        if payment_method == PaymentMethod.STRIPE:
            payment_result = await stripe_service.create_payment_intent(
                amount=total,
                currency="usd",
                order_id=order.id,
                customer_email=order.user.email if order.user else None,
                metadata={"order_number": order_number},
            )

            payment_client_secret = payment_result["client_secret"]

            # Update order metadata with payment intent ID
            order.metadata = {"payment_intent_id": payment_result["payment_intent_id"]}
            await self.session.commit()

        return order, payment_client_secret

    async def confirm_payment(
        self,
        order_id: uuid.UUID,
        payment_intent_id: str,
    ) -> Order:
        """
        Confirm payment and update order status.

        Args:
            order_id: Order ID
            payment_intent_id: Stripe payment intent ID

        Returns:
            Updated order

        Raises:
            ValueError: If order not found or payment failed
        """
        order = await self.order_repo.get_by_id_with_details(order_id)
        if not order:
            raise ValueError("Order not found")

        # Verify payment with Stripe
        payment_result = await stripe_service.confirm_payment_intent(payment_intent_id)

        if payment_result["status"] == "succeeded":
            # Update order status
            order.payment_status = PaymentStatus.PAID
            order.status = OrderStatus.CONFIRMED

            # Create history entry
            history = OrderStatusHistory(
                order_id=order_id,
                status=OrderStatus.CONFIRMED,
                notes="Payment confirmed",
            )
            self.session.add(history)

            # Fulfill reserved inventory
            for item in order.items:
                await self.inventory_service.fulfill(
                    variant_id=item.variant_id,
                    quantity=item.quantity,
                )

            await self.session.commit()

        else:
            # Payment failed
            order.payment_status = PaymentStatus.FAILED
            order.status = OrderStatus.FAILED

            # Release reserved inventory
            for item in order.items:
                await self.inventory_service.release(
                    variant_id=item.variant_id,
                    quantity=item.quantity,
                )

            await self.session.commit()
            raise ValueError(f"Payment failed: {payment_result['status']}")

        return order

    async def cancel_order(
        self,
        order_id: uuid.UUID,
        reason: str,
        cancelled_by: Optional[uuid.UUID] = None,
    ) -> Order:
        """
        Cancel an order.

        Args:
            order_id: Order ID
            reason: Cancellation reason
            cancelled_by: User who cancelled

        Returns:
            Updated order

        Raises:
            ValueError: If order cannot be cancelled
        """
        order = await self.order_repo.get_by_id_with_details(order_id)
        if not order:
            raise ValueError("Order not found")

        if not order.can_cancel:
            raise ValueError(f"Order in status {order.status.value} cannot be cancelled")

        # Release inventory
        for item in order.items:
            if order.status == OrderStatus.CONFIRMED:
                # Inventory was fulfilled, return it
                await self.inventory_service.adjust(
                    variant_id=item.variant_id,
                    quantity_change=item.quantity,
                    reason="Order cancelled",
                )
            else:
                # Inventory was only reserved, release it
                await self.inventory_service.release(
                    variant_id=item.variant_id,
                    quantity=item.quantity,
                )

        # Cancel payment intent if exists
        if order.metadata and "payment_intent_id" in order.metadata:
            try:
                await stripe_service.cancel_payment_intent(
                    order.metadata["payment_intent_id"]
                )
            except ValueError:
                # Payment intent may not be cancellable
                pass

        # Update order status
        await self.order_repo.update_status(
            order_id=order_id,
            new_status=OrderStatus.CANCELLED,
            notes=f"Order cancelled: {reason}",
            changed_by=cancelled_by,
        )

        await self.session.commit()

        return await self.order_repo.get_by_id_with_details(order_id) or order

    async def refund_order(
        self,
        order_id: uuid.UUID,
        reason: str,
        amount: Optional[Decimal] = None,
        refunded_by: Optional[uuid.UUID] = None,
    ) -> Order:
        """
        Refund an order.

        Args:
            order_id: Order ID
            reason: Refund reason
            amount: Amount to refund (None = full refund)
            refunded_by: User who issued refund

        Returns:
            Updated order

        Raises:
            ValueError: If order cannot be refunded
        """
        order = await self.order_repo.get_by_id_with_details(order_id)
        if not order:
            raise ValueError("Order not found")

        if not order.can_refund:
            raise ValueError(f"Order in status {order.status.value} cannot be refunded")

        # Process refund via Stripe
        if order.metadata and "payment_intent_id" in order.metadata:
            refund_result = await stripe_service.create_refund(
                payment_intent_id=order.metadata["payment_intent_id"],
                amount=amount,
                reason=reason,
            )

            # Update order
            order.payment_status = (
                PaymentStatus.PARTIALLY_REFUNDED
                if amount and amount < order.total
                else PaymentStatus.REFUNDED
            )

            order.status = OrderStatus.REFUNDED

            # Return inventory
            for item in order.items:
                await self.inventory_service.adjust(
                    variant_id=item.variant_id,
                    quantity_change=item.quantity,
                    reason="Order refunded",
                )

            # Create history entry
            history = OrderStatusHistory(
                order_id=order_id,
                status=OrderStatus.REFUNDED,
                notes=f"Refund issued: {reason}. Amount: {refund_result['amount']}",
                changed_by=refunded_by,
            )
            self.session.add(history)

            await self.session.commit()

        return await self.order_repo.get_by_id_with_details(order_id) or order

    async def update_order_status(
        self,
        order_id: uuid.UUID,
        new_status: OrderStatus,
        notes: Optional[str] = None,
        changed_by: Optional[uuid.UUID] = None,
    ) -> Order:
        """
        Update order status.

        Args:
            order_id: Order ID
            new_status: New status
            notes: Optional notes
            changed_by: User who changed status

        Returns:
            Updated order
        """
        await self.order_repo.update_status(
            order_id=order_id,
            new_status=new_status,
            notes=notes,
            changed_by=changed_by,
        )

        await self.session.commit()

        order = await self.order_repo.get_by_id_with_details(order_id)
        if not order:
            raise ValueError("Order not found")

        return order

    async def get_user_orders(
        self,
        user_id: uuid.UUID,
        page: int = 1,
        page_size: int = 20,
        status: Optional[OrderStatus] = None,
    ) -> tuple[list[Order], int]:
        """
        Get user's orders with pagination.

        Args:
            user_id: User ID
            page: Page number (1-indexed)
            page_size: Items per page
            status: Optional status filter

        Returns:
            Tuple of (orders list, total count)
        """
        skip = (page - 1) * page_size
        return await self.order_repo.get_user_orders(
            user_id=user_id,
            skip=skip,
            limit=page_size,
            status=status,
        )
