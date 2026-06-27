import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from splits import split_windows


class SplitSmokeTest(unittest.TestCase):
    def test_rejects_invalid_fraction(self) -> None:
        with self.assertRaises(ValueError):
            split_windows([], train_fraction=1.0)


if __name__ == "__main__":
    unittest.main()
