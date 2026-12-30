"""The tests of the mirrors."""

from __future__ import annotations

import unittest

from mirrors import Mirror, newest


class MirrorTest(unittest.TestCase):
    def test_an_address_is_written_in_plain_letters(self) -> None:
        mirror = Mirror("b\u00fccher.example", "1.0")
        self.assertEqual(mirror.address, "https://xn--bcher-kva.example/")

    def test_a_mirror_cannot_be_changed(self) -> None:
        mirror = Mirror("one.example", "1.0")
        with self.assertRaises(AttributeError):
            mirror.host = "two.example"  # type: ignore[misc]

    def test_the_newest_version_counts_by_its_numbers(self) -> None:
        mirrors = [Mirror("one.example", "1.9"), Mirror("two.example", "1.10")]
        self.assertEqual(newest(mirrors).host, "two.example")

    def test_a_trial_version_counts_less(self) -> None:
        mirrors = [Mirror("one.example", "1.9"), Mirror("two.example", "2.0rc1")]
        self.assertEqual(newest(mirrors).host, "one.example")


if __name__ == "__main__":
    unittest.main()
