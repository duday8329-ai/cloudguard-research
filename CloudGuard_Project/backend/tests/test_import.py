import unittest

from backend.app.main import app


class AppImportTest(unittest.TestCase):
    def test_application_metadata(self):
        self.assertEqual(app.title, "CloudGuard API")


if __name__ == "__main__":
    unittest.main()
