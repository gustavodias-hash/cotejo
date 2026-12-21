import math
import unittest

from core.gtin import ean_check_digit, is_valid_ean, normalize_ean
from demo.dataset import PRODUCTS

VALID = "2000000000008"
# The two leading zeros disappear in a numeric cell.
WITH_ZEROS = "0012345678905"


class CheckDigitTests(unittest.TestCase):
    def test_known_check_digits(self):
        self.assertEqual(ean_check_digit("200000000000"), "8")
        self.assertEqual(ean_check_digit("001234567890"), "5")

    def test_only_the_right_digit_is_accepted(self):
        accepted = [d for d in "0123456789" if is_valid_ean(VALID[:-1] + d)]
        self.assertEqual(accepted, ["8"])

    def test_wrong_length_repeated_digits_and_other_scripts_are_refused(self):
        for value in ("", "200000000000", VALID + "0", "0" * 13, "٢" * 13):
            with self.subTest(value=value):
                self.assertFalse(is_valid_ean(value))


class NormalizeTests(unittest.TestCase):
    def test_unambiguous_text_formats(self):
        for value in (
            VALID,
            f"  {VALID} ",
            f"{VALID}.0",
            "2 000000 000008",
            "2-000000-000008",
        ):
            with self.subTest(value=value):
                self.assertEqual(normalize_ean(value), VALID)

    def test_ambiguous_text_is_refused(self):
        for value in (
            "12345678905",  # text never lost its zeros
            "2 000000-000008",
            "20 00000 000008",
            "EAN 2000000000008",
            "2.000000000008",
            "2,000000000008E+12",
            "2000000000008.5",
            "2000000000009",
            "sem código",
            "",
            None,
        ):
            with self.subTest(value=value):
                self.assertEqual(normalize_ean(value), "")

    def test_numeric_cell_recovers_zeros_only_when_the_digit_matches(self):
        self.assertEqual(normalize_ean(12345678905), WITH_ZEROS)
        self.assertEqual(normalize_ean(12345678905.0), WITH_ZEROS)
        self.assertEqual(normalize_ean(int(VALID)), VALID)
        self.assertEqual(normalize_ean(12345678904), "")

    def test_other_numbers_are_refused(self):
        for value in (True, 0, -12345678905, 1234567, 1.5, math.nan, math.inf, 10**14):
            with self.subTest(value=value):
                self.assertEqual(normalize_ean(value), "")


class DemoEanTests(unittest.TestCase):
    def test_every_product_uses_a_valid_internal_prefix(self):
        eans = [product.ean for product in PRODUCTS]
        self.assertEqual(len(set(eans)), 60)
        for ean in eans:
            with self.subTest(ean=ean):
                self.assertTrue(is_valid_ean(ean))
                self.assertIn(int(ean[:3]), range(200, 300))


if __name__ == "__main__":
    unittest.main()
