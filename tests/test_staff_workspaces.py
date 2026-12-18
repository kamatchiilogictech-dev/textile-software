import unittest
from datetime import date, datetime
from decimal import Decimal
from unittest.mock import patch

import app as app_module
from flask import session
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
            return RecordingCursor([{
                "marked_days": 3,
                "present_days": 2,
                "deductions": Decimal("750"),
            }])
        return RecordingCursor()


class StaffDetailDatabase(RecordingDatabase):
    def execute(self, query, params=()):
        self.statements.append((query, params))
        if "SELECT * FROM tailors WHERE id = ?" in query:
            return RecordingCursor([{
                "id": 17,
                "tailor_code": "OP017",
                "name": "Asha",
                "role": "Operator",
                "phone": "9876543210",
                "status": "Active",
                "staff_type": "Full Time",
                "initial_salary": Decimal("12000"),
                "joining_date": date(2026, 1, 15),
            }])
        if "FROM staff_attendance" in query:
            return RecordingCursor([{
                "marked_days": 3,
                "present_days": 2,
                "deductions": Decimal("500"),
            }])
        return RecordingCursor()


class EmployeeEditDatabase(RecordingDatabase):
    def execute(self, query, params=()):
        self.statements.append((query, params))
        if "SELECT * FROM tailors WHERE id = ?" in query:
            return RecordingCursor([{
                "id": 17,
                "tailor_code": "OP017",
                "name": "Asha",
                "role": "Operator",
                "phone": "9876543210",
                "status": "Active",
                "staff_type": "Full Time",
                "initial_salary": Decimal("12500"),
                "joining_date": date(2026, 1, 15),
            }])
        return RecordingCursor()


class SalaryRecalculationDatabase(RecordingDatabase):
    def execute(self, query, params=()):
        self.statements.append((query, params))
        if "FROM salaries s" in query:
            return RecordingCursor([{
                "expense_id": 41,
                "staff_no": "OP017",
                "created_at": datetime(2026, 1, 15, 10, 30),
                "staff_id": 17,
                "initial_salary": Decimal("10000"),
            }])
        if "FROM staff_attendance" in query:
            return RecordingCursor([{
                "marked_days": 2,
                "present_days": 1,
                "deductions": Decimal("100"),
            }])
        return RecordingCursor()


class StaffWorkspaceTests(unittest.TestCase):
    def test_sidebar_has_separate_staff_and_attendance_links_for_each_workspace(self):
        with patch.object(app_module, "get_setting", return_value=""):
            with app_module.app.test_request_context("/"):
                session.update({
                    "is_authenticated": True,
                    "is_super_admin": True,
                    "workspace_mode": "both",
                })
                rendered = app_module.render_template("base.html")

        self.assertNotIn('<details class="nav-group"', rendered)
        self.assertEqual(rendered.count(">Expenses</span>"), 2)
        for workspace in ("textile", "showroom"):
            self.assertIn(f'href="/tailors?workspace={workspace}"', rendered)
            self.assertIn(f'href="/attendance?workspace={workspace}"', rendered)

    def test_attendance_form_has_only_one_save_button(self):
        with patch.object(app_module, "get_setting", return_value=""):
            with app_module.app.test_request_context("/attendance?workspace=textile"):
                session.update({
                    "is_authenticated": True,
                    "is_super_admin": True,
                    "workspace_mode": "textile",
                })
                rendered = app_module.render_template(
                    "attendance.html",
                    staff=[{
                        "id": 17,
                        "tailor_code": "OP017",
                        "name": "Asha",
                        "role": "Operator",
                        "staff_type": "Full Time",
                        "status": "Present",
                        "deduction_applied": False,
                        "deduction_amount": 0,
                    }],
                    att_date="2026-12-17",
                    today_iso="2026-12-17",
                    saved=False,
                    error="",
                    employee_workspace="textile",
                    employee_workspace_label="Textile Manufacturing",
                )

        self.assertEqual(rendered.lower().count("save attendance"), 1)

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
        self.assertFalse(any("INSERT INTO staff_attendance" in query for query, _ in database.statements))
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
        self.assertTrue(any("FROM salaries s" in query for query, _ in database.statements))
        self.assertIn("workspace=textile", response.headers["Location"])

    def test_absent_staff_cannot_be_saved_without_a_deduction(self):
        database = AttendanceDatabase()
        form = {
            "attendance_date": date.today().isoformat(),
            "staff_ids": "17",
            "status_17": "Absent",
            "deduction_amount_17": "0",
        }
        with patch.object(app_module, "get_db", return_value=database), patch.object(
            app_module, "render_template", return_value="rendered"
        ):
            with app_module.app.test_request_context(
                "/attendance/save?workspace=textile", method="POST", data=form
            ):
                response = app_module.attendance_save()

        self.assertEqual(response, "rendered")
        self.assertFalse(any("IF EXISTS" in query for query, _ in database.statements))

    def test_staff_salary_api_subtracts_current_month_attendance_deductions(self):
        database = SalaryDatabase()
        with patch.object(app_module, "get_db", return_value=database):
            with app_module.app.test_request_context(
                "/api/staff/OP001?workspace=textile"
            ):
                response = app_module.get_staff_name("OP001")

        self.assertEqual(response["monthly_salary"], 12500)
        self.assertEqual(response["monthly_deductions"], 750)
        self.assertEqual(response["attendance_percentage"], 66.67)
        self.assertEqual(response["net_salary"], 7583.33)
        self.assertEqual(database.statements[0][1], ("OP001", "textile"))

    def test_staff_compensation_is_prorated_by_present_days(self):
        compensation = app_module.staff_compensation(
            Decimal("10000"),
            {"marked_days": 4, "present_days": 3, "deductions": Decimal("500")},
        )

        self.assertEqual(compensation["attendance_percentage"], 75)
        self.assertEqual(compensation["final_salary"], Decimal("7000.00"))

    def test_staff_without_attendance_keeps_base_salary_until_attendance_is_recorded(self):
        compensation = app_module.staff_compensation(
            Decimal("10000"),
            {"marked_days": 0, "present_days": 0, "deductions": 0},
        )

        self.assertIsNone(compensation["attendance_percentage"])
        self.assertEqual(compensation["final_salary"], Decimal("10000.00"))

    def test_staff_detail_percentage_uses_saved_attendance_records(self):
        database = StaffDetailDatabase()
        template_context = {}
        with patch.object(app_module, "get_db", return_value=database), patch.object(
            app_module,
            "render_template",
            side_effect=lambda template, **context: template_context.update(context) or "rendered",
        ):
            with app_module.app.test_request_context("/tailors/17?workspace=textile"):
                app_module.tailor_detail(17)

        compensation = template_context["employee_compensation"]
        self.assertEqual(compensation["present_days"], 2)
        self.assertEqual(compensation["marked_days"], 3)
        self.assertEqual(compensation["attendance_percentage"], 66.67)
        self.assertEqual(compensation["final_salary"], Decimal("7500.00"))
        self.assertTrue(any("FROM staff_attendance" in query for query, _ in database.statements))

    def test_salary_expenses_recalculate_from_attendance_in_payment_month(self):
        database = SalaryRecalculationDatabase()

        app_module.recalculate_salary_expenses(
            database,
            "textile",
            staff_ids=[17],
            attendance_period=date(2026, 1, 20),
        )

        expense_update = next(
            params
            for query, params in database.statements
            if "UPDATE expenses SET amount" in query
        )
        salary_update = next(
            params
            for query, params in database.statements
            if "UPDATE salaries SET salary_amount" in query
        )
        self.assertEqual(expense_update, (Decimal("4900.00"), 41, "textile"))
        self.assertEqual(salary_update, (Decimal("4900.00"), 41))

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

    def test_employee_delete_removes_its_attendance_before_deleting_profile(self):
        database = RecordingDatabase()
        with patch.object(app_module, "get_db", return_value=database):
            with app_module.app.test_request_context(
                "/tailors/delete/17?workspace=textile", method="POST"
            ):
                response = app_module.tailor_delete(17)

        self.assertIn("DELETE a", database.statements[0][0])
        self.assertEqual(database.statements[0][1], (17, "textile"))
        self.assertIn("DELETE FROM tailors", database.statements[1][0])
        self.assertEqual(database.statements[1][1], (17, "textile"))
        self.assertIn("workspace=textile", response.headers["Location"])

    def test_role_change_keeps_salary_records_linked_to_employee(self):
        database = EmployeeEditDatabase()
        with patch.object(app_module, "get_db", return_value=database):
            with app_module.app.test_request_context(
                "/tailors/edit/17?workspace=textile",
                method="POST",
                data={
                    "name": "Asha",
                    "role": "Manager",
                    "phone": "9876543210",
                    "status": "Active",
                    "staff_type": "Full Time",
                    "initial_salary": "12500",
                    "joining_date": "2026-01-15",
                },
            ):
                response = app_module.tailor_edit(17)

        salary_update = next(
            (query, params)
            for query, params in database.statements
            if "UPDATE salaries SET staff_no" in query
        )
        self.assertEqual(salary_update[1], ("M001", "OP017"))
        self.assertTrue(any("FROM salaries s" in query for query, _ in database.statements))
        self.assertIn("workspace=textile", response.headers["Location"])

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
