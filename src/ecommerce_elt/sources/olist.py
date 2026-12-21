"""Catalog of the 9 Olist CSV files: columns, natural keys and batching role."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

KAGGLE_DATASET = "olistbr/brazilian-ecommerce"
PURCHASE_TIMESTAMP_COLUMN = "order_purchase_timestamp"


class BatchRole(Enum):
    """How a table's rows are distributed across daily batches (used from step E2)."""

    ORDERS = "orders"  # driving table, split by purchase date
    CHILD_OF_ORDER = "child_of_order"  # follows its order via order_id
    CHILD_OF_CUSTOMER = "child_of_customer"  # follows the order that references it
    REFERENCE = "reference"  # loaded once, as a full snapshot


@dataclass(frozen=True)
class SourceTable:
    """One Olist CSV file."""

    name: str
    filename: str
    columns: tuple[str, ...]
    key: tuple[str, ...]
    role: BatchRole
    link_column: str | None = None


def _cols(spec: str) -> tuple[str, ...]:
    return tuple(spec.split())


TABLES: tuple[SourceTable, ...] = (
    SourceTable(
        "orders",
        "olist_orders_dataset.csv",
        _cols(
            "order_id customer_id order_status order_purchase_timestamp order_approved_at "
            "order_delivered_carrier_date order_delivered_customer_date "
            "order_estimated_delivery_date"
        ),
        ("order_id",),
        BatchRole.ORDERS,
        "order_id",
    ),
    SourceTable(
        "order_items",
        "olist_order_items_dataset.csv",
        _cols(
            "order_id order_item_id product_id seller_id shipping_limit_date price freight_value"
        ),
        ("order_id", "order_item_id"),
        BatchRole.CHILD_OF_ORDER,
        "order_id",
    ),
    SourceTable(
        "order_payments",
        "olist_order_payments_dataset.csv",
        _cols("order_id payment_sequential payment_type payment_installments payment_value"),
        ("order_id", "payment_sequential"),
        BatchRole.CHILD_OF_ORDER,
        "order_id",
    ),
    SourceTable(
        "order_reviews",
        "olist_order_reviews_dataset.csv",
        _cols(
            "review_id order_id review_score review_comment_title review_comment_message "
            "review_creation_date review_answer_timestamp"
        ),
        ("review_id", "order_id"),
        BatchRole.CHILD_OF_ORDER,
        "order_id",
    ),
    SourceTable(
        "customers",
        "olist_customers_dataset.csv",
        _cols(
            "customer_id customer_unique_id customer_zip_code_prefix customer_city customer_state"
        ),
        ("customer_id",),
        BatchRole.CHILD_OF_CUSTOMER,
        "customer_id",
    ),
    SourceTable(
        "products",
        "olist_products_dataset.csv",
        _cols(
            "product_id product_category_name product_name_lenght product_description_lenght "
            "product_photos_qty product_weight_g product_length_cm product_height_cm "
            "product_width_cm"
        ),
        ("product_id",),
        BatchRole.REFERENCE,
    ),
    SourceTable(
        "sellers",
        "olist_sellers_dataset.csv",
        _cols("seller_id seller_zip_code_prefix seller_city seller_state"),
        ("seller_id",),
        BatchRole.REFERENCE,
    ),
    SourceTable(
        "geolocation",
        "olist_geolocation_dataset.csv",
        _cols(
            "geolocation_zip_code_prefix geolocation_lat geolocation_lng "
            "geolocation_city geolocation_state"
        ),
        (),  # no natural key: many rows per zip code prefix
        BatchRole.REFERENCE,
    ),
    SourceTable(
        "product_category_name_translation",
        "product_category_name_translation.csv",
        _cols("product_category_name product_category_name_english"),
        ("product_category_name",),
        BatchRole.REFERENCE,
    ),
)

TABLE_BY_NAME: dict[str, SourceTable] = {t.name: t for t in TABLES}
FILENAMES: tuple[str, ...] = tuple(t.filename for t in TABLES)
