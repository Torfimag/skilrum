"""Tests of the reader of Genode's format. It must not skip anything."""

import unittest

import hid

CONFIG = """config | prio_levels: 2
. a comment | + not a node
+ start viewer | caps: 400 | ram: 12M
  + binary viewer
  + route
    + service ROM | label: file | + child broker | label: viewer
    + service File_system | label_prefix: font -> | + child viewer_font
  + config
+ heartbeat | rate_ms: 100
-
"""

REPORT = """state
+ child viewer | binary: viewer
  + ram  | assigned: 12M | quota: 11M
  + requested
    + session ROM | state: OK | label: viewer -> x
      + args
        : ram_quota=6K, label="viewer -> x | y"
-
"""


class Read(unittest.TestCase):
    def test_the_structure_is_as_in_genode(self):
        top = hid.read(CONFIG)
        self.assertEqual((top.kind, top.attributes), ("config", {"prio_levels": "2"}))
        self.assertEqual([node.kind for node in top.children], ["start", "heartbeat"])
        start = top.children[0]
        self.assertEqual(start.attributes, {"name": "viewer", "caps": "400", "ram": "12M"})
        self.assertEqual([n.kind for n in start.children], ["binary", "route", "config"])
        rule, fonts = start.all("route")[0].children
        self.assertEqual(rule.attributes, {"name": "ROM", "label": "file"})
        self.assertEqual(rule.children[0].attributes, {"name": "broker", "label": "viewer"})
        self.assertEqual(fonts.get("label_prefix"), "font ->")

    def test_a_report_is_read(self):
        child = hid.read(REPORT).children[0]
        self.assertEqual(child.all("ram")[0].get("assigned"), "12M")
        session = child.all("requested")[0].children[0]
        self.assertEqual(session.get("label"), "viewer -> x")
        self.assertEqual(session.children[0].text, 'ram_quota=6K, label="viewer -> x | y"\n')

    def test_an_empty_value_is_a_value(self):
        rule = hid.read("config\n+ parent | label:\n-\n").children[0]
        self.assertEqual(rule.attributes, {"label": ""})

    def test_what_genode_would_skip_is_an_error(self):
        for wrong, right in (
            ("caps: 400", "caps 400"),
            ("caps: 400", "caps:400"),
            ("caps: 400", "caps: 400 | caps: 1"),
            ("+ binary viewer", "x binary viewer"),
            ("+ binary viewer", "- binary viewer"),
            ("+ binary viewer", "+ Binary viewer"),
            ("+ binary viewer", "+ binary\tviewer"),
            ("+ binary viewer", "+ binary viewer\r"),
            ("\n-\n", "\n"),
            ("\n-\n", "\n-\n+ start other\n"),
        ):
            self.assertEqual(CONFIG.count(wrong), 1)
            with self.assertRaises(ValueError, msg=right):
                hid.read(CONFIG.replace(wrong, right))
        for text in ("", "-\n", "+ config\n-\n"):
            with self.assertRaises(ValueError):
                hid.read(text)


if __name__ == "__main__":
    unittest.main()
