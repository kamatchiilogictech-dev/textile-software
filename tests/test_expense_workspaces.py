import unittest
from unittest.mock import patch

import app as app_module
from werkzeug.exceptions import NotFound


class RecordingCursor:
    lastrowid = 41

    def __init__(self, database):
        self.database = database

    def execute(self, query, params=()):
        self.database.statements.append((query, params))
        return self

    def fetchone(self):
        return None

    def fetchall(self):
        return []


class RecordingDatabase:
    def __init__(self):
        self.statements = []

    def cursor(self):
        return RecordingCursor(self)

    def execute(self, query, params=()):
        self.statements.append((query, params))
        return RecordingCursor(self)

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


class DashboardCursor:
    def fetchone(self):
        return (0,)

    def fetchall(self):
        return []


class ExpenseWorkspaceTests(unittest.TestCase):
    def test_expense_list_uses_selected_workspace(self):
        database = RecordingDatabase()
        database.execute = lambda query, params=(): (
            database.statements.append((query, params)) or DashboardCursor()
        )
        with patch.object(app_module, "get_db", return_value=database), patch.object(
            app_module, "render_template", return_value="rendered"
        ):
            with app_module.app.test_request_context("/expense?workspace=textile"):
                result = app_module.expense_dashboard()

        self.assertEqual(result, "rendered")
        self.assertTrue(
            any(
                "WHERE e.workspace = ?" in query and params == ("textile",)
                for query, params in database.statements
            )
        )
        self.assertEqual(database.statements[0][1], ("textile",))

    def test_new_expense_is_saved_to_selected_workspace(self):
        database = RecordingDatabase()
        with patch.object(app_module, "get_db", return_value=database), patch.object(
            app_module.textile, "ensure_tables"
        ), patch.object(app_module, "generate_expense_pdf_80mm"):
            with app_module.app.test_request_context(
                "/expense/add?workspace=textile",
                method="POST",
                data={"expense_name": "Electricity", "expense_amount": "1200.00"},
            ):
                response = app_module.expense_add()

        insert_query, insert_params = next(
            (query, params)
            for query, params in database.statements
            if "INSERT INTO expenses" in query
        )
        self.assertIn("workspace, customer_name", insert_query)
        self.assertEqual(insert_params[-2:], ("textile", None))
        self.assertIn("workspace=textile", response.headers["Location"])

    def test_textile_expense_customers_are_loaded_from_textile_sales(self):
        database = RecordingDatabase()
        with patch.object(app_module, "get_db", return_value=database), patch.object(
            app_module.textile, "ensure_tables"
        ):
            with app_module.app.test_request_context("/expense/add?workspace=textile"):
                app_module.expense_add()

        self.assertTrue(
            any("FROM tx_sales_orders" in query for query, _ in database.statements)
        )

    def test_expense_edit_cannot_read_other_workspace_record(self):
        database = RecordingDatabase()
        with patch.object(app_module, "get_db", return_value=database):
            with app_module.app.test_request_context(
                "/expense/41/edit?workspace=textile"
            ):
                with self.assertRaises(NotFound):
                    app_module.expense_edit(41)

        query, params = database.statements[0]
        self.assertIn("id = ? AND workspace = ?", query)
        self.assertEqual(params, (41, "textile"))


if __name__ == "__main__":
    unittest.main()
