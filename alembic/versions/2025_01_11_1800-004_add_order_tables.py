"""Add order tables - orders, order_items, order_status_history

Revision ID: 004
Revises: 003
Create Date: 2025-01-11 18:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "004"
down_revision: Union[str, None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade database schema."""
    # Create OrderStatus enum type
    orderstatus_enum = postgresql.ENUM(
        "pending",
        "confirmed",
        "processing",
        "shipped",
        "delivered",
        "cancelled",
        "failed",
        "returned",
        "refunded",
        name="orderstatus",
        create_type=True,
    )
    orderstatus_enum.create(op.get_bind(), checkfirst=True)

    # Create PaymentStatus enum type
    paymentstatus_enum = postgresql.ENUM(
        "pending",
        "authorized",
        "paid",
        "failed",
        "refunded",
        "partially_refunded",
        name="paymentstatus",
        create_type=True,
    )
    paymentstatus_enum.create(op.get_bind(), checkfirst=True)

    # Create PaymentMethod enum type
    paymentmethod_enum = postgresql.ENUM(
        "credit_card",
        "debit_card",
        "stripe",
        "paypal",
        "bank_transfer",
        "cash_on_delivery",
        name="paymentmethod",
        create_type=True,
    )
    paymentmethod_enum.create(op.get_bind(), checkfirst=True)

    # Create orders table
    op.create_table(
        "orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_number", sa.String(length=50), nullable=False),
        sa.Column(
            "status",
            orderstatus_enum,
            nullable=False,
            server_default="pending",
        ),
        sa.Column(
            "payment_status",
            paymentstatus_enum,
            nullable=False,
            server_default="pending",
        ),
        sa.Column("payment_method", paymentmethod_enum, nullable=False),
        sa.Column("subtotal", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column(
            "tax",
            sa.Numeric(precision=10, scale=2),
            nullable=False,
            server_default="0.00",
        ),
        sa.Column(
            "shipping_cost",
            sa.Numeric(precision=10, scale=2),
            nullable=False,
            server_default="0.00",
        ),
        sa.Column(
            "discount",
            sa.Numeric(precision=10, scale=2),
            nullable=False,
            server_default="0.00",
        ),
        sa.Column("total", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("shipping_address_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("billing_address_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("tracking_number", sa.String(length=100), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default="false"),
        sa.CheckConstraint("subtotal >= 0", name="check_positive_subtotal"),
        sa.CheckConstraint("tax >= 0", name="check_positive_tax"),
        sa.CheckConstraint("shipping_cost >= 0", name="check_positive_shipping"),
        sa.CheckConstraint("discount >= 0", name="check_positive_discount"),
        sa.CheckConstraint("total >= 0", name="check_positive_total"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_orders_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["shipping_address_id"],
            ["addresses.id"],
            name=op.f("fk_orders_shipping_address_id_addresses"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["billing_address_id"],
            ["addresses.id"],
            name=op.f("fk_orders_billing_address_id_addresses"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_orders_id"), "orders", ["id"], unique=False)
    op.create_index(op.f("ix_orders_user_id"), "orders", ["user_id"], unique=False)
    op.create_index(op.f("ix_orders_order_number"), "orders", ["order_number"], unique=True)
    op.create_index(op.f("ix_orders_status"), "orders", ["status"], unique=False)
    op.create_index(op.f("ix_orders_payment_status"), "orders", ["payment_status"], unique=False)
    op.create_index(op.f("ix_orders_is_deleted"), "orders", ["is_deleted"], unique=False)

    # Create order_items table
    op.create_table(
        "order_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("variant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_name", sa.String(length=200), nullable=False),
        sa.Column("variant_name", sa.String(length=200), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("price_snapshot", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column(
            "tax",
            sa.Numeric(precision=10, scale=2),
            nullable=False,
            server_default="0.00",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default="false"),
        sa.CheckConstraint("quantity > 0", name="check_positive_quantity"),
        sa.CheckConstraint("price_snapshot >= 0", name="check_positive_price"),
        sa.CheckConstraint("tax >= 0", name="check_positive_item_tax"),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name=op.f("fk_order_items_order_id_orders"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["variant_id"],
            ["product_variants.id"],
            name=op.f("fk_order_items_variant_id_product_variants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_order_items_id"), "order_items", ["id"], unique=False)
    op.create_index(op.f("ix_order_items_order_id"), "order_items", ["order_id"], unique=False)
    op.create_index(op.f("ix_order_items_variant_id"), "order_items", ["variant_id"], unique=False)
    op.create_index(op.f("ix_order_items_is_deleted"), "order_items", ["is_deleted"], unique=False)

    # Create order_status_history table
    op.create_table(
        "order_status_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", orderstatus_enum, nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("changed_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default="false"),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name=op.f("fk_order_status_history_order_id_orders"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["changed_by"],
            ["users.id"],
            name=op.f("fk_order_status_history_changed_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_order_status_history_id"), "order_status_history", ["id"], unique=False)
    op.create_index(
        op.f("ix_order_status_history_order_id"), "order_status_history", ["order_id"], unique=False
    )
    op.create_index(
        op.f("ix_order_status_history_is_deleted"),
        "order_status_history",
        ["is_deleted"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade database schema."""
    # Drop order_status_history table
    op.drop_index(op.f("ix_order_status_history_is_deleted"), table_name="order_status_history")
    op.drop_index(op.f("ix_order_status_history_order_id"), table_name="order_status_history")
    op.drop_index(op.f("ix_order_status_history_id"), table_name="order_status_history")
    op.drop_table("order_status_history")

    # Drop order_items table
    op.drop_index(op.f("ix_order_items_is_deleted"), table_name="order_items")
    op.drop_index(op.f("ix_order_items_variant_id"), table_name="order_items")
    op.drop_index(op.f("ix_order_items_order_id"), table_name="order_items")
    op.drop_index(op.f("ix_order_items_id"), table_name="order_items")
    op.drop_table("order_items")

    # Drop orders table
    op.drop_index(op.f("ix_orders_is_deleted"), table_name="orders")
    op.drop_index(op.f("ix_orders_payment_status"), table_name="orders")
    op.drop_index(op.f("ix_orders_status"), table_name="orders")
    op.drop_index(op.f("ix_orders_order_number"), table_name="orders")
    op.drop_index(op.f("ix_orders_user_id"), table_name="orders")
    op.drop_index(op.f("ix_orders_id"), table_name="orders")
    op.drop_table("orders")

    # Drop enum types
    orderstatus_enum = postgresql.ENUM(
        "pending",
        "confirmed",
        "processing",
        "shipped",
        "delivered",
        "cancelled",
        "failed",
        "returned",
        "refunded",
        name="orderstatus",
    )
    orderstatus_enum.drop(op.get_bind(), checkfirst=True)

    paymentstatus_enum = postgresql.ENUM(
        "pending",
        "authorized",
        "paid",
        "failed",
        "refunded",
        "partially_refunded",
        name="paymentstatus",
    )
    paymentstatus_enum.drop(op.get_bind(), checkfirst=True)

    paymentmethod_enum = postgresql.ENUM(
        "credit_card",
        "debit_card",
        "stripe",
        "paypal",
        "bank_transfer",
        "cash_on_delivery",
        name="paymentmethod",
    )
    paymentmethod_enum.drop(op.get_bind(), checkfirst=True)
