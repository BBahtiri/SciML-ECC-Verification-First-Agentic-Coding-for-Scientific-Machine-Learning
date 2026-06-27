import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from poisson import mean_squared_residual


class PoissonSmokeTest(unittest.TestCase):
    def test_rejects_mismatched_batches(self) -> None:
        with self.assertRaises(ValueError):
            mean_squared_residual([0.0], [0.25, 0.75])


if __name__ == "__main__":
    unittest.main()
