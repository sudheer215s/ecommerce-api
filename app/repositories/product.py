"""Product-related repositories."""

import base64
import json
import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.models.product import (
    Category,
    Inventory,
    Product,
    ProductImage,
    ProductStatus,
    ProductVariant,
)
from app.repositories.base import BaseRepository


class CategoryRepository(BaseRepository[Category]):
    """Repository for Category model with hierarchical queries."""

    def __init__(self, session: AsyncSession):
        """Initialize repository."""
        super().__init__(Category, session)

    async def get_by_slug(self, slug: str) -> Category | None:
        """
        Get category by slug.

        Args:
            slug: Category slug

        Returns:
            Category or None
        """
        stmt = select(Category).where(
            Category.slug == slug,
            Category.is_deleted == False,  # noqa: E712
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_root_categories(self) -> list[Category]:
        """
        Get all root categories (level 0, no parent).

        Returns:
            List of root categories
        """
        stmt = (
            select(Category)
            .where(
                Category.parent_id.is_(None),
                Category.is_active == True,  # noqa: E712
                Category.is_deleted == False,  # noqa: E712
            )
            .order_by(Category.name)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_children(self, parent_id: uuid.UUID) -> list[Category]:
        """
        Get all children of a category.

        Args:
            parent_id: Parent category ID

        Returns:
            List of child categories
        """
        stmt = (
            select(Category)
            .where(
                Category.parent_id == parent_id,
                Category.is_active == True,  # noqa: E712
                Category.is_deleted == False,  # noqa: E712
            )
            .order_by(Category.name)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_category_tree(self) -> list[Category]:
        """
        Get complete category tree with all relationships loaded.

        Returns:
            List of root categories with children loaded
        """
        # Load all categories with their relationships
        stmt = (
            select(Category)
            .where(
                Category.is_active == True,  # noqa: E712
                Category.is_deleted == False,  # noqa: E712
            )
            .options(selectinload(Category.children))
            .order_by(Category.level, Category.name)
        )
        result = await self.session.execute(stmt)
        all_categories = list(result.scalars().all())

        # Build tree structure (return only root categories)
        return [cat for cat in all_categories if cat.parent_id is None]

    async def get_with_product_count(
        self,
        category_id: uuid.UUID,
    ) -> tuple[Category | None, int]:
        """
        Get category with count of products.

        Args:
            category_id: Category ID

        Returns:
            Tuple of (Category, product_count)
        """
        category = await self.get(category_id)
        if not category:
            return None, 0

        stmt = (
            select(func.count())
            .select_from(Product)
            .where(
                Product.category_id == category_id,
                Product.is_deleted == False,  # noqa: E712
            )
        )
        result = await self.session.execute(stmt)
        count = result.scalar_one()

        return category, count


class ProductRepository(BaseRepository[Product]):
    """Repository for Product model with complex queries."""

    def __init__(self, session: AsyncSession):
        """Initialize repository."""
        super().__init__(Product, session)

    async def get_by_slug(self, slug: str) -> Product | None:
        """
        Get product by slug with all relationships.

        Args:
            slug: Product slug

        Returns:
            Product or None
        """
        stmt = (
            select(Product)
            .where(
                Product.slug == slug,
                Product.is_deleted == False,  # noqa: E712
            )
            .options(
                joinedload(Product.category),
                selectinload(Product.variants).selectinload(ProductVariant.inventory),
                selectinload(Product.images),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_sku(self, sku: str) -> Product | None:
        """
        Get product by SKU.

        Args:
            sku: Product SKU

        Returns:
            Product or None
        """
        stmt = select(Product).where(
            Product.sku == sku,
            Product.is_deleted == False,  # noqa: E712
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_with_relations(self, product_id: uuid.UUID) -> Product | None:
        """
        Get product with all relationships loaded.

        Args:
            product_id: Product ID

        Returns:
            Product with relationships or None
        """
        stmt = (
            select(Product)
            .where(
                Product.id == product_id,
                Product.is_deleted == False,  # noqa: E712
            )
            .options(
                joinedload(Product.category),
                selectinload(Product.variants).selectinload(ProductVariant.inventory),
                selectinload(Product.images),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def search_and_filter(
        self,
        search: str | None = None,
        category_id: uuid.UUID | None = None,
        brand: str | None = None,
        min_price: Decimal | None = None,
        max_price: Decimal | None = None,
        status: ProductStatus | None = None,
        is_featured: bool | None = None,
        skip: int = 0,
        limit: int = 20,
        sort_by: str = "created_at",
        sort_order: str = "desc",
    ) -> tuple[list[Product], int]:
        """
        Search and filter products with pagination.

        Args:
            search: Search term (searches name, description, brand)
            category_id: Filter by category
            brand: Filter by brand
            min_price: Minimum price filter
            max_price: Maximum price filter
            status: Filter by status
            is_featured: Filter by featured status
            skip: Number of records to skip
            limit: Maximum number of records
            sort_by: Field to sort by
            sort_order: Sort order (asc/desc)

        Returns:
            Tuple of (products, total_count)
        """
        # Base query
        stmt = (
            select(Product)
            .where(Product.is_deleted == False)  # noqa: E712
            .options(
                joinedload(Product.category),
                selectinload(Product.images),
            )
        )

        # Apply filters
        filters = []

        if search:
            search_term = f"%{search}%"
            filters.append(
                or_(
                    Product.name.ilike(search_term),
                    Product.description.ilike(search_term),
                    Product.brand.ilike(search_term),
                )
            )

        if category_id:
            filters.append(Product.category_id == category_id)

        if brand:
            filters.append(Product.brand == brand)

        if min_price is not None:
            filters.append(Product.base_price >= min_price)

        if max_price is not None:
            filters.append(Product.base_price <= max_price)

        if status:
            filters.append(Product.status == status)

        if is_featured is not None:
            filters.append(Product.is_featured == is_featured)

        if filters:
            stmt = stmt.where(and_(*filters))

        # Count total (before pagination)
        count_stmt = select(func.count()).select_from(stmt.subquery())
        count_result = await self.session.execute(count_stmt)
        total = count_result.scalar_one()

        # Apply sorting
        stmt = self._apply_sorting(stmt, sort_by, sort_order)

        # Apply pagination
        stmt = stmt.offset(skip).limit(limit)

        # Execute query
        result = await self.session.execute(stmt)
        products = list(result.scalars().all())

        return products, total

    async def get_featured(self, limit: int = 10) -> list[Product]:
        """
        Get featured products.

        Args:
            limit: Maximum number of products

        Returns:
            List of featured products
        """
        stmt = (
            select(Product)
            .where(
                Product.is_featured == True,  # noqa: E712
                Product.status == ProductStatus.ACTIVE,
                Product.is_deleted == False,  # noqa: E712
            )
            .options(
                joinedload(Product.category),
                selectinload(Product.images),
            )
            .order_by(Product.created_at.desc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_category(
        self,
        category_id: uuid.UUID,
        skip: int = 0,
        limit: int = 20,
    ) -> tuple[list[Product], int]:
        """
        Get products by category with pagination.

        Args:
            category_id: Category ID
            skip: Number of records to skip
            limit: Maximum number of records

        Returns:
            Tuple of (products, total_count)
        """
        return await self.search_and_filter(
            category_id=category_id,
            status=ProductStatus.ACTIVE,
            skip=skip,
            limit=limit,
        )

    async def increment_view_count(self, product_id: uuid.UUID) -> None:
        """
        Increment product view count.

        Args:
            product_id: Product ID
        """
        await self.update(product_id, view_count=Product.view_count + 1)

    async def update_average_rating(
        self,
        product_id: uuid.UUID,
        rating: Decimal,
    ) -> None:
        """
        Update product average rating.

        Args:
            product_id: Product ID
            rating: New average rating
        """
        await self.update(product_id, average_rating=rating)

    async def get_variants_with_inventory(
        self,
        product_id: uuid.UUID,
    ) -> list[ProductVariant]:
        """
        Get all variants with inventory for a product.

        Args:
            product_id: Product ID

        Returns:
            List of variants with inventory loaded
        """
        stmt = (
            select(ProductVariant)
            .where(
                ProductVariant.product_id == product_id,
                ProductVariant.is_deleted == False,  # noqa: E712
            )
            .options(selectinload(ProductVariant.inventory))
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def cursor_paginate(
        self,
        cursor: str | None = None,
        limit: int = 20,
        filters: dict[str, Any] | None = None,
    ) -> tuple[list[Product], str | None]:
        """
        Cursor-based pagination for infinite scroll.

        Args:
            cursor: Base64 encoded cursor (product_id,created_at)
            limit: Number of items to return
            filters: Additional filters to apply

        Returns:
            Tuple of (products, next_cursor)
        """
        stmt = (
            select(Product)
            .where(Product.is_deleted == False)  # noqa: E712
            .options(
                joinedload(Product.category),
                selectinload(Product.images),
            )
        )

        # Apply additional filters
        if filters:
            stmt = self._apply_filters(stmt, **filters)

        # Decode cursor
        if cursor:
            try:
                decoded = base64.b64decode(cursor).decode("utf-8")
                cursor_data = json.loads(decoded)
                cursor_id = uuid.UUID(cursor_data["id"])
                cursor_created_at = cursor_data["created_at"]

                # Apply cursor condition
                stmt = stmt.where(
                    or_(
                        Product.created_at < cursor_created_at,
                        and_(
                            Product.created_at == cursor_created_at,
                            Product.id < cursor_id,
                        ),
                    )
                )
            except (ValueError, KeyError, json.JSONDecodeError):
                pass  # Invalid cursor, ignore

        # Order and limit
        stmt = stmt.order_by(Product.created_at.desc(), Product.id.desc()).limit(limit + 1)

        # Execute
        result = await self.session.execute(stmt)
        products = list(result.scalars().all())

        # Calculate next cursor
        next_cursor = None
        if len(products) > limit:
            products = products[:limit]
            last_product = products[-1]
            cursor_data = {
                "id": str(last_product.id),
                "created_at": last_product.created_at.isoformat(),
            }
            next_cursor = base64.b64encode(
                json.dumps(cursor_data).encode("utf-8")
            ).decode("utf-8")

        return products, next_cursor

