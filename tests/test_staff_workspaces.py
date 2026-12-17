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


class AttendanceDatabase(RecordingDatabase):
    def execute(self, query, params=()):
        self.statements.append((query, params))
        if "SELECT id FROM tailors WHERE id = ?" in query:
            return RecordingCursor([{"id": params[0]}])
        return RecordingCursor()


class SalaryDatabase(RecordingDatabase):
    def execute(self, query, params=()):
        self.statements.append((query, params))
        if "SELECT id, name, phone, role, status, initial_salary FROM tailors" in query:
            return RecordingCursor([{
                "id": 17,
                "name": "Asha",
                "phone": "9876543210",
                "role": "Operator",
                "status": "Active",
                "initial_salary": Decimal("12500"),
            }])
        if "FROM staff_attendance" in query:
            return RecordingCursor([{"total": Decimal("750")}])
        return RecordingCursor()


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
            "attendance_status": "Absent",
            "deduction_applied": "1",
            "deduction_amount": "250.00",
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
        attendance_insert = next(
            (query, params)
            for query, params in database.statements
            if "INSERT INTO staff_attendance" in query
        )
        self.assertIn("staff_id, attendance_date, status", attendance_insert[0])
        self.assertEqual(attendance_insert[1][0], 17)
        self.assertEqual(
            attendance_insert[1][2:],
            ("Absent", True, Decimal("250.00")),
        )
        self.assertIn("workspace=textile", response.headers["Location"])

    def test_attendance_save_is_workspace_scoped_and_stores_deduction(self):
        database = AttendanceDatabase()
        attendance_day = date.today().isoformat()
        form = {
            "attendance_date": attendance_day,
            "staff_ids": "17",
            "status_17": "Absent",
            "deduction_applied_17": "1",
            "deduction_amount_17": "250.00",
        }
        with patch.object(app_module, "get_db", return_value=database):
            with app_module.app.test_request_context(
                "/attendance/save?workspace=textile", method="POST", data=form
            ):
                response = app_module.attendance_save()

        staff_query = next(
            (query, params)
            for query, params in database.statements
            if "SELECT id FROM tailors WHERE id = ?" in query
        )
        self.assertIn("workspace = ?", staff_query[0])
        self.assertEqual(staff_query[1], (17, "textile"))
        upsert = next(
            (query, params)
            for query, params in database.statements
            if "IF EXISTS" in query
        )
        self.assertEqual(upsert[1][2:5], ("Absent", True, Decimal("250.00")))
        self.assertIn("workspace=textile", response.headers["Location"])

    def test_staff_salary_api_subtracts_current_month_attendance_deductions(self):
        database = SalaryDatabase()
        with patch.object(app_module, "get_db", return_value=database):
            with app_module.app.test_request_context(
                "/api/staff/OP001?workspace=textile"
            ):
                response = app_module.get_staff_name("OP001")

        self.assertEqual(response["monthly_salary"], 12500)
        self.assertEqual(response["monthly_deductions"], 750)
        self.assertEqual(response["net_salary"], 11750)
        self.assertEqual(database.statements[0][1], ("OP001", "textile"))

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
