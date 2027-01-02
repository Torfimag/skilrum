"""Tests of how the recorder's lines are read, and of the twin (rule R1)."""

import unittest

import genode
import hid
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

    def test_a_report_that_says_the_same_is_not_a_new_one(self):
        lines = log("same system -> state", "same system -> inner -> state")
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


class Twin(unittest.TestCase):
    def test_r1_everything_about_the_twin_must_be_said(self):
        said = ["a: viewer: has ram ['13M']", "b: spy"]
        self.assertEqual(recorded.unseen(said, [("viewer:", "13M"), ("spy",)]), [])
        self.assertEqual(len(recorded.unseen(said, [("viewer:", "spy"), ("other",)])), 2)


class TakenBack(unittest.TestCase):
    """There must be a report after the file was taken back. What is in it is judged apart."""

    LINES = (
        ("init -> system -> inner -> broker", "viewer 1, request 1: taken back"),
        ("init -> system -> inner -> broker", "viewer 1, request 1: freed after 501 ms"),
        ("init -> recorder", "same system -> inner -> state"),
    )

    def judge(self, *lines):
        values = {"EXPECTED": {}, "TWIN": "no", "CORES": "2"}
        found = recorded.judge_taken_back(
            [x for sender, text in lines for x in log(text, sender=sender)], values
        )
        return [problem for problem in found if "in its turn" in problem]

    def test_r1_a_report_after_the_memory_was_freed(self):
        self.assertEqual(self.judge(*self.LINES), [])
        for wrong in (self.LINES[1:], self.LINES[:2], self.LINES[2:] + self.LINES[:2]):
            self.assertEqual(len(self.judge(*wrong)), 1)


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
            (rights.Given(), "x -> font -> /a"),
            (rights.Given("label", "viewer"), "viewer"),
            (rights.Given("identity", "viewer"), "viewer -> /a"),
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


class Sessions(unittest.TestCase):
    """Who the programs answer, also just when one of them is started again."""

    def judge(self, state, told="viewer", asked="viewer -> file"):
        rights_map = rights.read_map(MAP)
        text = (
            "state\n+ child broker | binary: broker\n  + provided\n    + session ROM | state: {}"
            ' | label: {} | + args | : label="{}"\n-\n'
        ).format(state, told, asked)
        routes = rights.routes_inside(rights_map.inside)
        found = running.check_report(text, routes, rights_map, rights_map.inside, False)
        return [problem for problem in found if "may not ask it" in problem]

    def test_r1_an_old_session_that_is_being_closed(self):
        self.assertEqual(self.judge("CLOSING"), [])
        self.assertTrue(self.judge("OK"))  # nobody has asked for it
        self.assertTrue(self.judge("CLOSING", told="spy", asked="spy -> file"))
        self.assertTrue(self.judge("CLOSING", told="viewer", asked="viewer -> other"))

    def test_r1_how_many_sessions_at_once(self):
        rights_map = rights.read_map(MAP)
        routes = rights.routes_inside(rights_map.inside)["broker"]
        line = (
            '    + session Timer | state: {} | label: broker | + args | : label="broker ->"\n'
        )

        def judge(*states, last=False):
            text = "state\n+ child broker | binary: broker\n  + requested\n"
            child = hid.read(text + "".join(map(line.format, states)) + "-\n").children[0]
            limits = rights_map.inside.limits["broker"]
            problems, _ = running.check_child(
                child, routes, ("broker",), limits, {"ROM"}, last, rights_map
            )
            return [problem for problem in problems if "sessions at once" in problem]

        self.assertEqual(judge("OK"), [])
        self.assertTrue(judge("OK", "OK"))
        self.assertEqual(judge("OK", "CLOSING"), [])  # just when it is started again

    def test_r1_a_program_that_is_just_being_started_has_no_memory(self):
        rights_map = rights.read_map(MAP)
        routes = rights.routes_inside(rights_map.inside)["broker"]
        ram, caps = "  + ram | assigned: 3M\n", "  + caps | assigned: 120\n"

        def judge(*lines, last=False):
            text = "state\n+ child broker | binary: broker\n  + requested\n  + provided\n"
            child = hid.read(text + "".join(lines) + "-\n").children[0]
            limits = rights_map.inside.limits["broker"]
            problems, _ = running.check_child(
                child, routes, ("broker",), limits, {"ROM"}, last, rights_map
            )
            return [problem for problem in problems if "does not use" not in problem]

        self.assertEqual(judge(ram, caps), [])
        self.assertEqual(judge(), [])
        self.assertTrue(judge(last=True))  # it must have got it at the end
        self.assertTrue(judge(ram))  # Genode says both or none
        self.assertTrue(judge(caps))
        self.assertTrue(judge(ram.replace("3M", "4M"), caps))

    def test_r1_words_that_nobody_has_read_what_they_mean(self):
        good = "state\n+ child x | binary: x\n  + ram\n  + caps\n  + provided\n  + requested\n"
        good += "    + session A | state: OK | + args | : a\n-\n"
        self.assertEqual(running.odd_words(hid.read(good).children[0]), [])
        for old, new in (
            ("binary: x", "binary: x | odd: 1"),
            ("+ requested", "+ requested | odd: 1"),
            ("state: OK", "state: OK | odd: 1"),
            ("+ args", "+ args | odd: 1"),
            ("+ session A", "+ odd"),
            ("  + provided\n", ""),
            ("  + provided\n", "  + provided\n  + provided\n"),
        ):
            self.assertTrue(
                running.odd_words(hid.read(good.replace(old, new)).children[0]), new
            )


class Arguments(unittest.TestCase):
    """What the programs ask with (rule R1). Genode skips a word that it does not know."""

    rights_map = rights.read_map(MAP)

    def test_they_are_read(self):
        found = {"cap_quota": "3", "label": '"a -> b, c"', "ram_quota": "6K"}
        text = 'cap_quota=3, label="a -> b, c", ram_quota=6K'
        self.assertEqual(running.read_arguments(text), found)
        self.assertEqual(running.read_arguments(", " + text), found)

    def test_what_cannot_be_read_is_an_error(self):
        for text in (
            "",
            "a",
            "a=",
            "a=1 b=2",
            "a=1,",
            ", , a=1",
            'a="b',
            'a="b"c',
            "a=1, a=2",
            "a=1; b=2",
        ):
            with self.assertRaises(ValueError, msg=text):
                running.read_arguments(text)

    def judge(self, name, service, asked, **words):
        arguments = {
            "label": '"{}"'.format(asked),
            "ram_quota": "8K",
            "cap_quota": "2",
            **words,
        }
        session = running.Session(service, asked, asked, arguments, "OK")
        return running.check_arguments(name, session, self.rights_map)

    def test_r1_what_nobody_has_read(self):
        self.assertEqual(self.judge("broker", "PD", "broker"), [])
        self.assertEqual(self.judge("broker", "Timer", "broker -> "), [])
        for word, value in (
            ("managing_system", "yes"),
            ("virt_space", "0"),
            ("writeable", "0"),
        ):
            self.assertTrue(self.judge("broker", "PD", "broker", **{word: value}), word)
        self.assertTrue(self.judge("broker", "PD", "broker", ram_quota="all"))

    def test_r6_only_the_dialog_library_asks_to_write_and_only_for_fonts(self):
        def judge(name, asked, writeable):
            words = {"tx_buf_size": "4096", "writeable": writeable}
            return bool(self.judge(name, "File_system", asked, **words))

        self.assertFalse(judge("broker", "broker -> documents -> /", "0"))
        self.assertTrue(judge("broker", "broker -> documents -> /", "1"))
        self.assertFalse(judge("inner", "inner -> broker -> /", "0"))
        self.assertTrue(judge("inner", "inner -> broker -> /", "1"))
        self.assertFalse(judge("viewer", "viewer -> font -> /", "1"))
        self.assertTrue(judge("viewer", "viewer -> font -> /", "0"))  # not as the map says
        self.assertTrue(judge("disk", "disk -> /", "0"))  # has no file system in the map
        self.assertTrue(self.judge("broker", "File_system", "broker -> documents -> /"))

    def test_r1_the_priority_that_is_asked_for(self):
        for name, asked, lowest in (
            ("viewer", "viewer", True),
            ("viewer", "viewer -> view", True),
            ("inner", "inner -> viewer", True),
            ("inner", "inner -> viewer -> view", True),
            ("inner", "inner -> broker", False),
            ("inner", "inner", False),
            ("desk", "desk", False),
        ):
            self.assertEqual(
                bool(self.judge(name, "CPU", asked, priority="0x8000")), not lowest
            )
            self.assertEqual(bool(self.judge(name, "CPU", asked, priority="0x0")), lowest)
            self.assertEqual(bool(self.judge(name, "CPU", asked)), lowest)


class Threads(unittest.TestCase):
    """Where the threads are, as the kernel says it (BR203 and rule R1)."""

    rights_map = rights.read_map(MAP)

    def judge(self, *lines, last=False, cores=2):
        line = "thread init -> system -> {}\n".format
        text = "".join(line(x) for x in lines)
        return running.check_threads(text, self.rights_map, cores, last)

    BROKER = "inner -> broker | ep | at 0 0 | size 1 1 | priority 10 | UNATTACHED"
    VIEWER = "inner -> viewer | ep | at 1 0 | size 1 1 | priority 5 | UNATTACHED"

    def test_r1_threads_that_are_where_they_should(self):
        self.assertEqual(self.judge(self.BROKER, self.VIEWER), [])
        four = self.VIEWER.replace("at 1 0", "at 3 0")
        self.assertEqual(self.judge(self.BROKER, four, cores=4), [])

    def test_r1_a_thread_that_is_not(self):
        for old, new in (
            ("at 1 0", "at 0 0"),
            ("size 1 1", "size 2 1"),
            ("size 1 1", "size 0 0"),
            ("priority 5", "priority 10"),
            ("viewer |", "viewer -> spy |"),
            ("viewer |", "viewer -> view -> spy |"),
            ("at 1 0", "at x"),
        ):
            self.assertIn(old, self.VIEWER)
            wrong = self.VIEWER.replace(old, new)
            self.assertTrue(self.judge(self.BROKER, wrong), new)

    def test_r1_threads_around_the_system(self):
        line = "thread {} | ep | at 0 0 | size 1 1 | priority 10 | {}\n".format
        for label in ("kernel", "core", "init", "init -> timer", "init -> system"):
            text = line(label, "UNATTACHED")
            self.assertEqual(running.check_threads(text, self.rights_map, 2, False), [], label)
        for label in (
            "spy",
            "init -> spy",
            "init -> system2",
            "core -> spy",
            "init -> timer -> x",
        ):
            text = line(label, "UNATTACHED")
            self.assertTrue(running.check_threads(text, self.rights_map, 2, False), label)
            text = line(label, "DEAD")
            self.assertEqual(running.check_threads(text, self.rights_map, 2, False), [], label)
        self.assertTrue(running.check_threads(line("init", "ODD"), self.rights_map, 2, False))

    def test_dead_threads_do_not_count(self):
        dead = "inner -> viewer | ep | at 0 0 | size 0 0 | priority 0 | DEAD"
        self.assertEqual(self.judge(self.BROKER, self.VIEWER, dead), [])
        # but they are not there instead of the living
        found = self.judge(self.BROKER, dead, last=True)
        self.assertIn("the kernel runs less than the map says: inner -> viewer", found)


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
