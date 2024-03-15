"""Product catalog models - Category, Product, ProductVariant, ProductImage, Inventory."""

import enum
import uuid
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel

if TYPE_CHECKING:
    pass


class ProductStatus(str, enum.Enum):
    """Product status enumeration."""

    DRAFT = "draft"
    ACTIVE = "active"
    INACTIVE = "inactive"
    DISCONTINUED = "discontinued"


class Category(BaseModel):
    """
    Hierarchical category model.

    Supports nested categories (parent-child relationships).

    Attributes:
        name: Category name
        slug: URL-friendly slug
        description: Category description
        parent_id: Parent category ID (for hierarchical structure)
        level: Category level in hierarchy (0 = root)
        is_active: Whether category is active
        parent: Parent category
        children: Child categories
        products: Products in this category
    """

    __tablename__ = "categories"

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )

    slug: Mapped[str] = mapped_column(
        String(150),
        unique=True,
        nullable=False,
        index=True,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("categories.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    level: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
        index=True,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
        index=True,
    )

    # Relationships
    parent: Mapped["Category | None"] = relationship(
        "Category",
        remote_side="Category.id",
        back_populates="children",
    )

    children: Mapped[list["Category"]] = relationship(
        "Category",
        back_populates="parent",
        cascade="all, delete-orphan",
    )

    products: Mapped[list["Product"]] = relationship(
        "Product",
        back_populates="category",
    )

    def __repr__(self) -> str:
        """String representation."""
        return f"<Category {self.name}>"


class Product(BaseModel):
    """
    Product model.

    Attributes:
        name: Product name
        slug: URL-friendly slug
        description: Product description
        base_price: Base price (before variant pricing)
        brand: Brand name
        category_id: Category foreign key
        status: Product status
        sku: Stock keeping unit (unique identifier)
        is_featured: Whether product is featured
        view_count: Number of views
        average_rating: Average rating (calculated)
        category: Related category
        variants: Product variants
        images: Product images
    """

    __tablename__ = "products"

    name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        index=True,
    )

    slug: Mapped[str] = mapped_column(
        String(250),
        unique=True,
        nullable=False,
        index=True,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    base_price: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        index=True,
    )

    brand: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
        index=True,
    )

    category_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("categories.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    status: Mapped[ProductStatus] = mapped_column(
        Enum(ProductStatus, native_enum=True),
        default=ProductStatus.DRAFT,
        nullable=False,
        index=True,
    )

    sku: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False,
        index=True,
    )

    is_featured: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
        index=True,
    )

    view_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    average_rating: Mapped[Decimal | None] = mapped_column(
        Numeric(3, 2),
        nullable=True,
        index=True,
    )

    # Additional metadata stored as JSON
    metadata: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    # Relationships
    category: Mapped["Category"] = relationship(
        "Category",
        back_populates="products",
        lazy="joined",
    )

    variants: Mapped[list["ProductVariant"]] = relationship(
        "ProductVariant",
        back_populates="product",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    images: Mapped[list["ProductImage"]] = relationship(
        "ProductImage",
        back_populates="product",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="ProductImage.display_order",
    )

    __table_args__ = (
        CheckConstraint("base_price >= 0", name="check_positive_base_price"),
        CheckConstraint(
            "average_rating IS NULL OR (average_rating >= 0 AND average_rating <= 5)",
            name="check_rating_range",
        ),
        Index("ix_products_name_trgm", "name", postgresql_using="gin"),  # Full-text search
    )

    def __repr__(self) -> str:
        """String representation."""
        return f"<Product {self.name}>"


class ProductVariant(BaseModel):
    """
    Product variant model (e.g., different sizes/colors).

    Attributes:
        product_id: Product foreign key
        sku: Unique SKU for this variant
        name: Variant name (e.g., "Large - Blue")
        price: Variant-specific price (overrides base_price if set)
        attributes: Variant attributes (e.g., {"size": "L", "color": "blue"})
        is_available: Whether variant is available for purchase
        product: Related product
        inventory: Inventory record
    """

    __tablename__ = "product_variants"

    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    sku: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False,
        index=True,
    )

    name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    price: Mapped[Decimal | None] = mapped_column(
        Numeric(10, 2),
        nullable=True,
    )

    # Attributes stored as JSON (e.g., {"size": "L", "color": "blue"})
    attributes: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
    )

    is_available: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
        index=True,
    )

    # Relationships
    product: Mapped["Product"] = relationship(
        "Product",
        back_populates="variants",
    )

    inventory: Mapped["Inventory"] = relationship(
        "Inventory",
        back_populates="variant",
        uselist=False,
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        CheckConstraint("price IS NULL OR price >= 0", name="check_positive_variant_price"),
    )

    def __repr__(self) -> str:
        """String representation."""
        return f"<ProductVariant {self.sku}>"

    def get_effective_price(self) -> Decimal:
        """Get effective price (variant price or product base price)."""
        return self.price if self.price is not None else self.product.base_price


class ProductImage(BaseModel):
    """
    Product image model.

    Attributes:
        product_id: Product foreign key
        url: Image URL (S3/Cloudinary)
        alt_text: Image alt text
        display_order: Display order
        is_primary: Whether this is the primary image
        product: Related product
    """

    __tablename__ = "product_images"

    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    url: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )

    alt_text: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    display_order: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    is_primary: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
        index=True,
    )

    # Relationships
    product: Mapped["Product"] = relationship(
        "Product",
        back_populates="images",
    )

    __table_args__ = (
        Index(
            "ix_product_images_product_primary",
            "product_id",
            "is_primary",
            unique=True,
            postgresql_where="is_primary = true",
        ),
    )

    def __repr__(self) -> str:
        """String representation."""
        return f"<ProductImage {self.url}>"


class Inventory(BaseModel):
    """
    Inventory tracking model.

    Attributes:
        variant_id: Product variant foreign key
        quantity: Available quantity
        reserved_quantity: Quantity reserved in pending orders
        reorder_level: Level at which to reorder
        reorder_quantity: Quantity to reorder
        warehouse_location: Physical location in warehouse
        variant: Related variant
    """

    __tablename__ = "inventory"

    variant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("product_variants.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )

    quantity: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
        index=True,
    )

    reserved_quantity: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    reorder_level: Mapped[int] = mapped_column(
        Integer,
        default=10,
        nullable=False,
    )

    reorder_quantity: Mapped[int] = mapped_column(
        Integer,
        default=50,
        nullable=False,
    )

    warehouse_location: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    # Relationships
    variant: Mapped["ProductVariant"] = relationship(
        "ProductVariant",
        back_populates="inventory",
    )

    __table_args__ = (
        CheckConstraint("quantity >= 0", name="check_positive_quantity"),
        CheckConstraint("reserved_quantity >= 0", name="check_positive_reserved"),
        CheckConstraint("reorder_level >= 0", name="check_positive_reorder_level"),
        CheckConstraint("reorder_quantity > 0", name="check_positive_reorder_quantity"),
    )

    def __repr__(self) -> str:
        """String representation."""
        return f"<Inventory {self.variant.sku}: {self.quantity}>"

    @property
    def available_quantity(self) -> int:
        """Calculate available quantity (total - reserved)."""
        return max(0, self.quantity - self.reserved_quantity)

    @property
    def needs_reorder(self) -> bool:
        """Check if inventory needs reordering."""
        return self.available_quantity <= self.reorder_level

    def reserve(self, quantity: int) -> bool:
        """
        Reserve inventory for an order.

        Args:
            quantity: Quantity to reserve

        Returns:
            True if successful, False if insufficient quantity
        """
        if self.available_quantity >= quantity:
            self.reserved_quantity += quantity
            return True
        return False

    def release(self, quantity: int) -> None:
        """
        Release reserved inventory.

        Args:
            quantity: Quantity to release
        """
        self.reserved_quantity = max(0, self.reserved_quantity - quantity)

    def fulfill(self, quantity: int) -> bool:
        """
        Fulfill an order (reduce inventory and reserved).

        Args:
            quantity: Quantity to fulfill

        Returns:
            True if successful, False if insufficient quantity
        """
        if self.reserved_quantity >= quantity and self.quantity >= quantity:
            self.reserved_quantity -= quantity
            self.quantity -= quantity
            return True
        return False


