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

import difflib
import json
import os
import re
import tempfile
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from flask import Blueprint, abort, jsonify, redirect, render_template, request, url_for
from groq import Groq

bp = Blueprint("textile", __name__, url_prefix="/textile")

SKIPPED_DEDUCTIONS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "SKIPPED_DEDUCTIONS.md")

_get_db = None
_tables_ready = False

# In-memory cache of AI-parsed sales orders keyed by parse_id.
# NOTE: NOT safe for multi-worker deployments (each worker has its own memory);
# replace with Redis or DB-backed storage if scaling beyond a single process.
_parse_cache: dict[str, dict] = {}

GST_PERCENT = 5  # GST on fabric; used for the "Tax Collected" dashboard card.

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
        created_at DATETIME2 NOT NULL DEFAULT SYSDATETIME())""",
    """IF OBJECT_ID('tx_sales_items','U') IS NULL CREATE TABLE tx_sales_items (
        id INT IDENTITY(1,1) PRIMARY KEY, order_id INT NOT NULL,
        product NVARCHAR(255), qty DECIMAL(18,3) NOT NULL DEFAULT 0,
        rate DECIMAL(18,2) NOT NULL DEFAULT 0, amount DECIMAL(18,2) NOT NULL DEFAULT 0)""",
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

    kpis = [
        {"label": "Total Purchase", "value": total_purchase, "icon": "bi-cart3", "change": _pct_change(p_cur, p_prev)},
        {"label": "Total Sales", "value": total_sales, "icon": "bi-bar-chart-fill", "change": _pct_change(s_cur, s_prev)},
        {"label": "This Month Sales", "value": s_cur, "icon": "bi-pie-chart-fill", "change": _pct_change(s_cur, s_prev)},
        {"label": "Tax Collected", "value": round(s_cur * GST_PERCENT / 100), "icon": "bi-percent",
         "change": _pct_change(s_cur, s_prev), "hint": f"GST {GST_PERCENT}% this month"},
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
            continue
        qty, rate = _dec(row.get("qty")), _dec(row.get("rate"))
        row["qty"], row["rate"], row["amount"] = qty, rate, (qty * rate).quantize(Decimal("0.01"))
        items.append(row)
    return items


def _next_seq(conn, table: str, column: str, pattern: str) -> int:
    best = 0
    for r in conn.execute(f"SELECT {column} AS v FROM {table}").fetchall():
        m = re.search(pattern, str(r["v"] or ""))
        if m:
            best = max(best, int(m.group(1)))
    return best + 1


def _next_sales_order_no(conn) -> str:
    n = _next_seq(conn, "tx_sales_orders", "order_no", r"(\d+)$")
    return f"SO-{max(n, 1001)}"


def _normalize_phone(raw_phone) -> str:
    return re.sub(r"\D", "", str(raw_phone or ""))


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
        order = conn.execute("SELECT * FROM tx_sales_orders WHERE id = ?", (order_id,)).fetchone()
        if not order:
            conn.close()
            abort(404)
        items = conn.execute("SELECT * FROM tx_sales_items WHERE order_id = ? ORDER BY id", (order_id,)).fetchall()

    if request.method == "POST":
        customer = (request.form.get("customer_name") or "").strip()
        status = request.form.get("status") if request.form.get("status") in SALES_STATUSES else "Pending"
        odate = _parse_date(request.form.get("order_date"))
        new_items = _parse_items(request.form, ["product", "qty", "rate"])
        if not customer:
            error = "Customer name is required."
        elif not new_items:
            error = "Add at least one item."
        if not error:
            total = sum(i["amount"] for i in new_items)
            if order_id:
                old_items = conn.execute(
                    "SELECT product, qty, matched_product_id FROM tx_sales_items WHERE order_id = ?",
                    (order_id,),
                ).fetchall()
                if (order["status"] or "") != "Cancelled":
                    _restore_stock_for_items(conn, old_items)
                conn.execute("UPDATE tx_sales_orders SET customer_name=?, order_date=?, status=?, total_amount=? WHERE id=?",
                             (customer, odate, status, total, order_id))
                conn.execute("DELETE FROM tx_sales_items WHERE order_id = ?", (order_id,))
                oid = order_id
            else:
                order_no = _next_sales_order_no(conn)
                cur = conn.execute("INSERT INTO tx_sales_orders (order_no, customer_name, order_date, total_amount, status) "
                                   "VALUES (?,?,?,?,?)", (order_no, customer, odate, total, status))
                oid = cur.lastrowid
            for it in new_items:
                conn.execute("INSERT INTO tx_sales_items (order_id, product, qty, rate, amount, matched_product_id) VALUES (?,?,?,?,?,?)",
                             (oid, it["product"], it["qty"], it["rate"], it["amount"], it.get("matched_product_id")))
            skipped = _deduct_stock_for_items(conn, new_items) if status != "Cancelled" else []
            conn.commit()
            conn.close()
            _log_skipped_deductions(oid, skipped)
            return redirect(url_for("textile.sales_list"))
        items = new_items

    products = conn.execute("SELECT DISTINCT name, rate FROM tx_products WHERE is_deleted = 0 ORDER BY name").fetchall()
    customers = conn.execute("SELECT DISTINCT customer_name FROM tx_sales_orders ORDER BY customer_name").fetchall()
    next_no = None
    if not order_id:
        next_no = _next_sales_order_no(conn)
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
    items = conn.execute("SELECT * FROM tx_sales_items WHERE order_id = ? ORDER BY id", (order_id,)).fetchall()
    conn.close()
    return render_template("tx_sales_view.html", title=order["order_no"], order=order, items=items,
                           statuses=SALES_STATUSES)


@bp.route("/sales/<int:order_id>/status", methods=["POST"])
def sales_status(order_id):
    status = request.form.get("status")
    if status in SALES_STATUSES:
        conn = db()
        conn.execute("UPDATE tx_sales_orders SET status = ? WHERE id = ?", (status, order_id))
        conn.commit()
        conn.close()
    return redirect(url_for("textile.sales_view", order_id=order_id))


@bp.route("/sales/<int:order_id>/delete", methods=["POST"])
def sales_delete(order_id):
    conn = db()
    conn.execute("DELETE FROM tx_sales_items WHERE order_id = ?", (order_id,))
    conn.execute("DELETE FROM tx_sales_orders WHERE id = ?", (order_id,))
    conn.commit()
    conn.close()
    return redirect(url_for("textile.sales_list"))


def resolve_matches(parsed: dict, conn) -> dict:
    """Enrich a parsed order dict with customer, product, and rate matches (read-only)."""
    phone_digits = _normalize_phone(parsed.get("customer_phone"))

    matched_customer: dict = {"id": None, "matched": False}
    prior_items: list = []

    if phone_digits:
        cust_row = conn.execute(
            "SELECT id, name FROM customers WHERE phone = ?",
            (phone_digits,),
        ).fetchone()
        if cust_row:
            parsed["customer_name"] = cust_row["name"]
            matched_customer = {
                "id": cust_row["id"],
                "name": cust_row["name"],
                "matched": True,
            }
            prior_items = conn.execute(
                "SELECT i.product, i.rate, i.matched_product_id "
                "FROM tx_sales_items i "
                "JOIN tx_sales_orders o ON o.id = i.order_id "
                "WHERE o.customer_id = ? "
                "ORDER BY o.order_date DESC, o.id DESC, i.id DESC",
                (cust_row["id"],),
            ).fetchall()

    products = conn.execute(
        "SELECT id, name, fabric_type, color, uom, rate "
        "FROM tx_products WHERE is_deleted = 0"
    ).fetchall()
    products_by_id = {p["id"]: p for p in products}

    enriched_items = []
    for item in parsed.get("line_items") or []:
        fabric_type = (item.get("fabric_type") or "").strip()
        color = (item.get("color") or "").strip()
        query_str = f"{fabric_type} {color}".strip().lower()

        best_ratio = 0.0
        best_prod = None
        for prod in products:
            prod_fc = f"{prod['fabric_type'] or ''} {prod['color'] or ''}".strip().lower()
            prod_name = (prod["name"] or "").strip().lower()
            r_fc = difflib.SequenceMatcher(None, query_str, prod_fc).ratio() if prod_fc else 0.0
            r_name = difflib.SequenceMatcher(None, query_str, prod_name).ratio() if prod_name else 0.0
            ratio = max(r_fc, r_name)
            if ratio > best_ratio:
                best_ratio = ratio
                best_prod = prod

        confidence = round(best_ratio, 4)
        if best_prod is not None and best_ratio > 0.7:
            matched_product_id = best_prod["id"]
            matched_product_name = best_prod["name"]
            needs_review = False
        else:
            matched_product_id = None
            matched_product_name = None
            needs_review = True

        # Rate resolution priority:
        # 1. Prior order for this customer with same matched_product_id or fabric_type
        # 2. LLM-extracted numeric rate_hint
        # 3. Matched product catalog default rate
        # 4. 0 (manual entry required)
        prior_rate = None
        if matched_customer["matched"] and prior_items:
            target_ft = (
                (best_prod["fabric_type"] or "").strip().lower()
                if matched_product_id is not None and best_prod["fabric_type"]
                else fabric_type.lower()
            )
            for p_item in prior_items:
                p_pid = p_item["matched_product_id"]
                if matched_product_id is not None and p_pid == matched_product_id:
                    prior_rate = _f(p_item["rate"])
                    break
                p_prod = products_by_id.get(p_pid) if p_pid is not None else None
                p_ft = (p_prod["fabric_type"] or "").strip().lower() if p_prod else ""
                p_name = (p_item["product"] or "").strip().lower()
                if target_ft and (p_ft == target_ft or target_ft in p_name):
                    prior_rate = _f(p_item["rate"])
                    break

        rate_hint = item.get("rate_hint")
        if prior_rate is not None:
            rate = prior_rate
            rate_source = "last_order"
        elif isinstance(rate_hint, (int, float)) and not isinstance(rate_hint, bool):
            rate = float(rate_hint)
            rate_source = "llm_extracted"
        elif matched_product_id is not None:
            rate = _f(best_prod["rate"])
            rate_source = "catalog_default"
        else:
            rate = 0
            rate_source = "none"

        enriched_items.append({
            **item,
            "matched_product_id": matched_product_id,
            "matched_product_name": matched_product_name,
            "match_confidence": confidence,
            "needs_review": needs_review,
            "rate": rate,
            "rate_source": rate_source,
        })

    return {
        **parsed,
        "matched_customer": matched_customer,
        "line_items": enriched_items,
    }


@bp.route("/sales/parse", methods=["POST"])
def sales_parse():
    payload = request.get_json(silent=True) or {}
    raw_text = payload.get("raw_text")
    if not isinstance(raw_text, str) or not raw_text.strip():
        return jsonify({"error": "raw_text is required and must be a non-empty string."}), 400

    api_key = (os.getenv("GROQ_API_KEY") or "").strip()
    if not api_key:
        return jsonify({"error": "GROQ_API_KEY is not configured."}), 500

    system_prompt = (
        "You are a textile ERP order extraction assistant. "
        f"Today's date is {date.today().isoformat()}. "
        "Extract the sales order details from the user's WhatsApp/email message and return STRICT JSON ONLY "
        "(no markdown, no code fences, no prose) with this exact shape:\n"
        "{\n"
        '  "customer_name": string or null,\n'
        '  "customer_phone": string or null (digits only, strip spaces, dashes, and leading +91),\n'
        '  "delivery_date": string (ISO YYYY-MM-DD) or null,\n'
        '  "line_items": [\n'
        "    {\n"
        '      "fabric_type": string,\n'
        '      "color": string or null,\n'
        '      "qty": number,\n'
        '      "uom": string (default "mts" if unclear),\n'
        '      "rate_hint": number or "same_as_last" or null\n'
        "    }\n"
        "  ]\n"
        "}\n"
        "If a field is not mentioned, use null (or [] for line_items if none found). "
        "Never include extra top-level keys."
    )

    try:
        client = Groq(api_key=api_key)
        completion = client.chat.completions.create(
            model="openai/gpt-oss-20b",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": raw_text.strip()},
            ],
            temperature=0,
            response_format={"type": "json_object"},
        )
        raw_response = completion.choices[0].message.content or ""
    except Exception as exc:
        return jsonify({"error": f"Groq API request failed: {exc}"}), 500

    try:
        parsed = json.loads(raw_response)
        if not isinstance(parsed, dict):
            raise ValueError("Top-level JSON must be an object")

        required_top = ("customer_name", "customer_phone", "delivery_date", "line_items")
        if any(k not in parsed for k in required_top):
            raise ValueError("Missing required top-level keys")

        line_items = parsed["line_items"]
        if not isinstance(line_items, list):
            raise ValueError("line_items must be a list")

        normalized_items = []
        for item in line_items:
            if not isinstance(item, dict):
                raise ValueError("Each line item must be an object")
            fabric_type = item.get("fabric_type")
            qty = item.get("qty")
            if not isinstance(fabric_type, str) or not fabric_type.strip():
                raise ValueError("line_item missing fabric_type")
            if isinstance(qty, bool) or not isinstance(qty, (int, float)):
                raise ValueError("line_item missing numeric qty")
            uom = item.get("uom")
            if not isinstance(uom, str) or not uom.strip():
                uom = "mts"
            normalized_items.append({
                "fabric_type": fabric_type.strip(),
                "color": item.get("color"),
                "qty": qty,
                "uom": uom.strip(),
                "rate_hint": item.get("rate_hint"),
            })

        result = {
            "customer_name": parsed["customer_name"],
            "customer_phone": parsed["customer_phone"],
            "delivery_date": parsed["delivery_date"],
            "line_items": normalized_items,
        }
    except Exception:
        return jsonify({"error": "parse_failed", "raw_response": raw_response}), 422

    conn = db()
    try:
        enriched = resolve_matches(result, conn)
    finally:
        conn.close()

    parse_id = str(uuid.uuid4())
    _parse_cache[parse_id] = enriched
    return jsonify({"parse_id": parse_id, **enriched}), 200


ALLOWED_AUDIO_EXTENSIONS = {".mp3", ".ogg", ".wav", ".m4a", ".webm"}
MAX_AUDIO_BYTES = 25 * 1024 * 1024


def _normalize_transcript(raw_text: str, client: Groq) -> str:
    """Translate a textile order transcript without dropping order details."""
    if not raw_text or not raw_text.strip():
        return ""
    completion = client.chat.completions.create(
        model="openai/gpt-oss-20b",
        messages=[
            {
                "role": "system",
                "content": (
                    "Translate this Tamil/Tanglish textile sales-order transcript into clear English. "
                    "Translate every spoken sentence; never summarize, shorten, or omit details. "
                    "Preserve the order and every customer name, phone number, quantity, unit, "
                    "fabric, color, rate, and date exactly as spoken. Keep unclear words as spoken "
                    "and mark them [unclear]; do not guess or invent details. "
                    "Output only the complete translated transcript."
                ),
            },
            {"role": "user", "content": raw_text.strip()},
        ],
        temperature=0,
    )
    return (completion.choices[0].message.content or "").strip()


@bp.route("/sales/transcribe", methods=["POST"])
def sales_transcribe():
    audio_file = request.files.get("file") or request.files.get("audio")
    if not audio_file or not (audio_file.filename or "").strip():
        return jsonify({"error": "Audio file is required."}), 400

    ext = os.path.splitext(audio_file.filename)[1].lower()
    if ext not in ALLOWED_AUDIO_EXTENSIONS:
        return jsonify({
            "error": "Unsupported audio format. Allowed: .mp3, .ogg, .wav, .m4a, .webm"
        }), 400

    api_key = (os.getenv("GROQ_API_KEY") or "").strip()
    if not api_key:
        return jsonify({"error": "GROQ_API_KEY is not configured."}), 500

    tmp_path = None
    try:
        fd, tmp_path = tempfile.mkstemp(suffix=ext, prefix="qo_voice_")
        os.close(fd)
        audio_file.save(tmp_path)

        size = os.path.getsize(tmp_path)
        if size == 0:
            return jsonify({"error": "Uploaded audio file is empty."}), 400
        if size > MAX_AUDIO_BYTES:
            return jsonify({"error": "Audio file exceeds 25 MB limit."}), 400

        client = Groq(api_key=api_key)
        with open(tmp_path, "rb") as fh:
            result = client.audio.transcriptions.create(
                file=(os.path.basename(tmp_path), fh),
                model="whisper-large-v3",
                language="ta",
                prompt=(
                    "Tamil, Tanglish, and English textile sales order. Transcribe every spoken detail; "
                    "do not summarize or translate. Preserve names, phone numbers, quantities, units, "
                    "fabric types, colors, rates, and dates. Textile terms include cotton, denim, silk, "
                    "linen, velvet (காட்டன், டெனிம், சில்க், லினன், வெல்வெட்)."
                ),
                response_format="json",
            )
        raw_transcript = (getattr(result, "text", None) or "").strip()
        if not raw_transcript:
            return jsonify({
                "error": "No usable speech was detected in the audio. Please try another recording or type the order manually.",
                "transcript": "",
                "raw_transcript": "",
                "normalization_incomplete": True,
            }), 422

        try:
            transcript = _normalize_transcript(raw_transcript, client)
        except Exception as norm_exc:
            return jsonify({
                "error": f"Transcript normalization failed ({norm_exc}). You can inspect and use the original ASR transcript below.",
                "transcript": "",
                "raw_transcript": raw_transcript,
                "normalization_incomplete": True,
            }), 422

        if not transcript:
            return jsonify({
                "error": "Transcript normalization returned empty text. You can inspect and use the original ASR transcript below.",
                "transcript": "",
                "raw_transcript": raw_transcript,
                "normalization_incomplete": True,
            }), 422

        normalization_incomplete = (
            len(raw_transcript) >= 80
            and len(transcript) < max(30, int(len(raw_transcript) * 0.25))
        )
        payload = {
            "transcript": transcript,
            "raw_transcript": raw_transcript,
            "normalization_incomplete": normalization_incomplete,
        }
        if normalization_incomplete:
            payload["warning"] = (
                "Normalized transcript is much shorter than the original ASR transcript. "
                "Please review it or switch to the original ASR transcript."
            )
        return jsonify(payload), 200
    except Exception as exc:
        return jsonify({"error": f"Groq transcription failed: {exc}"}), 500
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


@bp.route("/sales/confirm", methods=["POST"])
def sales_confirm():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Invalid JSON payload."}), 400

    raw_name = payload.get("customer_name")
    customer_name = raw_name.strip() if isinstance(raw_name, str) else ""
    if not customer_name:
        return jsonify({"error": "customer_name is required and must be non-empty."}), 400

    raw_phone = payload.get("customer_phone")
    if raw_phone is None or isinstance(raw_phone, bool) or not isinstance(raw_phone, (str, int)):
        return jsonify({"error": "customer_phone is required."}), 400
    phone_digits = _normalize_phone(raw_phone)
    if not phone_digits:
        return jsonify({"error": "customer_phone must contain digits."}), 400

    raw_customer_id = payload.get("customer_id")
    if raw_customer_id is not None:
        if isinstance(raw_customer_id, bool) or not isinstance(raw_customer_id, int):
            return jsonify({"error": "customer_id must be an integer or null."}), 400

    raw_items = payload.get("line_items")
    if not isinstance(raw_items, list) or not raw_items:
        return jsonify({"error": "line_items must be a non-empty array."}), 400

    prepared_items = []
    for idx, item in enumerate(raw_items):
        if not isinstance(item, dict):
            return jsonify({"error": f"line_items[{idx}] must be an object."}), 400

        raw_fabric = item.get("fabric_type")
        fabric_type = raw_fabric.strip() if isinstance(raw_fabric, str) else ""
        if not fabric_type:
            return jsonify({"error": f"line_items[{idx}].fabric_type is required."}), 400

        qty = item.get("qty")
        if isinstance(qty, bool) or not isinstance(qty, (int, float)) or qty <= 0:
            return jsonify({"error": f"line_items[{idx}].qty must be > 0."}), 400

        rate = item.get("rate")
        if isinstance(rate, bool) or not isinstance(rate, (int, float)) or rate < 0:
            return jsonify({"error": f"line_items[{idx}].rate must be >= 0."}), 400

        raw_uom = item.get("uom")
        uom = raw_uom.strip() if isinstance(raw_uom, str) else ""
        if not uom:
            return jsonify({"error": f"line_items[{idx}].uom is required."}), 400

        raw_color = item.get("color")
        color = raw_color.strip() if isinstance(raw_color, str) else ""
        product_label = f"{fabric_type} {color}".strip() if color else fabric_type

        matched_product_id = item.get("matched_product_id")
        if matched_product_id is not None and (
            isinstance(matched_product_id, bool) or not isinstance(matched_product_id, int)
        ):
            return jsonify({"error": f"line_items[{idx}].matched_product_id must be an integer or null."}), 400

        qty_d = _dec(qty)
        rate_d = _dec(rate)
        amount_d = (qty_d * rate_d).quantize(Decimal("0.01"))
        prepared_items.append({
            "product": product_label,
            "qty": qty_d,
            "rate": rate_d,
            "amount": amount_d,
            "matched_product_id": matched_product_id,
        })

    total_amount = sum((it["amount"] for it in prepared_items), Decimal("0.00"))
    now_ts = datetime.now()
    today_date = date.today()

    conn = db()
    try:
        customer_id = raw_customer_id
        if customer_id is None:
            existing_cust = conn.execute(
                "SELECT id FROM customers WHERE phone = ?",
                (phone_digits,),
            ).fetchone()
            if existing_cust:
                customer_id = int(existing_cust["id"])
            else:
                code_row = conn.execute(
                    "SELECT ISNULL(MAX(TRY_CAST(customer_code AS INT)), 0) + 1 AS next_code FROM customers"
                ).fetchone()
                next_code = str(int(code_row["next_code"] if code_row and code_row["next_code"] else 1))
                cust_cur = conn.execute(
                    "INSERT INTO customers (customer_code, name, phone, created_at) VALUES (?, ?, ?, ?)",
                    (next_code, customer_name, phone_digits, now_ts),
                )
                if cust_cur.lastrowid is None:
                    raise RuntimeError("Customer insert failed: could not read SCOPE_IDENTITY().")
                customer_id = int(cust_cur.lastrowid)

        order_no = _next_sales_order_no(conn)
        order_cur = conn.execute(
            "INSERT INTO tx_sales_orders "
            "(order_no, customer_name, order_date, total_amount, status, created_at, customer_id, customer_phone, source) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (order_no, customer_name, today_date, total_amount, "Pending", now_ts, customer_id, phone_digits, "ai_parsed"),
        )
        if order_cur.lastrowid is None:
            raise RuntimeError("Order insert failed: could not read SCOPE_IDENTITY().")
        order_id = int(order_cur.lastrowid)

        for it in prepared_items:
            conn.execute(
                "INSERT INTO tx_sales_items (order_id, product, qty, rate, amount, matched_product_id) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (order_id, it["product"], it["qty"], it["rate"], it["amount"], it["matched_product_id"]),
            )

        skipped_deductions = _deduct_stock_for_items(conn, prepared_items)
        conn.commit()
    except Exception as exc:
        conn.rollback()
        return jsonify({"error": f"Failed to persist order: {exc}"}), 500
    finally:
        conn.close()

    _log_skipped_deductions(order_id, skipped_deductions)

    return jsonify({
        "ok": True,
        "order_id": order_id,
        "order_no": order_no,
        "customer_id": customer_id,
        "total_amount": float(total_amount),
        "status": "Pending",
        "redirect_url": url_for("textile.sales_list"),
    }), 201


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
        pdate = _parse_date(request.form.get("purchase_date"))
        items = _parse_items(request.form, ["product", "fabric_type", "color", "qty", "uom", "rate"])
        supplier = ""
        if vendor_id and str(vendor_id).isdigit():
            v = conn.execute("SELECT name FROM vendors WHERE id = ?", (int(vendor_id),)).fetchone()
            supplier = v["name"] if v else ""
        else:
            vendor_id = None
        if not supplier:
            error = "Please select a supplier."
        elif not items:
            error = "Add at least one purchase item."
        elif conn.execute("SELECT 1 AS x FROM tx_purchases WHERE po_no = ?", (po_no,)).fetchone():
            error = f"Invoice / PO number {po_no} already exists."
        if not error:
            total = sum(i["amount"] for i in items)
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


def _deduct_stock_for_items(conn, items: list[dict]) -> list[dict]:
    """Deduct sold qty from tx_products.stock_qty when matched_product_id is present."""
    skipped: list[dict] = []
    for it in items:
        pid = it.get("matched_product_id")
        if pid is not None:
            conn.execute(
                "UPDATE tx_products SET stock_qty = ISNULL(stock_qty, 0) - ? WHERE id = ? AND is_deleted = 0",
                (it["qty"], pid),
            )
        else:
            skipped.append({"product": it["product"], "qty": it["qty"]})
    return skipped


def _restore_stock_for_items(conn, items) -> None:
    """Restore previously deducted stock_qty when an order's line items are replaced."""
    for it in items:
        pid = it["matched_product_id"]
        if pid is not None:
            conn.execute(
                "UPDATE tx_products SET stock_qty = ISNULL(stock_qty, 0) + ? WHERE id = ? AND is_deleted = 0",
                (it["qty"], pid),
            )


def _log_skipped_deductions(order_id: int, skipped_items: list[dict], log_path: str | None = None) -> None:
    """Append unlinked sales items (matched_product_id IS NULL) to SKIPPED_DEDUCTIONS.md."""
    if not skipped_items:
        return
    target = log_path or SKIPPED_DEDUCTIONS_PATH
    needs_header = not os.path.exists(target) or os.path.getsize(target) == 0
    ts = datetime.now().isoformat(timespec="seconds")
    lines: list[str] = []
    if needs_header:
        lines.extend([
            "# Skipped Stock Deductions (`SKIPPED_DEDUCTIONS.md`)",
            "",
            "Rows below had `matched_product_id = NULL` at sale confirmation/edit time, so `tx_products.stock_qty` was left untouched.",
            "",
            "| Timestamp | Order ID | Product Name | Qty | Reason |",
            "|---|---:|---|---:|---|",
        ])
    for it in skipped_items:
        prod_name = str(it.get("product") or "").replace("|", "\\|")
        lines.append(f"| {ts} | {order_id} | {prod_name} | {it.get('qty')} | matched_product_id is NULL |")
    with open(target, "a", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def _add_stock(conn, it: dict, uom: str) -> None:
    """Receiving a purchase adds to (or creates) the fabric in stock."""
    ftype = (it.get("fabric_type") or "").strip()
    color = (it.get("color") or "").strip()
    row = conn.execute("SELECT id FROM tx_products WHERE is_deleted = 0 AND name = ? "
                       "AND ISNULL(fabric_type,'') = ? AND ISNULL(color,'') = ?",
                       (it["product"], ftype, color)).fetchone()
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
        params.append(_parse_date(d_from))
    if d_to:
        where.append("purchase_date <= ?")
        params.append(_parse_date(d_to))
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
                error = f"{label} is required."
            if typ == "number":
                data[col] = _dec(raw)
            elif typ == "date":
                data[col] = _parse_date(raw) if raw else None
            elif typ == "select":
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
