from __future__ import annotations

import os
import sys
import uuid

import pytest
from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
load_dotenv()

import app as main_app  # noqa: E402


@pytest.fixture()
def client():
    main_app.app.config["TESTING"] = True
    with main_app.app.test_client() as c:
        with c.session_transaction() as sess:
            sess["is_authenticated"] = True
            sess["username"] = "admin"
        yield c


def _cleanup_order_and_customer(order_id: int | None, customer_id: int | None = None) -> None:
    conn = main_app.get_db()
    try:
        if order_id is not None:
            conn.execute("DELETE FROM tx_sales_items WHERE order_id = ?", (order_id,))
            conn.execute("DELETE FROM tx_sales_orders WHERE id = ?", (order_id,))
        if customer_id is not None:
            conn.execute("DELETE FROM customers WHERE id = ?", (customer_id,))
        conn.commit()
    finally:
        conn.close()


def test_confirm_validation_errors(client):
    # Empty / invalid payload
    r = client.post("/textile/sales/confirm", data="not-json", content_type="application/json")
    assert r.status_code == 400

    # Empty customer_name
    r = client.post("/textile/sales/confirm", json={
        "customer_name": "   ",
        "customer_phone": "9876543210",
        "customer_id": None,
        "delivery_date": None,
        "line_items": [{"fabric_type": "Cotton", "color": "White", "qty": 10, "uom": "mts", "rate": 100}],
    })
    assert r.status_code == 400

    # Invalid customer_phone (no digits)
    r = client.post("/textile/sales/confirm", json={
        "customer_name": "Test Buyer",
        "customer_phone": "abc---",
        "customer_id": None,
        "delivery_date": None,
        "line_items": [{"fabric_type": "Cotton", "color": "White", "qty": 10, "uom": "mts", "rate": 100}],
    })
    assert r.status_code == 400

    # Empty line_items
    r = client.post("/textile/sales/confirm", json={
        "customer_name": "Test Buyer",
        "customer_phone": "9876543210",
        "customer_id": None,
        "delivery_date": None,
        "line_items": [],
    })
    assert r.status_code == 400

    # Invalid line_item qty <= 0
    r = client.post("/textile/sales/confirm", json={
        "customer_name": "Test Buyer",
        "customer_phone": "9876543210",
        "customer_id": None,
        "delivery_date": None,
        "line_items": [{"fabric_type": "Cotton", "color": "White", "qty": 0, "uom": "mts", "rate": 100}],
    })
    assert r.status_code == 400

    # Invalid line_item rate < 0
    r = client.post("/textile/sales/confirm", json={
        "customer_name": "Test Buyer",
        "customer_phone": "9876543210",
        "customer_id": None,
        "delivery_date": None,
        "line_items": [{"fabric_type": "Cotton", "color": "White", "qty": 5, "uom": "mts", "rate": -1}],
    })
    assert r.status_code == 400


def test_confirm_creates_new_customer_and_order(client):
    unique_phone = f"99{uuid.uuid4().int % 10**8:08d}"
    order_id = None
    customer_id = None
    try:
        resp = client.post("/textile/sales/confirm", json={
            "customer_name": "M2.5 Test Textile Buyer",
            "customer_phone": f"+91 {unique_phone[:5]}-{unique_phone[5:]}",
            "customer_id": None,
            "delivery_date": "2026-12-25",
            "line_items": [
                {"fabric_type": "Cotton", "color": "White", "qty": 10, "uom": "mts", "rate": 120.5},
                {"fabric_type": "Silk", "color": None, "qty": 5, "uom": "mts", "rate": 0},
            ],
        })
        assert resp.status_code == 201, resp.get_data(as_text=True)
        data = resp.get_json()
        assert data["ok"] is True
        assert data["order_no"].startswith("SO-")
        assert data["status"] == "Pending"
        assert data["redirect_url"] == "/textile/sales"
        assert data["total_amount"] == pytest.approx(1205.0)
        order_id = data["order_id"]
        customer_id = data["customer_id"]
        assert isinstance(customer_id, int)

        conn = main_app.get_db()
        try:
            cust = conn.execute("SELECT id, name, phone, created_at FROM customers WHERE id = ?", (customer_id,)).fetchone()
            assert cust is not None
            assert cust["phone"] == f"91{unique_phone}"
            assert cust["created_at"] is not None

            order = conn.execute("SELECT * FROM tx_sales_orders WHERE id = ?", (order_id,)).fetchone()
            assert order is not None
            assert order["order_no"] == data["order_no"]
            assert order["status"] == "Pending"
            assert order["source"] == "ai_parsed"
            assert order["customer_id"] == customer_id
            assert order["customer_phone"] == f"91{unique_phone}"
            assert float(order["total_amount"]) == pytest.approx(1205.0)

            items = conn.execute("SELECT * FROM tx_sales_items WHERE order_id = ? ORDER BY id", (order_id,)).fetchall()
            assert len(items) == 2
            assert items[0]["product"] == "Cotton White"
            assert float(items[0]["amount"]) == pytest.approx(1205.0)
            assert items[1]["product"] == "Silk"
            assert float(items[1]["amount"]) == pytest.approx(0.0)
        finally:
            conn.close()
    finally:
        _cleanup_order_and_customer(order_id, customer_id)


def test_confirm_reuses_existing_customer_on_null_id_and_direct_id(client):
    unique_phone = f"98{uuid.uuid4().int % 10**8:08d}"
    order_id_1 = None
    order_id_2 = None
    customer_id = None
    try:
        # First call creates the customer
        r1 = client.post("/textile/sales/confirm", json={
            "customer_name": "M2.5 Existing Buyer",
            "customer_phone": unique_phone,
            "customer_id": None,
            "delivery_date": None,
            "line_items": [{"fabric_type": "Denim", "color": "Navy", "qty": 2, "uom": "mts", "rate": 200}],
        })
        assert r1.status_code == 201
        d1 = r1.get_json()
        order_id_1 = d1["order_id"]
        customer_id = d1["customer_id"]

        # Second call with customer_id=None and same phone reuses existing customer_id
        r2 = client.post("/textile/sales/confirm", json={
            "customer_name": "M2.5 Existing Buyer",
            "customer_phone": unique_phone,
            "customer_id": None,
            "delivery_date": None,
            "line_items": [{"fabric_type": "Linen", "color": "Beige", "qty": 3, "uom": "mts", "rate": 150}],
        })
        assert r2.status_code == 201
        d2 = r2.get_json()
        order_id_2 = d2["order_id"]
        assert d2["customer_id"] == customer_id
        assert d2["order_no"] != d1["order_no"]

        # Third call with explicit customer_id uses it directly
        r3 = client.post("/textile/sales/confirm", json={
            "customer_name": "M2.5 Existing Buyer",
            "customer_phone": unique_phone,
            "customer_id": customer_id,
            "delivery_date": None,
            "line_items": [{"fabric_type": "Cotton", "color": "Black", "qty": 4, "uom": "mts", "rate": 100}],
        })
        assert r3.status_code == 201
        d3 = r3.get_json()
        assert d3["customer_id"] == customer_id
        _cleanup_order_and_customer(d3["order_id"], None)
    finally:
        _cleanup_order_and_customer(order_id_1, None)
        _cleanup_order_and_customer(order_id_2, customer_id)


def test_resolve_matches_prefers_db_customer_name_when_phone_matches():
    import textile as textile_mod

    unique_phone = f"97{uuid.uuid4().int % 10**8:08d}"
    conn = main_app.get_db()
    customer_id = None
    try:
        code_row = conn.execute(
            "SELECT ISNULL(MAX(TRY_CAST(customer_code AS INT)), 0) + 1 AS next_code FROM customers"
        ).fetchone()
        next_code = str(int(code_row["next_code"] if code_row and code_row["next_code"] else 1))
        cur = conn.execute(
            "INSERT INTO customers (customer_code, name, phone, created_at) VALUES (?, ?, ?, GETDATE())",
            (next_code, "Ramesh Traders", unique_phone),
        )
        customer_id = int(cur.lastrowid)
        conn.commit()

        parsed = {
            "customer_name": "Ramesh Priyadas",
            "customer_phone": unique_phone,
            "delivery_date": None,
            "line_items": [{"fabric_type": "Cotton", "color": "White", "qty": 10, "uom": "mts", "rate_hint": None}],
        }
        resolved = textile_mod.resolve_matches(parsed, conn)
        assert resolved["matched_customer"]["matched"] is True
        assert resolved["customer_name"] == "Ramesh Traders"
    finally:
        if customer_id is not None:
            conn.execute("DELETE FROM customers WHERE id = ?", (customer_id,))
            conn.commit()
        conn.close()


def test_sales_transcribe_accepts_webm_and_guides_whisper(client, monkeypatch):
    import io
    from types import SimpleNamespace

    import textile as textile_mod

    calls = {}

    class FakeGroq:
        def __init__(self, api_key):
            self.audio = SimpleNamespace(
                transcriptions=SimpleNamespace(create=self.transcribe)
            )
            self.chat = SimpleNamespace(
                completions=SimpleNamespace(create=self.normalize)
            )

        def transcribe(self, **kwargs):
            calls["audio"] = kwargs
            return SimpleNamespace(text="Need 50 mts cotton, white, rate 100.")

        def normalize(self, **kwargs):
            calls["normalization"] = kwargs
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="Need 50 mts cotton, white, rate 100."))]
            )

    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setattr(textile_mod, "Groq", FakeGroq)

    response = client.post(
        "/textile/sales/transcribe",
        data={"file": (io.BytesIO(b"audio-data"), "voice-order.webm")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 200
    assert response.get_json()["raw_transcript"] == "Need 50 mts cotton, white, rate 100."
    assert calls["audio"]["file"][0].endswith(".webm")
    assert "Transcribe every spoken detail" in calls["audio"]["prompt"]
    normalization_prompt = calls["normalization"]["messages"][0]["content"]
    assert "never summarize, shorten, or omit details" in normalization_prompt
