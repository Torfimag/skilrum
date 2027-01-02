"""Tests of the check of the manual. Each thing that it is to see is a planted error."""

import unittest

import manual

HEAD = """/*
 * A program.
 *
 * May:     use a clock.
 * May not: do anything else, "error("no such line")".
 * Manual:  docs/manual/thing.md
"""

CODE = HEAD + """ */
#include <base/log.h>
void f(unsigned n, char const *why)   /* log("not this") */
{
	log("viewer ", n, ": ", why...);
	_log(n, "freed after ", n(1, 2), " ms");   // log("nor this")
	error("stopped: ", why);
	node.attribute_value("after_ms", 0);
}
char const *g(bool x) { return x ? nullptr : "too \\"big\\""; }
char const *NAME = "secret name";
"""

PAGE = """# Thing

## Vad det gör
Text.
```
a picture with one ` in it
```

## Får och får inte
Text.

## Flöde
Text.

## Inställningar
| Namn | Betyder |
|---|---|
| `after_ms` | Tid |

## Meddelanden och loggrader
| I loggen | Betyder |
|---|---|
| `viewer N: freed after T ms` | Borta. Skälet kan vara `too "big"` |
| `Error: stopped: …` | Fel |

Från Genode:

| I loggen | Betyder |
|---|---|
| `Warning: from Genode` | Ofarlig |

## När det går fel
Text.

## Tester
Text.
"""


class Page(unittest.TestCase):
    def judge(self, code=CODE, page=PAGE, head=HEAD):
        return manual.judge_page("thing", code, head, page)

    def test_a_page_that_is_right(self):
        self.assertEqual(self.judge(), [])

    def test_a_program_without_a_page(self):
        self.assertEqual(self.judge(page=None), ["has no page in the manual"])

    def test_every_section_is_needed(self):
        for section in manual.SECTIONS:
            page = PAGE.replace("## " + section, "### " + section)
            self.assertEqual(self.judge(page=page), ["the page has no section " + section])

    def test_an_empty_section(self):
        page = PAGE.replace("## Flöde\nText.", "## Flöde\n")
        self.assertEqual(self.judge(page=page), ["the page has no section Flöde"])

    def test_planted_errors_in_the_code(self):
        for old, new, problem in (
            ('error("stopped', 'warning("odd"); error("stopped', "what this means: odd"),
            ('"freed after "', '"gone after "', "what this means: gone after"),
            ("g(bool x) {", 'g(bool x) { if (x) return "new";', "have the text: new"),
            ('"after_ms"', '"before_ms"', "only in the code: before_ms"),
        ):
            self.assertEqual(CODE.count(old), 1, old)
            found = self.judge(code=CODE.replace(old, new))
            self.assertTrue(any(problem in text for text in found), (problem, found))

    def test_planted_errors_in_the_page(self):
        for old, new, problem in (
            (
                "| `viewer N: freed after T ms` |",
                "| `old line` `viewer N: freed after T ms` |",
                "does not write: old line",
            ),
            (
                "| `after_ms` | Tid |",
                "| `after_ms` | Tid |\n| `gone_ms` | Tid |",
                "only in the page: gone_ms",
            ),
            ('`too "big"`', "", 'have the text: too "big"'),
        ):
            self.assertEqual(PAGE.count(old), 1, old)
            found = self.judge(page=PAGE.replace(old, new))
            self.assertEqual(len(found), 1, found)
            self.assertIn(problem, found[0])

    def test_the_code_says_what_the_program_may_and_may_not(self):
        for words in ("May:", "May not:", "docs/manual/thing.md"):
            found = self.judge(head=HEAD.replace(words, ""))
            self.assertEqual(found, ["its code does not begin with " + words])

    def test_a_program_that_seems_to_write_nothing(self):
        found = self.judge(code=HEAD + " */")
        self.assertIn("writes nothing in the log, or the check cannot see it", found)

    def test_our_own_programs(self):
        problems, names = manual.check()
        self.assertEqual(problems, [])
        self.assertEqual(names, ["broker", "viewer"])

    def test_no_programs_is_an_error(self):
        self.assertTrue(manual.check(components=manual.PAGES)[0])


if __name__ == "__main__":
    unittest.main()
