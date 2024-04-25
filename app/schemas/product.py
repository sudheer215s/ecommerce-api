"""Product catalog Pydantic schemas."""

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.product import ProductStatus


# ==================== Category Schemas ====================


class CategoryBase(BaseModel):
    """Base category schema."""

    name: str = Field(..., min_length=1, max_length=100)
    slug: str = Field(..., min_length=1, max_length=150)
    description: str | None = None
    is_active: bool = True


class CategoryCreate(CategoryBase):
    """Schema for creating a category."""

    parent_id: uuid.UUID | None = None


class CategoryUpdate(BaseModel):
    """Schema for updating a category."""

    name: str | None = Field(None, min_length=1, max_length=100)
    slug: str | None = Field(None, min_length=1, max_length=150)
    description: str | None = None
    is_active: bool | None = None
    parent_id: uuid.UUID | None = None


class CategoryResponse(CategoryBase):
    """Schema for category response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    parent_id: uuid.UUID | None
    level: int
    created_at: datetime
    updated_at: datetime


class CategoryTree(CategoryResponse):
    """Schema for hierarchical category tree."""

    children: list["CategoryTree"] = []
    product_count: int = 0


# ==================== Product Image Schemas ====================


class ProductImageBase(BaseModel):
    """Base product image schema."""

    url: str = Field(..., max_length=500)
    alt_text: str | None = Field(None, max_length=255)
    display_order: int = 0
    is_primary: bool = False


class ProductImageCreate(ProductImageBase):
    """Schema for creating a product image."""

    pass


class ProductImageUpdate(BaseModel):
    """Schema for updating a product image."""

    url: str | None = Field(None, max_length=500)
    alt_text: str | None = Field(None, max_length=255)
    display_order: int | None = None
    is_primary: bool | None = None


class ProductImageResponse(ProductImageBase):
    """Schema for product image response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID
    created_at: datetime


# ==================== Inventory Schemas ====================


class InventoryBase(BaseModel):
    """Base inventory schema."""

    quantity: int = Field(default=0, ge=0)
    reserved_quantity: int = Field(default=0, ge=0)
    reorder_level: int = Field(default=10, ge=0)
    reorder_quantity: int = Field(default=50, gt=0)
    warehouse_location: str | None = Field(None, max_length=100)


class InventoryCreate(InventoryBase):
    """Schema for creating inventory."""

    pass


class InventoryUpdate(BaseModel):
    """Schema for updating inventory."""

    quantity: int | None = Field(None, ge=0)
    reserved_quantity: int | None = Field(None, ge=0)
    reorder_level: int | None = Field(None, ge=0)
    reorder_quantity: int | None = Field(None, gt=0)
    warehouse_location: str | None = Field(None, max_length=100)


class InventoryResponse(InventoryBase):
    """Schema for inventory response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    variant_id: uuid.UUID
    available_quantity: int
    needs_reorder: bool
    created_at: datetime
    updated_at: datetime


# ==================== Product Variant Schemas ====================


class ProductVariantBase(BaseModel):
    """Base product variant schema."""

    sku: str = Field(..., min_length=1, max_length=100)
    name: str = Field(..., min_length=1, max_length=200)
    price: Decimal | None = Field(None, ge=0, decimal_places=2)
    attributes: dict = Field(default_factory=dict)
    is_available: bool = True

    @field_validator("price")
    @classmethod
    def validate_price(cls, v: Decimal | None) -> Decimal | None:
        """Validate price has max 2 decimal places."""
        if v is not None and v.as_tuple().exponent < -2:
            raise ValueError("Price must have at most 2 decimal places")
        return v


class ProductVariantCreate(ProductVariantBase):
    """Schema for creating a product variant."""

    inventory: InventoryCreate | None = None


class ProductVariantUpdate(BaseModel):
    """Schema for updating a product variant."""

    sku: str | None = Field(None, min_length=1, max_length=100)
    name: str | None = Field(None, min_length=1, max_length=200)
    price: Decimal | None = Field(None, ge=0, decimal_places=2)
    attributes: dict | None = None
    is_available: bool | None = None


class ProductVariantResponse(ProductVariantBase):
    """Schema for product variant response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID
    inventory: InventoryResponse | None = None
    created_at: datetime
    updated_at: datetime


# ==================== Product Schemas ====================


class ProductBase(BaseModel):
    """Base product schema."""

    name: str = Field(..., min_length=1, max_length=200)
    slug: str = Field(..., min_length=1, max_length=250)
    description: str | None = None
    base_price: Decimal = Field(..., ge=0, decimal_places=2)
    brand: str | None = Field(None, max_length=100)
    sku: str = Field(..., min_length=1, max_length=100)
    status: ProductStatus = ProductStatus.DRAFT
    is_featured: bool = False
    metadata: dict | None = None

    @field_validator("base_price")
    @classmethod
    def validate_base_price(cls, v: Decimal) -> Decimal:
        """Validate price has max 2 decimal places."""
        if v.as_tuple().exponent < -2:
            raise ValueError("Price must have at most 2 decimal places")
        return v


class ProductCreate(ProductBase):
    """Schema for creating a product."""

    category_id: uuid.UUID
    variants: list[ProductVariantCreate] = []
    images: list[ProductImageCreate] = []


class ProductUpdate(BaseModel):
    """Schema for updating a product."""

    name: str | None = Field(None, min_length=1, max_length=200)
    slug: str | None = Field(None, min_length=1, max_length=250)
    description: str | None = None
    base_price: Decimal | None = Field(None, ge=0, decimal_places=2)
    brand: str | None = Field(None, max_length=100)
    category_id: uuid.UUID | None = None
    status: ProductStatus | None = None
    is_featured: bool | None = None
    metadata: dict | None = None


class ProductResponse(ProductBase):
    """Schema for product response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    category_id: uuid.UUID
    category: CategoryResponse
    variants: list[ProductVariantResponse] = []
    images: list[ProductImageResponse] = []
    view_count: int
    average_rating: Decimal | None
    created_at: datetime
    updated_at: datetime


class ProductListResponse(BaseModel):
    """Schema for product list response (lighter than full response)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    base_price: Decimal
    brand: str | None
    sku: str
    status: ProductStatus
    is_featured: bool
    view_count: int
    average_rating: Decimal | None
    category: CategoryResponse
    primary_image: ProductImageResponse | None = None
    variant_count: int = 0
    created_at: datetime


# ==================== Search and Filter Schemas ====================


class ProductFilter(BaseModel):
    """Schema for product filtering."""

    category_id: uuid.UUID | None = None
    brand: str | None = None
    min_price: Decimal | None = Field(None, ge=0)
    max_price: Decimal | None = Field(None, ge=0)
    status: ProductStatus | None = None
    is_featured: bool | None = None
    search: str | None = Field(None, max_length=200)

    @field_validator("max_price")
    @classmethod
    def validate_price_range(cls, v: Decimal | None, info: any) -> Decimal | None:
        """Validate max_price is greater than min_price."""
        if v is not None and info.data.get("min_price") is not None:
            if v < info.data["min_price"]:
                raise ValueError("max_price must be greater than min_price")
        return v


class ProductSort(BaseModel):
    """Schema for product sorting."""

    field: str = Field(default="created_at", pattern="^(name|base_price|created_at|view_count|average_rating)$")
    order: str = Field(default="desc", pattern="^(asc|desc)$")


# ==================== Pagination Schemas ====================


class PaginationParams(BaseModel):
    """Schema for pagination parameters."""

    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class CursorPaginationParams(BaseModel):
    """Schema for cursor-based pagination."""

    cursor: str | None = None
    limit: int = Field(default=20, ge=1, le=100)


class PaginatedProductResponse(BaseModel):
    """Schema for paginated product response."""

    items: list[ProductListResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
    has_next: bool
    has_prev: bool


class CursorPaginatedProductResponse(BaseModel):
    """Schema for cursor-paginated product response."""

    items: list[ProductListResponse]
    next_cursor: str | None
    has_next: bool


# Update CategoryTree to avoid forward reference issues
CategoryTree.model_rebuild()


