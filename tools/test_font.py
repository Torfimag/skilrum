"""Tests of the check that the font has every character we show."""

import unittest

import font
import genode


class Judge(unittest.TestCase):
    good = {" ": b"", "a": b"1", "b": b"2"}

    def test_good(self):
        self.assertEqual(font.judge(list(" ab"), self.good), [])

    def test_missing_is_red(self):
        self.assertTrue(font.judge(list(" abc"), self.good))

    def test_invisible_is_red(self):
        self.assertTrue(font.judge(list(" ab"), {**self.good, "b": b""}))

    def test_same_picture_is_red(self):
        self.assertTrue(font.judge(list(" ab"), {**self.good, "b": b"1"}))


class Characters(unittest.TestCase):
    def test_the_list_is_the_one_in_the_rust_tests(self):
        source = (genode.ROOT / "logic/tests/name.rs").read_text(encoding="utf-8")
        characters = font.shown_characters(source)
        self.assertEqual(len(characters), 156)
        self.assertEqual(len(set(characters)), 156)
        self.assertNotIn("\\", characters)

    def test_the_list_for_files_is_longer(self):
        source = (genode.ROOT / "text/tests/text.rs").read_text(encoding="utf-8")
        characters = font.shown_in_files(source)
        self.assertEqual(len(characters), 199)
        self.assertEqual(len(set(characters)), 199)
        self.assertTrue(set("\\×÷€…å") <= set(characters))
        self.assertNotIn("\u00ad", characters)


class GenodesFont(unittest.TestCase):
    """What was found with another program, fontTools, on 2026-12-29."""

    def test_reading_it(self):
        for name, data in font.read_fonts().items():
            drawn = font.pictures(data)
            self.assertEqual(len(drawn), 256, name)
            self.assertIn("ı", drawn)
            self.assertEqual(drawn[" "], b"")
            lacks = [c for c in map(chr, range(0x100, 0x180)) if c not in drawn]
            self.assertEqual(len(lacks), 108, name)


if __name__ == "__main__":
    unittest.main()
