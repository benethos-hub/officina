"""The tests of the module ``parking``."""

import unittest

import parking


class ParkingTest(unittest.TestCase):
    def test_a_time_is_read(self) -> None:
        self.assertEqual(parking.minutes("0:05"), 5)
        self.assertEqual(parking.minutes("1:30"), 90)

    def test_a_text_that_is_no_time_is_refused(self) -> None:
        for text in ("", "90", "1:5", "1:60", "a:10"):
            with self.subTest(text), self.assertRaises(ValueError):
                parking.minutes(text)

    def test_a_short_stay_is_free(self) -> None:
        self.assertEqual(parking.fee(0), 0)
        self.assertEqual(parking.fee(30), 0)

    def test_every_hour_that_has_begun_is_paid(self) -> None:
        self.assertEqual(parking.fee(31), 150)
        self.assertEqual(parking.fee(60), 150)
        self.assertEqual(parking.fee(61), 300)

    def test_a_day_has_a_highest_fee(self) -> None:
        self.assertEqual(parking.fee(23 * 60), 1200)
        self.assertEqual(parking.fee(24 * 60 + 61), 1500)

    def test_the_receipt_names_the_time_and_the_fee(self) -> None:
        self.assertEqual(parking.receipt(20), "0:20 h, 0.00 EUR")
        self.assertEqual(parking.receipt(90), "1:30 h, 3.00 EUR")
        self.assertEqual(parking.receipt(605), "10:05 h, 12.00 EUR")


if __name__ == "__main__":
    unittest.main()
