import json
import unittest
from unittest.mock import patch

from flask import Flask, session

import access_control


class FakeCursor:
    def __init__(self, rows=None):
        self.rows = rows or []

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class FakeDatabase:
    def __init__(self, permissions):
        self.permissions = permissions

    def execute(self, query, params=()):
        if "SELECT is_active FROM erp_access_users" in query:
            return FakeCursor([{"is_active": 1}])
        if "SELECT workspace FROM erp_access_user_workspaces" in query:
            return FakeCursor([{"workspace": "textile"}])
        if "SELECT s.branch_id, s.warehouse_id" in query:
            return FakeCursor([{"branch_id": 1, "warehouse_id": None}])
        if "SELECT id FROM erp_access_branches WHERE name" in query:
            return FakeCursor([{"id": 1}])
        if "SELECT p.can_read" in query:
            return FakeCursor(self.permissions)
        return FakeCursor()

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


class AccessControlRequestTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.secret_key = "test-key"

        def result(**kwargs):
            return json.dumps(access_control._request_access())

        self.app.add_url_rule(
            "/textile/purchases/new",
            endpoint="textile.purchase_new",
            view_func=result,
            methods=["GET", "POST"],
        )
        self.app.add_url_rule(
            "/inventory/<int:item_id>/delete",
            endpoint="inventory_delete",
            view_func=result,
            methods=["POST"],
        )
        self.app.add_url_rule(
            "/dashboard",
            endpoint="dashboard",
            view_func=result,
            methods=["GET"],
        )
        self.app.add_url_rule("/tailors", endpoint="tailors", view_func=result)
        self.app.add_url_rule(
            "/api/staff/<staff_code>", endpoint="get_staff_name", view_func=result
        )
        self.app.add_url_rule("/settings", endpoint="settings", view_func=result)

    def test_textile_purchase_post_requires_add_permission(self):
        response = self.app.test_client().post("/textile/purchases/new")
        self.assertEqual(
            json.loads(response.get_data(as_text=True)),
            ["textile", "purchase", "add", "purchase_orders"],
        )

    def test_inventory_delete_requires_delete_permission(self):
        response = self.app.test_client().post("/inventory/37/delete")
        self.assertEqual(
            json.loads(response.get_data(as_text=True)),
            ["showroom", "inventory", "delete", "stock"],
        )

    def test_workspace_query_selects_showroom_dashboard(self):
        response = self.app.test_client().get("/dashboard?workspace=showroom")
        self.assertEqual(
            json.loads(response.get_data(as_text=True)),
            ["showroom", "dashboard", "read", "dashboard"],
        )

    def test_employee_workspace_query_selects_textile_hr(self):
        response = self.app.test_client().get("/tailors?workspace=textile")
        self.assertEqual(
            json.loads(response.get_data(as_text=True)),
            ["textile", "hr", "read", "employees"],
        )

    def test_staff_lookup_requires_workspace_finance_access(self):
        response = self.app.test_client().get("/api/staff/S001?workspace=textile")
        self.assertEqual(
            json.loads(response.get_data(as_text=True)),
            ["textile", "finance", "read", "expenses"],
        )

    def test_settings_is_admin_only(self):
        response = self.app.test_client().get("/settings")
        self.assertEqual(
            json.loads(response.get_data(as_text=True)),
            ["showroom", "admin", "read", "settings"],
        )

    def test_backend_denies_missing_permission(self):
        self.app.add_url_rule(
            "/textile/dashboard",
            endpoint="textile.dashboard",
            view_func=lambda: "dashboard",
        )
        self.app.before_request(access_control._before_request)
        with patch.object(access_control, "ensure_schema"), patch.object(
            access_control, "_get_db", return_value=FakeDatabase([])
        ):
            client = self.app.test_client()
            with client.session_transaction() as user_session:
                user_session["is_authenticated"] = True
                user_session["access_user_id"] = 7
                user_session["workspace_mode"] = "textile"
            response = client.get("/textile/dashboard")
        self.assertEqual(response.status_code, 403)

    def test_backend_allows_assigned_read_permission(self):
        self.app.add_url_rule(
            "/textile/dashboard",
            endpoint="textile.dashboard",
            view_func=lambda: "dashboard",
        )
        self.app.before_request(access_control._before_request)
        permission = [{"can_read": 1, "can_edit": 0, "can_add": 0, "can_delete": 0, "requires_approval": 0}]
        with patch.object(access_control, "ensure_schema"), patch.object(
            access_control, "_get_db", return_value=FakeDatabase(permission)
        ):
            client = self.app.test_client()
            with client.session_transaction() as user_session:
                user_session["is_authenticated"] = True
                user_session["access_user_id"] = 7
                user_session["workspace_mode"] = "textile"
            response = client.get("/textile/dashboard")
        self.assertEqual(response.status_code, 200)


if __name__ == "__main__":
    unittest.main()
