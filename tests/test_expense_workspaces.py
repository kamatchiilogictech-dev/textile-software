import unittest
from decimal import Decimal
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


class VendorCursor(RecordingCursor):
    def fetchall(self):
        return [{"name": "Vendor Alpha"}]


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


class VendorDatabase(RecordingDatabase):
    def execute(self, query, params=()):
        self.statements.append((query, params))
        return VendorCursor(self) if "FROM vendors" in query else RecordingCursor(self)


class DashboardCursor:
    def fetchone(self):
        return (0,)

    def fetchall(self):
        return []


class ResultCursor:
    def __init__(self, rows):
        self.rows = rows

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class SalaryExpenseDatabase(VendorDatabase):
    def execute(self, query, params=()):
        self.statements.append((query, params))
        if "FROM vendors" in query:
            return VendorCursor(self)
        if "SELECT id, tailor_code, initial_salary FROM tailors" in query:
            return ResultCursor([{
                "id": 17,
                "tailor_code": "OP017",
                "initial_salary": Decimal("12500"),
            }])
        if "FROM staff_attendance" in query:
            return ResultCursor([{
                "marked_days": 3,
                "present_days": 2,
                "deductions": Decimal("750"),
            }])
        return RecordingCursor(self)


class SalaryDashboardDatabase(RecordingDatabase):
    def execute(self, query, params=()):
        self.statements.append((query, params))
        if "FROM tailors" in query:
            return ResultCursor([{
                "id": 17,
                "tailor_code": "OP017",
                "name": "Asha",
                "role": "Operator",
                "staff_type": "Full Time",
                "initial_salary": Decimal("9000"),
            }])
        if "FROM staff_attendance a" in query:
            return ResultCursor([{
                "staff_id": 17,
                "marked_days": 3,
                "present_days": 2,
                "deductions": Decimal("500"),
            }])
        return DashboardCursor()


class ExpenseWorkspaceTests(unittest.TestCase):
    def test_expense_list_uses_selected_workspace(self):
        database = RecordingDatabase()
        template_context = {}
        def capture_template(template, **context):
            template_context.update(context)
            return "rendered"

        database.execute = lambda query, params=(): (
            database.statements.append((query, params)) or DashboardCursor()
        )
        with patch.object(app_module, "get_db", return_value=database), patch.object(
            app_module, "render_template", side_effect=capture_template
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
        self.assertFalse(any("FROM tailors" in query for query, _ in database.statements))
        self.assertNotIn("employees", template_context)

    def test_salary_tab_shows_attendance_adjusted_employee_pay(self):
        database = SalaryDashboardDatabase()
        template_context = {}
        with patch.object(app_module, "get_db", return_value=database), patch.object(
            app_module,
            "render_template",
            side_effect=lambda template, **context: template_context.update(context) or "rendered",
        ):
            with app_module.app.test_request_context(
                "/expense?type=salary&workspace=textile"
            ):
                app_module.expense_dashboard()

        employee = template_context["salary_employees"][0]
        self.assertEqual(employee["tailor_code"], "OP017")
        self.assertEqual(employee["present_days"], 2)
        self.assertEqual(employee["marked_days"], 3)
        self.assertEqual(employee["attendance_percentage"], 66.67)
        self.assertEqual(employee["monthly_deductions"], 500)
        self.assertEqual(employee["final_salary"], Decimal("5500.00"))

    def test_salary_payment_uses_server_calculated_attendance_adjusted_amount(self):
        database = SalaryExpenseDatabase()
        with patch.object(app_module, "get_db", return_value=database), patch.object(
            app_module, "generate_expense_pdf_80mm"
        ):
            with app_module.app.test_request_context(
                "/expense/add?workspace=textile",
                method="POST",
                data={
                    "expense_name": "Salary payment",
                    "salary_amount": "999999",
                    "is_salary": "1",
                    "staff_no": "OP017",
                },
            ):
                response = app_module.expense_add()

        expense_insert = next(
            params
            for query, params in database.statements
            if "INSERT INTO expenses" in query
        )
        salary_insert = next(
            params
            for query, params in database.statements
            if "INSERT INTO salaries" in query
        )
        self.assertEqual(expense_insert[2], 7583.33)
        self.assertEqual(salary_insert[3], 7583.33)
        self.assertIn("workspace=textile", response.headers["Location"])

    def test_new_expense_is_saved_to_selected_workspace(self):
        database = VendorDatabase()
        with patch.object(app_module, "get_db", return_value=database), patch.object(
            app_module, "generate_expense_pdf_80mm"
        ):
            with app_module.app.test_request_context(
                "/expense/add?workspace=textile",
                method="POST",
                data={
                    "expense_name": "Electricity",
                    "expense_amount": "1200.00",
                    "paid_to": "Vendor Alpha",
                },
            ):
                response = app_module.expense_add()

        insert_query, insert_params = next(
            (query, params)
            for query, params in database.statements
            if "INSERT INTO expenses" in query
        )
        self.assertIn("workspace, paid_to", insert_query)
        self.assertEqual(insert_params[-2:], ("textile", "Vendor Alpha"))
        self.assertIn("workspace=textile", response.headers["Location"])

    def test_expense_form_receives_visible_vendor_options(self):
        database = RecordingDatabase()
        def execute(query, params=()):
            database.statements.append((query, params))
            return VendorCursor(database) if "FROM vendors" in query else RecordingCursor(database)

        database.execute = execute
        captured = {}
        with patch.object(app_module, "get_db", return_value=database), patch.object(
            app_module, "render_template", side_effect=lambda template, **context: captured.update(context) or "rendered"
        ):
            with app_module.app.test_request_context("/expense/add?workspace=textile"):
                result = app_module.expense_add()

        self.assertEqual(result, "rendered")
        self.assertEqual(captured["vendor_names"], ["Vendor Alpha"])
        self.assertTrue(any("FROM vendors" in query for query, _ in database.statements))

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
