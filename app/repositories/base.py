"""Base repository pattern implementation."""

import uuid
from typing import Any, Generic, TypeVar

from sqlalchemy import Select, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.base import BaseModel

ModelType = TypeVar("ModelType", bound=BaseModel)


class BaseRepository(Generic[ModelType]):
    """
    Base repository with common CRUD operations.

    Implements the repository pattern to abstract database operations.
    All repositories should inherit from this class.
    """

    def __init__(self, model: type[ModelType], session: AsyncSession):
        """
        Initialize repository.

        Args:
            model: SQLAlchemy model class
            session: Database session
        """
        self.model = model
        self.session = session

    async def get(self, id: uuid.UUID, include_deleted: bool = False) -> ModelType | None:
        """
        Get a single record by ID.

        Args:
            id: Record ID
            include_deleted: Whether to include soft-deleted records

        Returns:
            Model instance or None if not found
        """
        stmt = select(self.model).where(self.model.id == id)

        if not include_deleted:
            stmt = stmt.where(self.model.is_deleted == False)  # noqa: E712

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_all(
        self,
        skip: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
    ) -> list[ModelType]:
        """
        Get all records with pagination.

        Args:
            skip: Number of records to skip
            limit: Maximum number of records to return
            include_deleted: Whether to include soft-deleted records

        Returns:
            List of model instances
        """
        stmt = select(self.model).offset(skip).limit(limit)

        if not include_deleted:
            stmt = stmt.where(self.model.is_deleted == False)  # noqa: E712

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_multi_by_ids(
        self,
        ids: list[uuid.UUID],
        include_deleted: bool = False,
    ) -> list[ModelType]:
        """
        Get multiple records by IDs.

        Args:
            ids: List of record IDs
            include_deleted: Whether to include soft-deleted records

        Returns:
            List of model instances
        """
        stmt = select(self.model).where(self.model.id.in_(ids))

        if not include_deleted:
            stmt = stmt.where(self.model.is_deleted == False)  # noqa: E712

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create(self, **kwargs: Any) -> ModelType:
        """
        Create a new record.

        Args:
            **kwargs: Model attributes

        Returns:
            Created model instance
        """
        instance = self.model(**kwargs)
        self.session.add(instance)
        await self.session.flush()
        await self.session.refresh(instance)
        return instance

    async def update(self, id: uuid.UUID, **kwargs: Any) -> ModelType | None:
        """
        Update a record.

        Args:
            id: Record ID
            **kwargs: Attributes to update

        Returns:
            Updated model instance or None if not found
        """
        stmt = (
            update(self.model)
            .where(
                self.model.id == id,
                self.model.is_deleted == False,  # noqa: E712
            )
            .values(**kwargs)
            .returning(self.model)
        )

        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalar_one_or_none()

    async def delete(self, id: uuid.UUID, soft: bool = True) -> bool:
        """
        Delete a record (soft delete by default).

        Args:
            id: Record ID
            soft: Whether to soft delete (True) or hard delete (False)

        Returns:
            True if deleted, False if not found
        """
        if soft:
            # Soft delete - set is_deleted flag
            stmt = (
                update(self.model)
                .where(
                    self.model.id == id,
                    self.model.is_deleted == False,  # noqa: E712
                )
                .values(is_deleted=True)
            )
            result = await self.session.execute(stmt)
            await self.session.flush()
            return result.rowcount > 0
        else:
            # Hard delete - actually remove from database
            stmt = delete(self.model).where(self.model.id == id)
            result = await self.session.execute(stmt)
            await self.session.flush()
            return result.rowcount > 0

    async def restore(self, id: uuid.UUID) -> bool:
        """
        Restore a soft-deleted record.

        Args:
            id: Record ID

        Returns:
            True if restored, False if not found
        """
        stmt = (
            update(self.model)
            .where(
                self.model.id == id,
                self.model.is_deleted == True,  # noqa: E712
            )
            .values(is_deleted=False)
        )

        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.rowcount > 0

    async def count(self, include_deleted: bool = False) -> int:
        """
        Count total records.

        Args:
            include_deleted: Whether to include soft-deleted records

        Returns:
            Total count
        """
        stmt = select(func.count()).select_from(self.model)

        if not include_deleted:
            stmt = stmt.where(self.model.is_deleted == False)  # noqa: E712

        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def exists(self, id: uuid.UUID, include_deleted: bool = False) -> bool:
        """
        Check if a record exists.

        Args:
            id: Record ID
            include_deleted: Whether to include soft-deleted records

        Returns:
            True if exists, False otherwise
        """
        stmt = select(func.count()).select_from(self.model).where(self.model.id == id)

        if not include_deleted:
            stmt = stmt.where(self.model.is_deleted == False)  # noqa: E712

        result = await self.session.execute(stmt)
        return result.scalar_one() > 0

    def _apply_filters(self, stmt: Select, **filters: Any) -> Select:
        """
        Apply filters to a query.

        Args:
            stmt: SQLAlchemy select statement
            **filters: Filter conditions

        Returns:
            Modified select statement
        """
        for key, value in filters.items():
            if value is not None and hasattr(self.model, key):
                stmt = stmt.where(getattr(self.model, key) == value)
        return stmt

    def _apply_sorting(self, stmt: Select, sort_by: str, order: str = "asc") -> Select:
        """
        Apply sorting to a query.

        Args:
            stmt: SQLAlchemy select statement
            sort_by: Field to sort by
            order: Sort order ('asc' or 'desc')

        Returns:
            Modified select statement
        """
        if hasattr(self.model, sort_by):
            field = getattr(self.model, sort_by)
            stmt = stmt.order_by(field.desc() if order == "desc" else field.asc())
        return stmt

