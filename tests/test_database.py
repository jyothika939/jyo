import tempfile
import unittest
from pathlib import Path

from database import (
    get_review,
    get_reviews,
    initialize_database,
    save_review,
)


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_directory.name) / "test.db"
        initialize_database(self.database_path)

    def tearDown(self):
        self.temp_directory.cleanup()

    def test_saves_and_lists_reviews(self):
        review_id = save_review(
            "example.py",
            "def add(a, b):\n    return a + b\n",
            2,
            1,
            0,
            0,
            100,
            "No issues.",
            '{"summary":"Looks good.","findings":[]}',
            self.database_path,
        )

        reviews = get_reviews(self.database_path)
        self.assertEqual(len(reviews), 1)
        self.assertEqual(reviews[0][0], review_id)
        self.assertEqual(reviews[0][1], "example.py")

    def test_retrieves_complete_saved_review(self):
        review_id = save_review(
            "broken.py",
            "def broken(:\n",
            1,
            0,
            0,
            1,
            65,
            "Syntax error.",
            "No AI review.",
            self.database_path,
        )

        review = get_review(review_id, self.database_path)
        self.assertIsNotNone(review)
        self.assertEqual(review[1], "broken.py")
        self.assertEqual(review[2], "def broken(:\n")
        self.assertEqual(review[7], 65)

    def test_missing_review_returns_none(self):
        self.assertIsNone(get_review(999, self.database_path))


if __name__ == "__main__":
    unittest.main()
