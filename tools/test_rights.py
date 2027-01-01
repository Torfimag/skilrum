"""Tests of the rule check itself, mostly of how it reads the rights map (rule R1).

What it is to see in a configuration is in tools/planted.py. Those errors are put in the real
one by './test 2', which is where it is made.
"""

import unittest

import genode
import hid
import planted
import rights

MAP = (genode.ROOT / "docs/rattighetskarta.md").read_text("utf-8")
WORDS = {"xpos", "ypos", "width", "height"}


def node(text):
    return hid.read("config\n" + text + "\n-\n").children[0]


class ReadMap(unittest.TestCase):
    def test_r1_the_map_is_read(self):
        found = rights.read_map(MAP)
        programs = {"viewer", "viewer_font", "broker", "inner"}
        self.assertEqual(set(found.inside.files), programs)
        self.assertEqual(set(found.outside.files), {"timer", "nitpicker", "disk", "documents"})
        viewer = {(r.service, r.name) for r in found.inside.rights if r.program == "viewer"}
        expected = {("ROM", "file"), ("Gui", "viewer"), ("File_system", "font")}
        expected |= {("Timer", "viewer"), ("PD", "view"), ("CPU", "view"), ("LOG", "view")}
        self.assertEqual(viewer, expected)
        self.assertEqual(found.inside.limits["viewer"], ("12M", "400", True, True, "20"))
        self.assertEqual(found.inside.limits["broker"], ("3M", "120", False, False, "2"))

    def test_r1_only_broker_reaches_the_folder_and_only_documents_the_disk(self):
        found = rights.read_map(MAP)
        everyone = found.inside.rights + found.outside.rights
        for source, client in (("documents", "broker"), ("disk", "documents")):
            self.assertEqual([r.program for r in everyone if r.source == source], [client])
        self.assertEqual([r.program for r in everyone if r.name == "folder.raw"], ["disk"])

    def test_r1_what_is_not_built_yet_is_left_out(self):
        self.assertIn("| picker | Gui | picker |", MAP)
        found = rights.read_map(MAP)
        self.assertNotIn("picker", {r.program for r in found.inside.rights})
        self.assertNotIn("picker_font", found.inside.files)

    def test_r1_a_map_that_cannot_be_read_is_an_error(self):
        for old, new in (
            ("| viewer | 12M | 400 | Lägst |", "| viewer | 12M | 400 | Låg |"),
            ("| viewer | 12M | 400 |", "| viewer | 12 | 400 |"),
            ("| Lägst | Bara den sista | 20 |", "| Lägst | Den sista | 20 |"),
            ("| Lägst | Bara den sista | 20 |", "| Lägst | Bara den sista | Ja |"),
            ("| Lägst | Bara den sista | 20 |", "| Lägst | Bara den sista |"),
            ("| Dela ut, starta om | P2 |", "| Dela ut, starta om | |"),
            ("| bara namnen ovan |", "| alla |"),
            ("| broker | `broker` |", "| broker | broker |"),
            ("| broker | `broker` |\n", ""),
            ("| broker | `broker` |", "| broker | `broker` |\n| broker | `viewer` |"),
            (
                "| Minne | Kapabiliteter | Processor | Kärna | Övervakas | Underlag |\n|---",
                "| Minne | Caps | Processor | Kärna | Övervakas | Underlag |\n|---",
            ),
            (
                "| nitpicker | Timer |",
                "| nitpicker | Timer | alla | timer | x | x | P2 |\n| nitpicker | Timer |",
            ),
            # the map itself says that nobody in it may have this
            (
                "| broker | Timer |",
                "| broker | IO_MEM | alla | kärnan | x | x | P2 |\n| broker | Timer |",
            ),
        ):
            self.assertIn(old, MAP)
            with self.assertRaises(ValueError, msg=new):
                rights.read_map(MAP.replace(old, new, 1))
        with self.assertRaises(ValueError):
            rights.read_map("")


class Place(unittest.TestCase):
    """The lock of the viewer to one processor (BR203)."""

    limit = rights.Limit("1M", "1", True, True, "0")
    space = {"w": 64, "h": 2}

    def check(self, words, known=WORDS, limit=limit):
        start = node("+ start viewer" + ("\n  + affinity | " + words if words else ""))
        return rights.check_place(start, self.space, limit, known)

    def test_the_last_place(self):
        self.assertEqual(self.check("xpos: 63 | ypos: 1"), [])
        self.assertEqual(self.check("xpos: 63 | ypos: 1 | width: 1 | height: 1"), [])

    def test_any_other_place(self):
        for words in ("", "xpos: 0 | ypos: 1", "xpos: 63 | ypos: 0", "xpos: 63", "ypos: 1"):
            self.assertTrue(self.check(words), words)
        for words in ("width: 2", "height: 2", "width: 0", "size: 1", "height: -1"):
            self.assertTrue(self.check("xpos: 63 | ypos: 1 | " + words), words)

    def test_the_words_are_those_that_this_version_of_genode_knows(self):
        short = "x: 63 | y: 1 | w: 1 | h: 1"
        self.assertTrue(self.check(short))
        self.assertEqual(self.check(short, known={"x", "y", "w", "h"}), [])
        self.assertTrue(self.check("xpos: 63 | ypos: 1", known={"x", "y", "w", "h"}))
        both = WORDS | {"x", "y", "w", "h"}
        self.assertEqual(self.check("x: 63 | ypos: 1", known=both), [])
        self.assertTrue(self.check("x: 63 | xpos: 63 | ypos: 1", known=both))

    def test_a_lock_that_the_map_does_not_say(self):
        free = self.limit._replace(last=False)
        self.assertEqual(self.check("", limit=free), [])
        self.assertTrue(self.check("xpos: 63 | ypos: 1", limit=free))


class Routes(unittest.TestCase):
    def read(self, rule):
        return rights.read_routes(node("+ start x\n  + route\n    + " + rule))

    def test_a_route_is_read(self):
        problems, routes = self.read(
            "service ROM | label: file | + child broker | label: viewer"
        )
        self.assertEqual(problems, [])
        self.assertEqual(routes, [("ROM", "label", "file", "broker", "label: viewer")])

    def test_what_cannot_be_judged_is_a_problem(self):
        for rule in (
            "any-service | + parent",
            "service ROM | + any-child",
            "service ROM",
            "service ROM | + parent | + child x",
            "service ROM | + child",
            "service ROM | + parent x",
            "service ROM | + local",
            "service ROM | label: a | label_last: b | + parent",
            "service ROM | odd: a | + parent",
            "service ROM | + parent | resource: a",
            "service ROM | + parent | prepend_resource: a",
            "service ROM | + parent | label: a | identity: b",
        ):
            problems, routes = self.read(rule)
            self.assertEqual((len(problems), routes), (1, []), rule)

    def test_more_less_and_twice(self):
        self.assertEqual(rights.compare("has", {"a", "b"}, ["b", "a"]), [])
        found = rights.compare("has", {"a", "b"}, ["b", "b", "c"])
        expected = [
            "has less than the map says: a",
            "has more than the map says: c",
            "has twice: b",
        ]
        self.assertEqual(found, expected)


class Planted(unittest.TestCase):
    """A planted error that is not noticed must be noticed."""

    error = planted.Error("x", "map", "", "old", "new", ("bad", "new"))

    def missed(self, text, check):
        return planted.missed([self.error], {"map": text}, lambda texts: check(texts["map"]))

    def test_found_for_the_right_reason(self):
        self.assertEqual(self.missed("old", lambda text: ["new is bad"] * ("new" in text)), [])

    def test_not_found_or_for_another_reason_or_always_red(self):
        for check in (
            lambda text: [],
            lambda text: ["something else"] if "new" in text else [],
            lambda text: ["bad"] if "new" in text else [],
            lambda text: ["new is bad"],
        ):
            self.assertTrue(self.missed("old", check))

    def test_cannot_be_planted(self):
        for text in ("", "old old"):
            self.assertTrue(self.missed(text, lambda text: ["new is bad"] * ("new" in text)))

    def test_planted_in_just_that_program(self):
        text = "config\n+ start a | x: old\n+ start b | x: old\n-\n"
        error = self.error._replace(program="b")
        self.assertEqual(
            planted.plant(text, error), "config\n+ start a | x: old\n+ start b | x: new\n-\n"
        )


if __name__ == "__main__":
    unittest.main()
