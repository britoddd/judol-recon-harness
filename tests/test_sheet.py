import unittest

from harness import sheet


class SheetTest(unittest.TestCase):
    def test_clean(self):
        self.assertEqual(sheet.clean({"Status": "Reported", "Notes": "  a   b "}), {"Status": "Reported", "Notes": "a b"})
        for bad in ({"Status": "maybe"}, {"Domain": "x.com"}, {"Score": "99"}):
            with self.assertRaises(ValueError):
                sheet.clean(bad)


if __name__ == "__main__":
    unittest.main()
