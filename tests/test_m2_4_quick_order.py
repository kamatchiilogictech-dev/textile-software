"""
End-to-end Playwright test for M2.4 Quick Order UI on /textile/sales/new.

Usage:
    python tests/test_m2_4_quick_order.py
    python tests/test_m2_4_quick_order.py --headless
    TEST_USERNAME=admin TEST_PASSWORD=123 python tests/test_m2_4_quick_order.py
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from playwright.sync_api import sync_playwright

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


RAW_TEXT = (
    "Hi, Ramesh Traders here (9876543210). Need 100 mts White Cotton "
    "same rate as last time, 50 mts Navy Blue Denim at 175, 30 mts "
    "Maroon Silk, and 20 mts Emerald Velvet."
)


def main() -> int:
    parser = argparse.ArgumentParser(description="E2E test for M2.4 Quick Order UI")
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

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=args.headless, slow_mo=0 if args.headless else 150)
        context = browser.new_context()
        page = context.new_page()
        page.route("https://**/*", lambda route: route.abort())

        try:
            # 1. Log in
            page.goto(f"{base_url}/login", wait_until="domcontentloaded")
            page.fill('input[name="username"]', args.username)
            page.fill('input[name="password"]', args.password)
            with page.expect_navigation(wait_until="domcontentloaded"):
                page.click('button[type="submit"], input[type="submit"]')

            if "/login" in page.url:
                err_text = page.locator(".alert, .error, .tx-alert").first.inner_text() if page.locator(".alert, .error, .tx-alert").count() else "still on /login"
                print(f"[FAIL] Login failed for user '{args.username}': {err_text}")
                return 1

            # 2. Navigate to /textile/sales/new
            page.goto(f"{base_url}/textile/sales/new", wait_until="domcontentloaded")

            # 3. Verify the Manual/Auto switch and the Auto-first default.
            check(
                "Auto tab is the default and manual form stays available",
                page.locator("#qoAutoTab").get_attribute("aria-selected") == "true"
                and page.locator("#qoBody").is_visible()
                and not page.locator("#txForm").is_visible(),
                "Auto selected; quick-order panel visible; manual form hidden",
                f"selected={page.locator('#qoAutoTab').get_attribute('aria-selected')}, auto_visible={page.locator('#qoBody').is_visible()}, manual_visible={page.locator('#txForm').is_visible()}",
            )
            page.click("#qoManualTab")
            check(
                "Manual tab shows the original order form",
                page.locator("#qoManualTab").get_attribute("aria-selected") == "true"
                and page.locator("#txForm").is_visible()
                and not page.locator("#qoBody").is_visible(),
                "manual form visible; quick-order panel hidden",
                f"manual_visible={page.locator('#txForm').is_visible()}, auto_visible={page.locator('#qoBody').is_visible()}",
            )
            page.click("#qoAutoTab")
            check(
                "Send button starts the AI parse flow",
                page.locator("#qoParseBtn").inner_text().strip() == "Send",
                "button label is Send",
                repr(page.locator("#qoParseBtn").inner_text().strip()),
            )

            # 4. Verify live microphone recording uses the existing transcription endpoint.
            captured_audio: dict = {}

            def _mock_transcription(route) -> None:
                captured_audio["content_type"] = route.request.headers.get("content-type", "")
                captured_audio["body"] = route.request.post_data or ""
                route.fulfill(
                    status=200,
                    json={
                        "transcript": "Normalized order message",
                        "raw_transcript": "Original ASR order message",
                        "normalization_incomplete": True,
                        "warning": "Use the original transcript if normalization is incomplete.",
                    },
                )

            page.route("**/textile/sales/transcribe", _mock_transcription)
            page.click("#qoVoiceMenuBtn")
            check(
                "Voice note button reveals record and upload options",
                page.locator("#qoRecordBtn").is_visible()
                and page.locator('label[for="qoVoiceFile"]').is_visible(),
                "record and upload actions visible",
                f"record_visible={page.locator('#qoRecordBtn').is_visible()}, upload_visible={page.locator('label[for=\"qoVoiceFile\"]').is_visible()}",
            )
            page.evaluate("""() => {
              const track = { stop: () => { window.__audioTrackStopped = true; } };
              window.__audioTrackStopped = false;
              Object.defineProperty(navigator, "mediaDevices", {
                configurable: true,
                value: { getUserMedia: async () => ({ getTracks: () => [track] }) }
              });
              class MockMediaRecorder extends EventTarget {
                static isTypeSupported(type) { return type === "audio/webm;codecs=opus"; }
                constructor(stream, options) {
                  super();
                  this.stream = stream;
                  this.mimeType = options.mimeType;
                  this.state = "inactive";
                }
                start() { this.state = "recording"; }
                stop() {
                  this.state = "inactive";
                  const dataEvent = new Event("dataavailable");
                  Object.defineProperty(dataEvent, "data", {
                    value: new Blob(["test audio"], { type: this.mimeType })
                  });
                  this.dispatchEvent(dataEvent);
                  this.dispatchEvent(new Event("stop"));
                }
              }
              window.MediaRecorder = MockMediaRecorder;
            }""")
            page.click("#qoRecordBtn")
            page.wait_for_function(
                "() => document.getElementById('qoRecordingStatus').textContent === 'Recording…'"
            )
            page.click("#qoStopRecordBtn")
            page.wait_for_function(
                "() => document.getElementById('qoRawText').value === 'Original ASR order message'"
            )
            check(
                "Mic recording uploads WebM and defaults to raw text when normalization is incomplete",
                "multipart/form-data" in captured_audio.get("content_type", "")
                and "sales-order.webm" in captured_audio.get("body", "")
                and page.input_value("#qoRawText") == "Original ASR order message"
                and page.evaluate("window.__audioTrackStopped") is True
                and not page.locator("#qoReview").is_visible(),
                "multipart WebM sent to transcription; raw text visible; mic released; review still gated on Parse",
                f"content-type={captured_audio.get('content_type')!r}, raw={page.input_value('#qoRawText')!r}, mic_released={page.evaluate('window.__audioTrackStopped')}",
            )
            page.unroute("**/textile/sales/transcribe", _mock_transcription)

            # 5. Fill textarea and run the existing text-to-order flow.
            page.fill("#qoRawText", RAW_TEXT)

            # 6. Click "Parse with AI" and wait for review section
            page.click("#qoParseBtn")
            page.wait_for_selector("#qoReview", state="visible", timeout=30000)

            # 6. Assertions on parsed & matched fields
            cust_name = page.input_value("#qoCustomerName").strip()
            check("Customer name", cust_name == "Ramesh Traders", "'Ramesh Traders'", repr(cust_name))

            cust_phone = page.input_value("#qoCustomerPhone").strip()
            check("Customer phone", cust_phone == "9876543210", "'9876543210'", repr(cust_phone))

            badge_text = page.locator("#qoCustomerBadge").inner_text().strip()
            check(
                "Match badge",
                "Matched" in badge_text and "New Customer" not in badge_text,
                "contains 'Matched' (not 'New Customer')",
                repr(badge_text),
            )

            rows = page.locator("#qoItemsTable tbody tr")
            row_count = rows.count()
            check("Line item row count", row_count == 4, "4 rows", str(row_count))

            def find_row_by_fabric(keyword: str):
                for idx in range(rows.count()):
                    r = rows.nth(idx)
                    ft = r.locator('input[data-field="fabric_type"]').input_value().lower()
                    if keyword.lower() in ft:
                        return r
                return None

            def norm_rate(val: str) -> str:
                try:
                    f = float(val)
                    return str(int(f)) if f.is_integer() else str(f)
                except ValueError:
                    return val

            cotton_row = find_row_by_fabric("cotton")
            cotton_rate = norm_rate(cotton_row.locator('input[data-field="rate"]').input_value()) if cotton_row else "<row not found>"
            check("Cotton rate", cotton_rate == "115", "'115'", repr(cotton_rate))

            denim_row = find_row_by_fabric("denim")
            denim_rate = norm_rate(denim_row.locator('input[data-field="rate"]').input_value()) if denim_row else "<row not found>"
            check("Denim rate", denim_rate == "175", "'175'", repr(denim_rate))

            silk_row = find_row_by_fabric("silk")
            silk_rate = norm_rate(silk_row.locator('input[data-field="rate"]').input_value()) if silk_row else "<row not found>"
            check("Silk rate", silk_rate == "420", "'420'", repr(silk_rate))

            velvet_row = find_row_by_fabric("velvet")
            if velvet_row:
                velvet_style = velvet_row.get_attribute("style") or ""
                warn_title_count = velvet_row.locator('span[title*="Low confidence"]').count()
                has_warn = ("fffbeb" in velvet_style.lower()) and (warn_title_count > 0)
                check(
                    "Velvet needs_review warning",
                    has_warn,
                    "row background #fffbeb and warning span[title*='Low confidence']",
                    f"style={velvet_style!r}, warn_spans={warn_title_count}",
                )

                velvet_rate_style = velvet_row.locator('input[data-field="rate"]').get_attribute("style") or ""
                has_rate_hl = ("dc2626" in velvet_rate_style.lower()) or ("fef2f2" in velvet_rate_style.lower())
                check(
                    "Velvet rate_source='none' highlight",
                    has_rate_hl,
                    "rate input style containing #dc2626 / #fef2f2",
                    f"style={velvet_rate_style!r}",
                )
            else:
                check("Velvet needs_review warning", False, "Velvet row present", "not found")
                check("Velvet rate_source='none' highlight", False, "Velvet row present", "not found")

            # 7. Click "+ Add Row" -> 5th row appears
            page.click("#qoAddRow")
            count_after_add = rows.count()
            check("Add Row increases count to 5", count_after_add == 5, "5 rows", str(count_after_add))

            # 8. Click "Remove" on 5th row -> back to 4 rows
            rows.nth(4).locator("button.qo-rm").click()
            count_after_rm = rows.count()
            check("Remove Row restores count to 4", count_after_rm == 4, "4 rows", str(count_after_rm))

        finally:
            browser.close()

    passed = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print(f"\n=== SUMMARY: {passed}/{total} checks passed ===")
    for name, ok, detail in results:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name} ({detail})")

    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
