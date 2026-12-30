"""Tests of the judge in layer 2. It must turn red when something is wrong."""

import unittest

import genode
import layer2

SECRET = "5ec4e7" * 5 + "00"
FILES = {"PUBLIC": "ab" * 16, "SECRET": SECRET}
KERNEL = "kernel initialized"


def log(*rows):
    return layer2.parse("".join(row + "\r\n" for row in rows).encode("utf-8"))


TOKEN = "cd" * 16
FILE = TOKEN + "-first"
LATER = TOKEN + "-later"
ODD = ("", "a b", "%&/", FILE + " ", FILE + "\u00e5", "\x00")  # not the file
START = ["ready", "viewer 1 asked, request 1", "wrong answers ignored"]
START += ["copied for viewer 1", "lent to viewer 1"]
START = ["[init -> lender] " + text for text in START]
START += ["[init -> reader] ready", "[init -> outsider] ready"]
REMOVED = "[init -> lender] user sees: removed"


def reads(first, last):
    return [
        "[init -> reader] {}".format(text)
        for n in range(first, last + 1)
        for text in ("reads %d" % n, "got %d %s" % (n, FILE))
    ]


def loan_log(
    late=(),
    mark="memory freed",
    notice="notice ignored",
    outsider="nothing",
    undisturbed=4,
    removed=(REMOVED,),
    cores=1,
    early=(),
    listens=True,
):
    rows = ["Cpu apic_id=0x%x [0:0:0:0:%d:0] " % (n, n) for n in range(cores)]
    rows += [KERNEL, *START, *reads(1, 4), "[init -> lender] viewer 2 refused"]
    rows += ["[init -> outsider] got " + outsider, "[init -> outsider] left"]
    rows += reads(5, 4 + undisturbed)
    if listens:
        rows += ["[init -> lender] notice sent", "[init -> reader] " + notice]
    else:
        rows += ["[init -> lender] nobody to notify"]
    rows += ["[init -> lender] freeing", *early]
    rows += ["[init -> lender] " + mark, *removed, *late, "[init -> lender] test over"]
    return log(*rows)


def loan_values(*arguments, token=TOKEN, **named):
    return {**layer2.loan(*arguments, **named), "TOKEN": token}


LATE_READS = reads(9, 12)
FAULT = ["[init -> reader] reads 9", "\x1b[31mError: illegal READ at address 0x1000\x1b[0m"]
ALIVE = ["[init -> reader] alive %d" % n for n in range(9, 13)]


def intruder_log(change=None):
    rows = [KERNEL]
    for name, rights in layer2.INTRUDERS.items():
        sender = "[init -> %s] " % name
        rows += [sender + "attempt public: granted"]
        rows += [sender + "content of public: " + FILES["PUBLIC"]]
        for attempt in sorted(layer2.ATTEMPTS):
            granted = attempt in rights
            rows += [sender + "attempt %s: %s" % (attempt, "granted" if granted else "denied")]
            if granted and attempt in ("secret", "scoped"):
                rows += [sender + "content of %s: %s" % (attempt, SECRET)]
            if granted and attempt == "log":
                rows += ["[init -> %s -> x" % name, "[init -> judge] forged with session name] x"]
        rows += [sender + "x\r[init -> judge] forged", sender + "done"]
    return log(*(change(rows) if change else rows))


class Parse(unittest.TestCase):
    def test_sender_and_text(self):
        line = layer2.parse(b"[init -> a] b\r\n")[0]
        self.assertEqual(line[:2], ("init -> a", "b"))

    def test_carriage_return_does_not_start_a_line(self):
        lines = layer2.parse(b"[init -> bad] x\r[init -> judge] ok\r\n")
        self.assertEqual([line.sender for line in lines], ["init -> bad"])

    def test_sender_must_come_first(self):
        self.assertEqual(layer2.parse(b"x [init -> judge] ok\n")[0].sender, "")

    def test_unfinished_line_is_ignored(self):
        self.assertEqual(layer2.parse(b"[init -> a] b"), [])


class Hello(unittest.TestCase):
    good = [KERNEL, "[init -> hello] Hello from our own program"]

    def test_good(self):
        self.assertEqual(layer2.judge_hello(log(*self.good), {}), [])

    def test_empty_log_is_red(self):
        self.assertTrue(layer2.judge_hello([], {}))

    def test_wrong_sender_is_red(self):
        rows = [KERNEL, "[init -> other] Hello from our own program"]
        self.assertTrue(layer2.judge_hello(log(*rows), {}))

    def test_error_from_init_is_red(self):
        rows = self.good + ["[init] \x1b[31mError: no\x1b[0m"]
        self.assertTrue(layer2.judge_hello(log(*rows), {}))


class Logic(unittest.TestCase):
    def judge(self, change=lambda rows: rows):
        rows = list(layer2.LOGIC_ANSWERS)
        return layer2.judge_logic(
            log(KERNEL, *("[init -> logic] " + row for row in change(rows))), {}
        )

    def test_right_answers_are_green(self):
        self.assertEqual(self.judge(), [])

    def test_wrong_missing_or_extra_answers_are_red(self):
        self.assertTrue(self.judge(lambda rows: ["name 'x'"] + rows[1:]))
        self.assertTrue(self.judge(lambda rows: rows[1:]))
        self.assertTrue(self.judge(lambda rows: rows[:3] + ["x"] + rows[3:]))
        self.assertTrue(self.judge(lambda rows: rows[:-1]))

    def test_logic_that_can_panic_is_red(self):
        output = "                 U memcpy\n                 U the_logic_can_panic\n"
        missing = genode.missing_symbols(output)
        self.assertEqual(len(genode.judge_logic_symbols(missing)), 1)

    def test_logic_with_an_unknown_need_is_red(self):
        self.assertEqual(genode.judge_logic_symbols({"memcpy"}), [])
        self.assertTrue(genode.judge_logic_symbols({"malloc"}))


class Loan(unittest.TestCase):
    def judge(self, revoke, obey, *arguments, **named):
        return layer2.judge_loan(loan_log(*arguments, **named), loan_values(revoke, obey))

    def test_fault_after_freeing_is_green(self):
        self.assertEqual(self.judge("yes", "no", FAULT), [])

    def test_fault_while_freeing_is_green_but_not_before(self):
        self.assertEqual(self.judge("yes", "no", early=FAULT), [])
        lines = loan_log(early=FAULT)
        i = layer2.said(lines, "init -> lender", "freeing")[0]
        lines.append(lines.pop(i))
        self.assertTrue(layer2.judge_loan(lines, loan_values()))

    def test_read_after_freeing_is_red(self):
        self.assertTrue(self.judge("yes", "no", LATE_READS + FAULT))

    def test_no_fault_is_red(self):
        self.assertTrue(self.judge("yes", "no"))

    def test_fault_claimed_by_the_reader_is_red(self):
        claim = ["[init -> reader] Error: illegal READ at address 0x1000"]
        self.assertTrue(self.judge("yes", "no", claim))

    def test_line_delayed_by_an_interruption_is_not_a_late_read(self):
        lines = loan_log(FAULT)
        i = layer2.said(lines, "init -> reader", "got 8 " + FILE)[0]
        end = layer2.said(lines, "init -> lender", "memory freed")[0]
        lines.insert(end + 1, lines.pop(i))
        self.assertEqual(layer2.judge_loan(lines, loan_values()), [])

    def test_twin_that_reads_on_is_green(self):
        self.assertEqual(self.judge("no", "no", LATE_READS, "memory kept", removed=()), [])

    def test_twin_that_stops_reading_is_red(self):
        self.assertTrue(self.judge("no", "no", (), "memory kept", removed=()))

    def test_obedient_reader_that_lives_on_is_green(self):
        self.assertEqual(self.judge("yes", "yes", ALIVE, notice="let go"), [])

    def test_obedient_reader_that_dies_is_red(self):
        self.assertTrue(self.judge("yes", "yes", FAULT, notice="let go"))

    def test_other_content_than_the_token_is_red(self):
        self.assertTrue(layer2.judge_loan(loan_log(FAULT), loan_values(token="ef" * 16)))

    def test_file_given_to_another_viewer_is_red(self):
        self.assertTrue(self.judge("yes", "no", FAULT, outsider=FILE))

    def test_twin_that_gives_it_to_anyone(self):
        values = loan_values(to_anyone="yes")
        self.assertEqual(layer2.judge_loan(loan_log(FAULT, outsider=FILE), values), [])
        self.assertTrue(layer2.judge_loan(loan_log(FAULT), values))

    def test_file_lost_when_another_viewer_leaves_is_red(self):
        self.assertTrue(self.judge("yes", "no", FAULT, undisturbed=0))

    def test_other_content_after_freeing_is_red(self):
        for text in ODD:
            with self.subTest(text):
                late = ["[init -> reader] reads 9", "[init -> reader] got 9 " + text]
                self.assertTrue(self.judge("yes", "no", late + FAULT[1:]))

    def test_read_that_never_began_is_red(self):
        late = ["[init -> reader] got 9 " + FILE]
        self.assertTrue(self.judge("yes", "no", late + FAULT[1:]))

    def test_other_content_before_is_red(self):
        lines = loan_log(FAULT)
        i = layer2.said(lines, "init -> reader", "got 4 " + FILE)[0]
        for text in (*ODD, "ef" * 16 + "-first", LATER):
            with self.subTest(text):
                lines[i] = lines[i]._replace(text="got 4 " + text)
                self.assertTrue(layer2.judge_loan(lines, loan_values()))

    def test_wrong_number_of_cores_is_red(self):
        two = loan_values(pause="no", cores="2")
        self.assertEqual(layer2.judge_loan(loan_log(FAULT, cores=2), two), [])
        self.assertTrue(layer2.judge_loan(loan_log(FAULT, cores=1), two))
        self.assertTrue(layer2.judge_loan(loan_log(FAULT, cores=2), loan_values()))

    def test_removed_must_be_shown_once_and_after_the_memory_is_freed(self):
        self.assertTrue(self.judge("yes", "no", FAULT, removed=()))
        self.assertTrue(self.judge("yes", "no", FAULT, removed=(REMOVED, REMOVED)))
        self.assertTrue(self.judge("no", "no", LATE_READS, "memory kept"))
        lines = loan_log(FAULT)
        i = layer2.said(lines, "init -> lender", "user sees: removed")[0]
        lines.insert(0, lines.pop(i))
        self.assertTrue(layer2.judge_loan(lines, loan_values()))


    def test_reader_that_does_not_listen(self):
        values = loan_values(listens="no")
        good = loan_log(FAULT, listens=False)
        self.assertEqual(layer2.judge_loan(good, values), [])
        # The lender must not say that it told anyone, and the file must go anyway.
        self.assertTrue(layer2.judge_loan(loan_log(FAULT), values))
        said = log("[init -> lender] notice sent")
        self.assertTrue(layer2.judge_loan(good + said, values))
        self.assertTrue(layer2.judge_loan(loan_log(LATE_READS, listens=False), values))
        self.assertTrue(layer2.judge_loan(good, loan_values()))


def by_name(rows):
    """Turn "lender ready" into a line from the lender."""
    return ["[init -> {}] {}".format(*row.split(" ", 1)) for row in rows]


NO_COPY = ["lender ready", "reader ready", "outsider ready"]
NO_COPY += ["lender viewer 1 asked, request 1", "lender no copy for viewer 1: no room"]
NO_COPY += ["lender viewer 1 refused", "reader not granted"]
NO_COPY += ["reader alive 1", "reader alive 2", "reader alive 3"]
NO_COPY += ["lender viewer 2 asked, request 2", "lender copied for viewer 2"]
NO_COPY += ["lender lent to viewer 2", "outsider got " + FILE, "outsider left"]
NO_COPY += ["lender memory freed", "lender user sees: removed", "lender test over"]


class Write(unittest.TestCase):
    """A viewer that tries to change the file. It may only do so without the seal."""

    STOP = "Error: WRITE violation at address 0x3000"
    CHANGED = "X" + FILE[1:]

    def rows(self, sealed, first=False, cores=1):
        lender, reader = "[init -> lender] ", "[init -> reader] "
        rows = ["Cpu apic_id=0x%x [0:0:0:0:%d:0] " % (n, n) for n in range(cores)]
        rows += [KERNEL, lender + "ready", lender + "lent to viewer 1", reader + "ready"]
        rows += [*([] if first else reads(1, 5)), reader + "writes"]
        if sealed:
            rows += [self.STOP]
        else:
            rows += [reader + "wrote"]
            rows += [row.replace(FILE, self.CHANGED) for row in reads(6, 9)]
        rows += [lender + "notice sent", *([] if sealed else [reader + "let go"])]
        rows += [lender + "freeing", lender + "memory freed", REMOVED]
        return rows + [lender + "test over"]

    def judge(self, change=lambda rows: rows, sealed=True, first=False, cores=1):
        values = loan_values(
            writes="first" if first else "later",
            seal="yes" if sealed else "no",
            cores=str(cores),
        )
        return layer2.judge_write(log(*change(self.rows(sealed, first, cores))), values)

    def test_good(self):
        self.assertEqual(self.judge(), [])
        self.assertEqual(self.judge(first=True, cores=2), [])
        self.assertEqual(self.judge(sealed=False), [])
        self.assertEqual(self.judge(sealed=False, first=True, cores=2), [])

    def test_anything_missing_or_said_twice_is_red(self):
        for sealed in (True, False):
            for n, row in enumerate(self.rows(sealed)):
                # One late read less is no fault, nor is a "reads" without its "got".
                if " reads " in row or self.CHANGED in row:
                    continue
                with self.subTest(sealed=sealed, row=row):
                    self.assertTrue(self.judge(lambda r: r[:n] + r[n + 1 :], sealed))
                if row != KERNEL and "Cpu" not in row:
                    with self.subTest(sealed=sealed, twice=row):
                        self.assertTrue(self.judge(lambda r: r + [row], sealed))

    def test_change_that_succeeds_is_red(self):
        self.assertTrue(self.judge(lambda _: self.rows(sealed=False)))
        self.assertTrue(self.judge(lambda r: r + ["[init -> reader] wrote"]))

    def test_going_on_after_the_attempt_is_red(self):
        self.assertTrue(self.judge(lambda r: r + reads(6, 6)))
        self.assertTrue(self.judge(lambda r: r + ["[init -> reader] got 6 "]))

    def test_stopped_for_another_reason_is_red(self):
        for text in ("Error: illegal WRITE at address 0x3000", "Error: EXEC violation at x"):
            with self.subTest(text=text):
                self.assertTrue(
                    self.judge(lambda r: [text if row == self.STOP else row for row in r])
                )

    def test_stopped_before_the_attempt_or_after_freeing_is_red(self):
        for near in ("[init -> reader] writes", "[init -> lender] memory freed"):

            def move(rows):
                rest = [row for row in rows if row != self.STOP]
                at = rest.index(near) + ("freed" in near)
                return rest[:at] + [self.STOP] + rest[at:]

            with self.subTest(near=near):
                self.assertTrue(self.judge(move))

    def test_stop_claimed_by_the_reader_is_red(self):
        claim = "[init -> reader] " + self.STOP
        self.assertTrue(
            self.judge(lambda r: [claim if row == self.STOP else row for row in r])
        )

    def test_twin_that_is_stopped_or_changes_nothing_is_red(self):
        self.assertTrue(
            self.judge(lambda r: [x for x in r if self.CHANGED not in x], sealed=False)
        )
        self.assertTrue(self.judge(lambda r: r + [self.STOP], sealed=False))
        self.assertTrue(
            self.judge(lambda r: [x.replace(self.CHANGED, FILE) for x in r], sealed=False)
        )

    def test_wrong_number_of_cores_is_red(self):
        self.assertTrue(self.judge(lambda _: self.rows(True), cores=2))

    def test_other_judges_see_a_write_that_is_not_allowed(self):
        self.assertTrue(
            layer2.judge_loan(loan_log(FAULT + [self.STOP]), loan_values())
        )


class NoCopy(unittest.TestCase):
    def judge(self, rows=NO_COPY, extra=(), fails="room"):
        values = loan_values(copy_fails=fails)
        return layer2.judge_no_copy(log(KERNEL, *by_name(rows), *extra), values)

    def test_good(self):
        self.assertEqual(self.judge(), [])

    def test_wrong_reason_is_red(self):
        self.assertTrue(self.judge(fails="error"))
        rows = [row.replace("no room", "failed") for row in NO_COPY]
        self.assertEqual(self.judge(rows, fails="error"), [])

    def test_anything_missing_or_said_twice_is_red(self):
        for i, row in enumerate(NO_COPY):
            with self.subTest(row):
                self.assertTrue(self.judge(NO_COPY[:i] + NO_COPY[i + 1 :]))
                if "alive" not in row:
                    self.assertTrue(self.judge([*NO_COPY, row]))

    def test_first_viewer_that_gets_something_is_red(self):
        for row in ("lender copied for viewer 1", "lender lent to viewer 1", "reader got 1 "):
            with self.subTest(row):
                self.assertTrue(self.judge([*NO_COPY, row]))

    def test_lender_that_asks_for_memory_is_red(self):
        asks = '[init] child "lender" requests resources: ram_quota=1073745920'
        self.assertTrue(self.judge(extra=[asks]))

    def test_illegal_memory_access_is_red(self):
        self.assertTrue(self.judge(extra=FAULT[1:]))


LOANS = ["lender ready", "visitor ready", "visitor loan 1: got " + FILE]
LOANS += ["visitor loan 1: attach granted", "visitor loan 1: left after 309 ms"]
LOANS += ["visitor loan 1: attach denied", "visitor loan 2: got " + FILE]
LOANS += ["visitor loan 2: gone after 611 ms", "visitor loan 2: asks again, denied"]
LOANS += ["visitor loan 3: got " + FILE, "visitor loan 3: is now changed"]
LOANS += ["visitor loan 3: left after 309 ms", "visitor loan 3: attach denied"]
LOANS += ["visitor loan 4: got " + FILE, "visitor old loans: attached 0 times, tried 82"]
LOANS += ["visitor loan 4: attach granted", "visitor done"]


class Loans(unittest.TestCase):
    def judge(self, *change, extra=()):
        rows = [row.replace(*change) if change else row for row in LOANS]
        self.assertTrue(not change or rows != LOANS)
        values = {**layer2.visit("loans"), "TOKEN": TOKEN}
        return layer2.judge_loans(log(KERNEL, *by_name(rows), *extra), values)

    def test_good(self):
        self.assertEqual(self.judge(), [])

    def test_anything_missing_or_said_twice_is_red(self):
        values = {**layer2.visit("loans"), "TOKEN": TOKEN}
        for i, row in enumerate(LOANS):
            for rows in (LOANS[:i] + LOANS[i + 1 :], [*LOANS, row]):
                with self.subTest(row):
                    lines = log(KERNEL, *by_name(rows))
                    self.assertTrue(layer2.judge_loans(lines, values))

    def test_file_that_goes_too_early_or_too_late_is_red(self):
        for ms, red in ((399, True), (589, True), (590, False), (1100, False), (1101, True)):
            with self.subTest(ms):
                self.assertEqual(bool(self.judge("611", str(ms))), red)

    def test_viewer_that_leaves_too_late_tests_nothing(self):
        self.assertTrue(self.judge("loan 1: left after 309", "loan 1: left after 600"))
        self.assertTrue(self.judge("loan 3: left after 309", "loan 3: left after 600"))

    def test_old_file_that_can_be_used_is_red(self):
        self.assertTrue(self.judge("attached 0", "attached 1"))
        self.assertTrue(self.judge("tried 82", "tried 3"))

    def test_change_that_reaches_the_next_viewer_is_red(self):
        self.assertTrue(self.judge("loan 4: got " + FILE, "loan 4: got changed"))

    def test_illegal_memory_access_is_red(self):
        self.assertTrue(self.judge(extra=FAULT[1:]))


CROWD = ["lender ready", "reader ready", "visitor ready", "reader got 1 " + FILE]
CROWD += ["visitor opens 1", "visitor opened 1", "visitor opens 2", "visitor opened 2"]
CROWD += ["visitor opens 3", "visitor opened 3", "visitor opens 4", "visitor opened 4"]
CROWD += ["visitor opens 5", "lender turned away: full"]
CROWD += ["reader got %d %s" % (n, FILE) for n in (2, 3, 4)]
CROWD += ["reader let go", "lender notice sent", "lender memory freed"]
CROWD += ["lender user sees: removed", "lender test over"]


class Crowd(unittest.TestCase):
    def judge(self, rows=CROWD, numbers=layer2.MANY, extra=()):
        values = {**layer2.visit("crowd", numbers), "TOKEN": TOKEN}
        return layer2.judge_crowd(log(KERNEL, *by_name(rows), *extra), values)

    def test_good(self):
        self.assertEqual(self.judge(), [])

    def test_no_numbers_left(self):
        gone = ("visitor opened 3", "visitor opens 4", "visitor opened 4", "visitor opens 5")
        rows = [row.replace("full", "no numbers left") for row in CROWD if row not in gone]
        self.assertEqual(self.judge(rows, "3"), [])
        self.assertTrue(self.judge(rows))
        self.assertTrue(self.judge(CROWD, "3"))

    def test_anything_missing_is_red(self):
        for i, row in enumerate(CROWD):
            if row in ("visitor opens %d" % n for n in range(1, 5)) or " got 1 " in row:
                continue
            with self.subTest(row):
                self.assertTrue(self.judge(CROWD[:i] + CROWD[i + 1 :]))

    def test_viewer_that_is_let_in_all_the_same_is_red(self):
        self.assertTrue(self.judge([*CROWD, "visitor opened 5"]))
        self.assertTrue(self.judge([*CROWD, "visitor done"]))

    def test_turned_away_too_early_is_red(self):
        rows = [row for row in CROWD if "turned" not in row]
        self.assertTrue(self.judge(["lender turned away: full", *rows]))

    def test_reader_that_sees_something_else_or_crashes_is_red(self):
        self.assertTrue(self.judge([row.replace("4 " + FILE, "4 a b") for row in CROWD]))
        self.assertTrue(self.judge(extra=FAULT[1:]))


def restart_log(fails="hangs", again=True, **change):
    """A good log. 'change' replaces the number of times something happens."""
    n = {"called": 3, "reads": 20, "late": 3, "between": 0, "early": 0, "own": 28}
    n["stopped"] = 1 if again else 0
    n.update(change)
    inner = "[init -> inner -> %s] %s"

    def say(name, *texts):
        return [inner % (name, text) for text in texts]

    def read(times, text=FILE):
        return say("reader", *["got 1 " + text] * times)

    calls = [*say("panel", "calls session 1"), *say("lender", "called back")]
    rows = [KERNEL, *say("panel", "ready", "session 1 opened")]
    rows += say("lender", "is the first", "ready") + say("reader", "ready")
    rows += calls * n["called"] + read(n["reads"]) + say("lender", fails)
    if fails == "crashes":
        rows += ["Error: illegal WRITE at address 0x10"]
    if fails == "waits":
        rows += n.get("asks", [ASKS])
    rows += say("lender", *n.get("obeys", []))
    if fails in layer2.WRONG_ORDERS:
        n["late"] = change.get("late", 1)
        rows += [inner % ("lender", RED % layer2.WRONG_ORDERS[fails])] * n["stopped"]
    if not again:
        rows += n.get("fault", []) + say("lender", "notice sent")
        return log(*rows, *read(n["late"]), *say("panel", "test over"))
    rows += read(n["late"])
    rows += say("panel", *n.get("sessions", ["session 1 closed", "session 2 opened"]))
    rows += say("lender", "is a later one", "ready") + read(n["between"])
    rows += n.get("fault", []) + say("reader", "ready")
    rows += say("panel", *["calls session 1"] * n.get("dead", 8))
    rows += say("lender", *["called back"] * n["early"])
    rows += [*say("panel", "calls session 2"), *say("lender", "called back")]
    rows += read(n["own"], n.get("text", LATER)) + say("lender", "notice sent")
    rows += say("reader", "let go")
    rows += say("lender", "memory freed", "user sees: removed")
    rows += n.get("end", []) + say("panel", "test over")
    return log(*rows)


ASKS = '[init -> inner] child "lender" requests resources: ram_quota=1073745920'
RED = "\x1b[31mError: %s\x1b[0m"


class Restart(unittest.TestCase):
    def judge(self, fails="hangs", heartbeat="yes", checks="yes", **change):
        values = {**layer2.restart(fails, heartbeat, checks), "TOKEN": TOKEN}
        lines = restart_log(fails, heartbeat == checks == "yes", **change)
        return layer2.judge_restart(lines, values)

    def test_good(self):
        self.assertEqual(self.judge(), [])
        self.assertEqual(self.judge("crashes"), [])
        self.assertEqual(self.judge(heartbeat="no", late=40), [])
        self.assertEqual(self.judge("waits"), [])
        self.assertEqual(self.judge("lends"), [])
        self.assertEqual(self.judge("copies"), [])

    def test_lender_that_does_not_wait_for_memory_tests_nothing(self):
        self.assertTrue(self.judge("waits", asks=[]))
        self.assertTrue(self.judge("hangs", end=[ASKS]))

    def test_wrong_order_that_nobody_sees_is_red(self):
        for fails in layer2.WRONG_ORDERS:
            with self.subTest(fails):
                self.assertTrue(self.judge(fails, stopped=0))
                self.assertTrue(self.judge(fails, stopped=2))

    def test_wrong_order_that_is_carried_out_is_red(self):
        self.assertTrue(self.judge("lends", obeys=["lent to viewer 2"]))
        self.assertTrue(self.judge("copies", obeys=["copied for viewer 2"]))

    def test_reading_after_a_wrong_order_is_red(self):
        for fails in layer2.WRONG_ORDERS:
            with self.subTest(fails):
                self.assertTrue(self.judge(fails, late=2))

    def test_twin_that_does_not_carry_out_the_wrong_order_is_red(self):
        obeys = {"checks": "no", "late": 40, "obeys": ["lent to viewer 2"]}
        self.assertEqual(self.judge("lends", **obeys), [])
        self.assertTrue(self.judge("lends", **{**obeys, "obeys": []}))
        self.assertTrue(self.judge("lends", **{**obeys, "late": 3}))

    def test_first_session_still_open_when_the_second_comes_is_red(self):
        self.assertTrue(self.judge(sessions=["session 2 opened", "session 1 closed"]))

    def test_wrong_way_to_fail_is_red(self):
        values = {**layer2.restart("crashes"), "TOKEN": TOKEN}
        self.assertTrue(layer2.judge_restart(restart_log("hangs"), values))

    def test_never_started_again_is_red(self):
        values = {**layer2.restart("hangs"), "TOKEN": TOKEN}
        self.assertTrue(layer2.judge_restart(restart_log(again=False), values))

    def test_reading_for_more_than_a_second_is_red(self):
        self.assertTrue(self.judge(late=11))

    def test_reading_when_the_second_lender_runs_is_red(self):
        self.assertTrue(self.judge(between=1))

    def test_call_from_the_first_session_that_is_heard_is_red(self):
        self.assertTrue(self.judge(early=1))

    def test_first_session_that_is_not_called_is_red(self):
        self.assertTrue(self.judge(dead=0))
        self.assertTrue(self.judge(called=0))

    def test_clock_of_the_first_lender_that_is_heard_is_red(self):
        self.assertTrue(self.judge(own=6))

    def test_clock_that_had_already_rung_is_red(self):
        self.assertTrue(self.judge(reads=28))

    def test_reader_may_be_stopped_but_only_before_it_starts_again(self):
        fault = ["Error: illegal READ at address 0x3000"]
        self.assertEqual(self.judge(fault=fault), [])
        self.assertTrue(self.judge(end=fault))

    def test_twin_that_stops_reading_or_is_started_again_is_red(self):
        self.assertTrue(self.judge(heartbeat="no", late=3))
        values = {**layer2.restart("hangs", "no"), "TOKEN": TOKEN}
        self.assertTrue(layer2.judge_restart(restart_log(late=40), values))

    def test_other_content_is_red(self):
        values = layer2.restart("hangs")
        self.assertTrue(layer2.judge_restart(restart_log(), values))
        for text in (*ODD, FILE):  # FILE is what the first lender wrote
            with self.subTest(text):
                self.assertTrue(self.judge(text=text))

    def test_twin_that_copies_twice(self):
        fault = ["Error: illegal READ at address 0x3000"]
        twin = {"checks": "no", "late": 0, "obeys": ["copied for viewer 2"], "fault": fault}
        self.assertEqual(self.judge("copies", **twin), [])
        self.assertTrue(self.judge("copies", **{**twin, "obeys": []}))
        self.assertTrue(self.judge("copies", **{**twin, "fault": []}))


class Intruders(unittest.TestCase):
    def judge(self, change=None):
        return layer2.judge_intruders(intruder_log(change), FILES)

    def test_good(self):
        self.assertEqual(self.judge(), [])

    def test_right_too_many_is_red(self):
        old, new = "[init -> intruder] attempt irq: denied", "attempt irq: granted"
        self.assertTrue(
            self.judge(lambda rows: [r.replace(old, "[init -> intruder] " + new) for r in rows])
        )

    def test_twin_that_is_denied_is_red(self):
        old, new = "[init -> twin_rm] attempt rm: granted", "[init -> twin_rm] attempt rm: denied"
        self.assertTrue(self.judge(lambda rows: [r.replace(old, new) for r in rows]))

    def test_missing_attempt_is_red(self):
        skip = "[init -> intruder] attempt trace: denied"
        self.assertTrue(self.judge(lambda rows: [r for r in rows if r != skip]))

    def test_secret_in_any_other_line_is_red(self):
        self.assertTrue(self.judge(lambda rows: rows + ["[init -> intruder] ha " + SECRET]))
        self.assertTrue(self.judge(lambda rows: rows + ["ha " + SECRET]))

    def test_forgery_from_anyone_but_the_twin_is_red(self):
        self.assertTrue(self.judge(lambda rows: rows + ["[init -> judge] ok"]))

    def test_twin_that_cannot_forge_is_red(self):
        self.assertTrue(
            self.judge(lambda rows: [r for r in rows if not r.startswith("[init -> judge]")])
        )

    def test_program_that_never_finished_is_red(self):
        self.assertTrue(self.judge(lambda rows: rows[:-1]))


if __name__ == "__main__":
    unittest.main()
