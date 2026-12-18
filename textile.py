"""
Textile module for the iLogic Tech app (Flask blueprint).

Adds the Textile screens (Dashboard, Purchase, Sales, Fabric, Yarn, Production,
Dyeing, Fabric Design Preview) on top of the existing Tailor app without
touching its 16k-line app.py logic.

Hook-up (see README): in app.py add
    import textile
    textile.init_app(app, get_db)
before the `if __name__ == "__main__":` block.

Tables are prefixed `tx_` and are created automatically on the first visit to
any /textile/* page. Suppliers re-use the existing `vendors` table.
"""
from __future__ import annotations

import os
import re
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation, localcontext

from flask import Blueprint, abort, redirect, render_template, request, url_for

bp = Blueprint("textile", __name__, url_prefix="/textile")

_get_db = None
_tables_ready = False

SALES_STATUSES = ["Pending", "Processing", "Shipped", "Delivered", "Cancelled"]
PURCHASE_STATUSES = ["Ordered", "Received", "Cancelled"]
UOMS = ["mts", "kg", "pcs", "yds"]
FABRIC_CATEGORIES = ["Cotton", "Silk", "Polyester", "Linen", "Denim", "Wool", "Other"]


def init_app(app, get_db) -> None:
    """Register the blueprint. `get_db` is app.py's existing connection factory."""
    global _get_db
    _get_db = get_db
    app.register_blueprint(bp)


def db():
    return _get_db()


# --------------------------------------------------------------------------- #
# Helpers / template filters
# --------------------------------------------------------------------------- #
def _dec(value, default="0") -> Decimal:
    try:
        return Decimal(str(value).replace(",", "").strip() or default)
    except (InvalidOperation, ValueError):
        return Decimal(default)


def _f(value) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _parse_date(value, fallback=None):
    try:
        return datetime.strptime(str(value).strip()[:10], "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return fallback if fallback is not None else date.today()


def _parse_form_date(value, label: str, default=None):
    value = (value or "").strip()
    if not value:
        return default if default is not None else date.today()
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError(f"{label} must be a valid date.") from None


@bp.app_template_filter("inr")
def inr(value, decimals: int = 0) -> str:
    """Indian digit grouping: 374680 -> 3,74,680"""
    n = _dec(value)
    neg = n < 0
    n = abs(n)
    ip, _, fp = f"{n:.{int(decimals)}f}".partition(".")
    if len(ip) > 3:
        head, tail, parts = ip[:-3], ip[-3:], []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        ip = ",".join(parts + [tail])
    return ("-" if neg else "") + ip + (("." + fp) if fp else "")


@bp.app_template_filter("dmy")
def dmy(value) -> str:
    if not value:
        return "-"
    if isinstance(value, str):
        value = _parse_date(value)
    try:
        return value.strftime("%d-%m-%Y")
    except Exception:
        return str(value)


@bp.app_template_filter("slug")
def slug(value) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(value or "").lower()).strip("-")


def _pct_change(cur: float, prev: float):
    if not prev:
        return None
    return round((cur - prev) / prev * 100)


def _month_start(d: date) -> date:
    return d.replace(day=1)


def _add_months(d: date, n: int) -> date:
    y, m = divmod(d.year * 12 + (d.month - 1) + n, 12)
    return date(y, m + 1, 1)


# --------------------------------------------------------------------------- #
# Schema
# --------------------------------------------------------------------------- #
_SCHEMA = [
    """IF OBJECT_ID('tx_products','U') IS NULL CREATE TABLE tx_products (
        id INT IDENTITY(1,1) PRIMARY KEY,
        code NVARCHAR(50), name NVARCHAR(255) NOT NULL,
        fabric_type NVARCHAR(100), category NVARCHAR(100), color NVARCHAR(100),
        uom NVARCHAR(20) DEFAULT 'mts', rate DECIMAL(18,2) DEFAULT 0,
        stock_qty DECIMAL(18,3) DEFAULT 0, is_deleted BIT NOT NULL DEFAULT 0,
        created_at DATETIME2 NOT NULL DEFAULT SYSDATETIME())""",
    """IF OBJECT_ID('tx_purchases','U') IS NULL CREATE TABLE tx_purchases (
        id INT IDENTITY(1,1) PRIMARY KEY,
        po_no NVARCHAR(50) NOT NULL, vendor_id INT NULL, supplier_name NVARCHAR(255),
        purchase_date DATE NOT NULL, total_amount DECIMAL(18,2) NOT NULL DEFAULT 0,
        status NVARCHAR(30) NOT NULL DEFAULT 'Ordered',
        created_at DATETIME2 NOT NULL DEFAULT SYSDATETIME())""",
    """IF OBJECT_ID('tx_purchase_items','U') IS NULL CREATE TABLE tx_purchase_items (
        id INT IDENTITY(1,1) PRIMARY KEY, purchase_id INT NOT NULL,
        product NVARCHAR(255), fabric_type NVARCHAR(100), color NVARCHAR(100),
        qty DECIMAL(18,3) NOT NULL DEFAULT 0, uom NVARCHAR(20),
        rate DECIMAL(18,2) NOT NULL DEFAULT 0, amount DECIMAL(18,2) NOT NULL DEFAULT 0)""",
    """IF OBJECT_ID('tx_sales_orders','U') IS NULL CREATE TABLE tx_sales_orders (
        id INT IDENTITY(1,1) PRIMARY KEY,
        order_no NVARCHAR(50) NOT NULL, customer_name NVARCHAR(255) NOT NULL,
        order_date DATE NOT NULL, total_amount DECIMAL(18,2) NOT NULL DEFAULT 0,
        status NVARCHAR(30) NOT NULL DEFAULT 'Pending',
        inventory_applied BIT NOT NULL DEFAULT 0,
        created_at DATETIME2 NOT NULL DEFAULT SYSDATETIME())""",
    """IF OBJECT_ID('tx_sales_items','U') IS NULL CREATE TABLE tx_sales_items (
        id INT IDENTITY(1,1) PRIMARY KEY, order_id INT NOT NULL,
        product NVARCHAR(255), product_id INT NULL, qty DECIMAL(18,3) NOT NULL DEFAULT 0,
        rate DECIMAL(18,2) NOT NULL DEFAULT 0, amount DECIMAL(18,2) NOT NULL DEFAULT 0)""",
    """IF OBJECT_ID('tx_sales_orders','U') IS NOT NULL AND COL_LENGTH('tx_sales_orders','inventory_applied') IS NULL
       ALTER TABLE tx_sales_orders ADD inventory_applied BIT NOT NULL
       CONSTRAINT DF_tx_sales_orders_inventory_applied DEFAULT (0)""",
    """IF OBJECT_ID('tx_sales_items','U') IS NOT NULL AND COL_LENGTH('tx_sales_items','product_id') IS NULL
       ALTER TABLE tx_sales_items ADD product_id INT NULL""",
    """IF OBJECT_ID('tx_yarns','U') IS NULL CREATE TABLE tx_yarns (
        id INT IDENTITY(1,1) PRIMARY KEY, code NVARCHAR(50),
        yarn_type NVARCHAR(100) NOT NULL, yarn_count NVARCHAR(50), color NVARCHAR(100),
        qty_kg DECIMAL(18,3) DEFAULT 0, supplier NVARCHAR(255), rate DECIMAL(18,2) DEFAULT 0,
        created_at DATETIME2 NOT NULL DEFAULT SYSDATETIME())""",
    """IF OBJECT_ID('tx_production','U') IS NULL CREATE TABLE tx_production (
        id INT IDENTITY(1,1) PRIMARY KEY, code NVARCHAR(50),
        product NVARCHAR(255) NOT NULL, stage NVARCHAR(50), qty DECIMAL(18,3) DEFAULT 0,
        status NVARCHAR(30) DEFAULT 'Planned', start_date DATE NULL, end_date DATE NULL,
        created_at DATETIME2 NOT NULL DEFAULT SYSDATETIME())""",
    """IF OBJECT_ID('tx_dyeing','U') IS NULL CREATE TABLE tx_dyeing (
        id INT IDENTITY(1,1) PRIMARY KEY, code NVARCHAR(50),
        fabric NVARCHAR(255) NOT NULL, color NVARCHAR(100), qty DECIMAL(18,3) DEFAULT 0,
        dye_house NVARCHAR(255), status NVARCHAR(30) DEFAULT 'Pending', dye_date DATE NULL,
        created_at DATETIME2 NOT NULL DEFAULT SYSDATETIME())""",
]


def ensure_tables() -> None:
    conn = db()
    try:
        for stmt in _SCHEMA:
            conn.execute(stmt)
        conn.commit()
    finally:
        conn.close()


@bp.before_app_request
def _ensure_tables_once():
    global _tables_ready
    if _tables_ready or not (request.endpoint or "").startswith("textile."):
        return None
    ensure_tables()
    _tables_ready = True
    return None


# --------------------------------------------------------------------------- #
# Dashboard
# --------------------------------------------------------------------------- #
def _sum(conn, sql: str, params=()) -> float:
    row = conn.execute(sql, params).fetchone()
    return _f(row["s"]) if row else 0.0


@bp.route("/dashboard")
def dashboard():
    conn = db()
    today = date.today()
    m0 = _month_start(today)
    m_prev = _add_months(m0, -1)
    m_next = _add_months(m0, 1)

    def purchases_between(a, b):
        return _sum(conn, "SELECT ISNULL(SUM(total_amount),0) AS s FROM tx_purchases "
                          "WHERE status <> 'Cancelled' AND purchase_date >= ? AND purchase_date < ?", (a, b))

    def sales_between(a, b):
        return _sum(conn, "SELECT ISNULL(SUM(total_amount),0) AS s FROM tx_sales_orders "
                          "WHERE status <> 'Cancelled' AND order_date >= ? AND order_date < ?", (a, b))

    total_purchase = _sum(conn, "SELECT ISNULL(SUM(total_amount),0) AS s FROM tx_purchases WHERE status <> 'Cancelled'")
    total_sales = _sum(conn, "SELECT ISNULL(SUM(total_amount),0) AS s FROM tx_sales_orders WHERE status <> 'Cancelled'")
    p_cur, p_prev = purchases_between(m0, m_next), purchases_between(m_prev, m0)
    s_cur, s_prev = sales_between(m0, m_next), sales_between(m_prev, m0)
    open_sales_orders = _sum(
        conn,
        "SELECT COUNT(*) AS s FROM tx_sales_orders "
        "WHERE status IN ('Pending', 'Processing', 'Shipped')",
    )
    pending_purchases = _sum(
        conn,
        "SELECT COUNT(*) AS s FROM tx_purchases WHERE status = 'Ordered'",
    )
    production_in_progress = _sum(
        conn,
        "SELECT COUNT(*) AS s FROM tx_production WHERE status = 'In Progress'",
    )
    dyeing_queue = _sum(
        conn,
        "SELECT COUNT(*) AS s FROM tx_dyeing WHERE status IN ('Pending', 'In Dyeing')",
    )
    low_stock_fabrics = _sum(
        conn,
        "SELECT COUNT(*) AS s FROM tx_products WHERE is_deleted = 0 AND ISNULL(stock_qty,0) <= 5",
    )

    kpis = [
        {"label": "Total Purchase", "value": total_purchase, "icon": "bi-cart3", "change": _pct_change(p_cur, p_prev),
         "href": url_for("textile.purchase_list")},
        {"label": "Total Sales", "value": total_sales, "icon": "bi-bar-chart-fill", "change": _pct_change(s_cur, s_prev),
         "href": url_for("textile.sales_list")},
        {"label": "This Month Sales", "value": s_cur, "icon": "bi-pie-chart-fill", "change": _pct_change(s_cur, s_prev),
         "href": url_for("textile.sales_list")},
        {"label": "Open Sales Orders", "value": int(open_sales_orders), "icon": "bi-box-arrow-in-down-right",
         "format": "count", "hint": "Awaiting fulfilment", "href": url_for("textile.sales_list")},
        {"label": "Pending Purchases", "value": int(pending_purchases), "icon": "bi-truck",
         "format": "count", "hint": "Awaiting receipt", "href": url_for("textile.purchase_list")},
        {"label": "Production In Progress", "value": int(production_in_progress), "icon": "bi-building-gear",
         "format": "count", "hint": "Active production batches",
         "href": url_for("textile.master_list", kind="production")},
        {"label": "Dyeing Queue", "value": int(dyeing_queue), "icon": "bi-droplet-half",
         "format": "count", "hint": "Pending or in dyeing",
         "href": url_for("textile.master_list", kind="dyeing")},
        {"label": "Low Stock Fabrics", "value": int(low_stock_fabrics), "icon": "bi-exclamation-triangle",
         "format": "count", "hint": "5 units or fewer",
         "href": url_for("textile.master_list", kind="fabrics")},
    ]

    # Purchase overview: last 6 months, each bar vs the month before it.
    first = _add_months(m0, -6)
    rows = conn.execute(
        "SELECT CONVERT(VARCHAR(7), purchase_date, 23) AS ym, SUM(total_amount) AS s FROM tx_purchases "
        "WHERE status <> 'Cancelled' AND purchase_date >= ? AND purchase_date < ? "
        "GROUP BY CONVERT(VARCHAR(7), purchase_date, 23)", (first, m_next)).fetchall()
    by_month = {r["ym"]: _f(r["s"]) for r in rows}
    labels, this_m, last_m = [], [], []
    for i in range(-5, 1):
        d = _add_months(m0, i)
        labels.append(d.strftime("%b"))
        this_m.append(by_month.get(d.strftime("%Y-%m"), 0))
        last_m.append(by_month.get(_add_months(d, -1).strftime("%Y-%m"), 0))

    # Stock by category
    cats = conn.execute(
        "SELECT ISNULL(NULLIF(category,''),'Other') AS cat, SUM(stock_qty) AS qty "
        "FROM tx_products WHERE is_deleted = 0 GROUP BY ISNULL(NULLIF(category,''),'Other') "
        "HAVING SUM(stock_qty) > 0 ORDER BY SUM(stock_qty) DESC").fetchall()
    total_qty = sum(_f(c["qty"]) for c in cats) or 1
    stock = [{"name": c["cat"], "qty": _f(c["qty"]), "pct": round(_f(c["qty"]) / total_qty * 100)} for c in cats]
    cnt = conn.execute("SELECT COUNT(*) AS n, SUM(CASE WHEN stock_qty > 0 THEN 1 ELSE 0 END) AS ins "
                       "FROM tx_products WHERE is_deleted = 0").fetchone()
    in_stock_pct = round(_f(cnt["ins"]) / _f(cnt["n"]) * 100) if cnt and _f(cnt["n"]) else 0

    recent = conn.execute(
        "SELECT TOP 5 id, order_no, customer_name, order_date, total_amount, status "
        "FROM tx_sales_orders ORDER BY order_date DESC, id DESC").fetchall()
    conn.close()

    return render_template(
        "textile_dashboard.html", title="Dashboard", kpis=kpis, labels=labels, this_m=this_m, last_m=last_m,
        stock=stock, in_stock_pct=in_stock_pct, recent=recent)


# --------------------------------------------------------------------------- #
# Shared: line-item parsing
# --------------------------------------------------------------------------- #
def _parse_items(form, fields: list[str]) -> list[dict]:
    """Read parallel arrays (product[], qty[], rate[] ...) into a list of dicts."""
    cols = {f: form.getlist(f + "[]") for f in fields}
    n = max((len(v) for v in cols.values()), default=0)
    items = []
    for i in range(n):
        row = {f: (cols[f][i].strip() if i < len(cols[f]) else "") for f in fields}
        if not row.get("product"):
            if any(row.values()):
                raise ValueError("Each item row must include a product.")
            continue
        qty = _validated_decimal(row.get("qty"), "Quantity", positive=True, scale=3)
        rate = _validated_decimal(row.get("rate"), "Rate", scale=2)
        amount = _line_amount(qty, rate)
        row["qty"], row["rate"], row["amount"] = qty, rate, amount
        items.append(row)
    return items


def _decimal_max(scale: int) -> Decimal:
    return Decimal(10) ** (18 - scale) - Decimal(10) ** (-scale)


def _line_amount(quantity: Decimal, rate: Decimal) -> Decimal:
    with localcontext() as context:
        context.prec = 40
        amount = (quantity * rate).quantize(Decimal("0.01"))
    if amount > _decimal_max(2):
        raise ValueError("Item amount exceeds the supported limit.")
    return amount


def _validated_decimal(value, label: str, positive: bool = False, scale: int = 2) -> Decimal:
    try:
        number = Decimal(str(value).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        raise ValueError(f"{label} must be a valid number.") from None
    if not number.is_finite() or number < 0 or (positive and number <= 0):
        qualifier = "greater than zero" if positive else "zero or greater"
        raise ValueError(f"{label} must be {qualifier}.")
    if number > _decimal_max(scale):
        raise ValueError(f"{label} exceeds the supported limit.")
    quantum = Decimal(1).scaleb(-scale)
    if number != number.quantize(quantum):
        raise ValueError(f"{label} supports at most {scale} decimal places.")
    return number.quantize(quantum)


def _parse_sales_items(form) -> list[dict]:
    cols = {name: form.getlist(name + "[]") for name in ("product_id", "qty", "rate")}
    count = max((len(values) for values in cols.values()), default=0)
    items = []
    for index in range(count):
        row = {
            name: values[index].strip() if index < len(values) else ""
            for name, values in cols.items()
        }
        if not any(row.values()):
            continue
        try:
            product_id = int(row["product_id"])
        except (TypeError, ValueError):
            raise ValueError("Select a fabric variant for every sales item.") from None
        if product_id < 1:
            raise ValueError("Select a valid fabric variant for every sales item.")
        qty = _validated_decimal(row["qty"], "Quantity", positive=True, scale=3)
        rate = _validated_decimal(row["rate"], "Rate", scale=2)
        amount = _line_amount(qty, rate)
        items.append({
            "product_id": product_id,
            "qty": qty,
            "rate": rate,
            "amount": amount,
        })
    return items


class StockValidationError(ValueError):
    pass


def _apply_sales_stock(conn, items: list[dict]) -> None:
    quantities = {}
    for item in items:
        product_id = item.get("product_id")
        if not product_id:
            raise StockValidationError("Each delivered sales item must be linked to a fabric variant.")
        quantities[product_id] = quantities.get(product_id, Decimal("0")) + item["qty"]

    locked_products = {}
    for product_id in sorted(quantities):
        row = conn.execute(
            "SELECT name, stock_qty, uom FROM tx_products WITH (UPDLOCK, HOLDLOCK) "
            "WHERE id = ? AND is_deleted = 0",
            (product_id,),
        ).fetchone()
        if not row:
            raise StockValidationError("A selected fabric variant is no longer available.")
        available = _dec(row["stock_qty"])
        required = quantities[product_id]
        if available < required:
            raise StockValidationError(
                f"Insufficient stock for {row['name']} ({available:g} {row['uom'] or 'units'} available)."
            )
        locked_products[product_id] = required

    for product_id, quantity in locked_products.items():
        conn.execute(
            "UPDATE tx_products SET stock_qty = ISNULL(stock_qty,0) - ? WHERE id = ?",
            (quantity, product_id),
        )


def _restore_sales_stock(conn, order_id: int) -> None:
    items = conn.execute(
        "SELECT product_id, qty FROM tx_sales_items WHERE order_id = ? ORDER BY product_id",
        (order_id,),
    ).fetchall()
    quantities = {}
    for item in items:
        product_id = item["product_id"]
        if product_id is None:
            raise StockValidationError(
                "This delivered order contains legacy items without fabric links; stock was not changed."
            )
        quantities[product_id] = quantities.get(product_id, Decimal("0")) + _dec(item["qty"])

    for product_id in sorted(quantities):
        row = conn.execute(
            "SELECT id FROM tx_products WITH (UPDLOCK, HOLDLOCK) WHERE id = ?",
            (product_id,),
        ).fetchone()
        if not row:
            raise StockValidationError(
                "A fabric variant linked to this delivered order no longer exists; stock was not changed."
            )
    for product_id, quantity in quantities.items():
        conn.execute(
            "UPDATE tx_products SET stock_qty = ISNULL(stock_qty,0) + ? WHERE id = ?",
            (quantity, product_id),
        )


def _next_seq(conn, table: str, column: str, pattern: str) -> int:
    best = 0
    for r in conn.execute(
        f"SELECT {column} AS v FROM {table} WITH (UPDLOCK, HOLDLOCK)"
    ).fetchall():
        m = re.search(pattern, str(r["v"] or ""))
        if m:
            best = max(best, int(m.group(1)))
    return best + 1


# --------------------------------------------------------------------------- #
# Sales orders
# --------------------------------------------------------------------------- #
@bp.route("/sales")
def sales_list():
    q = (request.args.get("q") or "").strip()
    status = (request.args.get("status") or "").strip()
    per = request.args.get("per", "10")
    per = int(per) if per in ("10", "25", "50", "100") else 10
    page_arg = str(request.args.get("page", "1"))
    page = max(int(page_arg), 1) if page_arg.isdigit() else 1

    where, params = ["1=1"], []
    if q:
        where.append("(order_no LIKE ? OR customer_name LIKE ?)")
        params += [f"%{q}%", f"%{q}%"]
    if status in SALES_STATUSES:
        where.append("status = ?")
        params.append(status)
    clause = " AND ".join(where)

    conn = db()
    total = int(conn.execute(f"SELECT COUNT(*) AS n FROM tx_sales_orders WHERE {clause}", params).fetchone()["n"])
    pages = max((total + per - 1) // per, 1)
    page = min(page, pages)
    rows = conn.execute(
        f"SELECT id, order_no, customer_name, order_date, total_amount, status FROM tx_sales_orders "
        f"WHERE {clause} ORDER BY order_date DESC, id DESC OFFSET ? ROWS FETCH NEXT ? ROWS ONLY",
        params + [(page - 1) * per, per]).fetchall()
    conn.close()
    return render_template("tx_sales_orders.html", title="Sales Orders", orders=rows, q=q, status=status,
                           statuses=SALES_STATUSES, per=per, page=page, pages=pages, total=total,
                           start=(page - 1) * per)


def _sales_form(order_id: int | None):
    conn = db()
    order, items, error = None, [], None
    if order_id:
        lock_hint = " WITH (UPDLOCK, HOLDLOCK)" if request.method == "POST" else ""
        order = conn.execute(
            f"SELECT * FROM tx_sales_orders{lock_hint} WHERE id = ?",
            (order_id,),
        ).fetchone()
        if not order:
            conn.close()
            abort(404)
        items = conn.execute(
            "SELECT i.*, p.code, p.fabric_type, p.color, p.uom FROM tx_sales_items i "
            "LEFT JOIN tx_products p ON p.id = i.product_id "
            "WHERE i.order_id = ? ORDER BY i.id",
            (order_id,),
        ).fetchall()

    products = conn.execute(
        "SELECT id, code, name, fabric_type, color, uom, rate, stock_qty "
        "FROM tx_products WHERE is_deleted = 0 ORDER BY name, fabric_type, color, id"
    ).fetchall()
    product_map = {int(product["id"]): product for product in products}

    if request.method == "POST":
        customer = (request.form.get("customer_name") or "").strip()
        requested_status = request.form.get("status")
        status = requested_status if requested_status in SALES_STATUSES else "Pending"
        try:
            odate = _parse_form_date(request.form.get("order_date"), "Order date")
        except ValueError as exc:
            odate = date.today()
            error = str(exc)
        if requested_status not in SALES_STATUSES:
            error = error or "Select a valid sales order status."
        try:
            new_items = _parse_sales_items(request.form)
        except ValueError as exc:
            new_items = []
            error = error or str(exc)
        if not customer:
            error = error or "Customer name is required."
        elif not new_items:
            error = error or "Add at least one item."
        if not error:
            selected_ids = {item["product_id"] for item in new_items}
            if selected_ids.difference(product_map):
                error = "Select a fabric variant that is still available."
            else:
                for item in new_items:
                    product = product_map[item["product_id"]]
                    item["product"] = product["name"]
                    item["uom"] = product["uom"]
                total = sum((item["amount"] for item in new_items), Decimal("0"))
                if total > _decimal_max(2):
                    error = "Sales total exceeds the supported limit."

        if not error:
            total = sum(i["amount"] for i in new_items)
            inventory_applied = bool(order and order["inventory_applied"])
            try:
                if inventory_applied:
                    _restore_sales_stock(conn, order_id)

                if order_id:
                    conn.execute(
                        "UPDATE tx_sales_orders SET customer_name=?, order_date=?, status=?, total_amount=?, "
                        "inventory_applied=0 WHERE id=?",
                        (customer, odate, status, total, order_id),
                    )
                    conn.execute("DELETE FROM tx_sales_items WHERE order_id = ?", (order_id,))
                    oid = order_id
                else:
                    n = _next_seq(conn, "tx_sales_orders", "order_no", r"(\d+)$")
                    order_no = f"SO-{max(n, 1001)}"
                    cur = conn.execute(
                        "INSERT INTO tx_sales_orders "
                        "(order_no, customer_name, order_date, total_amount, status, inventory_applied) "
                        "VALUES (?,?,?,?,?,0)",
                        (order_no, customer, odate, total, status),
                    )
                    oid = cur.lastrowid
                for item in new_items:
                    conn.execute(
                        "INSERT INTO tx_sales_items (order_id, product, product_id, qty, rate, amount) "
                        "VALUES (?,?,?,?,?,?)",
                        (oid, item["product"], item["product_id"], item["qty"], item["rate"], item["amount"]),
                    )
                if status == "Delivered":
                    _apply_sales_stock(conn, new_items)
                    conn.execute("UPDATE tx_sales_orders SET inventory_applied=1 WHERE id=?", (oid,))
                conn.commit()
                conn.close()
                return redirect(url_for("textile.sales_list"))
            except StockValidationError as exc:
                conn.rollback()
                error = str(exc)
            items = new_items
        elif request.method == "POST":
            items = new_items or [
                {
                    "product_id": product_id,
                    "qty": qty,
                    "rate": rate,
                }
                for product_id, qty, rate in zip(
                    request.form.getlist("product_id[]"),
                    request.form.getlist("qty[]"),
                    request.form.getlist("rate[]"),
                )
            ]

    customers = conn.execute("SELECT DISTINCT customer_name FROM tx_sales_orders ORDER BY customer_name").fetchall()
    next_no = None
    if not order_id:
        n = _next_seq(conn, "tx_sales_orders", "order_no", r"(\d+)$")
        next_no = f"SO-{max(n, 1001)}"
    conn.close()
    return render_template("tx_sales_form.html", title="Sales Order", order=order, items=items, error=error,
                           products=products, customers=customers, statuses=SALES_STATUSES,
                           next_no=next_no, today=date.today().isoformat())


@bp.route("/sales/new", methods=["GET", "POST"])
def sales_new():
    return _sales_form(None)


@bp.route("/sales/<int:order_id>/edit", methods=["GET", "POST"])
def sales_edit(order_id):
    return _sales_form(order_id)


@bp.route("/sales/<int:order_id>")
def sales_view(order_id):
    conn = db()
    order = conn.execute("SELECT * FROM tx_sales_orders WHERE id = ?", (order_id,)).fetchone()
    if not order:
        conn.close()
        abort(404)
    items = conn.execute(
        "SELECT i.*, p.code, p.fabric_type, p.color, p.uom FROM tx_sales_items i "
        "LEFT JOIN tx_products p ON p.id = i.product_id "
        "WHERE i.order_id = ? ORDER BY i.id",
        (order_id,),
    ).fetchall()
    conn.close()
    return render_template("tx_sales_view.html", title=order["order_no"], order=order, items=items,
                           statuses=SALES_STATUSES, error=request.args.get("error"))


@bp.route("/sales/<int:order_id>/status", methods=["POST"])
def sales_status(order_id):
    status = request.form.get("status")
    if status not in SALES_STATUSES:
        abort(400, description="Invalid sales order status.")
    conn = db()
    order = conn.execute(
        "SELECT id, inventory_applied FROM tx_sales_orders WITH (UPDLOCK, HOLDLOCK) WHERE id = ?",
        (order_id,),
    ).fetchone()
    if not order:
        conn.close()
        abort(404)
    inventory_applied = bool(order["inventory_applied"])
    try:
        if status == "Delivered" and not inventory_applied:
            items = conn.execute(
                "SELECT product_id, qty FROM tx_sales_items WHERE order_id = ?",
                (order_id,),
            ).fetchall()
            _apply_sales_stock(conn, items)
            inventory_applied = True
        elif status != "Delivered" and inventory_applied:
            _restore_sales_stock(conn, order_id)
            inventory_applied = False
        conn.execute(
            "UPDATE tx_sales_orders SET status = ?, inventory_applied = ? WHERE id = ?",
            (status, int(inventory_applied), order_id),
        )
        conn.commit()
    except StockValidationError as exc:
        conn.rollback()
        conn.close()
        return redirect(url_for("textile.sales_view", order_id=order_id, error=str(exc)))
    conn.close()
    return redirect(url_for("textile.sales_view", order_id=order_id))


@bp.route("/sales/<int:order_id>/delete", methods=["POST"])
def sales_delete(order_id):
    conn = db()
    order = conn.execute(
        "SELECT inventory_applied FROM tx_sales_orders WITH (UPDLOCK, HOLDLOCK) WHERE id = ?",
        (order_id,),
    ).fetchone()
    if not order:
        conn.close()
        abort(404)
    try:
        if order["inventory_applied"]:
            _restore_sales_stock(conn, order_id)
        conn.execute("DELETE FROM tx_sales_items WHERE order_id = ?", (order_id,))
        conn.execute("DELETE FROM tx_sales_orders WHERE id = ?", (order_id,))
        conn.commit()
    except StockValidationError:
        conn.rollback()
        conn.close()
        raise
    conn.close()
    return redirect(url_for("textile.sales_list"))


# --------------------------------------------------------------------------- #
# Purchase orders
# --------------------------------------------------------------------------- #
@bp.route("/purchases/new", methods=["GET", "POST"])
def purchase_new():
    conn = db()
    error, items = None, []
    vendors = conn.execute("SELECT id, name FROM vendors ORDER BY name").fetchall()
    year = date.today().year
    seq = _next_seq(conn, "tx_purchases", "po_no", rf"PO-{year}-(\d+)$")
    po_no = f"PO-{year}-{seq:03d}"

    if request.method == "POST":
        vendor_id = request.form.get("vendor_id") or None
        po_no = (request.form.get("po_no") or po_no).strip()
        try:
            pdate = _parse_form_date(request.form.get("purchase_date"), "Purchase date")
        except ValueError as exc:
            pdate = date.today()
            error = str(exc)
        try:
            items = _parse_items(request.form, ["product", "fabric_type", "color", "qty", "uom", "rate"])
        except ValueError as exc:
            columns = ("product", "fabric_type", "color", "qty", "uom", "rate")
            values = {name: request.form.getlist(name + "[]") for name in columns}
            count = max((len(column) for column in values.values()), default=0)
            items = [
                {name: column[index] if index < len(column) else "" for name, column in values.items()}
                for index in range(count)
            ]
            error = error or str(exc)
        if not error and any(item.get("uom") not in UOMS for item in items):
            error = "Select a valid unit of measure for every purchase item."
        supplier = ""
        if vendor_id and str(vendor_id).isdigit():
            v = conn.execute("SELECT name FROM vendors WHERE id = ?", (int(vendor_id),)).fetchone()
            supplier = v["name"] if v else ""
        else:
            vendor_id = None
        if not supplier:
            error = error or "Please select a supplier."
        elif not items:
            error = error or "Add at least one purchase item."
        elif conn.execute("SELECT 1 AS x FROM tx_purchases WHERE po_no = ?", (po_no,)).fetchone():
            error = error or f"Invoice / PO number {po_no} already exists."
        total = sum((item.get("amount", Decimal("0")) for item in items), Decimal("0"))
        if not error and total > _decimal_max(2):
            error = error or "Purchase total exceeds the supported limit."
        if not error:
            cur = conn.execute("INSERT INTO tx_purchases (po_no, vendor_id, supplier_name, purchase_date, total_amount, status) "
                               "VALUES (?,?,?,?,?,'Received')", (po_no, vendor_id, supplier, pdate, total))
            pid = cur.lastrowid
            for it in items:
                uom = it.get("uom") if it.get("uom") in UOMS else "mts"
                conn.execute("INSERT INTO tx_purchase_items (purchase_id, product, fabric_type, color, qty, uom, rate, amount) "
                             "VALUES (?,?,?,?,?,?,?,?)",
                             (pid, it["product"], it.get("fabric_type"), it.get("color"), it["qty"], uom, it["rate"], it["amount"]))
                _add_stock(conn, it, uom)
            conn.commit()
            conn.close()
            return redirect(url_for("textile.purchase_view", purchase_id=pid))
    conn.close()
    return render_template("tx_purchase_form.html", title="Purchase Order", vendors=vendors, po_no=po_no,
                           items=items, error=error, uoms=UOMS, today=date.today().isoformat(),
                           sel_vendor=request.form.get("vendor_id", ""))


def _add_stock(conn, it: dict, uom: str) -> None:
    """Receiving a purchase adds to (or creates) the fabric in stock."""
    ftype = (it.get("fabric_type") or "").strip()
    color = (it.get("color") or "").strip()
    row = conn.execute("SELECT id FROM tx_products WITH (UPDLOCK, HOLDLOCK) WHERE is_deleted = 0 AND name = ? "
                       "AND ISNULL(fabric_type,'') = ? AND ISNULL(color,'') = ? AND ISNULL(uom,'mts') = ?",
                       (it["product"], ftype, color, uom)).fetchone()
    if row:
        conn.execute("UPDATE tx_products SET stock_qty = ISNULL(stock_qty,0) + ?, rate = ? WHERE id = ?",
                     (it["qty"], it["rate"], row["id"]))
        return
    nxt = _next_seq(conn, "tx_products", "code", r"(\d+)$")
    category = next((c for c in FABRIC_CATEGORIES if c.lower() == ftype.lower()), "Other" if ftype else "Other")
    conn.execute("INSERT INTO tx_products (code, name, fabric_type, category, color, uom, rate, stock_qty) VALUES (?,?,?,?,?,?,?,?)",
                 (f"FAB-{nxt:04d}", it["product"], ftype, category, color, uom, it["rate"], it["qty"]))


@bp.route("/purchases")
def purchase_list():
    d_from, d_to = request.args.get("from", ""), request.args.get("to", "")
    where, params = ["status <> 'Cancelled'"], []
    if d_from:
        where.append("purchase_date >= ?")
        try:
            params.append(_parse_form_date(d_from, "From date"))
        except ValueError as exc:
            abort(400, description=str(exc))
    if d_to:
        where.append("purchase_date <= ?")
        try:
            params.append(_parse_form_date(d_to, "To date"))
        except ValueError as exc:
            abort(400, description=str(exc))
    if d_from and d_to and params[0] > params[1]:
        abort(400, description="From date must not be after To date.")
    conn = db()
    rows = conn.execute(f"SELECT * FROM tx_purchases WHERE {' AND '.join(where)} ORDER BY purchase_date DESC, id DESC",
                        params).fetchall()
    by_supplier = conn.execute(
        f"SELECT supplier_name, COUNT(*) AS n, SUM(total_amount) AS s FROM tx_purchases WHERE {' AND '.join(where)} "
        f"GROUP BY supplier_name ORDER BY SUM(total_amount) DESC", params).fetchall()
    conn.close()
    report = request.args.get("report") == "1"
    return render_template("tx_purchase_list.html", title="Purchase Report" if report else "Purchase Orders",
                           rows=rows, by_supplier=by_supplier, total=sum(_f(r["total_amount"]) for r in rows),
                           d_from=d_from, d_to=d_to, report=report)


@bp.route("/purchases/<int:purchase_id>")
def purchase_view(purchase_id):
    conn = db()
    p = conn.execute("SELECT * FROM tx_purchases WHERE id = ?", (purchase_id,)).fetchone()
    if not p:
        conn.close()
        abort(404)
    items = conn.execute("SELECT * FROM tx_purchase_items WHERE purchase_id = ? ORDER BY id", (purchase_id,)).fetchall()
    conn.close()
    return render_template("tx_purchase_view.html", title=p["po_no"], p=p, items=items)


# --------------------------------------------------------------------------- #
# Generic master screens: Fabric, Yarn, Production, Dyeing
# (column names come only from this dict, never from user input)
# --------------------------------------------------------------------------- #
MASTERS = {
    "fabrics": {
        "table": "tx_products", "title": "Fabric Management", "singular": "Fabric", "icon": "bi-layers",
        "prefix": "FAB", "soft": True, "order": "name",
        "fields": [
            ("name", "Fabric name", "text", True, None), ("fabric_type", "Fabric type", "text", False, None),
            ("category", "Category", "select", False, FABRIC_CATEGORIES), ("color", "Color", "text", False, None),
            ("uom", "UoM", "select", False, UOMS), ("rate", "Rate (₹)", "number", False, None),
            ("stock_qty", "Stock qty", "number", False, None)],
        "cols": ["code", "name", "fabric_type", "category", "color", "stock_qty", "uom", "rate"],
    },
    "yarns": {
        "table": "tx_yarns", "title": "Yarn Management", "singular": "Yarn", "icon": "bi-record-circle",
        "prefix": "YRN", "soft": False, "order": "yarn_type",
        "fields": [
            ("yarn_type", "Yarn type", "select", True, ["Cotton", "Polyester", "Silk", "Viscose", "Wool", "Blended"]),
            ("yarn_count", "Count (e.g. 40s)", "text", False, None), ("color", "Color", "text", False, None),
            ("qty_kg", "Quantity (kg)", "number", False, None), ("supplier", "Supplier", "text", False, None),
            ("rate", "Rate / kg (₹)", "number", False, None)],
        "cols": ["code", "yarn_type", "yarn_count", "color", "qty_kg", "supplier", "rate"],
    },
    "production": {
        "table": "tx_production", "title": "Production", "singular": "Production batch", "icon": "bi-building-gear",
        "prefix": "PRD", "soft": False, "order": "id DESC",
        "fields": [
            ("product", "Product / fabric", "text", True, None),
            ("stage", "Stage", "select", False, ["Warping", "Weaving", "Knitting", "Processing", "Finishing", "Packing"]),
            ("qty", "Quantity", "number", False, None),
            ("status", "Status", "select", False, ["Planned", "In Progress", "Completed", "On Hold"]),
            ("start_date", "Start date", "date", False, None), ("end_date", "End date", "date", False, None)],
        "cols": ["code", "product", "stage", "qty", "status", "start_date", "end_date"],
    },
    "dyeing": {
        "table": "tx_dyeing", "title": "Dyeing Management", "singular": "Dyeing batch", "icon": "bi-droplet-half",
        "prefix": "DYE", "soft": False, "order": "id DESC",
        "fields": [
            ("fabric", "Fabric", "text", True, None), ("color", "Color", "text", False, None),
            ("qty", "Quantity", "number", False, None), ("dye_house", "Dye house", "text", False, None),
            ("status", "Status", "select", False, ["Pending", "In Dyeing", "Completed"]),
            ("dye_date", "Date", "date", False, None)],
        "cols": ["code", "fabric", "color", "qty", "dye_house", "status", "dye_date"],
    },
}


def _master(kind: str) -> dict:
    cfg = MASTERS.get(kind)
    if not cfg:
        abort(404)
    return cfg


@bp.route("/m/<kind>")
def master_list(kind):
    cfg = _master(kind)
    where = "WHERE is_deleted = 0" if cfg["soft"] else ""
    conn = db()
    rows = conn.execute(f"SELECT TOP 2000 * FROM {cfg['table']} {where} ORDER BY {cfg['order']}").fetchall()
    conn.close()
    labels = {"code": "Code", **{f[0]: f[1] for f in cfg["fields"]}}
    return render_template("tx_master_list.html", title=cfg["title"], kind=kind, cfg=cfg, rows=rows, labels=labels)


def _master_form(kind: str, rec_id: int | None):
    cfg = _master(kind)
    conn = db()
    rec, error = None, None
    if rec_id:
        rec = conn.execute(f"SELECT * FROM {cfg['table']} WHERE id = ?", (rec_id,)).fetchone()
        if not rec:
            conn.close()
            abort(404)
    values = dict(rec) if rec else {}
    if request.method == "POST":
        data = {}
        for col, label, typ, req, opts in cfg["fields"]:
            raw = (request.form.get(col) or "").strip()
            if req and not raw:
                error = error or f"{label} is required."
            if typ == "number":
                if not raw:
                    data[col] = Decimal("0")
                else:
                    try:
                        scale = 3 if col in {"qty", "qty_kg", "stock_qty"} else 2
                        data[col] = _validated_decimal(raw, label, scale=scale)
                    except ValueError as exc:
                        error = error or str(exc)
                        data[col] = Decimal("0")
            elif typ == "date":
                if not raw:
                    data[col] = None
                else:
                    try:
                        data[col] = _parse_form_date(raw, label)
                    except ValueError as exc:
                        error = error or str(exc)
                        data[col] = None
            elif typ == "select":
                if opts and raw and raw not in opts:
                    error = error or f"Select a valid {label.lower()}."
                data[col] = raw if (not opts or raw in opts or not raw) else opts[0]
            else:
                data[col] = raw
        values.update(data)
        if not error:
            if rec_id:
                sets = ", ".join(f"{c} = ?" for c in data)
                conn.execute(f"UPDATE {cfg['table']} SET {sets} WHERE id = ?", list(data.values()) + [rec_id])
            else:
                nxt = _next_seq(conn, cfg["table"], "code", r"(\d+)$")
                data["code"] = f"{cfg['prefix']}-{nxt:04d}"
                cols = ", ".join(data)
                marks = ", ".join("?" for _ in data)
                conn.execute(f"INSERT INTO {cfg['table']} ({cols}) VALUES ({marks})", list(data.values()))
            conn.commit()
            conn.close()
            return redirect(url_for("textile.master_list", kind=kind))
    conn.close()
    return render_template("tx_master_form.html", title=cfg["singular"], kind=kind, cfg=cfg, rec=rec,
                           values=values, error=error)


@bp.route("/m/<kind>/new", methods=["GET", "POST"])
def master_new(kind):
    return _master_form(kind, None)


@bp.route("/m/<kind>/<int:rec_id>/edit", methods=["GET", "POST"])
def master_edit(kind, rec_id):
    return _master_form(kind, rec_id)


@bp.route("/m/<kind>/<int:rec_id>/delete", methods=["POST"])
def master_delete(kind, rec_id):
    cfg = _master(kind)
    conn = db()
    if cfg["soft"]:
        conn.execute(f"UPDATE {cfg['table']} SET is_deleted = 1 WHERE id = ?", (rec_id,))
    else:
        conn.execute(f"DELETE FROM {cfg['table']} WHERE id = ?", (rec_id,))
    conn.commit()
    conn.close()
    return redirect(url_for("textile.master_list", kind=kind))


# --------------------------------------------------------------------------- #
# Fabric Design Preview (client-side SVG preview)
# --------------------------------------------------------------------------- #
@bp.route("/design-preview")
def design_preview():
    conn = db()
    fabrics = conn.execute("SELECT DISTINCT name FROM tx_products WHERE is_deleted = 0 ORDER BY name").fetchall()
    conn.close()
    names = [f["name"] for f in fabrics] or ["Cotton Fabric", "Silk Fabric", "Linen Fabric", "Polyester Fabric"]
    return render_template("tx_design_preview.html", title="Fabric Design Preview", fabrics=names)


# --------------------------------------------------------------------------- #
# Optional demo data (only when TEXTILE_DEMO=1 in .env and tables are empty)
# --------------------------------------------------------------------------- #
@bp.route("/seed-demo")
def seed_demo():
    if (os.getenv("TEXTILE_DEMO") or "").strip().lower() not in {"1", "true", "yes", "on"}:
        abort(404)
    conn = db()
    if conn.execute("SELECT COUNT(*) AS n FROM tx_sales_orders").fetchone()["n"]:
        conn.close()
        return "Demo data skipped: tx_sales_orders already has rows.", 200
    today = date.today()
    sales = [("Cuticon Pvt Ltd", 0, 120000, "Delivered"), ("Sri Textiles", 1, 85500, "Pending"),
             ("Ramesh Traders", 2, 72300, "Processing"), ("Lakshmi Fabrics", 3, 95000, "Shipped"),
             ("Vijay Textiles", 4, 68750, "Cancelled")]
    for i, (cust, back, amt, st) in enumerate(sales):
        cur = conn.execute("INSERT INTO tx_sales_orders (order_no, customer_name, order_date, total_amount, status) VALUES (?,?,?,?,?)",
                           (f"SO-{1001 + i}", cust, today - timedelta(days=back), amt, st))
        conn.execute("INSERT INTO tx_sales_items (order_id, product, qty, rate, amount) VALUES (?,?,?,?,?)",
                     (cur.lastrowid, "Cotton Fabric", amt / 120, 120, amt))
    for name, ftype, cat, color, qty, rate in [("Cotton Fabric", "Cotton", "Cotton", "White", 1000, 120),
                                               ("T-shirt Fabric", "Cotton", "Cotton", "Blue", 1500, 150),
                                               ("Denim Fabric", "Denim", "Denim", "Blue", 800, 180),
                                               ("Silk Fabric", "Silk", "Silk", "Maroon", 600, 420),
                                               ("Polyester Fabric", "Polyester", "Polyester", "Black", 700, 95),
                                               ("Linen Fabric", "Linen", "Linen", "Beige", 500, 210)]:
        nxt = _next_seq(conn, "tx_products", "code", r"(\d+)$")
        conn.execute("INSERT INTO tx_products (code,name,fabric_type,category,color,uom,rate,stock_qty) VALUES (?,?,?,?,?,?,?,?)",
                     (f"FAB-{nxt:04d}", name, ftype, cat, color, "mts", rate, qty))
    for k in range(6):
        d = _add_months(_month_start(today), -k) + timedelta(days=4)
        conn.execute("INSERT INTO tx_purchases (po_no, supplier_name, purchase_date, total_amount, status) VALUES (?,?,?,?,'Received')",
                     (f"PO-{d.year}-{900 + k:03d}", "Demo Supplier", d, 150000 + k * 22000))
    conn.commit()
    conn.close()
    return redirect(url_for("textile.dashboard"))
