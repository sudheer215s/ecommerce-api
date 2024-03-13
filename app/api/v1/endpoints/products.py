"""Product management endpoints."""

import logging
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import require_admin
from app.models.user import User
from app.schemas.product import (
    CursorPaginatedProductResponse,
    CursorPaginationParams,
    PaginatedProductResponse,
    PaginationParams,
    ProductCreate,
    ProductFilter,
    ProductListResponse,
    ProductResponse,
    ProductSort,
    ProductUpdate,
)
from app.services.image_service import ImageService
from app.services.product_service import ProductService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/products", tags=["Products"])


def get_product_service(db: AsyncSession = Depends(get_db)) -> ProductService:
    """Get product service instance."""
    return ProductService(db)


@router.get(
    "",
    response_model=PaginatedProductResponse,
    summary="List and search products",
    description="Get paginated list of products with filtering and searching",
)
async def list_products(
    pagination: PaginationParams = Depends(),
    filters: ProductFilter = Depends(),
    sort: ProductSort = Depends(),
    product_service: ProductService = Depends(get_product_service),
) -> dict[str, Any]:
    """
    List products with pagination, filtering, and sorting.

    - **page**: Page number (default: 1)
    - **page_size**: Items per page (default: 20, max: 100)
    - **search**: Search term (searches name, description, brand)
    - **category_id**: Filter by category
    - **brand**: Filter by brand
    - **min_price**: Minimum price
    - **max_price**: Maximum price
    - **status**: Filter by status
    - **is_featured**: Filter by featured status
    - **sort**: Sort field and order
    """
    try:
        products, total = await product_service.search_products(
            search=filters.search,
            category_id=filters.category_id,
            brand=filters.brand,
            min_price=filters.min_price,
            max_price=filters.max_price,
            status=filters.status,
            is_featured=filters.is_featured,
            page=pagination.page,
            page_size=pagination.page_size,
            sort_by=sort.field,
            sort_order=sort.order,
        )

        # Convert to list response (lighter than full response)
        items = [
            ProductListResponse(
                **product.__dict__,
                category=product.category,
                primary_image=next(
                    (img for img in product.images if img.is_primary),
                    product.images[0] if product.images else None,
                ),
                variant_count=len(product.variants),
            )
            for product in products
        ]

        total_pages = (total + pagination.page_size - 1) // pagination.page_size

        return {
            "items": items,
            "total": total,
            "page": pagination.page,
            "page_size": pagination.page_size,
            "total_pages": total_pages,
            "has_next": pagination.page < total_pages,
            "has_prev": pagination.page > 1,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error listing products: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while listing products",
        ) from e


@router.get(
    "/cursor",
    response_model=CursorPaginatedProductResponse,
    summary="List products with cursor pagination",
    description="Get products using cursor-based pagination (for infinite scroll)",
)
async def list_products_cursor(
    cursor: str | None = Query(None, description="Pagination cursor"),
    limit: int = Query(20, ge=1, le=100, description="Number of items"),
    filters: ProductFilter = Depends(),
    product_service: ProductService = Depends(get_product_service),
) -> dict[str, Any]:
    """
    List products with cursor-based pagination.

    Better for infinite scroll and real-time data.
    """
    try:
        from app.repositories.product import ProductRepository

        repo = ProductRepository(product_service.db)

        filter_dict = filters.model_dump(exclude_none=True)
        products, next_cursor = await repo.cursor_paginate(
            cursor=cursor,
            limit=limit,
            filters=filter_dict,
        )

        items = [
            ProductListResponse(
                **product.__dict__,
                category=product.category,
                primary_image=next(
                    (img for img in product.images if img.is_primary),
                    product.images[0] if product.images else None,
                ),
                variant_count=len(product.variants),
            )
            for product in products
        ]

        return {
            "items": items,
            "next_cursor": next_cursor,
            "has_next": next_cursor is not None,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in cursor pagination: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while listing products",
        ) from e


@router.get(
    "/featured",
    response_model=list[ProductListResponse],
    summary="Get featured products",
    description="Get list of featured products",
)
async def get_featured_products(
    limit: int = Query(10, ge=1, le=50),
    product_service: ProductService = Depends(get_product_service),
) -> list[ProductListResponse]:
    """Get featured products."""
    try:
        from app.repositories.product import ProductRepository

        repo = ProductRepository(product_service.db)
        products = await repo.get_featured(limit=limit)

        return [
            ProductListResponse(
                **product.__dict__,
                category=product.category,
                primary_image=next(
                    (img for img in product.images if img.is_primary),
                    product.images[0] if product.images else None,
                ),
                variant_count=len(product.variants),
            )
            for product in products
        ]

    except Exception as e:
        logger.error(f"Error getting featured products: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while fetching featured products",
        ) from e


@router.get(
    "/{product_id}",
    response_model=ProductResponse,
    summary="Get product by ID",
    description="Get detailed product information with all relationships",
)
async def get_product(
    product_id: uuid.UUID,
    product_service: ProductService = Depends(get_product_service),
) -> ProductResponse:
    """Get product by ID with all details."""
    try:
        product = await product_service.get_product(product_id)
        return ProductResponse(**product.__dict__, category=product.category)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting product {product_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while fetching product",
        ) from e


@router.get(
    "/by-slug/{slug}",
    response_model=ProductResponse,
    summary="Get product by slug",
    description="Get product by URL-friendly slug",
)
async def get_product_by_slug(
    slug: str,
    product_service: ProductService = Depends(get_product_service),
) -> ProductResponse:
    """Get product by slug."""
    try:
        product = await product_service.get_product_by_slug(slug)
        return ProductResponse(**product.__dict__, category=product.category)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting product by slug {slug}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while fetching product",
        ) from e


@router.post(
    "",
    response_model=ProductResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create product",
    description="Create a new product (Admin only)",
)
async def create_product(
    product_data: ProductCreate,
    product_service: ProductService = Depends(get_product_service),
    current_user: User = Depends(require_admin),
) -> ProductResponse:
    """
    Create a new product.

    Requires admin authentication.
    """
    try:
        product = await product_service.create_product(product_data)
        logger.info(f"Product created: {product.id} by user {current_user.email}")
        return ProductResponse(**product.__dict__, category=product.category)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating product: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while creating product",
        ) from e


@router.put(
    "/{product_id}",
    response_model=ProductResponse,
    summary="Update product",
    description="Update product (Admin only)",
)
async def update_product(
    product_id: uuid.UUID,
    product_data: ProductUpdate,
    product_service: ProductService = Depends(get_product_service),
    current_user: User = Depends(require_admin),
) -> ProductResponse:
    """Update product."""
    try:
        product = await product_service.update_product(product_id, product_data)
        logger.info(f"Product updated: {product_id} by user {current_user.email}")
        return ProductResponse(**product.__dict__, category=product.category)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating product {product_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while updating product",
        ) from e


@router.delete(
    "/{product_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete product",
    description="Soft delete product (Admin only)",
)
async def delete_product(
    product_id: uuid.UUID,
    product_service: ProductService = Depends(get_product_service),
    current_user: User = Depends(require_admin),
) -> None:
    """Soft delete product."""
    try:
        await product_service.delete_product(product_id)
        logger.info(f"Product deleted: {product_id} by user {current_user.email}")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting product {product_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while deleting product",
        ) from e


@router.post(
    "/{product_id}/images",
    response_model=dict[str, list[str]],
    summary="Upload product images",
    description="Upload images for a product (Admin only)",
)
async def upload_product_images(
    product_id: uuid.UUID,
    files: list[UploadFile],
    product_service: ProductService = Depends(get_product_service),
    current_user: User = Depends(require_admin),
) -> dict[str, list[str]]:
    """Upload product images to S3."""
    try:
        # Verify product exists
        await product_service.get_product(product_id)

        # Upload images
        image_service = ImageService()
        urls = await image_service.upload_multiple(files, product_id)

        logger.info(f"Uploaded {len(urls)} images for product {product_id}")

        return {"urls": urls}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error uploading images for product {product_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while uploading images",
        ) from e


