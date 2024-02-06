"""Cart repository for database operations."""

import uuid
from typing import Optional

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.models.cart import Cart, CartItem, CartStatus
from app.repositories.base import BaseRepository


class CartRepository(BaseRepository[Cart]):
    """Repository for Cart model."""

    def __init__(self, session: AsyncSession):
        """Initialize repository."""
        super().__init__(Cart, session)

    async def get_by_user(
        self,
        user_id: uuid.UUID,
        status: CartStatus = CartStatus.ACTIVE,
        load_items: bool = True,
    ) -> Optional[Cart]:
        """
        Get active cart for a user.

        Args:
            user_id: User ID
            status: Cart status (default: active)
            load_items: Whether to load cart items

        Returns:
            Cart or None
        """
        query = select(Cart).where(
            and_(
                Cart.user_id == user_id,
                Cart.status == status,
                Cart.is_deleted.is_(False),
            )
        )

        if load_items:
            query = query.options(
                selectinload(Cart.items).joinedload(CartItem.variant)
            )

        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_session(
        self,
        session_id: str,
        status: CartStatus = CartStatus.ACTIVE,
        load_items: bool = True,
    ) -> Optional[Cart]:
        """
        Get active cart for a session (guest user).

        Args:
            session_id: Session ID
            status: Cart status (default: active)
            load_items: Whether to load cart items

        Returns:
            Cart or None
        """
        query = select(Cart).where(
            and_(
                Cart.session_id == session_id,
                Cart.status == status,
                Cart.is_deleted.is_(False),
            )
        )

        if load_items:
            query = query.options(
                selectinload(Cart.items).joinedload(CartItem.variant)
            )

        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def get_or_create_for_user(
        self,
        user_id: uuid.UUID,
    ) -> Cart:
        """
        Get or create active cart for user.

        Args:
            user_id: User ID

        Returns:
            Cart
        """
        cart = await self.get_by_user(user_id)

        if not cart:
            cart = Cart(
                user_id=user_id,
                status=CartStatus.ACTIVE,
            )
            self.session.add(cart)
            await self.session.flush()
            await self.session.refresh(cart)

        return cart

    async def get_or_create_for_session(
        self,
        session_id: str,
    ) -> Cart:
        """
        Get or create active cart for session.

        Args:
            session_id: Session ID

        Returns:
            Cart
        """
        cart = await self.get_by_session(session_id)

        if not cart:
            cart = Cart(
                session_id=session_id,
                status=CartStatus.ACTIVE,
            )
            self.session.add(cart)
            await self.session.flush()
            await self.session.refresh(cart)

        return cart

    async def get_with_items(self, cart_id: uuid.UUID) -> Optional[Cart]:
        """
        Get cart with all items eagerly loaded.

        Args:
            cart_id: Cart ID

        Returns:
            Cart or None
        """
        query = (
            select(Cart)
            .where(and_(Cart.id == cart_id, Cart.is_deleted.is_(False)))
            .options(
                selectinload(Cart.items).joinedload(CartItem.variant)
            )
        )

        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def mark_as_converted(self, cart_id: uuid.UUID) -> bool:
        """
        Mark cart as converted to order.

        Args:
            cart_id: Cart ID

        Returns:
            True if successful
        """
        cart = await self.get(cart_id)
        if not cart:
            return False

        cart.status = CartStatus.CONVERTED
        await self.session.flush()
        return True

    async def mark_as_merged(self, cart_id: uuid.UUID) -> bool:
        """
        Mark cart as merged (guest cart merged into user cart).

        Args:
            cart_id: Cart ID

        Returns:
            True if successful
        """
        cart = await self.get(cart_id)
        if not cart:
            return False

        cart.status = CartStatus.MERGED
        await self.session.flush()
        return True


class CartItemRepository(BaseRepository[CartItem]):
    """Repository for CartItem model."""

    def __init__(self, session: AsyncSession):
        """Initialize repository."""
        super().__init__(CartItem, session)

    async def get_by_cart_and_variant(
        self,
        cart_id: uuid.UUID,
        variant_id: uuid.UUID,
    ) -> Optional[CartItem]:
        """
        Get cart item by cart and variant.

        Args:
            cart_id: Cart ID
            variant_id: Product variant ID

        Returns:
            CartItem or None
        """
        query = select(CartItem).where(
            and_(
                CartItem.cart_id == cart_id,
                CartItem.variant_id == variant_id,
                CartItem.is_deleted.is_(False),
            )
        )

        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def get_cart_items(
        self,
        cart_id: uuid.UUID,
        load_variant: bool = True,
    ) -> list[CartItem]:
        """
        Get all items for a cart.

        Args:
            cart_id: Cart ID
            load_variant: Whether to load variant data

        Returns:
            List of cart items
        """
        query = select(CartItem).where(
            and_(
                CartItem.cart_id == cart_id,
                CartItem.is_deleted.is_(False),
            )
        )

        if load_variant:
            query = query.options(joinedload(CartItem.variant))

        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def delete_by_cart(self, cart_id: uuid.UUID) -> int:
        """
        Delete all items in a cart (soft delete).

        Args:
            cart_id: Cart ID

        Returns:
            Number of items deleted
        """
        items = await self.get_cart_items(cart_id, load_variant=False)

        count = 0
        for item in items:
            item.is_deleted = True
            count += 1

        await self.session.flush()
        return count

