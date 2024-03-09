"""Product service with business logic."""

import uuid
from typing import Any

from fastapi import HTTPException, status
from slugify import slugify
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.product import (
    Category,
    Product,
    ProductImage,
    ProductStatus,
    ProductVariant,
)
from app.repositories.product import CategoryRepository, ProductRepository
from app.schemas.product import (
    CategoryCreate,
    CategoryUpdate,
    ProductCreate,
    ProductUpdate,
    ProductVariantCreate,
)


class ProductService:
    """Service for product management."""

    def __init__(self, db: AsyncSession):
        """Initialize service."""
        self.db = db
        self.product_repo = ProductRepository(db)
        self.category_repo = CategoryRepository(db)

    async def create_product(
        self,
        product_data: ProductCreate,
    ) -> Product:
        """
        Create a new product with variants and images.

        Args:
            product_data: Product creation data

        Returns:
            Created product

        Raises:
            HTTPException: If category not found or SKU already exists
        """
        # Verify category exists
        category = await self.category_repo.get(product_data.category_id)
        if not category:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Category not found",
            )

        # Check if SKU already exists
        existing = await self.product_repo.get_by_sku(product_data.sku)
        if existing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Product with SKU '{product_data.sku}' already exists",
            )

        # Check if slug already exists
        existing_slug = await self.product_repo.get_by_slug(product_data.slug)
        if existing_slug:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Product with slug '{product_data.slug}' already exists",
            )

        # Create product
        product = await self.product_repo.create(
            name=product_data.name,
            slug=product_data.slug,
            description=product_data.description,
            base_price=product_data.base_price,
            brand=product_data.brand,
            category_id=product_data.category_id,
            sku=product_data.sku,
            status=product_data.status,
            is_featured=product_data.is_featured,
            metadata=product_data.metadata,
        )

        # Create variants if provided
        if product_data.variants:
            for idx, variant_data in enumerate(product_data.variants):
                variant = ProductVariant(
                    product_id=product.id,
                    sku=variant_data.sku,
                    name=variant_data.name,
                    price=variant_data.price,
                    attributes=variant_data.attributes,
                    is_available=variant_data.is_available,
                )
                self.db.add(variant)

                # Create inventory if provided
                if variant_data.inventory:
                    from app.models.product import Inventory

                    await self.db.flush()  # Get variant ID
                    inventory = Inventory(
                        variant_id=variant.id,
                        quantity=variant_data.inventory.quantity,
                        reserved_quantity=variant_data.inventory.reserved_quantity,
                        reorder_level=variant_data.inventory.reorder_level,
                        reorder_quantity=variant_data.inventory.reorder_quantity,
                        warehouse_location=variant_data.inventory.warehouse_location,
                    )
                    self.db.add(inventory)

        # Create images if provided
        if product_data.images:
            for idx, image_data in enumerate(product_data.images):
                image = ProductImage(
                    product_id=product.id,
                    url=image_data.url,
                    alt_text=image_data.alt_text,
                    display_order=image_data.display_order or idx,
                    is_primary=image_data.is_primary,
                )
                self.db.add(image)

        await self.db.commit()
        await self.db.refresh(product)

        # Load relationships
        return await self.product_repo.get_with_relations(product.id)  # type: ignore

    async def get_product(self, product_id: uuid.UUID) -> Product:
        """
        Get product by ID with all relationships.

        Args:
            product_id: Product ID

        Returns:
            Product

        Raises:
            HTTPException: If product not found
        """
        product = await self.product_repo.get_with_relations(product_id)
        if not product:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Product not found",
            )

        # Increment view count (fire and forget)
        await self.product_repo.increment_view_count(product_id)
        await self.db.commit()

        return product

    async def get_product_by_slug(self, slug: str) -> Product:
        """
        Get product by slug.

        Args:
            slug: Product slug

        Returns:
            Product

        Raises:
            HTTPException: If product not found
        """
        product = await self.product_repo.get_by_slug(slug)
        if not product:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Product not found",
            )

        # Increment view count
        await self.product_repo.increment_view_count(product.id)
        await self.db.commit()

        return product

    async def update_product(
        self,
        product_id: uuid.UUID,
        product_data: ProductUpdate,
    ) -> Product:
        """
        Update product.

        Args:
            product_id: Product ID
            product_data: Update data

        Returns:
            Updated product

        Raises:
            HTTPException: If product not found or validation fails
        """
        product = await self.product_repo.get(product_id)
        if not product:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Product not found",
            )

        # Check slug uniqueness if being updated
        if product_data.slug and product_data.slug != product.slug:
            existing = await self.product_repo.get_by_slug(product_data.slug)
            if existing:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Product with slug '{product_data.slug}' already exists",
                )

        # Check category exists if being updated
        if product_data.category_id:
            category = await self.category_repo.get(product_data.category_id)
            if not category:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Category not found",
                )

        # Update product
        update_data = product_data.model_dump(exclude_unset=True)
        updated_product = await self.product_repo.update(product_id, **update_data)

        await self.db.commit()
        return await self.product_repo.get_with_relations(product_id)  # type: ignore

    async def delete_product(self, product_id: uuid.UUID) -> None:
        """
        Soft delete product.

        Args:
            product_id: Product ID

        Raises:
            HTTPException: If product not found
        """
        success = await self.product_repo.delete(product_id, soft=True)
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Product not found",
            )
        await self.db.commit()

    async def search_products(
        self,
        search: str | None = None,
        category_id: uuid.UUID | None = None,
        brand: str | None = None,
        min_price: Any = None,
        max_price: Any = None,
        status: ProductStatus | None = None,
        is_featured: bool | None = None,
        page: int = 1,
        page_size: int = 20,
        sort_by: str = "created_at",
        sort_order: str = "desc",
    ) -> tuple[list[Product], int]:
        """
        Search and filter products.

        Args:
            search: Search term
            category_id: Filter by category
            brand: Filter by brand
            min_price: Minimum price
            max_price: Maximum price
            status: Filter by status
            is_featured: Filter by featured
            page: Page number
            page_size: Items per page
            sort_by: Sort field
            sort_order: Sort order

        Returns:
            Tuple of (products, total_count)
        """
        skip = (page - 1) * page_size

        products, total = await self.product_repo.search_and_filter(
            search=search,
            category_id=category_id,
            brand=brand,
            min_price=min_price,
            max_price=max_price,
            status=status,
            is_featured=is_featured,
            skip=skip,
            limit=page_size,
            sort_by=sort_by,
            sort_order=sort_order,
        )

        return products, total

    # ==================== Category Methods ====================

    async def create_category(self, category_data: CategoryCreate) -> Category:
        """
        Create a new category.

        Args:
            category_data: Category data

        Returns:
            Created category

        Raises:
            HTTPException: If validation fails
        """
        # Check slug uniqueness
        existing = await self.category_repo.get_by_slug(category_data.slug)
        if existing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Category with slug '{category_data.slug}' already exists",
            )

        # Calculate level if parent exists
        level = 0
        if category_data.parent_id:
            parent = await self.category_repo.get(category_data.parent_id)
            if not parent:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Parent category not found",
                )
            level = parent.level + 1

        category = await self.category_repo.create(
            name=category_data.name,
            slug=category_data.slug,
            description=category_data.description,
            parent_id=category_data.parent_id,
            level=level,
            is_active=category_data.is_active,
        )

        await self.db.commit()
        await self.db.refresh(category)
        return category

    async def get_category(self, category_id: uuid.UUID) -> Category:
        """
        Get category by ID.

        Args:
            category_id: Category ID

        Returns:
            Category

        Raises:
            HTTPException: If not found
        """
        category = await self.category_repo.get(category_id)
        if not category:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Category not found",
            )
        return category

    async def get_category_tree(self) -> list[Category]:
        """
        Get complete category hierarchy.

        Returns:
            List of root categories with children
        """
        return await self.category_repo.get_category_tree()

    async def update_category(
        self,
        category_id: uuid.UUID,
        category_data: CategoryUpdate,
    ) -> Category:
        """
        Update category.

        Args:
            category_id: Category ID
            category_data: Update data

        Returns:
            Updated category

        Raises:
            HTTPException: If not found or validation fails
        """
        category = await self.category_repo.get(category_id)
        if not category:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Category not found",
            )

        # Check slug uniqueness if being updated
        if category_data.slug and category_data.slug != category.slug:
            existing = await self.category_repo.get_by_slug(category_data.slug)
            if existing:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Category with slug '{category_data.slug}' already exists",
                )

        # Update level if parent changed
        update_data = category_data.model_dump(exclude_unset=True)
        if category_data.parent_id:
            parent = await self.category_repo.get(category_data.parent_id)
            if not parent:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Parent category not found",
                )
            update_data["level"] = parent.level + 1

        updated_category = await self.category_repo.update(category_id, **update_data)
        await self.db.commit()
        return updated_category  # type: ignore

    async def delete_category(self, category_id: uuid.UUID) -> None:
        """
        Soft delete category.

        Args:
            category_id: Category ID

        Raises:
            HTTPException: If not found or has products
        """
        category, product_count = await self.category_repo.get_with_product_count(
            category_id
        )
        if not category:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Category not found",
            )

        if product_count > 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot delete category with {product_count} products",
            )

        await self.category_repo.delete(category_id, soft=True)
        await self.db.commit()

