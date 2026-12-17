import unittest
from datetime import date
from decimal import Decimal
from unittest.mock import patch

import app as app_module
from werkzeug.exceptions import NotFound


class RecordingCursor:
    def __init__(self, rows=None, lastrowid=17):
        self.rows = rows or []
        self.lastrowid = lastrowid

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.rows[0] if self.rows else None


class RecordingDatabase:
    def __init__(self):
        self.statements = []

    def execute(self, query, params=()):
        self.statements.append((query, params))
        return RecordingCursor()

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


class StaffWorkspaceTests(unittest.TestCase):
    def test_staff_list_filters_to_selected_workspace(self):
        for workspace in ("textile", "showroom"):
            database = RecordingDatabase()
            with patch.object(app_module, "get_db", return_value=database), patch.object(
                app_module, "render_template", return_value="rendered"
            ):
                with app_module.app.test_request_context(
                    f"/tailors?workspace={workspace}"
                ):
                    result = app_module.tailors()

            self.assertEqual(result, "rendered")
            list_query, params = database.statements[0]
            self.assertIn("WHERE t.workspace = ?", list_query)
            self.assertEqual(params, (workspace,))

    def test_new_employee_saves_workspace_and_profile_fields(self):
        database = RecordingDatabase()
        form = {
            "name": "Asha",
            "role": "Operator",
            "phone": "9876543210",
            "status": "Active",
            "staff_type": "Part Time",
            "initial_salary": "12500.50",
            "joining_date": "2026-01-15",
        }
        with patch.object(app_module, "get_db", return_value=database):
            with app_module.app.test_request_context(
                "/tailors/add?workspace=textile", method="POST", data=form
            ):
                response = app_module.tailor_add()

        insert_query, insert_params = next(
            (query, params)
            for query, params in database.statements
            if "INSERT INTO tailors" in query
        )
        self.assertIn("workspace", insert_query)
        self.assertEqual(insert_params[6:], (
            "textile",
            "Part Time",
            Decimal("12500.50"),
            date(2026, 1, 15),
        ))
        self.assertIn("workspace=textile", response.headers["Location"])

    def test_employee_detail_cannot_read_other_workspace_record(self):
        database = RecordingDatabase()
        with patch.object(app_module, "get_db", return_value=database):
            with app_module.app.test_request_context(
                "/tailors/17?workspace=textile"
            ):
                with self.assertRaises(NotFound):
                    app_module.tailor_detail(17)

        query, params = database.statements[0]
        self.assertIn("id = ? AND workspace = ?", query)
        self.assertEqual(params, (17, "textile"))

    def test_staff_form_rejects_negative_salary(self):
        form = {
            "name": "Asha",
            "role": "Operator",
            "phone": "9876543210",
            "staff_type": "Full Time",
            "initial_salary": "-1",
            "joining_date": "2026-01-15",
        }
        with app_module.app.test_request_context(
            "/tailors/add?workspace=showroom", method="POST", data=form
        ):
            fields, error = app_module.validate_staff_form()

        self.assertIsNone(fields)
        self.assertEqual(error, "Enter a valid non-negative initial salary.")


if __name__ == "__main__":
    unittest.main()
