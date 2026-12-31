"""Tests of the checks of the file broker. They must turn red when something is wrong."""

import unittest

import broker
import lines
from test_window import drawn, page_rows

KERNEL = "kernel initialized"
TEXT, SECRET = "ab" * 16, "5ec4e7" * 5 + "00"
FAULT = "Error: {} at address 0x3008 by pager_object: pd='init -> inner -> viewer'"


def values(**named):
    basic = {"TEXT": TEXT, "SECRET": SECRET, "FILES": "no", "FILE": TEXT.encode()}
    basic["HELPER"] = "no"
    return {**basic, "TAKE_BACK": "0", "WATCHED": "yes", **named}


def rows(text):
    """Return log lines. The first letter is who writes: 'B ready' is from the broker."""
    who = {"B": broker.BROKER, "V": broker.VIEWER, "N": broker.NEXT}
    who.update({"D": broker.FOLDER, "I": "init -> inner", "S": "init -> desk"})
    result = []
    for row in filter(str.strip, text.splitlines()):
        sender, _, rest = row.strip().partition(" ")
        result.append(rest if sender == "K" else "[{}] {}".format(who[sender], rest))
    return result


def log(text):
    return lines.parse("".join(row + "\r\n" for row in rows(text)).encode("utf-8"))


START = "K " + KERNEL + "\nV ready\nB ready\n"
LENT = """
B viewer {0}, request {0}: asked
B viewer {0}, request {0}: lent
"""
REFUSED = """
B viewer {0}, request {0}: asked
B viewer {0}, request {0}: no copy, {1}
B viewer {0}, request {0}: refused
V got nothing
"""
GOT = "V " + broker.got(TEXT.encode()) + "\n"
FREED = "B viewer {0}, request {0}: freed\n"


class Judge(unittest.TestCase):
    """Each class below says what is right, and then what must be red."""

    def green(self, judge, text, values):
        self.assertEqual(judge(log(text), values), [])

    def red(self, judge, text, values, *changes):
        """Each change is (old, new) and must turn a green log red."""
        self.green(judge, text, values)
        for old, new in changes:
            self.assertEqual(text.count(old) > 0, True, old)
            changed = text.replace(old, new, 1)
            with self.subTest(old=old, new=new):
                self.assertTrue(judge(log(changed), values))


ASKED = "D asked with writeable=0, tx_buf_size=40960\n"


class Lent(Judge):
    whole = START + LENT.format(1) + GOT + FREED.format(1) + LENT.format(2) + GOT + "V done\n"

    def test_a_loan_that_is_wrong_is_red(self):
        copy = broker.got(TEXT.encode())
        self.red(
            broker.judge_lent,
            self.whole,
            values(),
            ("K " + KERNEL, "K something else"),
            ("B ready", "B steady"),
            (": lent", ": refused"),
            (FREED.format(1), ""),
            (GOT, ""),
            ("V done", "V gone"),
            *((copy, copy.replace(*change)) for change in (
                ("version 1", "version 2"),
                ("length 32", "length 31"),
                ("memory 4096", "memory 8192"),
                ("rest 0", "rest 1"),
                (" sum 0x", " sum 0x1"),
                ("text ab", "text ba"),
            )),
        )

    def test_what_must_never_be_there_is_red(self):
        self.red(
            broker.judge_lent,
            self.whole,
            values(),
            ("V done", "K " + FAULT.format("illegal READ") + "\nV done"),
            ("V done", 'I child "broker" requests resources: ram_quota=4096\nV done'),
            ("V done", "V " + SECRET + "\nV done"),
            ("V done", "B lends document\nV done"),
            ("V done", "B lends neighbour\nV done"),
            ("V done", "B lends " + TEXT + "\nV done"),
        )

    def test_a_broker_that_starts_slowly_is_green(self):
        slow = "B ready\nB viewer 1, request 1: asked\n"
        self.green(broker.judge_lent, self.whole.replace("B ready\n", slow + "B ready\n"), values())

    def test_a_broker_that_starts_again_with_a_file_lent_is_red(self):
        early = "B ready\n" + LENT.format(1)
        self.red(broker.judge_lent, self.whole, values(), ("B ready\n", early + "B ready\n"))


    def test_a_broker_that_does_not_wait_is_red(self):
        waits = "B waits for the folder\n"
        text = self.whole.replace("B ready", waits + "B ready")
        changes = [(waits, waits + waits), (waits, ""), (LENT.format(1), "")]
        self.red(broker.judge_late, text, values(), *changes)


class Refused(Judge):
    def test_a_file_that_is_lent_or_a_reason_that_leaks_is_red(self):
        whole = START + REFUSED.format(1, "too big") + REFUSED.format(2, "too big") + "V done\n"
        self.red(
            broker.judge_refused,
            whole,
            values(REASON="too big"),
            ("too big", "empty"),
            ("V got nothing", "V got no session"),
            ("V got nothing", GOT),
            ("V got nothing", "V got version 1 length 3\nV got nothing"),
            (": refused", ": lent"),
            ("V done", "B viewer 2, request 2: lent\nV done"),
            ("V done", "V gone"),
        )


class Liar(Judge):
    file = TEXT.encode() * 40
    first = """
    B viewer 1, request 1: asked
    D still open: 0
    D opens the file, and lies
    """
    second = """
    B viewer 2, request 2: asked
    D still open: 0
    D opens the file, honestly
    D still open: 1
    D still open: 0
    B viewer 2, request 2: lent
    """

    def test_a_lie_that_is_believed_is_red(self):
        no = "D still open: 0\nB viewer 1, request 1: no copy, could not be read\n"
        no += "B viewer 1, request 1: refused\nV got nothing\n"
        copy = "V " + broker.got(self.file) + "\n"
        self.red(
            broker.judge_liar,
            ASKED + START + self.first + no + self.second + copy + "V done\n",
            values(FILE=self.file),
            ("writeable=0", "writeable=1"),
            (ASKED, ""),
            (no, "B viewer 1, request 1: lent\n" + copy),
            ("D opens the file, and lies", "D opens the file, honestly"),
            ("D still open: 0\n    B viewer 2, request 2: lent", "B viewer 2, request 2: lent"),
            (copy, "V got nothing\n"),
        )

    def test_a_broker_that_waits_for_ever_is_red(self):
        copy = "V " + broker.got(self.file) + "\n"
        stop = "B Error: stopped: the file server does not answer\n"
        again = "B ready\n" + LENT.format(1) + copy + FREED.format(1)
        again += LENT.format(2) + copy + "V done\n"
        self.red(
            broker.judge_silent,
            START + self.first + stop + again,
            values(FILE=self.file),
            (stop, ""),
            (stop, "B viewer 1, request 1: lent\n" + stop),
            ("and lies", "honestly"),
            ("B ready\n" + LENT.format(1), ""),
        )


class Twice(Judge):
    def test_an_answer_too_many_that_is_believed_is_red(self):
        text = (
            "K " + KERNEL + "\nV ready\nB ready\nB viewer 1, request 1: asked\n"
            "B " + broker.OTHER_ANSWER + "\n" + Lent.whole.replace("K " + KERNEL, "")
        )
        self.red(
            broker.judge_twice,
            text,
            values(),
            ("B " + broker.OTHER_ANSWER, "B viewer 1, request 1: refused"),
            ("B " + broker.OTHER_ANSWER, "B viewer 1, request 1: lent\nB " + broker.OTHER_ANSWER),
            ("B viewer 2, request 2: lent", "B viewer 2, request 2: refused"),
            (GOT, "V got nothing\n"),
        )


class Alone(Judge):
    def test_a_broker_that_needs_to_be_woken_is_red(self):
        self.red(
            broker.judge_alone,
            START + "B viewer 1, request 1: asked\nB " + broker.NO_ANSWER + "\n",
            values(),
            (broker.NO_ANSWER, "still waiting"),
        )


class Times(Judge):
    text = (
        START + LENT.format(1) + GOT + FREED.format(1) + LENT.format(2) + GOT + "V done\n"
        "B viewer 2, request 2: taken back\nV taken back after 301 ms\n"
    )

    def test_the_clock_of_another_loan_is_red(self):
        self.red(
            broker.judge_times,
            self.text,
            values(TAKE_BACK="300"),
            ("after 301 ms", "after 2 ms"),
            ("V taken back after 301 ms", "V waits"),
            ("B viewer 2, request 2: taken back", "B viewer 1, request 1: taken back"),
            (FREED.format(1), ""),
        )

    def test_it_is_seen_when_the_viewer_has_been_told(self):
        self.assertTrue(broker.taken_back(log(self.text)))
        self.assertFalse(broker.taken_back(log(self.text.replace("V taken", "B taken"))))


class Misled(Judge):
    def test_a_broker_that_does_as_it_is_told_is_red(self):
        stop = "Error: stopped: told something unknown"
        first = START + LENT.format(1) + FREED.format(1) + LENT.format(2)
        text = first + "B " + stop + "\nB ready" + LENT.format(1)
        self.red(
            broker.judge_misled,
            text,
            values(STOP=stop),
            ("B " + stop, "B viewer 2, request 2: taken back"),
            ("B " + stop, "B viewer 3, request 2: taken back\nB " + stop),
            ("B viewer 2, request 2: lent", "B viewer 2, request 2: refused"),
            ("B ready" + LENT.format(1), "V waits"),
        )
        self.assertTrue(broker.lent_again(log(text), stop))
        self.assertFalse(broker.lent_again(log(first), stop))


class TooLong(Judge):
    def test_a_time_that_is_not_noticed_is_red(self):
        self.red(
            broker.judge_too_long,
            "K " + KERNEL + "\nV ready\nB " + broker.TOO_LONG + "\n",
            values(),
            ("B " + broker.TOO_LONG, "B ready"),
        )


class Reaches(Judge):
    def text(self, granted):
        text = START
        for attempt in sorted(broker.REACH_ATTEMPTS):
            answer = "granted" if attempt in granted else "denied"
            text += "V attempt {}: {}\n".format(attempt, answer)
            if attempt == "file":
                text += GOT
        return text

    def test_a_viewer_that_reaches_more_is_red(self):
        changes = [
            ("V attempt {}: denied".format(a), "V attempt {}: granted".format(a))
            for a in ("neighbour", "file -> neighbour", "folder.raw", "Block", "File_system")
        ]
        self.red(
            broker.judge_reaches,
            self.text({"file"}) + "V done\n",
            values(),
            *changes,
            ("V attempt Block: denied\n", ""),
            ("V done", "V read " + SECRET + "\nV done"),
            (GOT, ""),
        )

    def test_a_twin_that_fails_is_red(self):
        read = "V read " + SECRET + "\n"
        self.red(
            broker.judge_reaches,
            self.text({"file", "File_system"}) + read + "V done\n",
            values(FILES="yes"),
            (read, ""),
            ("File_system: granted", "File_system: denied"),
        )


class Crowds(Judge):
    def test_a_viewer_too_many_or_a_lost_file_is_red(self):
        text = START + LENT.format(1) + GOT
        for n in (2, 3, 4):
            text += "B viewer {0}, request 0: refused\nV session {0}: granted\n".format(n)
        away = "B a viewer was turned away\n"
        text += away + "V session 5: denied\n" + away + "V session 6: denied\n"
        text += "B viewer 5, request 0: refused\nV session 5: granted\n"
        text += away + "V session 6: denied\n" + GOT + "V done\n"
        self.red(
            broker.judge_crowds,
            text,
            values(),
            ("V session 5: denied", "V session 5: granted"),
            ("V session 4: granted", "V session 4: denied"),
            ("V session 3: granted", "V session 3: granted with a file"),
            (away, ""),
            (GOT, ""),
            ("B viewer 3, request 0: refused", "B viewer 3, request 3: lent"),
        )


class Writes(Judge):
    def test_a_copy_that_can_be_changed_is_red(self):
        stop = "K " + FAULT.format("WRITE violation") + "\n"
        text = START + LENT.format(1) + GOT + "V writes\n" + stop + FREED.format(1)
        self.red(
            broker.judge_writes,
            text + LENT.format(2),
            values(),
            (stop, ""),
            (stop, "V wrote\n" + stop),
            ("WRITE violation", "illegal READ"),
            ("V writes\n", ""),
            (FREED.format(1), ""),
            ("request 2: lent", "request 2: refused"),
        )


class Gone(Judge):
    def text(self, way, fault=""):
        text = START + LENT.format(1) + GOT + "V " + way + "\n" + fault
        return text + FREED.format(1) + LENT.format(2)

    def test_a_file_that_is_not_taken_back_is_red(self):
        fault = "K " + FAULT.format("illegal WRITE") + "\n"
        self.red(
            broker.judge_gone,
            self.text("crashes", fault),
            values(WAY="crashes"),
            (fault, ""),
            (FREED.format(1), ""),
            (LENT.format(2), ""),
            ("V crashes\n", ""),
        )
        self.red(
            broker.judge_gone,
            self.text("hangs"),
            values(WAY="hangs"),
            ("V hangs\n", "V hangs\n" + fault),
            ("V hangs\n", "B viewer 1, request 1: freed\nV hangs\n"),
        )

    def test_a_twin_that_fails_is_red(self):
        fault = "K " + FAULT.format("illegal WRITE") + "\n"
        text = START + LENT.format(1) + GOT + "V crashes\n" + fault
        text += "N waits\nB viewer 2, request 0: refused\nN got nothing\n"
        self.red(
            broker.judge_gone,
            text,
            values(WAY="crashes", WATCHED="no"),
            ("N waits", FREED.format(1) + "N waits"),
            ("N got nothing", "N got something"),
            ("request 0: refused", "request 2: lent"),
        )


class Hogs(Judge):
    def test_a_file_that_goes_late_or_not_at_all_is_red(self):
        freed = "B viewer 1, request 1: freed after 502 ms\n"
        fault = "K " + FAULT.format("illegal READ") + "\n"
        text = START + "V started 64\n" + LENT.format(1) + GOT + "V still reads 1\n"
        text += "B viewer 1, request 1: taken back\n"
        text += freed + "V still reads 3\n" + fault + "V hogs\n"
        self.red(
            broker.judge_hogs,
            text,
            values(THREADS="64"),
            ("502 ms", "1001 ms"),
            ("502 ms", "499 ms"),
            (freed, ""),
            (freed, freed + freed),
            (fault, ""),
            (fault, "V still reads 4\n" + fault),
            ("V still reads 1\n", ""),
            ("V started 64", "V started 63"),
            ("V hogs\n", ""),
        )


class Spreads(Judge):
    def text(self, has, *places):
        text = "K {}\nV ready\nV has {} processors\nV runs on {}\n".format(KERNEL, has, places[0])
        return text + "".join(
            "V worker {} runs on {}\n".format(n, place) for n, place in enumerate(places[1:])
        )

    def test_a_viewer_that_gets_out_of_its_lock_is_red(self):
        self.red(
            broker.judge_spreads,
            self.text("1 x 1", 1, 1, 1),
            values(LOCKED="yes", CORES="2"),
            ("worker 1 runs on 1", "worker 1 runs on 0"),
            ("worker 0 runs on 1", "worker 0 runs on 0"),
            ("1 x 1", "2 x 1"),
            ("V worker 1 runs on 1\n", ""),
        )
        # The lock must be on the last processor, not only on any.
        wrong = self.text("1 x 1", 0, 0, 0)
        self.assertTrue(broker.judge_spreads(log(wrong), values(LOCKED="yes", CORES="2")))

    def test_half_a_core_is_not_the_same_as_a_whole_one(self):
        cores = "4,cores=2,threads=2"
        self.red(
            broker.judge_spreads,
            self.text("1 x 1", 3, 3, 3),
            values(LOCKED="yes", CORES=cores),
            ("1 x 1", "1 x 2"),
            ("worker 1 runs on 3", "worker 1 runs on 2"),
        )

    def test_a_twin_that_fails_is_red(self):
        self.red(
            broker.judge_spreads,
            self.text("2 x 1", 0, 0, 1),
            values(LOCKED="no", CORES="2"),
            ("worker 1 runs on 1", "worker 1 runs on 0"),
            ("2 x 1", "1 x 1"),
        )


class Prowls(Judge):
    def text(self, granted):
        text = "K " + KERNEL + "\nB read " + TEXT + "\n"
        for attempt in sorted(broker.PROWL_ATTEMPTS):
            answer = "granted" if attempt in granted else "denied"
            text += "B attempt {}: {}\n".format(attempt, answer)
        return text + "B done\n"

    def test_a_folder_that_can_be_changed_is_red(self):
        changes = [
            ("B attempt {}: denied".format(a), "B attempt {}: granted".format(a))
            for a in sorted(broker.PROWL_ATTEMPTS - {"read"})
        ]
        self.red(
            broker.judge_prowls,
            self.text({"read"}),
            values(OPEN="no"),
            *changes,
            ("B read " + TEXT, "B read " + SECRET),
            ("B done", "B gone"),
        )

    def test_a_twin_that_fails_is_red(self):
        changes = [
            ("B attempt {}: granted".format(a), "B attempt {}: denied".format(a))
            for a in sorted(broker.PROWLS["yes"])
        ]
        text = self.text(broker.PROWLS["yes"])
        self.red(broker.judge_prowls, text, values(OPEN="yes"), *changes)


class Together(Judge):
    def test_another_text_or_a_file_that_stays_is_red(self):
        taken = "B viewer 1, request 1: taken back\nV let go of the file\n"
        taken += "B viewer 1, request 1: freed after 502 ms\n"
        text = START + LENT.format(1) + "V shows a file of 32 bytes\n"
        before = "".join("S " + r.split("] ", 1)[1] + "\n" for r in drawn(page_rows(TEXT), "a"))
        after = "".join("S " + r.split("] ", 1)[1] + "\n" for r in drawn(["Taken"], "b"))
        self.red(
            broker.judge_together,
            text + before + taken + after + "S done\n",
            values(TAKE_BACK="1", EXPECTED={"a": (0, TEXT), "b": (0, None)}),
            (before, before.replace("picture a", "picture c").replace("end a", "end c")),
            (after, before.replace("picture a", "picture b").replace("end a", "end b")),
            ("V let go of the file\n", ""),
            ("freed after 502 ms", "freed"),
            ("shows a file of 32", "shows a file of 31"),
            ("S done", "S gone"),
        )
        other = values(EXPECTED={"a": (0, TEXT[::-1])})
        self.assertTrue(broker.judge_together(log(text + before + "S done\n"), other))


class Pieces(unittest.TestCase):
    def test_the_checksum_is_the_one_in_the_test_program(self):
        # Known answers for FNV-1a with 64 bits.
        self.assertEqual(broker.checksum(b""), "0xcbf29ce484222325")
        self.assertEqual(broker.checksum(b"a"), "0xaf63dc4c8601ec8c")
        self.assertEqual(broker.checksum(b"foobar"), "0x85944171f73967e8")

    def test_the_memory_is_whole_pages(self):
        for size, memory in ((1, 4096), (4088, 4096), (4089, 8192), (1048576, 1052672)):
            self.assertIn(" memory {} ".format(memory), broker.got(b"x" * size))


if __name__ == "__main__":
    unittest.main()
