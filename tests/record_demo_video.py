"""
Record a narrated-by-text demo video (.webm + .mp4 via ffmpeg if available)
of the #2 Automation: Sales Order AI Intake (/textile/sales/parse + /textile/sales/confirm).

Usage:
    python tests/record_demo_video.py
    python tests/record_demo_video.py --headless
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import app as main_app  # noqa: E402


RAW_TEXT = (
    "Hi, Ramesh Traders here (9876543210). Need 100 mts White Cotton "
    "same rate as last time, 50 mts Navy Blue Denim at 175, 30 mts "
    "Maroon Silk, and 20 mts Emerald Velvet."
)


def show_banner(page, title: str, subtitle: str = "", hold_ms: int = 2500) -> None:
    """Inject a prominent fixed-position top banner onto the current page."""
    page.evaluate(
        """([title, subtitle]) => {
            let existing = document.getElementById("demoSegmentBanner");
            if (existing) existing.remove();
            const el = document.createElement("div");
            el.id = "demoSegmentBanner";
            el.style.cssText = [
                "position:fixed",
                "top:16px",
                "left:50%",
                "transform:translateX(-50%)",
                "z-index:999999",
                "background:linear-gradient(135deg,#0f172a,#1e293b)",
                "color:#f8fafc",
                "padding:14px 28px",
                "border-radius:12px",
                "border:2px solid #38bdf8",
                "box-shadow:0 12px 32px rgba(0,0,0,0.35)",
                "font-family:system-ui,-apple-system,Segoe UI,sans-serif",
                "text-align:center",
                "max-width:880px",
                "pointer-events:none"
            ].join(";");
            const h = document.createElement("div");
            h.textContent = title;
            h.style.cssText = "font-size:20px;font-weight:700;letter-spacing:0.2px;color:#38bdf8;";
            el.appendChild(h);
            if (subtitle) {
                const s = document.createElement("div");
                s.textContent = subtitle;
                s.style.cssText = "font-size:13px;color:#cbd5e1;margin-top:4px;";
                el.appendChild(s);
            }
            document.body.appendChild(el);
        }""",
        [title, subtitle],
    )
    if hold_ms > 0:
        page.wait_for_timeout(hold_ms)


def build_summary_html(badge: str, heading: str, items: list[str], footer: str = "") -> str:
    li_html = "\n".join(
        f'<li style="margin:14px 0;padding:14px 18px;background:#1e293b;border-left:4px solid #38bdf8;border-radius:8px;font-size:19px;line-height:1.45;">{item}</li>'
        for item in items
    )
    footer_html = (
        f'<div style="margin-top:24px;padding:14px 20px;background:#064e3b;border:1px solid #10b981;border-radius:10px;font-size:20px;font-weight:700;color:#6ee7b7;text-align:center;">{footer}</div>'
        if footer
        else ""
    )
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>{heading}</title>
</head>
<body style="margin:0;min-height:100vh;background:#0f172a;color:#f8fafc;font-family:system-ui,-apple-system,Segoe UI,sans-serif;display:flex;align-items:center;justify-content:center;">
  <div style="width:940px;padding:40px 48px;background:#111827;border:1px solid #334155;border-radius:18px;box-shadow:0 24px 60px rgba(0,0,0,0.5);">
    <div style="display:inline-block;padding:6px 14px;border-radius:999px;background:#0284c7;color:#fff;font-size:13px;font-weight:700;letter-spacing:0.6px;text-transform:uppercase;margin-bottom:14px;">{badge}</div>
    <h1 style="margin:0 0 22px 0;font-size:32px;font-weight:800;color:#f8fafc;">{heading}</h1>
    <ul style="list-style:none;padding:0;margin:0;">
      {li_html}
    </ul>
    {footer_html}
  </div>
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Record demo video for #2 Sales Order AI Intake")
    parser.add_argument("--base-url", default=os.getenv("BASE_URL", "http://127.0.0.1:5000"))
    parser.add_argument("--username", default=os.getenv("TEST_USERNAME", "admin"))
    parser.add_argument("--password", default=os.getenv("TEST_PASSWORD", "123"))
    parser.add_argument("--headless", action="store_true", help="Run headless (default is headed)")
    args = parser.parse_args()

    base_url = args.base_url.rstrip("/")
    out_dir = Path("demo_recordings")
    out_dir.mkdir(parents=True, exist_ok=True)

    temp_files: list[Path] = []
    created_order_id: int | None = None
    webm_path: Path | None = None

    def _write_temp_html(html: str) -> str:
        fd, path = tempfile.mkstemp(suffix=".html", prefix="demo_slide_")
        os.close(fd)
        p_obj = Path(path)
        p_obj.write_text(html, encoding="utf-8")
        temp_files.append(p_obj)
        return p_obj.resolve().as_uri()

    seg3_uri = _write_temp_html(
        build_summary_html(
            "Segment 3 · Automated Verification",
            "Test Coverage Behind This Feature",
            [
                "✅ 11/11 UI checks passed (test_m2_4_quick_order.py)",
                "✅ 7/7 full end-to-end checks passed (test_m2_5_e2e_confirm.py)",
                "✅ 3/3 backend validation checks passed (test_m2_5_sales_confirm.py)",
            ],
            footer="Total: 21/21 automated checks passing",
        )
    )
    seg4_uri = _write_temp_html(
        build_summary_html(
            "Segment 4 · Business & Engineering Impact",
            "Impact Summary",
            [
                "⏱ Order entry time: manual typing of every field → paste + 1-click confirm",
                "🎯 Auto-matched customer by phone number (zero re-typing of customer history)",
                "💰 Auto-suggested correct rate from last order (115) vs risking wrong catalog rate (120)",
                "⚠️ Low-confidence items (e.g. unknown fabric 'Velvet') are flagged for manual review, not silently guessed",
                "🔒 Every AI-created order is tagged source='ai_parsed' for full audit traceability",
                "✅ Zero changes to existing manual entry — fully backward compatible",
            ],
        )
    )

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=args.headless)

            # Pre-authenticate in a non-recorded context so the video begins cleanly on /textile/sales/new
            auth_ctx = browser.new_context()
            auth_page = auth_ctx.new_page()
            auth_page.goto(f"{base_url}/login", wait_until="domcontentloaded")
            auth_page.fill('input[name="username"]', args.username)
            auth_page.fill('input[name="password"]', args.password)
            with auth_page.expect_navigation(wait_until="domcontentloaded"):
                auth_page.click('button[type="submit"], input[type="submit"]')
            if "/login" in auth_page.url:
                print(f"[ERROR] Login failed for '{args.username}'.")
                auth_ctx.close()
                browser.close()
                return 1
            storage_state = auth_ctx.storage_state()
            auth_ctx.close()

            context = browser.new_context(
                storage_state=storage_state,
                viewport={"width": 1280, "height": 720},
                record_video_dir=str(out_dir),
                record_video_size={"width": 1280, "height": 720},
            )
            page = context.new_page()

            def _capture_confirm(route) -> None:
                nonlocal created_order_id
                resp = route.fetch()
                try:
                    data = resp.json()
                    created_order_id = data.get("order_id")
                except Exception:
                    pass
                route.fulfill(response=resp)

            page.route("**/textile/sales/confirm", _capture_confirm)

            # -----------------------------------------------------------------
            # SEGMENT 1 — BEFORE: Manual Order Entry (the old way)
            # -----------------------------------------------------------------
            page.goto(f"{base_url}/textile/sales/new", wait_until="domcontentloaded")
            page.click("#qoManualTab")
            show_banner(
                page,
                "BEFORE: Manual Order Entry (the old way)",
                "Every field and line item must be typed manually",
                hold_ms=2200,
            )

            page.click('input[name="customer_name"]')
            page.type('input[name="customer_name"]', "Ramesh Traders", delay=75)

            prod_sel = '#txItems tbody tr:first-child input[name="product[]"]'
            qty_sel = '#txItems tbody tr:first-child input[name="qty[]"]'
            rate_sel = '#txItems tbody tr:first-child input[name="rate[]"]'

            page.click(prod_sel)
            page.type(prod_sel, "White Cotton", delay=75)

            page.fill(qty_sel, "")
            page.type(qty_sel, "100", delay=85)

            page.fill(rate_sel, "")
            page.type(rate_sel, "115", delay=85)

            page.wait_for_timeout(1500)
            # Abandon manual form cleanly
            page.reload(wait_until="domcontentloaded")

            # -----------------------------------------------------------------
            # SEGMENT 2 — NOW: AI-Powered Quick Order
            # -----------------------------------------------------------------
            show_banner(
                page,
                "NOW: AI-Powered Quick Order",
                "Paste WhatsApp / email text → AI extracts & matches → 1-click confirm",
                hold_ms=2200,
            )

            page.click("#qoAutoTab")
            page.wait_for_selector("#qoBody", state="visible")
            page.click("#qoRawText")
            page.type("#qoRawText", RAW_TEXT, delay=22)

            page.click("#qoParseBtn")
            page.wait_for_selector("#qoReview", state="visible", timeout=30000)
            page.wait_for_timeout(3000)

            with page.expect_navigation(wait_until="domcontentloaded", timeout=15000):
                page.click("#qoConfirmBtn")

            show_banner(
                page,
                "Order Created & Saved to SQL Server",
                "Redirected to Sales Orders list with SO-xxxx, customer, and total",
                hold_ms=3000,
            )

            # -----------------------------------------------------------------
            # SEGMENT 3 — Test Coverage Behind This Feature
            # -----------------------------------------------------------------
            page.goto(seg3_uri, wait_until="domcontentloaded")
            page.wait_for_timeout(5000)

            # -----------------------------------------------------------------
            # SEGMENT 4 — Impact Summary
            # -----------------------------------------------------------------
            page.goto(seg4_uri, wait_until="domcontentloaded")
            page.wait_for_timeout(6500)

            video_obj = page.video
            context.close()
            browser.close()
            if video_obj is not None:
                webm_path = Path(video_obj.path())

    finally:
        for tf in temp_files:
            try:
                tf.unlink(missing_ok=True)
            except Exception:
                pass
        if created_order_id is not None:
            conn = main_app.get_db()
            try:
                conn.execute("DELETE FROM tx_sales_items WHERE order_id = ?", (created_order_id,))
                conn.execute("DELETE FROM tx_sales_orders WHERE id = ?", (created_order_id,))
                conn.commit()
                print(f"[CLEANUP] Deleted demo order id={created_order_id} and its items.")
            finally:
                conn.close()

    if webm_path is None or not webm_path.exists():
        print("[ERROR] Recorded .webm file was not found.")
        return 1

    print(f"[VIDEO] Recorded WebM: {webm_path.resolve()}")

    ffmpeg_bin = shutil.which("ffmpeg")
    if ffmpeg_bin:
        mp4_path = out_dir / "sales_order_ai_intake_demo.mp4"
        cmd = [
            ffmpeg_bin,
            "-y",
            "-i",
            str(webm_path),
            "-c:v",
            "libx264",
            "-crf",
            "23",
            str(mp4_path),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode == 0 and mp4_path.exists():
            print(f"[VIDEO] Converted MP4: {mp4_path.resolve()}")
        else:
            print(f"[WARN] ffmpeg conversion failed (exit {proc.returncode}); WebM is still ready at {webm_path.resolve()}")
            if proc.stderr:
                print(proc.stderr[-500:])
    else:
        print(
            "[INFO] ffmpeg is not installed. The .webm file is ready to share directly, "
            "or install ffmpeg (https://ffmpeg.org) to convert it to .mp4."
        )

    return 0


if __name__ == "__main__":
    sys.exit(main())
