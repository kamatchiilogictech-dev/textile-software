import unittest
from unittest.mock import patch

import app as app_module


class RecordingCursor:
    def __init__(self, statements):
        self.statements = statements

    def execute(self, query, params=()):
        self.statements.append(query)
        return self


class RecordingDatabase:
    def __init__(self):
        self.statements = []

    def cursor(self):
        return RecordingCursor(self.statements)

    def commit(self):
        pass

    def close(self):
        pass


class OptionalCategoryTableTests(unittest.TestCase):
    def _run_delete(self, action, field, value):
        database = RecordingDatabase()
        with patch.object(app_module, "get_db", return_value=database), patch.object(
            app_module, "db_table_exists", return_value=False
        ):
            with app_module.app.test_request_context(
                "/categories",
                method="POST",
                data={"action": action, field: value},
            ):
                response = app_module.categories()

        self.assertEqual(response.status_code, 302)
        self.assertTrue(database.statements)
        return "\n".join(database.statements)

    def test_category_delete_skips_missing_optional_tables(self):
        statements = self._run_delete("delete_category", "category_id", "23")
        for table in ("worker_work_salaries", "subcategory_prices", "work_salary_configs"):
            self.assertNotIn(table, statements)
        self.assertIn("DELETE FROM subcategories", statements)
        self.assertIn("DELETE FROM categories", statements)

    def test_subcategory_delete_skips_missing_optional_tables(self):
        statements = self._run_delete("delete_subcategory", "subcategory_id", "41")
        for table in ("worker_work_salaries", "subcategory_prices", "work_salary_configs"):
            self.assertNotIn(table, statements)
        self.assertIn("DELETE FROM measurement_fields", statements)
        self.assertIn("DELETE FROM subcategories", statements)


if __name__ == "__main__":
    unittest.main()
