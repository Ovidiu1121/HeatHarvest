import unittest

from app.main import allowed_origins


class AllowedOriginsTests(unittest.TestCase):
    def test_local_frontend_only_by_default(self):
        self.assertEqual(allowed_origins(None), ["http://localhost:5173"])
        self.assertEqual(allowed_origins(""), ["http://localhost:5173"])

    def test_adds_hosted_frontends_from_the_setting(self):
        self.assertEqual(
            allowed_origins(" https://heatharvest.onrender.com/ , https://other.example ,"),
            ["http://localhost:5173", "https://heatharvest.onrender.com", "https://other.example"],
        )


if __name__ == "__main__":
    unittest.main()
