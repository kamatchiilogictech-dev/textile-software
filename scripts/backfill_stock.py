"""One-time stock backfill script for tx_products.

Recalculates stock_qty for every active tx_products row as:
    new_stock_qty = current_stock_qty (which already includes _add_stock() additions)
                    - SUM(tx_sales_items.qty linked via matched_product_id across non-Cancelled orders)

Always backs up every active row's old stock_qty and proposed new stock_qty to
BACKFILL_LOG.md BEFORE applying any database updates.

Usage (run manually by user after reviewing):
    python scripts/backfill_stock.py            # Dry-run: writes BACKFILL_LOG.md, no DB changes
    python scripts/backfill_stock.py --apply    # Writes BACKFILL_LOG.md, then updates DB
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime
from decimal import Decimal

from dotenv import load_dotenv

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

load_dotenv(os.path.join(ROOT_DIR, ".env"))

DEFAULT_LOG_PATH = os.path.join(ROOT_DIR, "BACKFILL_LOG.md")


def _dec(val) -> Decimal:
    return Decimal(str(val if val is not None else 0)).quantize(Decimal("0.001"))


def compute_backfill_rows(products: list[dict], sales_items: list[dict]) -> list[dict]:
    """Compute old and new stock_qty for each active product using an in-memory dataset.

    Args:
        products: list of dicts with keys {id, code, stock_qty, is_deleted (optional, default 0)}.
        sales_items: list of dicts with keys {matched_product_id, qty, order_status}.

    Returns:
        List of dicts: {id, code, old_stock, sold_qty, new_stock}.
    """
    sold_by_pid: dict[int, Decimal] = {}
    for item in sales_items:
        pid = item.get("matched_product_id")
        status = (item.get("order_status") or "").strip()
        if pid is None or status == "Cancelled":
            continue
        sold_by_pid[int(pid)] = sold_by_pid.get(int(pid), Decimal("0.000")) + _dec(item.get("qty"))

    plan: list[dict] = []
    for prod in products:
        if prod.get("is_deleted", 0):
            continue
        pid = int(prod["id"])
        old_stock = _dec(prod.get("stock_qty"))
        sold_qty = sold_by_pid.get(pid, Decimal("0.000"))
        new_stock = old_stock - sold_qty
        plan.append({
            "id": pid,
            "code": prod.get("code") or "",
            "old_stock": old_stock,
            "sold_qty": sold_qty,
            "new_stock": new_stock,
        })
    return plan


def write_backfill_log(plan: list[dict], log_path: str = DEFAULT_LOG_PATH, applied: bool = False) -> None:
    """Write every active product's old and new stock_qty to BACKFILL_LOG.md."""
    mode_label = "APPLIED" if applied else "DRY-RUN (no DB changes made)"
    lines = [
        "# Stock Backfill Log (`BACKFILL_LOG.md`)",
        "",
        f"- **Generated at:** {datetime.now().isoformat(timespec='seconds')}",
        f"- **Mode:** {mode_label}",
        "",
        "| Product ID | Code | Old `stock_qty` | Deducted Sold Qty | New `stock_qty` |",
        "|---:|---|---:|---:|---:|",
    ]
    for row in plan:
        lines.append(
            f"| {row['id']} | {row['code']} | {row['old_stock']} | {row['sold_qty']} | {row['new_stock']} |"
        )
    lines.append("")
    with open(log_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))


def run_backfill(conn, log_path: str = DEFAULT_LOG_PATH, apply: bool = False) -> list[dict]:
    """Read active products and matched sales items from DB, write BACKFILL_LOG.md, optionally apply."""
    prod_rows = conn.execute(
        "SELECT id, code, stock_qty, is_deleted FROM tx_products WHERE is_deleted = 0 ORDER BY id"
    ).fetchall()
    sales_rows = conn.execute(
        """
        SELECT si.matched_product_id, si.qty, so.status AS order_status
        FROM tx_sales_items si
        JOIN tx_sales_orders so ON so.id = si.order_id
        WHERE si.matched_product_id IS NOT NULL
          AND ISNULL(so.status, '') <> 'Cancelled'
        """
    ).fetchall()

    products = [
        {"id": r["id"], "code": r["code"], "stock_qty": r["stock_qty"], "is_deleted": r["is_deleted"]}
        for r in prod_rows
    ]
    sales_items = [
        {
            "matched_product_id": r["matched_product_id"],
            "qty": r["qty"],
            "order_status": r["order_status"],
        }
        for r in sales_rows
    ]

    plan = compute_backfill_rows(products, sales_items)
    # Always back up old values to BACKFILL_LOG.md BEFORE changing anything.
    write_backfill_log(plan, log_path=log_path, applied=apply)

    if apply:
        try:
            for row in plan:
                if row["new_stock"] != row["old_stock"]:
                    conn.execute(
                        "UPDATE tx_products SET stock_qty = ? WHERE id = ? AND is_deleted = 0",
                        (row["new_stock"], row["id"]),
                    )
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    return plan


def main() -> int:
    parser = argparse.ArgumentParser(description="Backfill tx_products.stock_qty from matched sales.")
    parser.add_argument("--apply", action="store_true", help="Apply updates to the database after logging.")
    parser.add_argument("--log", default=DEFAULT_LOG_PATH, help="Path to BACKFILL_LOG.md.")
    args = parser.parse_args()

    import app as main_app

    conn = main_app.get_db()
    try:
        plan = run_backfill(conn, log_path=args.log, apply=args.apply)
    finally:
        conn.close()

    changed = sum(1 for r in plan if r["new_stock"] != r["old_stock"])
    print(f"Processed {len(plan)} active products ({changed} changed). Log written to {args.log}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
