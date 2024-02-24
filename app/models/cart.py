"""Shopping cart models."""

import enum
import uuid
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Enum, ForeignKey, Integer, Numeric, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel

if TYPE_CHECKING:
    from app.models.product import ProductVariant
    from app.models.user import User


class CartStatus(str, enum.Enum):
    """Cart status enumeration."""

    ACTIVE = "active"
    MERGED = "merged"  # Guest cart merged into user cart
    ABANDONED = "abandoned"
    CONVERTED = "converted"  # Converted to order


class Cart(BaseModel):
    """
    Shopping cart model.

    Supports both authenticated users and guest sessions.

    Attributes:
        user_id: User ID (null for guest carts)
        session_id: Session ID for guest carts
        status: Cart status
        items: Cart items
        user: Related user
    """

    __tablename__ = "carts"

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    session_id: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        index=True,
    )

    status: Mapped[CartStatus] = mapped_column(
        Enum(CartStatus, native_enum=True),
        default=CartStatus.ACTIVE,
        nullable=False,
        index=True,
    )

    # Relationships
    user: Mapped["User | None"] = relationship(
        "User",
        back_populates="carts",
        lazy="joined",
    )

    items: Mapped[list["CartItem"]] = relationship(
        "CartItem",
        back_populates="cart",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        """String representation."""
        identifier = f"user={self.user_id}" if self.user_id else f"session={self.session_id}"
        return f"<Cart {identifier}>"

    @property
    def total_items(self) -> int:
        """Calculate total number of items in cart."""
        return sum(item.quantity for item in self.items)

    @property
    def subtotal(self) -> Decimal:
        """Calculate cart subtotal (sum of all item totals)."""
        return sum(
            (item.price_snapshot * item.quantity for item in self.items),
            start=Decimal("0.00"),
        )

    def get_item_by_variant(self, variant_id: uuid.UUID) -> "CartItem | None":
        """
        Get cart item by variant ID.

        Args:
            variant_id: Product variant ID

        Returns:
            CartItem if found, None otherwise
        """
        return next((item for item in self.items if item.variant_id == variant_id), None)


class CartItem(BaseModel):
    """
    Cart item model.

    Stores snapshot of price at time of adding to cart.

    Attributes:
        cart_id: Cart foreign key
        variant_id: Product variant foreign key
        quantity: Quantity in cart
        price_snapshot: Price at time of adding (protects against price changes)
        cart: Related cart
        variant: Related product variant
    """

    __tablename__ = "cart_items"

    cart_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("carts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    variant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("product_variants.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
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

    # Relationships
    cart: Mapped["Cart"] = relationship(
        "Cart",
        back_populates="items",
    )

    variant: Mapped["ProductVariant"] = relationship(
        "ProductVariant",
        lazy="joined",
    )

    __table_args__ = (
        CheckConstraint("quantity > 0", name="check_positive_quantity"),
        CheckConstraint("price_snapshot >= 0", name="check_positive_price"),
    )

    def __repr__(self) -> str:
        """String representation."""
        return f"<CartItem variant={self.variant_id} qty={self.quantity}>"

    @property
    def total(self) -> Decimal:
        """Calculate total for this item (price * quantity)."""
        return self.price_snapshot * self.quantity

    @property
    def has_price_changed(self) -> bool:
        """Check if current variant price differs from snapshot."""
        if not self.variant:
            return False
        current_price = self.variant.get_effective_price()
        return current_price != self.price_snapshot

    @property
    def current_price(self) -> Decimal | None:
        """Get current price from variant."""
        if not self.variant:
            return None
        return self.variant.get_effective_price()



