import math
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tolerance import relative_error_pct, within_tolerance

class ToleranceBoundaryTests(unittest.TestCase):
    def test_exactly_five_percent_is_accepted(self):
        error = relative_error_pct(200, 210)
        self.assertEqual(error, 5.0)
        self.assertTrue(within_tolerance(error, 5))

    def test_less_than_five_percent_is_accepted(self):
        self.assertTrue(within_tolerance(relative_error_pct(200, 209.999), 5))

    def test_any_material_excess_is_rejected(self):
        self.assertFalse(within_tolerance(relative_error_pct(200, 210.0001), 5))

    def test_does_not_use_a_broad_rounding_band(self):
        self.assertFalse(within_tolerance(5.00000001, 5))

    def test_zero_reference_requires_an_alternate_metric(self):
        with self.assertRaises(ValueError):
            relative_error_pct(0, 1)

    def test_non_finite_measurements_fail_closed(self):
        with self.assertRaises(ValueError):
            relative_error_pct(1, math.inf)
        with self.assertRaises(ValueError):
            within_tolerance(math.nan, 5)

if __name__ == '__main__':
    unittest.main(verbosity=2)
