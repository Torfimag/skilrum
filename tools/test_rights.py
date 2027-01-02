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


def with_row(before, row):
    """Return the map with one more row, just before the one that begins like this."""
    assert MAP.count("\n" + before) == 1, before
    return MAP.replace("\n" + before, "\n" + row + "\n" + before)


class ReadMap(unittest.TestCase):
    def test_r1_the_map_is_read(self):
        found = rights.read_map(MAP)
        programs = {"viewer", "viewer_font", "broker", "inner"}
        self.assertEqual(set(found.inside.files), programs)
        self.assertEqual(set(found.outside.files), {"timer", "nitpicker", "disk", "documents"})
        self.assertEqual(found.tests.files, {"desk": ("test-desk",)})
        viewer = {r[1:] for r in found.inside.rights if r.program == "viewer"}
        expected = {("ROM", "file", "broker", 1), ("Gui", rights.ANY, "nitpicker", 1)}
        expected |= {("File_system", "font ->", "viewer_font", 1)}
        expected |= {("Timer", rights.ANY, "timer", 4)}
        expected |= {(service, "view", rights.KERNEL, 1) for service in rights.OWN}
        self.assertEqual(viewer, expected)
        self.assertEqual(found.inside.limits["viewer"], ("12M", "400", True, True, "20"))
        self.assertEqual(found.inside.limits["broker"], ("3M", "120", False, False, "2"))
        self.assertEqual(found.settings["inner", "rate_ms", ""], "100")

    def test_r1_what_is_planned_is_left_out(self):
        self.assertIn("| picker | Gui | allt |", MAP)
        found = rights.read_map(MAP)
        self.assertNotIn("picker", {r.program for r in found.inside.rights})
        self.assertNotIn("picker_font", found.inside.files)
        # and a plan in the wrong table is not read as something else
        with self.assertRaises(ValueError):
            rights.read_map(MAP.replace("| " + rights.PLANNED, "| Program"))

    def test_r1_a_map_that_cannot_be_read_is_an_error(self):
        for old, new in (
            ("| viewer | 12M | 400 | Lägst |", "| viewer | 12M | 400 | Låg |"),
            ("| viewer | 12M | 400 |", "| viewer | 12 | 400 |"),
            ("| Lägst | Bara den sista | 20 |", "| Lägst | Den sista | 20 |"),
            ("| Lägst | Bara den sista | 20 |", "| Lägst | Bara den sista | Ja |"),
            ("| Lägst | Bara den sista | 20 |", "| Lägst | Bara den sista |"),
            ("| viewer | Timer | allt | timer | 4 |", "| viewer | Timer | allt | timer | |"),
            ("| viewer | Timer | allt | timer | 4 |", "| viewer | Timer | allt | timer | 0 |"),
            ("| viewer | Timer | allt |", "| viewer | Timer | inget namn |"),
            ("| viewer | Timer | allt |", "| viewer | Timer | timer |"),
            ("| viewer | PD, CPU, LOG | `view` |", "| viewer | PD, CPU, LOG | allt |"),
            ("| inner | Timer | inget namn |", "| outer | Timer | inget namn |"),
            ("| inner | 64M |", "| outer | 64M |"),
            ("| broker | `broker` |", "| broker | broker |"),
            ("| broker | `broker` |\n", ""),
            ("| broker | `broker` |", "| broker | `broker` |\n| broker | `viewer` |"),
            (
                "| Kapabiliteter | Turordning | Processorer |",
                "| Caps | Turordning | Processorer |",
            ),
            ("| Inställning | Värde |", "| Inställningar | Värde |"),
            ("| disk | `writeable` | no |", "| disk | writeable | no |"),
            ("| disk | `writeable` | no |", "| documents | `writeable` | no |"),
            ("| I `inner` |", "| Inne |"),
        ):
            self.assertIn(old, MAP)
            with self.assertRaises(ValueError, msg=new):
                rights.read_map(MAP.replace(old, new, 1))
        with self.assertRaises(ValueError):
            rights.read_map(
                with_row(
                    "| nitpicker | Timer |", "| nitpicker | Timer | allt | timer | 1 | x | x |"
                )
            )
        with self.assertRaises(ValueError):
            rights.read_map("")


class MapAndRules(unittest.TestCase):
    """The check goes by the map. Here the map itself is held against docs/regler.md."""

    rights_map = rights.read_map(MAP)

    def clients(self, source):
        everyone = self.rights_map.inside.rights + self.rights_map.outside.rights
        return [right.program for right in everyone if right.source == source]

    def test_r2_r6_only_broker_reaches_the_folder_and_only_documents_the_disk(self):
        self.assertEqual(self.clients("documents"), ["broker"])
        self.assertEqual(self.clients("disk"), ["documents"])
        everyone = self.rights_map.inside.rights + self.rights_map.outside.rights
        self.assertEqual([r.program for r in everyone if r.asks == "folder.raw"], ["disk"])

    def test_r6_the_folder_is_only_for_reading(self):
        for program in ("documents", "disk"):
            self.assertEqual(self.rights_map.settings[program, "writeable", ""], "no")

    def test_r19_viewer_gets_no_keys(self):
        self.assertEqual(self.rights_map.settings["nitpicker", "focus", "viewer"], "none")

    def test_r3_nobody_gets_what_the_map_forbids(self):
        never = (
            "Nic Uplink Capture Event Report Usb TRACE IO_MEM IO_PORT IRQ Platform RM".split()
        )
        rows = MAP.partition("| Ingen får |")[2].partition("\n\n")[0]
        for service in [*never, "ROM clipboard"]:
            self.assertIn("`{}`".format(service), rows)
        for service in never:
            row = "| viewer | {} | allt | nitpicker | 1 | x | x |".format(service)
            wrong = with_row("| broker | Timer |", row)
            # also when somebody has written that the service is allowed
            allowed = wrong.replace("| I `inner` | ", "| I `inner` | `{}`, ".format(service))
            for text, words in ((wrong, "other services"), (allowed, "nobody gets")):
                with self.assertRaisesRegex(ValueError, words, msg=service):
                    rights.read_map(text)

    def test_r3_nobody_gets_the_clipboard(self):
        row = "| viewer | ROM | `clipboard` | broker | 1 | x | x |"
        with self.assertRaisesRegex(ValueError, "nobody gets"):
            rights.read_map(with_row("| broker | Timer |", row))

    def test_r1_a_service_that_nobody_has_heard_of(self):
        row = "| viewer | Gpu | allt | gpu | 1 | x | x |"
        with self.assertRaisesRegex(ValueError, "other services"):
            rights.read_map(with_row("| broker | Timer |", row))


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
        given = rights.Given("label", "viewer")
        self.assertEqual(routes, [("ROM", "label", "file", "broker", given)])
        _, routes = self.read("service ROM | label: file | + child broker")
        self.assertEqual(routes[0].given, rights.Given())

    def test_r1_what_inner_hands_on_is_what_it_has_given_the_program(self):
        part = rights.read_map(MAP).inside
        routes = rights.routes_of_inner(part, False)
        for service, name, to in (
            ("Gui", "viewer", "nitpicker"),
            ("File_system", "broker -> /", "documents"),
            ("PD", "viewer -> view", "parent"),
        ):
            self.assertIn(rights.Route(service, "label", name, to, rights.Given()), routes)

    def test_r1_inner_cannot_hand_on_a_name_that_it_does_not_know(self):
        right = rights.Right("viewer", "File_system", "font ->", "fonts", 1)
        self.assertEqual(rights.route_inside(right, {"fonts"}).given.how, "identity")
        with self.assertRaises(ValueError):
            rights.route_inside(right, set())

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

    def test_words_that_nobody_looks_at(self):
        start = node("+ start x\n  + route | odd: 1\n    + service ROM | + parent")
        self.assertEqual(rights.read_routes(start)[0], ["cannot judge the words beside route"])
        for text in (
            "+ provides | odd: 1",
            "+ provides | + odd",
            "+ provides | + service A | odd: 1",
        ):
            self.assertTrue(rights._services([node(text)])[0], text)
        self.assertEqual(rights._services([node("+ provides | + service A")]), ([], ["A"]))

    def test_more_less_and_twice(self):
        self.assertEqual(rights.compare("has", {"a", "b"}, ["b", "a"]), [])
        found = rights.compare("has", {"a", "b"}, ["b", "b", "c"])
        expected = [
            "has less than the map says: a",
            "has more than the map says: c",
            "has twice: b",
        ]
        self.assertEqual(found, expected)


class OwnConfiguration(unittest.TestCase):
    """What a program has in its own configuration. Genode skips words, this does not."""

    expected = rights.Expected(
        "config",
        {"a": "1"},
        (rights.Expected("size", {"n": rights.NUMBER}), rights.Expected("x", {"name": "y"})),
    )

    def differences(self, text):
        return rights.differences(self.expected, hid.read(text + "\n-\n"))

    def test_r1_as_it_should(self):
        self.assertEqual(self.differences("config | a: 1\n+ size | n: 7\n+ x y"), [])
        self.assertEqual(self.differences("config | a: 1\n+ x y\n+ size | n: 8"), [])

    def test_r1_everything_else_is_red(self):
        good = "config | a: 1\n+ size | n: 7\n+ x y"
        for old, new in (
            ("a: 1", "a: 2"),
            ("a: 1", "a: 1 | b: 1"),
            (" | a: 1", ""),
            ("n: 7", "n: 7x"),
            ("n: 7", "m: 7"),
            ("n: 7", "n: 7 | o: 7"),
            ("+ x y", "+ x z"),
            ("+ x y", "+ x y\n+ x y"),
            ("+ x y", "+ x y\n  + z"),
            ("+ x y", "+ x y\n  : text"),
            ("\n+ x y", ""),
        ):
            self.assertIn(old, good)
            self.assertTrue(self.differences(good.replace(old, new)), new)

    def test_r1_a_setting_in_the_map_must_be_there_and_be_used(self):
        settings = rights.Settings({("a", "b", ""): "1", ("a", "c", ""): "2"})
        self.assertEqual(settings.take("a", "b"), "1")
        self.assertEqual(settings.unused(), ["has a setting that nobody looks at: a c "])
        with self.assertRaises(ValueError):
            settings.take("a", "d")

    def test_r1_a_program_that_nobody_has_thought_of(self):
        rights_map = rights.read_map(MAP)
        with self.assertRaises(ValueError):
            rights.own_config("new", rights_map, rights.Settings(rights_map.settings))


class RealSystem(unittest.TestCase):
    """The test program must not be in a real system, and nobody may have what it has."""

    def test_r3_without_the_test_program(self):
        test = rights.read_map(MAP)
        real = rights.without_tests(test)
        self.assertIn("desk", rights.routes_outside(test, False))
        self.assertNotIn("desk", rights.routes_outside(real, False))
        self.assertEqual(rights.offered(test, "nitpicker"), {"Gui", "Capture", "Event"})
        self.assertEqual(rights.offered(real, "nitpicker"), {"Gui"})
        kinds = [
            [
                child.kind
                for child in rights.own_config(
                    "nitpicker", some, rights.Settings(some.settings)
                ).children
            ]
            for some in (test, real)
        ]
        self.assertEqual(set(kinds[0]) - set(kinds[1]), {"capture", "event"})

    def test_r3_it_is_taken_out_of_a_configuration(self):
        text = (
            "config\n+ start nitpicker | ram: 1M\n  + provides\n    + service Gui\n"
            "    + service Capture\n    + service Event\n  + config\n"
            "    + capture | + default-policy\n    + event\n"
            "+ start desk | ram: 1M\n  + route\n    + service Capture | + child nitpicker\n-\n"
        )
        left = planted.without_desk(text)
        for word in ("desk", "Capture", "Event", "capture", "event"):
            self.assertNotIn(word, left)
        self.assertEqual([n.kind for n in hid.read(left).children], ["start"])
        for wrong in (text.replace("start desk", "start x"), text.replace("    + event\n", "")):
            with self.assertRaises(ValueError):
                planted.without_desk(wrong)


class SmallChanges(unittest.TestCase):
    """The test that changes every word must itself notice what is not noticed."""

    OUTER = "config\n+ start disk | ram: 1M\n    + policy | block_size: 512 | label: a\n-\n"

    def unnoticed(self, check):
        texts = {
            "outer": self.OUTER,
            "inner": "-",
            "map": "| Program | Filer |\n|---|---|\n| a | `b` |",
        }
        recorded = {"outer": "-", "inner": "-", "threads": ""}
        changes = planted.small_changes(texts, recorded)
        return planted.unnoticed(changes, texts, recorded, lambda wrong, _: check(texts, wrong))

    def test_every_word_and_every_cell_is_changed(self):
        tried = []
        self.unnoticed(lambda texts, wrong: tried.append(wrong))
        outer = {wrong["outer"] for wrong in tried}
        for old, new in (
            ("ram: 1M", "ram: 2M"),
            ("ram: 1M", "ramq: 1M"),
            ("label: a", "label: ax"),
            ("label: a", "label: a | odd: 1"),
            (" | label: a", ""),
            ("block_size: 512", "block_size: 513"),
            ("+ start disk | ram: 1M\n", ""),
        ):
            self.assertIn(self.OUTER.replace(old, new), outer)
        cells = {wrong["map"].splitlines()[-1] for wrong in tried}
        self.assertLessEqual({"| ax | `b` |", "| a | `bx` |", "|---|---|"}, cells)

    def test_what_is_not_noticed_is_said(self):
        def check(texts, wrong):
            if "513" in wrong["outer"]:
                return []  # the one that has no meaning
            return ["red"] * (wrong != texts and "ram: 2M" not in wrong["outer"])

        problems, note = self.unnoticed(check)
        self.assertEqual(len(problems), 1)
        self.assertIn("not noticed, texts outer: another ram", problems[0])
        self.assertIn(" 1 are values without meaning", note)
        # and the list of what has no meaning must be right
        problems, _ = self.unnoticed(lambda texts, wrong: ["red"])
        self.assertEqual(len(problems), 1)
        self.assertIn("is not without meaning, texts outer: another block_size", problems[0])

    def test_every_word_in_a_report_is_changed(self):
        line = '    + session File_system | state: OK | ram: 9K | + args | : writeable=0, label="a"'
        text = "state\n+ child x | binary: y\n  + requested\n" + line + "\n-"
        changes = {new: meaning for _, new, meaning in planted.changes_of_a_report(text, True)}
        for old, new, meaning in (
            ("binary: y", "binary: yx", True),
            ("state: OK", "state: OKx", True),
            ("ram: 9K", "ram: 10K", False),
            ("ram: 9K", "ramq: 9K", True),
            ("ram: 9K", "ram: 9K | odd: 1", True),
            ("writeable=0", "writeable=1", True),
            ("writeable=0", "writeableq=0", True),
            ('label="a"', 'label="ax"', True),
            ('label="a"', 'label="a", odd=1', True),
            ('label="a"', 'label="a", label="a"', True),
            (line + "\n", "", True),
            (line, line + "\n" + line, True),
        ):
            self.assertIn(old, text)
            self.assertIs(changes.get(text.replace(old, new, 1)), meaning, new)

    def test_every_thread_is_changed(self):
        line = "thread {} | ep | at 1 0 | size 1 1 | priority 5 | UNATTACHED".format
        viewer = "init -> system -> inner -> viewer"
        for label, locked, lowest in (
            (viewer, True, True),
            (viewer + " -> view", True, True),
            (viewer + "_font", False, True),
            ("init -> system -> inner -> broker", False, False),
        ):
            found = {
                new: meaning for _, new, meaning in planted.changes_of_threads(line(label))
            }
            self.assertIs(found[line(label + "x")], True)
            self.assertIs(found[line(label).replace("at 1 0", "at 0 0")], locked)
            self.assertIs(found[line(label).replace("size 1 1", "size 2 1")], locked)
            self.assertIs(found[line(label).replace("priority 5", "priority 10")], lowest)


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
