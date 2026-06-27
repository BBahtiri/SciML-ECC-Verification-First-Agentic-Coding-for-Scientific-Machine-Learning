import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from material import algorithmic_tangent


class MaterialSmokeTest(unittest.TestCase):
    def test_origin_tangent_is_finite(self) -> None:
        self.assertEqual(algorithmic_tangent(0.0, 12.0, 4.0), 12.0)


if __name__ == "__main__":
    unittest.main()
