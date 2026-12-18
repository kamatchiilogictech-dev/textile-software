"""
End-to-end Playwright test for M2.5: Confirm & persist AI-parsed order to database.

Usage:
    python tests/test_m2_5_e2e_confirm.py
    python tests/test_m2_5_e2e_confirm.py --headless
    TEST_USERNAME=admin TEST_PASSWORD=123 python tests/test_m2_5_e2e_confirm.py
"""
from __future__ import annotations

import argparse
import os
import re
import sys

from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import app as main_app  # noqa: E402
import textile as textile_mod  # noqa: E402


RAW_TEXT = (
    "Hi, Ramesh Traders here (9876543210). Need 100 mts White Cotton "
    "same rate as last time, 50 mts Navy Blue Denim at 175, 30 mts "
    "Maroon Silk, and 20 mts Emerald Velvet."
)


def main() -> int:
    parser = argparse.ArgumentParser(description="E2E test for M2.5 Confirm & Persist AI Order")
    parser.add_argument("--base-url", default=os.getenv("BASE_URL", "http://127.0.0.1:5000"))
    parser.add_argument("--username", default=os.getenv("TEST_USERNAME", "admin"))
    parser.add_argument("--password", default=os.getenv("TEST_PASSWORD", "123"))
    parser.add_argument("--headless", action="store_true", help="Run browser in headless mode")
    args = parser.parse_args()

    base_url = args.base_url.rstrip("/")
    results: list[tuple[str, bool, str]] = []

    def check(name: str, condition: bool, expected: str, actual: str) -> None:
        if condition:
            results.append((name, True, f"actual={actual}"))
            print(f"[PASS] {name}: {actual}")
        else:
            results.append((name, False, f"expected {expected}, got {actual}"))
            print(f"[FAIL] {name}: expected {expected}, got {actual}")

    created_order_id: int | None = None

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=args.headless, slow_mo=0 if args.headless else 150)
        context = browser.new_context()
        page = context.new_page()
        page.route("https://**/*", lambda route: route.abort())

        try:
            # a. Log in
            page.goto(f"{base_url}/login", wait_until="domcontentloaded")
            page.fill('input[name="username"]', args.username)
            page.fill('input[name="password"]', args.password)
            with page.expect_navigation(wait_until="domcontentloaded"):
                page.click('button[type="submit"], input[type="submit"]')

            if "/login" in page.url:
                err_text = (
                    page.locator(".alert, .error, .tx-alert").first.inner_text()
                    if page.locator(".alert, .error, .tx-alert").count()
                    else "still on /login"
                )
                print(f"[FAIL] Login failed for user '{args.username}': {err_text}")
                return 1

            # b. Navigate to /textile/sales/new
            page.goto(f"{base_url}/textile/sales/new", wait_until="domcontentloaded")

            # c. Use the Auto tab and paste the test message
            page.click("#qoAutoTab")
            page.wait_for_selector("#qoBody", state="visible")
            page.fill("#qoRawText", RAW_TEXT)

            # d. Click Send and wait for the AI review section
            page.click("#qoParseBtn")
            page.wait_for_selector("#qoReview", state="visible", timeout=30000)

            # e-f. Intercept /textile/sales/confirm response cleanly before navigation, click Confirm, wait for redirect
            captured_confirm: dict = {}

            def _capture_confirm(route) -> None:
                resp = route.fetch()
                captured_confirm["status"] = resp.status
                captured_confirm["body"] = resp.json()
                route.fulfill(response=resp)

            page.route("**/textile/sales/confirm", _capture_confirm)
            with page.expect_navigation(wait_until="domcontentloaded", timeout=15000):
                page.click("#qoConfirmBtn")

            confirm_status = captured_confirm.get("status")
            confirm_json = captured_confirm.get("body") or {}
            created_order_id = confirm_json.get("order_id")
            order_no = confirm_json.get("order_no", "")
            expected_redirect = confirm_json.get("redirect_url", "/textile/sales")

            check(
                "POST /textile/sales/confirm HTTP 201",
                confirm_status == 201,
                "201",
                str(confirm_status),
            )
            check(
                "Browser redirected to /textile/sales",
                page.url.rstrip("/").endswith(expected_redirect.rstrip("/")),
                f"ends with {expected_redirect!r}",
                repr(page.url),
            )

            # g. Assert newly created order appears on /textile/sales
            body_text = page.locator("table.tx-table").inner_text()
            formatted_total = textile_mod.inr(confirm_json.get("total_amount", 0), 2)

            check(
                "Order number visible on sales list",
                bool(re.match(r"^SO-\d+$", order_no)) and order_no in body_text,
                f"SO-xxxx ({order_no!r}) in table",
                repr(order_no),
            )
            check(
                "Customer name 'Ramesh Traders' visible on sales list",
                "Ramesh Traders" in body_text,
                "'Ramesh Traders' in table",
                "found" if "Ramesh Traders" in body_text else "not found",
            )
            check(
                "Total amount visible on sales list",
                formatted_total in body_text,
                f"{formatted_total!r} in table",
                f"formatted_total={formatted_total!r}",
            )

            # h. Independently verify in SQL Server via pyodbc
            conn = main_app.get_db()
            try:
                order_row = conn.execute(
                    "SELECT id, order_no, customer_name, total_amount, status, source, customer_id, customer_phone "
                    "FROM tx_sales_orders WHERE id = ?",
                    (created_order_id,),
                ).fetchone()
                check(
                    "DB tx_sales_orders row exists with source='ai_parsed'",
                    order_row is not None and order_row["source"] == "ai_parsed" and order_row["customer_name"] == "Ramesh Traders",
                    "row with source='ai_parsed' and customer_name='Ramesh Traders'",
                    repr(dict(order_row)) if order_row else "None",
                )

                item_rows = conn.execute(
                    "SELECT product, qty, rate, amount FROM tx_sales_items WHERE order_id = ? ORDER BY id",
                    (created_order_id,),
                ).fetchall()
                items_valid = (
                    len(item_rows) == 4
                    and all(float(r["qty"]) > 0 and float(r["rate"]) >= 0 and round(float(r["qty"]) * float(r["rate"]), 2) == round(float(r["amount"]), 2) for r in item_rows)
                )
                check(
                    "DB tx_sales_items has 4 valid rows",
                    items_valid,
                    "4 rows with amount == qty * rate",
                    f"count={len(item_rows)}",
                )
            finally:
                conn.close()

            # j. Garbled customer name ("Ramesh Priyadas") + matching phone ("9876543210")
            # must resolve to DB customer name ("Ramesh Traders") in review UI and DB row.
            garbled_order_id: int | None = None
            try:
                page.goto(f"{base_url}/textile/sales/new", wait_until="domcontentloaded")
                page.click("#qoAutoTab")
                page.wait_for_selector("#qoBody", state="visible")
                page.fill(
                    "#qoRawText",
                    "Hi, Ramesh Priyadas here (9876543210). Need 100 mts White Cotton same rate as last time.",
                )
                page.click("#qoParseBtn")
                page.wait_for_selector("#qoReview", state="visible", timeout=30000)

                ui_cust_name = page.input_value("#qoCustomerName").strip()
                check(
                    "Review UI overrides garbled name with DB customer_name",
                    ui_cust_name == "Ramesh Traders",
                    "'Ramesh Traders'",
                    repr(ui_cust_name),
                )

                captured_garbled: dict = {}

                def _capture_garbled(route) -> None:
                    resp = route.fetch()
                    captured_garbled["status"] = resp.status
                    captured_garbled["body"] = resp.json()
                    route.fulfill(response=resp)

                page.route("**/textile/sales/confirm", _capture_garbled)
                with page.expect_navigation(wait_until="domcontentloaded", timeout=15000):
                    page.click("#qoConfirmBtn")

                garbled_order_id = (captured_garbled.get("body") or {}).get("order_id")
                conn2 = main_app.get_db()
                try:
                    g_row = conn2.execute(
                        "SELECT customer_name FROM tx_sales_orders WHERE id = ?",
                        (garbled_order_id,),
                    ).fetchone()
                    check(
                        "DB row persists DB customer_name instead of garbled name",
                        g_row is not None and g_row["customer_name"] == "Ramesh Traders",
                        "'Ramesh Traders'",
                        repr(g_row["customer_name"] if g_row else None),
                    )
                finally:
                    conn2.close()
            finally:
                if garbled_order_id is not None:
                    conn3 = main_app.get_db()
                    try:
                        conn3.execute("DELETE FROM tx_sales_items WHERE order_id = ?", (garbled_order_id,))
                        conn3.execute("DELETE FROM tx_sales_orders WHERE id = ?", (garbled_order_id,))
                        conn3.commit()
                        print(f"[CLEANUP] Deleted garbled-name test order id={garbled_order_id} and its items.")
                    finally:
                        conn3.close()

        finally:
            browser.close()
            # i. Clean up test order & items even on failure
            if created_order_id is not None:
                conn = main_app.get_db()
                try:
                    conn.execute("DELETE FROM tx_sales_items WHERE order_id = ?", (created_order_id,))
                    conn.execute("DELETE FROM tx_sales_orders WHERE id = ?", (created_order_id,))
                    conn.commit()
                    print(f"[CLEANUP] Deleted test order id={created_order_id} and its items.")
                finally:
                    conn.close()

    passed = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print(f"\n=== SUMMARY: {passed}/{total} checks passed ===")
    for name, ok, detail in results:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name} ({detail})")

    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
