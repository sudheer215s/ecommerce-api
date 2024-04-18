"""Order repository for database operations."""

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.models.order import Order, OrderItem, OrderStatus, OrderStatusHistory
from app.repositories.base import BaseRepository


class OrderRepository(BaseRepository[Order]):
    """Repository for Order model."""

    def __init__(self, session: AsyncSession):
        """Initialize repository."""
        super().__init__(Order, session)

    async def get_by_order_number(self, order_number: str) -> Optional[Order]:
        """
        Get order by order number.

        Args:
            order_number: Order number

        Returns:
            Order or None
        """
        query = (
            select(Order)
            .where(and_(Order.order_number == order_number, Order.is_deleted.is_(False)))
            .options(
                selectinload(Order.items).joinedload(OrderItem.variant),
                joinedload(Order.shipping_address),
                joinedload(Order.billing_address),
                selectinload(Order.status_history),
            )
        )

        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_id_with_details(self, order_id: uuid.UUID) -> Optional[Order]:
        """
        Get order by ID with all relationships loaded.

        Args:
            order_id: Order ID

        Returns:
            Order with all details or None
        """
        query = (
            select(Order)
            .where(and_(Order.id == order_id, Order.is_deleted.is_(False)))
            .options(
                selectinload(Order.items).joinedload(OrderItem.variant),
                joinedload(Order.shipping_address),
                joinedload(Order.billing_address),
                selectinload(Order.status_history),
            )
        )

        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def get_user_orders(
        self,
        user_id: uuid.UUID,
        skip: int = 0,
        limit: int = 20,
        status: Optional[OrderStatus] = None,
    ) -> tuple[list[Order], int]:
        """
        Get all orders for a user with pagination.

        Args:
            user_id: User ID
            skip: Number of records to skip
            limit: Maximum number of records to return
            status: Optional status filter

        Returns:
            Tuple of (orders list, total count)
        """
        # Base query
        conditions = [Order.user_id == user_id, Order.is_deleted.is_(False)]

        if status:
            conditions.append(Order.status == status)

        # Count query
        count_query = select(func.count(Order.id)).where(and_(*conditions))
        total_result = await self.session.execute(count_query)
        total = total_result.scalar() or 0

        # Data query
        query = (
            select(Order)
            .where(and_(*conditions))
            .options(
                selectinload(Order.items),
                joinedload(Order.shipping_address),
            )
            .order_by(Order.created_at.desc())
            .offset(skip)
            .limit(limit)
        )

        result = await self.session.execute(query)
        orders = list(result.scalars().all())

        return orders, total

    async def get_recent_orders(
        self,
        limit: int = 10,
        status: Optional[OrderStatus] = None,
    ) -> list[Order]:
        """
        Get recent orders.

        Args:
            limit: Maximum number of orders
            status: Optional status filter

        Returns:
            List of recent orders
        """
        conditions = [Order.is_deleted.is_(False)]

        if status:
            conditions.append(Order.status == status)

        query = (
            select(Order)
            .where(and_(*conditions))
            .options(
                selectinload(Order.items),
                joinedload(Order.user),
            )
            .order_by(Order.created_at.desc())
            .limit(limit)
        )

        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def generate_order_number(self) -> str:
        """
        Generate unique order number.

        Format: ORD-YYYYMMDD-XXXXX
        Where XXXXX is a sequential number for the day.

        Returns:
            Unique order number
        """
        today = datetime.utcnow().strftime("%Y%m%d")
        prefix = f"ORD-{today}-"

        # Get count of orders created today
        query = select(func.count(Order.id)).where(
            and_(
                Order.order_number.like(f"{prefix}%"),
                Order.is_deleted.is_(False),
            )
        )

        result = await self.session.execute(query)
        count = result.scalar() or 0

        # Generate next number
        next_num = count + 1
        order_number = f"{prefix}{next_num:05d}"

        return order_number

    async def update_status(
        self,
        order_id: uuid.UUID,
        new_status: OrderStatus,
        notes: Optional[str] = None,
        changed_by: Optional[uuid.UUID] = None,
    ) -> bool:
        """
        Update order status and create history entry.

        Args:
            order_id: Order ID
            new_status: New status
            notes: Optional notes
            changed_by: User who changed status

        Returns:
            True if successful
        """
        order = await self.get(order_id)
        if not order:
            return False

        # Update status
        old_status = order.status
        order.status = new_status

        # Create history entry
        history = OrderStatusHistory(
            order_id=order_id,
            status=new_status,
            notes=notes or f"Status changed from {old_status.value} to {new_status.value}",
            changed_by=changed_by,
        )
        self.session.add(history)

        await self.session.flush()
        return True


class OrderItemRepository(BaseRepository[OrderItem]):
    """Repository for OrderItem model."""

    def __init__(self, session: AsyncSession):
        """Initialize repository."""
        super().__init__(OrderItem, session)

    async def get_by_order(
        self,
        order_id: uuid.UUID,
    ) -> list[OrderItem]:
        """
        Get all items for an order.

        Args:
            order_id: Order ID

        Returns:
            List of order items
        """
        query = (
            select(OrderItem)
            .where(and_(OrderItem.order_id == order_id, OrderItem.is_deleted.is_(False)))
            .options(joinedload(OrderItem.variant))
        )

        result = await self.session.execute(query)
        return list(result.scalars().all())


