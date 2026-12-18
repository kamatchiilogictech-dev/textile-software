import unittest
from decimal import Decimal
from unittest.mock import patch

from flask import Flask
from werkzeug.datastructures import MultiDict

import textile


class FakeResult:
    def __init__(self, rows=None, lastrowid=None):
        self.rows = rows or []
        self.lastrowid = lastrowid

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class FakeTextileDatabase:
    def __init__(self, stock=10, quantity=3):
        self.orders = {1: {"id": 1, "status": "Pending", "inventory_applied": 0}}
        self.items = {1: [{"product_id": 10, "qty": Decimal(str(quantity))}]}
        self.vendors = [{"id": 1, "name": "Supplier"}]
        self.products = {
            10: {
                "id": 10,
                "code": "FAB-0010",
                "name": "Cotton",
                "fabric_type": "Cotton",
                "color": "White",
                "uom": "mts",
                "rate": Decimal("12.50"),
                "stock_qty": Decimal(str(stock)),
            }
        }

    def execute(self, query, params=()):
        if query.startswith("SELECT id, inventory_applied FROM tx_sales_orders"):
            order = self.orders.get(params[0])
            return FakeResult([dict(order)] if order else [])
        if query.startswith("SELECT inventory_applied FROM tx_sales_orders"):
            order = self.orders.get(params[0])
            return FakeResult([dict(order)] if order else [])
        if query.startswith("SELECT * FROM tx_sales_orders"):
            order = self.orders.get(params[0])
            return FakeResult([dict(order)] if order else [])
        if query.startswith("SELECT i.*, p.code, p.fabric_type, p.color, p.uom"):
            return FakeResult([dict(row) for row in self.items.get(params[0], [])])
        if query.startswith("SELECT product_id, qty FROM tx_sales_items"):
            return FakeResult([dict(row) for row in self.items.get(params[0], [])])
        if query.startswith("SELECT id, code, name, fabric_type, color, uom, rate, stock_qty"):
            return FakeResult([dict(product) for product in self.products.values()])
        if query.startswith("SELECT DISTINCT customer_name FROM tx_sales_orders"):
            return FakeResult()
        if query.startswith("SELECT order_no AS v FROM tx_sales_orders"):
            return FakeResult([{"v": order.get("order_no")} for order in self.orders.values()])
        if query.startswith("SELECT po_no AS v FROM tx_purchases"):
            return FakeResult()
        if query.startswith("SELECT id, name FROM vendors ORDER BY name"):
            return FakeResult([dict(vendor) for vendor in self.vendors])
        if query.startswith("SELECT name FROM vendors WHERE id = ?"):
            vendor = next((v for v in self.vendors if v["id"] == params[0]), None)
            return FakeResult([{"name": vendor["name"]}] if vendor else [])
        if query.startswith("SELECT 1 AS x FROM tx_purchases WHERE po_no = ?"):
            return FakeResult()
        if query.startswith("SELECT name, stock_qty, uom FROM tx_products"):
            product = self.products.get(params[0])
            return FakeResult([dict(product)] if product else [])
        if query.startswith("SELECT id FROM tx_products"):
            product = self.products.get(params[0])
            return FakeResult([{"id": product["id"]}] if product else [])
        if query.startswith("UPDATE tx_products SET stock_qty = ISNULL(stock_qty,0) -"):
            quantity, product_id = params
            self.products[product_id]["stock_qty"] -= Decimal(str(quantity))
            return FakeResult()
        if query.startswith("UPDATE tx_products SET stock_qty = ISNULL(stock_qty,0) +"):
            quantity, product_id = params
            self.products[product_id]["stock_qty"] += Decimal(str(quantity))
            return FakeResult()
        if query.startswith("UPDATE tx_sales_orders SET status = ?, inventory_applied = ?"):
            status, applied, order_id = params
            self.orders[order_id].update(status=status, inventory_applied=applied)
            return FakeResult()
        if query.startswith("UPDATE tx_sales_orders SET customer_name="):
            customer, order_date, status, total, order_id = params
            self.orders[order_id].update(
                customer_name=customer,
                order_date=order_date,
                status=status,
                total_amount=total,
                inventory_applied=0,
            )
            return FakeResult()
        if query.startswith("INSERT INTO tx_sales_orders"):
            order_no, customer_name, order_date, total_amount, status = params
            order_id = max(self.orders, default=0) + 1
            self.orders[order_id] = {
                "id": order_id,
                "order_no": order_no,
                "customer_name": customer_name,
                "order_date": order_date,
                "total_amount": total_amount,
                "status": status,
                "inventory_applied": 0,
            }
            return FakeResult(lastrowid=order_id)
        if query.startswith("INSERT INTO tx_sales_items"):
            order_id, product, product_id, quantity, rate, amount = params
            self.items.setdefault(order_id, []).append({
                "product": product,
                "product_id": product_id,
                "qty": Decimal(str(quantity)),
                "rate": rate,
                "amount": amount,
            })
            return FakeResult()
        if query.startswith("UPDATE tx_sales_orders SET inventory_applied=1"):
            self.orders[params[0]]["inventory_applied"] = 1
            return FakeResult()
        if query.startswith("DELETE FROM tx_sales_items WHERE order_id = ?"):
            self.items.pop(params[0], None)
            return FakeResult()
        if query.startswith("DELETE FROM tx_sales_orders WHERE id = ?"):
            self.orders.pop(params[0], None)
            return FakeResult()
        raise AssertionError(f"Unexpected query: {query}")

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


class DashboardTextileDatabase:
    def __init__(self):
        self.statements = []

    def execute(self, query, params=()):
        self.statements.append((query, params))
        if "COUNT(*) AS s FROM tx_sales_orders" in query:
            return FakeResult([{"s": 4}])
        if "COUNT(*) AS s FROM tx_purchases" in query:
            return FakeResult([{"s": 2}])
        if "COUNT(*) AS s FROM tx_production" in query:
            return FakeResult([{"s": 3}])
        if "COUNT(*) AS s FROM tx_dyeing" in query:
            return FakeResult([{"s": 1}])
        if "COUNT(*) AS s FROM tx_products" in query:
            return FakeResult([{"s": 2}])
        if "SELECT ISNULL(SUM(total_amount),0) AS s FROM tx_purchases WHERE status <> 'Cancelled'" in query:
            return FakeResult([{"s": 12000}])
        if "SELECT ISNULL(SUM(total_amount),0) AS s FROM tx_sales_orders WHERE status <> 'Cancelled'" in query:
            return FakeResult([{"s": 18000}])
        if "SELECT ISNULL(SUM(total_amount),0) AS s FROM tx_purchases" in query:
            return FakeResult([{"s": 3000}])
        if "SELECT ISNULL(SUM(total_amount),0) AS s FROM tx_sales_orders" in query:
            return FakeResult([{"s": 4500}])
        if "GROUP BY CONVERT(VARCHAR(7), purchase_date, 23)" in query:
            return FakeResult()
        if "ISNULL(NULLIF(category,''),'Other')" in query:
            return FakeResult()
        if "SELECT COUNT(*) AS n" in query:
            return FakeResult([{"n": 0, "ins": 0}])
        if "SELECT TOP 5 id, order_no" in query:
            return FakeResult()
        raise AssertionError(f"Unexpected query: {query}")

    def close(self):
        pass


class TextileValidationTests(unittest.TestCase):
    def test_sales_items_require_a_valid_variant_and_positive_quantity(self):
        form = MultiDict([
            ("product_id[]", "10"),
            ("qty[]", "0"),
            ("rate[]", "2.50"),
        ])
        with self.assertRaisesRegex(ValueError, "greater than zero"):
            textile._parse_sales_items(form)

    def test_purchase_items_reject_negative_rates(self):
        form = MultiDict([
            ("product[]", "Cotton"),
            ("fabric_type[]", "Cotton"),
            ("color[]", "White"),
            ("qty[]", "2"),
            ("uom[]", "mts"),
            ("rate[]", "-5"),
        ])
        with self.assertRaisesRegex(ValueError, "zero or greater"):
            textile._parse_items(form, ["product", "fabric_type", "color", "qty", "uom", "rate"])

    def test_invalid_form_date_is_not_replaced_with_today(self):
        with self.assertRaisesRegex(ValueError, "valid date"):
            textile._parse_form_date("not-a-date", "Order date")

    def test_invalid_purchase_line_returns_validation_error_instead_of_server_error(self):
        app = Flask(__name__)
        app.secret_key = "test-key"
        app.register_blueprint(textile.bp)
        database = FakeTextileDatabase()
        with patch.object(textile, "_tables_ready", True), patch.object(
            textile, "db", return_value=database
        ), patch.object(
            textile, "render_template", side_effect=lambda _template, **context: context["error"]
        ):
            response = app.test_client().post(
                "/textile/purchases/new",
                data={
                    "vendor_id": "1",
                    "po_no": "PO-2026-001",
                    "purchase_date": "2026-12-17",
                    "product[]": "Cotton",
                    "fabric_type[]": "Cotton",
                    "color[]": "White",
                    "qty[]": "1",
                    "uom[]": "mts",
                    "rate[]": "-1",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Rate must be zero or greater.", response.data)

    def test_dashboard_replaces_estimated_gst_with_actionable_order_counts(self):
        app = Flask(__name__)
        app.secret_key = "test-key"
        app.register_blueprint(textile.bp)
        database = DashboardTextileDatabase()
        template_context = {}
        with patch.object(textile, "_tables_ready", True), patch.object(
            textile, "db", return_value=database
        ), patch.object(
            textile,
            "render_template",
            side_effect=lambda template, **context: template_context.update(context) or "rendered",
        ):
            with app.test_request_context("/textile/dashboard"):
                textile.dashboard()

        kpis = {kpi["label"]: kpi for kpi in template_context["kpis"]}
        self.assertNotIn("Estimated GST (5%)", kpis)
        self.assertEqual(kpis["Open Sales Orders"]["value"], 4)
        self.assertEqual(kpis["Pending Purchases"]["value"], 2)
        self.assertEqual(kpis["Open Sales Orders"]["format"], "count")
        self.assertEqual(kpis["Production In Progress"]["value"], 3)
        self.assertEqual(kpis["Dyeing Queue"]["value"], 1)
        self.assertEqual(kpis["Low Stock Fabrics"]["value"], 2)


class TextileSalesInventoryTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.secret_key = "test-key"
        self.app.register_blueprint(textile.bp)
        self.database = FakeTextileDatabase()

    def post_status(self, status):
        with patch.object(textile, "_tables_ready", True), patch.object(
            textile, "db", return_value=self.database
        ):
            return self.app.test_client().post(
                "/textile/sales/1/status", data={"status": status}
            )

    def test_delivery_deducts_stock_once_and_reverting_status_restores_it(self):
        self.post_status("Delivered")
        self.assertEqual(self.database.products[10]["stock_qty"], Decimal("7"))
        self.assertEqual(self.database.orders[1]["inventory_applied"], 1)

        self.post_status("Delivered")
        self.assertEqual(self.database.products[10]["stock_qty"], Decimal("7"))

        self.post_status("Shipped")
        self.assertEqual(self.database.products[10]["stock_qty"], Decimal("10"))
        self.assertEqual(self.database.orders[1]["inventory_applied"], 0)

    def test_delivery_with_insufficient_stock_does_not_change_order_or_stock(self):
        self.database = FakeTextileDatabase(stock=2, quantity=3)

        response = self.post_status("Delivered")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.database.products[10]["stock_qty"], Decimal("2"))
        self.assertEqual(self.database.orders[1]["status"], "Pending")
        self.assertEqual(self.database.orders[1]["inventory_applied"], 0)

    def test_deleting_delivered_order_restores_stock(self):
        self.post_status("Delivered")

        with patch.object(textile, "_tables_ready", True), patch.object(
            textile, "db", return_value=self.database
        ):
            response = self.app.test_client().post("/textile/sales/1/delete")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.database.products[10]["stock_qty"], Decimal("10"))
        self.assertNotIn(1, self.database.orders)

    def test_saving_delivered_order_links_variant_and_deducts_stock(self):
        with patch.object(textile, "_tables_ready", True), patch.object(
            textile, "db", return_value=self.database
        ):
            response = self.app.test_client().post(
                "/textile/sales/new",
                data={
                    "customer_name": "Sample Customer",
                    "order_date": "2026-12-17",
                    "status": "Delivered",
                    "product_id[]": "10",
                    "qty[]": "2",
                    "rate[]": "12.50",
                },
            )

        self.assertEqual(response.status_code, 302)
        order = self.database.orders[2]
        self.assertEqual(order["status"], "Delivered")
        self.assertEqual(order["inventory_applied"], 1)
        self.assertEqual(self.database.items[2][0]["product_id"], 10)
        self.assertEqual(self.database.products[10]["stock_qty"], Decimal("8"))

    def test_editing_delivered_order_replaces_its_stock_deduction(self):
        client = self.app.test_client()
        with patch.object(textile, "_tables_ready", True), patch.object(
            textile, "db", return_value=self.database
        ):
            client.post(
                "/textile/sales/new",
                data={
                    "customer_name": "Sample Customer",
                    "order_date": "2026-12-17",
                    "status": "Delivered",
                    "product_id[]": "10",
                    "qty[]": "2",
                    "rate[]": "12.50",
                },
            )
            response = client.post(
                "/textile/sales/2/edit",
                data={
                    "customer_name": "Sample Customer",
                    "order_date": "2026-12-17",
                    "status": "Delivered",
                    "product_id[]": "10",
                    "qty[]": "4",
                    "rate[]": "12.50",
                },
            )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.database.products[10]["stock_qty"], Decimal("6"))
        self.assertEqual(self.database.items[2][0]["qty"], Decimal("4.000"))


if __name__ == "__main__":
    unittest.main()
