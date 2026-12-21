"""Synthetic Olist-shaped dataset with injected defects and a ground-truth file.

Every injected defect is written to ``ground_truth.csv`` with the table, the 1-based data row
number in the written file, the row key and the defect type. Each defect hits a different
order (or product/customer), so the expected count of every defect type is exact.

Usage:
    python -m ecommerce_elt.synthetic --out-dir data/raw/synthetic --orders 500 --seed 42
"""

from __future__ import annotations

import argparse
import csv
import random
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from ecommerce_elt.sources.olist import TABLE_BY_NAME

GROUND_TRUTH_FILE = "ground_truth.csv"
GROUND_TRUTH_COLUMNS = ("table", "row_number", "row_key", "defect")
TS = "%Y-%m-%d %H:%M:%S"
BR_TS = "%d/%m/%Y %H:%M:%S"

ORDER_STATUSES = ("delivered",) * 16 + ("shipped", "canceled", "invoiced", "unavailable")
PAYMENT_TYPES = ("credit_card", "boleto", "voucher", "debit_card")
STATES = ("SP", "RJ", "MG", "RS", "PR", "SC", "BA", "PE", "DF", "GO")
CITIES = {"SP": "sao paulo", "RJ": "rio de janeiro", "MG": "belo horizonte", "RS": "porto alegre",
          "PR": "curitiba", "SC": "florianopolis", "BA": "salvador", "PE": "recife",
          "DF": "brasilia", "GO": "goiania"}  # fmt: skip
CATEGORIES = {
    "beleza_saude": "health_beauty",
    "informatica_acessorios": "computers_accessories",
    "cama_mesa_banho": "bed_bath_table",
    "esporte_lazer": "sports_leisure",
    "moveis_decoracao": "furniture_decor",
    "utilidades_domesticas": "housewares",
    "relogios_presentes": "watches_gifts",
    "telefonia": "telephony",
    "brinquedos": "toys",
    "automotivo": "auto",
}
UNTRANSLATED_CATEGORY = "categoria_sem_traducao"

# defect type -> table it is recorded on
DEFECT_TABLES: dict[str, str] = {
    "invalid_status": "orders",
    "delivered_without_date": "orders",
    "delivered_before_purchase": "orders",
    "non_iso_timestamp": "orders",
    "orphan_customer": "orders",
    "negative_price": "order_items",
    "malformed_decimal": "order_items",
    "orphan_order_item": "order_items",
    "payment_mismatch": "order_payments",
    "review_score_out_of_range": "order_reviews",
    "duplicate_review": "order_reviews",
    "invalid_state": "customers",
    "category_without_translation": "products",
}
DEFECT_TYPES = tuple(DEFECT_TABLES)


def _id(rng: random.Random) -> str:
    return uuid.UUID(int=rng.getrandbits(128)).hex


def _money(value: float) -> str:
    return f"{value:.2f}"


class _Builder:
    """Holds the rows of every table while clean data is built and defects are injected."""

    def __init__(self, rng: random.Random):
        self.rng = rng
        self.rows: dict[str, list[dict]] = {name: [] for name in TABLE_BY_NAME}

    # ---- clean data -------------------------------------------------------------------
    def build_clean(self, n_orders: int, n_products: int, n_sellers: int) -> None:
        rng = self.rng
        for pt, en in CATEGORIES.items():
            self.rows["product_category_name_translation"].append(
                {"product_category_name": pt, "product_category_name_english": en}
            )
        zips: set[str] = set()
        for _ in range(n_sellers):
            state = rng.choice(STATES)
            zip_code = f"{rng.randint(1000, 99999):05d}"
            zips.add(f"{zip_code}|{state}")
            self.rows["sellers"].append({
                "seller_id": _id(rng),
                "seller_zip_code_prefix": zip_code,
                "seller_city": CITIES[state],
                "seller_state": state,
            })  # fmt: skip
        for _ in range(n_products):
            self.rows["products"].append({
                "product_id": _id(rng),
                "product_category_name": rng.choice(list(CATEGORIES)),
                "product_name_lenght": str(rng.randint(10, 60)),
                "product_description_lenght": str(rng.randint(50, 3000)),
                "product_photos_qty": str(rng.randint(1, 6)),
                "product_weight_g": str(rng.randint(100, 20000)),
                "product_length_cm": str(rng.randint(10, 100)),
                "product_height_cm": str(rng.randint(2, 100)),
                "product_width_cm": str(rng.randint(8, 100)),
            })  # fmt: skip

        unique_customers = [_id(rng) for _ in range(max(1, int(n_orders * 0.9)))]
        start = datetime(2017, 1, 1)
        for _ in range(n_orders):
            state = rng.choice(STATES)
            zip_code = f"{rng.randint(1000, 99999):05d}"
            zips.add(f"{zip_code}|{state}")
            customer_id = _id(rng)
            self.rows["customers"].append({
                "customer_id": customer_id,
                "customer_unique_id": rng.choice(unique_customers),
                "customer_zip_code_prefix": zip_code,
                "customer_city": CITIES[state],
                "customer_state": state,
            })  # fmt: skip
            order_id = _id(rng)
            status = rng.choice(ORDER_STATUSES)
            purchase = start + timedelta(seconds=rng.randint(0, 600 * 86400))
            approved = purchase + timedelta(minutes=rng.randint(5, 2880))
            carrier = approved + timedelta(hours=rng.randint(12, 96))
            delivered = carrier + timedelta(hours=rng.randint(24, 400))
            estimated = (purchase + timedelta(days=rng.randint(10, 30))).replace(
                hour=0, minute=0, second=0
            )
            self.rows["orders"].append({
                "order_id": order_id,
                "customer_id": customer_id,
                "order_status": status,
                "order_purchase_timestamp": purchase.strftime(TS),
                "order_approved_at": "" if status == "canceled" else approved.strftime(TS),
                "order_delivered_carrier_date":
                    carrier.strftime(TS) if status in ("delivered", "shipped") else "",
                "order_delivered_customer_date":
                    delivered.strftime(TS) if status == "delivered" else "",
                "order_estimated_delivery_date": estimated.strftime(TS),
            })  # fmt: skip
            for item_no in range(1, rng.randint(1, 3) + 1):
                product = rng.choice(self.rows["products"])
                seller = rng.choice(self.rows["sellers"])
                self.rows["order_items"].append({
                    "order_id": order_id,
                    "order_item_id": str(item_no),
                    "product_id": product["product_id"],
                    "seller_id": seller["seller_id"],
                    "shipping_limit_date": (purchase + timedelta(days=6)).strftime(TS),
                    "price": _money(rng.uniform(10, 500)),
                    "freight_value": _money(rng.uniform(5, 50)),
                })  # fmt: skip
            if status == "delivered":
                created = delivered + timedelta(days=1)
                self.rows["order_reviews"].append({
                    "review_id": _id(rng),
                    "order_id": order_id,
                    "review_score": str(rng.choice((1, 2, 3, 4, 4, 5, 5, 5))),
                    "review_comment_title": "",
                    "review_comment_message": rng.choice(("", "", "chegou no prazo, recomendo",
                                                          "produto otimo; entrega rapida")),
                    "review_creation_date": created.strftime("%Y-%m-%d 00:00:00"),
                    "review_answer_timestamp": (created + timedelta(hours=30)).strftime(TS),
                })  # fmt: skip
        for entry in sorted(zips):
            zip_code, state = entry.split("|")
            for _ in range(2):  # Olist has several coordinates per zip prefix
                self.rows["geolocation"].append({
                    "geolocation_zip_code_prefix": zip_code,
                    "geolocation_lat": f"{rng.uniform(-33, -3):.6f}",
                    "geolocation_lng": f"{rng.uniform(-60, -35):.6f}",
                    "geolocation_city": CITIES[state],
                    "geolocation_state": state,
                })  # fmt: skip

    def build_payments(self) -> None:
        """Payments match items + freight of each order (after item defects)."""
        rng = self.rng
        totals: dict[str, float] = {}
        for item in self.rows["order_items"]:
            value = float(item["price"].replace(",", ".")) + float(item["freight_value"])
            totals[item["order_id"]] = totals.get(item["order_id"], 0.0) + value
        for order in self.rows["orders"]:
            total = round(totals.get(order["order_id"], 0.0), 2)
            if total <= 0:
                continue
            parts = [total] if rng.random() < 0.85 or total < 20 else [round(total - 10, 2), 10.0]
            for seq, value in enumerate(parts, start=1):
                kind = rng.choice(PAYMENT_TYPES) if seq == 1 else "voucher"
                self.rows["order_payments"].append({
                    "order_id": order["order_id"],
                    "payment_sequential": str(seq),
                    "payment_type": kind,
                    "payment_installments": str(rng.randint(1, 10) if kind == "credit_card" else 1),
                    "payment_value": _money(value),
                })  # fmt: skip

    # ---- defects ----------------------------------------------------------------------
    def _mark(self, row: dict, defect: str) -> None:
        row["_defect"] = defect

    def inject_order_level(self, per_type: int) -> None:
        """Defects on orders and their items; each one on a different order."""
        rng = self.rng
        items_by_order: dict[str, list[dict]] = {}
        for item in self.rows["order_items"]:
            items_by_order.setdefault(item["order_id"], []).append(item)
        delivered = [o for o in self.rows["orders"] if o["order_status"] == "delivered"]
        others = [o for o in self.rows["orders"] if o["order_status"] != "delivered"]
        rng.shuffle(delivered)
        rng.shuffle(others)
        pool = delivered + others  # delivered first: two defect types need them

        def take(need_delivered: bool = False) -> dict:
            for i, order in enumerate(pool):
                if not need_delivered or order["order_status"] == "delivered":
                    return pool.pop(i)
            raise ValueError("not enough orders for the requested defects; raise --orders")

        for _ in range(per_type):
            o = take(need_delivered=True)
            o["order_delivered_customer_date"] = ""
            self._mark(o, "delivered_without_date")

            o = take(need_delivered=True)
            purchase = datetime.strptime(o["order_purchase_timestamp"], TS)
            o["order_delivered_customer_date"] = (purchase - timedelta(days=2)).strftime(TS)
            self._mark(o, "delivered_before_purchase")

            o = take()
            o["order_status"] = "unknown_status"
            self._mark(o, "invalid_status")

            o = take()
            purchase = datetime.strptime(o["order_purchase_timestamp"], TS)
            o["order_purchase_timestamp"] = purchase.strftime(BR_TS)
            self._mark(o, "non_iso_timestamp")

            o = take()
            o["customer_id"] = _id(rng)
            self._mark(o, "orphan_customer")

            item = items_by_order[take()["order_id"]][0]
            item["price"] = _money(-rng.uniform(0.01, 4.99))  # small, so totals stay > 0
            self._mark(item, "negative_price")

            item = items_by_order[take()["order_id"]][0]
            item["price"] = item["price"].replace(".", ",")
            self._mark(item, "malformed_decimal")

            template = items_by_order[take()["order_id"]][0]
            orphan = dict(template, order_id=_id(rng), order_item_id="1")
            orphan.pop("_defect", None)
            self._mark(orphan, "orphan_order_item")
            self.rows["order_items"].insert(rng.randrange(len(self.rows["order_items"])), orphan)
        self._reserved_orders = {o["order_id"] for o in self.rows["orders"]} - {
            o["order_id"] for o in pool
        }

    def inject_after_payments(self, per_type: int) -> None:
        """Defects on payments, reviews, customers and products."""
        rng = self.rng
        clean = lambda rows: [r for r in rows if "_defect" not in r]  # noqa: E731

        orders_with_one_payment = {}
        for p in self.rows["order_payments"]:
            orders_with_one_payment.setdefault(p["order_id"], []).append(p)
        candidates = [
            ps[0] for oid, ps in orders_with_one_payment.items()
            if oid not in self._reserved_orders
        ]  # fmt: skip
        for p in rng.sample(candidates, per_type):
            p["payment_value"] = _money(float(p["payment_value"]) + rng.choice((-1, 1)) * 15.5)
            self._mark(p, "payment_mismatch")

        reviews = clean(self.rows["order_reviews"])
        picked = rng.sample(reviews, 2 * per_type)
        for r in picked[:per_type]:
            r["review_score"] = rng.choice(("0", "6"))
            self._mark(r, "review_score_out_of_range")
        for r in picked[per_type:]:
            dup = {k: v for k, v in r.items() if k != "_defect"}
            self._mark(dup, "duplicate_review")
            self.rows["order_reviews"].insert(rng.randrange(len(self.rows["order_reviews"])), dup)

        for c in rng.sample(clean(self.rows["customers"]), per_type):
            c["customer_state"] = "XX"
            self._mark(c, "invalid_state")

        for p in rng.sample(clean(self.rows["products"]), per_type):
            p["product_category_name"] = UNTRANSLATED_CATEGORY
            self._mark(p, "category_without_translation")

    # ---- output -----------------------------------------------------------------------
    def write(self, out_dir: Path) -> list[dict]:
        out_dir.mkdir(parents=True, exist_ok=True)
        truth: list[dict] = []
        for name, table in TABLE_BY_NAME.items():
            with (out_dir / table.filename).open("w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=table.columns, extrasaction="ignore")
                writer.writeheader()
                for row_number, row in enumerate(self.rows[name], start=1):
                    writer.writerow(row)
                    if "_defect" in row:
                        key = "|".join(row[k] for k in table.key)
                        truth.append({"table": name, "row_number": row_number,
                                      "row_key": key, "defect": row["_defect"]})  # fmt: skip
        with (out_dir / GROUND_TRUTH_FILE).open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=GROUND_TRUTH_COLUMNS)
            writer.writeheader()
            writer.writerows(truth)
        return truth


def generate(
    out_dir: Path,
    n_orders: int = 500,
    seed: int = 42,
    defects_per_type: int = 3,
    n_products: int = 60,
    n_sellers: int = 15,
) -> list[dict]:
    """Write the 9 CSVs and ``ground_truth.csv`` to ``out_dir``; return the ground truth."""
    if defects_per_type < 0:
        raise ValueError("defects_per_type must be >= 0")
    builder = _Builder(random.Random(seed))
    builder.build_clean(n_orders, n_products, n_sellers)
    builder.inject_order_level(defects_per_type)
    builder.build_payments()
    builder.inject_after_payments(defects_per_type)
    return builder.write(out_dir)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, default=Path("data/raw/synthetic"))
    parser.add_argument("--orders", type=int, default=500)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--defects-per-type", type=int, default=3)
    args = parser.parse_args(argv)
    truth = generate(args.out_dir, args.orders, args.seed, args.defects_per_type)
    print(f"wrote {args.orders} orders and {len(truth)} injected defects to {args.out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
