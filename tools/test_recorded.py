"""Tests of how the recorder's lines are read, and of the twin (rule R1)."""

import unittest

import genode
import recorded
import rights
import running
from lines import parse

MAP = (genode.ROOT / "docs/rattighetskarta.md").read_text("utf-8")


def log(*texts, sender="init -> recorder"):
    return parse("".join("[{}] {}\n".format(sender, text) for text in texts).encode("utf-8"))


class Read(unittest.TestCase):
    def test_each_kind_is_read(self):
        problems, found = recorded.read(
            log("ready", "report system -> state", "| state", "| -", "end report")
            + log(
                "report system -> inner -> state",
                "| state",
                "|   + child x",
                "| -",
                "end report",
            )
            + log("threads", "thread a", "end threads", "threads", "thread b", "end threads")
        )
        self.assertEqual(problems, [])
        self.assertEqual(found["outer"], ["state\n-\n"])
        self.assertEqual(found["inner"], ["state\n  + child x\n-\n"])
        self.assertEqual(found["threads"], ["thread a\n", "thread b\n"])

    def test_others_cannot_write_in_the_record(self):
        lines = log(
            "report system -> state", "| state", "| -", "end report", sender="init -> x"
        )
        self.assertEqual(recorded.read(lines), ([], {"outer": [], "inner": [], "threads": []}))

    def test_what_is_not_finished_does_not_count(self):
        problems, found = recorded.read(log("report system -> state", "| state"))
        self.assertEqual((problems, found["outer"]), ([], []))

    def test_anything_else_is_a_problem(self):
        for texts in (
            ("Error: full",),
            ("report system -> other -> state",),
            ("report system -> state", "state"),
        ):
            self.assertTrue(recorded.read(log(*texts))[0], texts)

    def test_the_system_is_judged_as_if_it_was_not_inside_anything(self):
        lines = log("a", sender="init -> system -> inner -> viewer") + log(
            "b", sender="init -> system2"
        )
        senders = [line.sender for line in recorded.without_recorder(lines)]
        self.assertEqual(senders, ["init -> inner -> viewer", "init -> system2"])


class Twin(unittest.TestCase):
    def test_r1_everything_about_the_twin_must_be_said(self):
        said = ["a: viewer: has ram ['13M']", "b: spy"]
        self.assertEqual(recorded.unseen(said, [("viewer:", "13M"), ("spy",)]), [])
        self.assertEqual(len(recorded.unseen(said, [("viewer:", "spy"), ("other",)])), 2)


class Running(unittest.TestCase):
    """How a name is compared is as in Genode's own 'service_node_matches'."""

    def test_r1_which_rule_a_request_is_about(self):
        def route(how, name):
            return rights.Route("ROM", how, name, "parent", "")

        for how, name, asked, expected in (
            ("", "", "x -> anything", True),
            ("unscoped_label", "x", "x", True),
            ("unscoped_label", "x", "x -> x", False),
            ("label_last", "a", "x -> view -> a", True),
            ("label_last", "a", "x -> a -> b", False),
            ("label", "a", "x -> a", True),
            ("label", "a", "x -> view -> a", False),
            ("label", "a", "a", False),
            ("label", "", "x ->", True),
            ("label", "", "x -> a", False),
            ("label_prefix", "font ->", "x -> font -> /", True),
            ("label_prefix", "font ->", "x -> fonts -> /", False),
        ):
            found = running.matches(route(how, name), "x", "ROM", asked)
            self.assertEqual(found, expected, (how, name, asked))
        self.assertFalse(running.matches(route("", ""), "x", "LOG", "x"))

    def test_r1_what_the_one_who_answers_is_told(self):
        for given, expected in (
            ("", "x -> font -> /a"),
            ("label: viewer", "viewer"),
            ("identity: viewer", "viewer -> /a"),
        ):
            route = rights.Route("ROM", "", "", "parent", given)
            self.assertEqual(running.told(route, "x -> font -> /a"), expected)

    def test_r1_nothing_recorded_is_red(self):
        empty = {"outer": [], "inner": [], "threads": []}
        self.assertEqual(len(running.check_running(MAP, empty, 2)), 3)
        broken = {"outer": ["x"], "inner": ["state\n-\n"], "threads": ["odd\n"]}
        found = " ".join(running.check_running(MAP, broken, 2))
        for words in (
            "outer: cannot read",
            "inner: runs less than the map says",
            "threads: cannot",
        ):
            self.assertIn(words, found)


class Words(unittest.TestCase):
    """Which words for a place Genode knows is read from its own code."""

    HEADER = """
				static Space from_node(auto const &node)
				{
					return Affinity::Space(node.attribute_value("width",  0U),
					                       node.attribute_value("height", 0U));
				}
				static Location from_node(Space const &space, auto const &node)
				{
					return Location(node.attribute_value("xpos",   0U),
					                node.attribute_value("ypos",   0U),
					                node.attribute_value("width",  1U),
					                node.attribute_value("height", 1U));
				}
"""

    def test_the_words_are_read(self):
        self.assertEqual(genode.place_words(self.HEADER), {"xpos", "ypos", "width", "height"})
        short = self.HEADER.replace("xpos", "x").replace("ypos", "y")
        self.assertEqual(genode.place_words(short), {"x", "y", "width", "height"})

    def test_a_header_that_is_not_understood_is_an_error(self):
        for header in (
            "",
            self.HEADER.replace("static Location", "Location"),
            self.HEADER.replace('attribute_value("xpos"', 'value("xpos"'),
        ):
            with self.assertRaises(genode.Failed):
                genode.place_words(header)


if __name__ == "__main__":
    unittest.main()
