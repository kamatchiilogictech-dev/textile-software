import unittest
from unittest.mock import patch

import app as app_module


class LicenseViewTests(unittest.TestCase):
    def test_invalid_license_renders_existing_error_template(self):
        with patch.object(
            app_module, "validate_license", return_value=(False, "Invalid license", None)
        ):
            with app_module.app.test_request_context("/"):
                response = app_module.check_license()

        self.assertIn("Application blocked", response)
        self.assertIn("Invalid license", response)


if __name__ == "__main__":
    unittest.main()
