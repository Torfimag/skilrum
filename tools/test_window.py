"""Tests of the checks of the viewer. They must turn red when something is wrong."""

import struct
import unittest
import zlib

import genode
import lines
import screen
import window

KERNEL = "kernel initialized"
TOKEN = "0123456789abcdef" * 2
W, H = 720, 640


def drawn(rows, name="only", left=screen.LEFT, change=()):
    """Return the log lines for a window with these rows, in a font of our own."""
    light = [[3 < x < 613 and 3 < y < 501 for x in range(W)] for y in range(H)]
    for row, text in enumerate(rows):
        for column, sign in enumerate(text):
            bits = zlib.crc32(sign.encode()) | 1
            for i in range(32):
                x = left + round(column * screen.SIGN_WIDTH) + i % 6
                y = screen.TOP + row * screen.ROW_HEIGHT + i // 6
                light[y][x] = not bits >> i & 1
    for x, y in change:
        light[y][x] = not light[y][x]
    numbers = [sum(bit << (W - 1 - x) for x, bit in enumerate(row)) for row in light]
    text = ["picture {} {} {}".format(name, W, H)]
    text += ["row {} {:0180x}".format(y, n) for y, n in enumerate(numbers) if n]
    return ["[init -> desk] " + line for line in text + ["end " + name]]


def page_rows(last, before=()):
    return [*before, *(sign * screen.WIDTH for sign in screen.SIGNS), last]


def log(*rows):
    return lines.parse("".join(row + "\n" for row in rows).encode("utf-8"))


ASKED = '[init -> inner -> broker] asked with label="viewer", ram_quota=1238, cap_quota=2'


def shown_log(rows, *more, size=800, asked=ASKED, name="only"):
    return log(
        KERNEL,
        "[init -> desk] ready",
        "[init -> inner -> broker] ready",
        asked,
        "[init -> inner -> broker] lent a file",
        "[init -> inner -> viewer] shows a file of {} bytes".format(size),
        *drawn(rows, name),
        *more,
        "[init -> desk] done",
    )


VALUES = {"FILE": b"x" * 800, "EXPECTED": {"only": (0, TOKEN)}}


class Screen(unittest.TestCase):
    def read(self, rows, first=0, **named):
        picture = screen.pictures(log(*drawn(rows, **named)), "init -> desk")["only"]
        return screen.read(picture, first)

    def test_text_is_read(self):
        text = r"\x{FF}\u{202E}\u{0}0123456789abc"
        self.assertEqual(self.read(page_rows(text)), text)

    def test_text_further_down_is_read(self):
        self.assertEqual(self.read(page_rows(TOKEN, before=["odd", ""]), 2), TOKEN)
        self.assertNotEqual(self.read(page_rows(TOKEN, before=["odd", ""]), 0), TOKEN)

    def test_a_single_wrong_pixel_is_seen(self):
        y = screen.TOP + len(screen.SIGNS) * screen.ROW_HEIGHT
        text = self.read(page_rows(TOKEN), change=[(screen.LEFT, y)])
        self.assertEqual(text, "?" + TOKEN[1:])

    def test_unknown_or_missing_signs_are_question_marks(self):
        self.assertEqual(self.read(page_rows("Z" + TOKEN[1:])), "?" + TOKEN[1:])
        self.assertEqual(self.read(page_rows("")), "?" * 32)
        self.assertEqual(self.read([]), "?" * 32)

    def test_signs_that_look_the_same_tell_nothing(self):
        rows = page_rows(TOKEN)
        rows[3] = rows[4]
        self.assertEqual(self.read(rows), "?" * 32)

    def test_a_page_that_lacks_a_sign_is_not_read(self):
        rows = page_rows(TOKEN)
        rows[0] = rows[0][1:]  # the first sign in the file was left out
        self.assertEqual(self.read(rows), TOKEN[:-1] + "?")

    def test_a_window_in_another_place_is_not_read(self):
        self.assertNotEqual(self.read(page_rows(TOKEN), left=screen.LEFT + 4), TOKEN)

    def test_only_whole_pictures_from_the_right_sender_count(self):
        rows = drawn(page_rows(TOKEN))
        self.assertEqual(screen.pictures(log(*rows[:-1]), "init -> desk"), {})
        self.assertEqual(screen.pictures(log(*rows), "init -> inner -> viewer"), {})

    def test_rows_with_text(self):
        picture = screen.pictures(log(*drawn(["a", "", "b"])), "init -> desk")["only"]
        self.assertEqual(screen.rows_with_text(picture), [0, 2])

    def test_the_picture_file_has_the_same_pixels(self):
        picture = screen.pictures(log(*drawn(["a"])), "init -> desk")["only"]
        png = screen.png(picture)
        self.assertEqual(struct.unpack(">II", png[16:24]), (W, H))
        length = struct.unpack(">I", png[33:37])[0]
        data = zlib.decompress(png[41 : 41 + length])
        row = data[10 * 91 + 1 : 11 * 91]
        self.assertEqual(int.from_bytes(row, "big"), picture.rows[10])

    def test_the_file_is_one_that_can_be_read(self):
        rows = screen.page(b"x").decode().splitlines()
        self.assertEqual(rows, page_rows("x"))
        self.assertLessEqual(len(rows), screen.ROWS)


class Shown(unittest.TestCase):
    def judge(self, *arguments, **named):
        return window.judge_shown(shown_log(*arguments, **named), VALUES)

    def test_the_right_text_is_green(self):
        self.assertEqual(self.judge(page_rows(TOKEN)), [])

    def test_another_text_is_red(self):
        self.assertTrue(self.judge(page_rows(TOKEN[::-1])))
        self.assertTrue(self.judge([]))

    def test_no_picture_is_red(self):
        self.assertTrue(self.judge(page_rows(TOKEN), name="other"))

    def test_another_size_is_red(self):
        self.assertTrue(self.judge(page_rows(TOKEN), size=799))

    def test_a_request_that_says_something_is_red(self):
        for label in ("file", "viewer -> secret", "viewer/../secret"):
            asked = ASKED.replace('"viewer"', '"{}"'.format(label))
            self.assertTrue(self.judge(page_rows(TOKEN), asked=asked))
        self.assertTrue(self.judge(page_rows(TOKEN), ASKED))

    def test_too_little_memory_is_red(self):
        asks = '[init -> inner] child "viewer" requests resources: ram_quota=4096'
        self.assertTrue(self.judge(page_rows(TOKEN), asks))

    def test_an_illegal_access_is_red(self):
        self.assertTrue(self.judge(page_rows(TOKEN), "Error: illegal READ at address 0x1"))


class Taken_back(unittest.TestCase):
    steps = [
        "[init -> inner -> broker] notice sent",
        "[init -> inner -> viewer] let go of the file",
        "[init -> inner -> broker] memory freed",
    ]
    values = {"FILE": b"x" * 800, "EXPECTED": {"before": (0, TOKEN)}}

    def judge(self, after=("gone",), steps=None):
        more = [*(steps or self.steps), *drawn(after, "after")]
        return window.judge_taken_back(
            shown_log(page_rows(TOKEN), *more, name="before"), self.values
        )

    def test_a_viewer_that_lets_go_is_green(self):
        self.assertEqual(self.judge(), [])

    def test_a_window_that_still_shows_the_file_is_red(self):
        self.assertTrue(self.judge(after=page_rows(TOKEN)))

    def test_an_empty_window_is_red(self):
        self.assertTrue(self.judge(after=[]))

    def test_a_viewer_that_keeps_the_file_is_red(self):
        self.assertTrue(self.judge(steps=[self.steps[0], self.steps[2]]))

    def test_letting_go_too_late_is_red(self):
        self.assertTrue(self.judge(steps=[self.steps[i] for i in (0, 2, 1)]))

    def test_a_file_that_is_taken_before_it_was_seen_is_red(self):
        rows = shown_log([], *self.steps, *drawn(page_rows(TOKEN), "before"))
        self.assertTrue(window.judge_taken_back(rows, self.values))


class No_file(unittest.TestCase):
    def judge(self, gives="lie", says="lie", rows=("no",)):
        return window.judge_no_file(
            log(
                KERNEL,
                "[init -> desk] ready",
                "[init -> inner -> broker] ready",
                "[init -> inner -> viewer] " + window.NO_FILE[says],
                *drawn(rows),
                "[init -> desk] done",
            ),
            {"GIVES": gives},
        )

    def test_a_message_is_green(self):
        self.assertEqual(self.judge(), [])

    def test_a_false_length_that_is_believed_is_red(self):
        self.assertTrue(self.judge(gives="lie", says="nothing"))

    def test_an_empty_window_or_a_whole_page_is_red(self):
        self.assertTrue(self.judge(rows=()))
        self.assertTrue(self.judge(rows=page_rows(TOKEN)))


class Keys(unittest.TestCase):
    pointer = ["pointer 100 100", "pointer 140 100"]
    whole = [*pointer[:1], "button", *("key " + c for c in "efgh"), "wheel -7"]
    whole += pointer[1:]

    def judge(self, focus, got):
        rows = ["[init -> inner -> viewer] got " + text for text in got]
        return window.judge_keys(
            log(
                KERNEL,
                "[init -> desk] ready",
                "[init -> inner -> viewer] ready",
                *rows,
                "[init -> desk] done",
            ),
            {"FOCUS": focus, "TYPED": "abcdefgh"},
        )

    def test_only_the_pointer_is_green(self):
        self.assertEqual(self.judge("none", self.pointer), [])

    def test_a_single_key_is_red(self):
        for key in ("key a", "key  ", "key \u00e5"):
            self.assertTrue(self.judge("none", [key, *self.pointer]))

    def test_a_window_that_gets_nothing_is_red(self):
        self.assertTrue(self.judge("none", []))
        self.assertTrue(self.judge("none", self.pointer[:1]))

    def test_the_wheel_or_a_button_without_focus_is_red(self):
        for more in ("wheel -7", "button"):
            self.assertTrue(self.judge("none", [more, *self.pointer]))

    def test_the_twin_must_get_the_keys(self):
        self.assertEqual(self.judge("click", self.whole), [])
        self.assertTrue(self.judge("click", self.pointer))
        self.assertTrue(self.judge("click", self.whole[:3] + self.whole[4:]))


class Fonts(unittest.TestCase):
    def judge(self, opened, rights):
        rows = [
            "attempt {}: {}".format(a, "granted" if a in rights else "denied")
            for a in window.FONT_ATTEMPTS
        ]
        rows = ["[init -> inner -> viewer] " + row for row in [*rows, "done"]]
        return window.judge_fonts(log(KERNEL, *rows), {"OPEN": opened})

    def test_what_is_expected_is_green(self):
        self.assertEqual(self.judge("no", window.FONT_RIGHTS["no"]), [])
        self.assertEqual(self.judge("yes", window.FONT_RIGHTS["yes"]), [])

    def test_every_other_right_is_red(self):
        for attempt in window.FONT_ATTEMPTS:
            changed = window.FONT_RIGHTS["no"] ^ {attempt}
            self.assertTrue(self.judge("no", changed), attempt)

    def test_a_twin_that_is_refused_is_red(self):
        self.assertTrue(self.judge("yes", window.FONT_RIGHTS["no"]))


class Values(unittest.TestCase):
    def test_the_limits_are_read_from_the_rights_map(self):
        rights_map = (genode.ROOT / "docs/rattighetskarta.md").read_text("utf-8")
        for program, name in (("viewer", "VIEWER"), ("broker", "BROKER")):
            found = window.limits(rights_map, program)
            self.assertEqual(set(found), {name + "_RAM", name + "_CAPS"})
        row = "| viewer | 5M | 70 | Lägst | Bara den sista | x |\n"
        rows = row + "| viewer_font | 1M | 2 | Lägst | Alla | x |"
        expected = {"VIEWER_RAM": "5M", "VIEWER_CAPS": "70"}
        self.assertEqual(window.limits(rows, "viewer"), expected)
        for wrong in (("Lägst", "Vanlig"), ("Bara den sista", "Alla")):
            with self.assertRaises(ValueError):
                window.limits(rows.replace(*wrong), "viewer")

    def test_the_long_file_is_as_long_as_a_file_may_be(self):
        file = window.long_file(b"the end")
        self.assertEqual(len(file), 1048576)
        self.assertTrue(file.endswith(b"\nthe end"))


if __name__ == "__main__":
    unittest.main()
