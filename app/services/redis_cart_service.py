"""Redis-based cart service for fast operations."""

import json
import uuid
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

import redis.asyncio as redis

from app.config import settings


class RedisCartService:
    """
    Redis service for shopping cart operations.

    Uses Redis hashes for cart storage with TTL for auto-expiry.

    Redis structure:
        cart:{user_id} or cart:session:{session_id}
        - Hash with variant_id as key
        - Value: JSON with {quantity, price_snapshot, added_at}
    """

    CART_PREFIX = "cart"
    SESSION_PREFIX = "session"
    CART_TTL_DAYS = 30  # 30 days for cart expiry

    def __init__(self):
        """Initialize Redis client."""
        self.redis_client: redis.Redis | None = None

    async def connect(self) -> None:
        """Connect to Redis."""
        if not self.redis_client:
            self.redis_client = await redis.from_url(
                settings.REDIS_URL,
                encoding="utf-8",
                decode_responses=True,
            )

    async def disconnect(self) -> None:
        """Disconnect from Redis."""
        if self.redis_client:
            await self.redis_client.close()

    def _get_cart_key(self, user_id: uuid.UUID | None, session_id: str | None) -> str:
        """
        Generate Redis key for cart.

        Args:
            user_id: User ID (for authenticated users)
            session_id: Session ID (for guest users)

        Returns:
            Redis key

        Raises:
            ValueError: If both user_id and session_id are None
        """
        if user_id:
            return f"{self.CART_PREFIX}:{str(user_id)}"
        elif session_id:
            return f"{self.CART_PREFIX}:{self.SESSION_PREFIX}:{session_id}"
        else:
            raise ValueError("Either user_id or session_id must be provided")

    async def add_item(
        self,
        user_id: uuid.UUID | None,
        session_id: str | None,
        variant_id: uuid.UUID,
        quantity: int,
        price: Decimal,
    ) -> None:
        """
        Add item to cart in Redis.

        Args:
            user_id: User ID
            session_id: Session ID
            variant_id: Product variant ID
            quantity: Quantity to add
            price: Price snapshot
        """
        if not self.redis_client:
            await self.connect()

        cart_key = self._get_cart_key(user_id, session_id)

        # Get existing item if any
        existing = await self.redis_client.hget(cart_key, str(variant_id))  # type: ignore

        if existing:
            # Update quantity
            item_data = json.loads(existing)
            item_data["quantity"] += quantity
            item_data["updated_at"] = datetime.utcnow().isoformat()
        else:
            # New item
            item_data = {
                "quantity": quantity,
                "price_snapshot": str(price),
                "added_at": datetime.utcnow().isoformat(),
            }

        # Store in Redis
        await self.redis_client.hset(  # type: ignore
            cart_key,
            str(variant_id),
            json.dumps(item_data),
        )

        # Set TTL (30 days)
        ttl_seconds = self.CART_TTL_DAYS * 24 * 60 * 60
        await self.redis_client.expire(cart_key, ttl_seconds)  # type: ignore

    async def update_item_quantity(
        self,
        user_id: uuid.UUID | None,
        session_id: str | None,
        variant_id: uuid.UUID,
        quantity: int,
    ) -> None:
        """
        Update item quantity in cart.

        Args:
            user_id: User ID
            session_id: Session ID
            variant_id: Product variant ID
            quantity: New quantity (0 = remove)
        """
        if not self.redis_client:
            await self.connect()

        cart_key = self._get_cart_key(user_id, session_id)

        if quantity == 0:
            # Remove item
            await self.remove_item(user_id, session_id, variant_id)
            return

        # Get existing item
        existing = await self.redis_client.hget(cart_key, str(variant_id))  # type: ignore

        if not existing:
            raise ValueError(f"Item {variant_id} not in cart")

        # Update quantity
        item_data = json.loads(existing)
        item_data["quantity"] = quantity
        item_data["updated_at"] = datetime.utcnow().isoformat()

        await self.redis_client.hset(  # type: ignore
            cart_key,
            str(variant_id),
            json.dumps(item_data),
        )

    async def remove_item(
        self,
        user_id: uuid.UUID | None,
        session_id: str | None,
        variant_id: uuid.UUID,
    ) -> None:
        """
        Remove item from cart.

        Args:
            user_id: User ID
            session_id: Session ID
            variant_id: Product variant ID
        """
        if not self.redis_client:
            await self.connect()

        cart_key = self._get_cart_key(user_id, session_id)
        await self.redis_client.hdel(cart_key, str(variant_id))  # type: ignore

    async def get_cart(
        self,
        user_id: uuid.UUID | None,
        session_id: str | None,
    ) -> dict[str, Any]:
        """
        Get cart from Redis.

        Args:
            user_id: User ID
            session_id: Session ID

        Returns:
            Dictionary of items {variant_id: {quantity, price_snapshot, added_at}}
        """
        if not self.redis_client:
            await self.connect()

        cart_key = self._get_cart_key(user_id, session_id)
        cart_data = await self.redis_client.hgetall(cart_key)  # type: ignore

        # Parse JSON values
        return {
            variant_id: json.loads(item_json)
            for variant_id, item_json in cart_data.items()
        }

    async def clear_cart(
        self,
        user_id: uuid.UUID | None,
        session_id: str | None,
    ) -> None:
        """
        Clear entire cart.

        Args:
            user_id: User ID
            session_id: Session ID
        """
        if not self.redis_client:
            await self.connect()

        cart_key = self._get_cart_key(user_id, session_id)
        await self.redis_client.delete(cart_key)  # type: ignore

    async def get_cart_count(
        self,
        user_id: uuid.UUID | None,
        session_id: str | None,
    ) -> int:
        """
        Get total items in cart.

        Args:
            user_id: User ID
            session_id: Session ID

        Returns:
            Number of items
        """
        if not self.redis_client:
            await self.connect()

        cart_key = self._get_cart_key(user_id, session_id)
        return await self.redis_client.hlen(cart_key)  # type: ignore

    async def merge_carts(
        self,
        from_session_id: str,
        to_user_id: uuid.UUID,
    ) -> None:
        """
        Merge guest cart into user cart (on login).

        Args:
            from_session_id: Guest session ID
            to_user_id: Target user ID
        """
        if not self.redis_client:
            await self.connect()

        guest_cart_key = self._get_cart_key(None, from_session_id)
        user_cart_key = self._get_cart_key(to_user_id, None)

        # Get guest cart
        guest_cart = await self.redis_client.hgetall(guest_cart_key)  # type: ignore

        if not guest_cart:
            return  # No guest cart to merge

        # Get user cart
        user_cart = await self.redis_client.hgetall(user_cart_key)  # type: ignore

        # Merge: for each item in guest cart
        for variant_id, item_json in guest_cart.items():
            guest_item = json.loads(item_json)

            if variant_id in user_cart:
                # Item exists in user cart - add quantities
                user_item = json.loads(user_cart[variant_id])
                user_item["quantity"] += guest_item["quantity"]
                user_item["updated_at"] = datetime.utcnow().isoformat()
                await self.redis_client.hset(  # type: ignore
                    user_cart_key,
                    variant_id,
                    json.dumps(user_item),
                )
            else:
                # New item - add to user cart
                await self.redis_client.hset(  # type: ignore
                    user_cart_key,
                    variant_id,
                    item_json,
                )

        # Delete guest cart
        await self.redis_client.delete(guest_cart_key)  # type: ignore

        # Set TTL on user cart
        ttl_seconds = self.CART_TTL_DAYS * 24 * 60 * 60
        await self.redis_client.expire(user_cart_key, ttl_seconds)  # type: ignore


# Global instance
redis_cart_service = RedisCartService()
