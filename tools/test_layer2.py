"""Tests of the judge in layer 2. It must turn red when something is wrong."""

import unittest

import genode
import layer2

SECRET = "5ec4e7" * 5 + "00"
FILES = {"PUBLIC": "ab" * 16, "SECRET": SECRET}
KERNEL = "kernel initialized"


def log(*rows):
    return layer2.parse("".join(row + "\r\n" for row in rows).encode("utf-8"))


START = ["[init -> lender] " + text for text in ("ready", "asked, request 1")]
START += ["[init -> lender] wrong answer ignored", "[init -> lender] lent"]
START += ["[init -> reader] ready"]


def loan_log(late=(), mark="memory freed", end=(), notice="notice ignored"):
    token = "cd" * 16
    rows = [KERNEL, *START]
    for n in range(1, 5):
        rows += ["[init -> reader] reads %d" % n, "[init -> reader] got %d %s" % (n, token)]
    rows += ["[init -> lender] notice sent", "[init -> reader] " + notice]
    rows += ["[init -> lender] " + mark, *late, "[init -> lender] test over", *end]
    return log(*rows)


LATE_READS = [
    row
    for n in range(5, 9)
    for row in ("[init -> reader] reads %d" % n, "[init -> reader] got %d %s" % (n, "cd" * 16))
]
FAULT = ["[init -> reader] reads 5", "\x1b[31mError: illegal READ at address 0x1000\x1b[0m"]
ALIVE = ["[init -> reader] alive %d" % n for n in range(5, 9)]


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
        rows = ["name '%s'" % name for name in layer2.SHOWN_NAMES]
        rows += ["event %d action %d request %d" % step for step in layer2.LOAN_STEPS]
        rows += ["damaged, action 6", "done"]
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
        values = {"LOAN_REVOKE": revoke, "READER_OBEY": obey, "TOKEN": "cd" * 16}
        return layer2.judge_loan(loan_log(*arguments, **named), values)

    def test_fault_after_freeing_is_green(self):
        self.assertEqual(self.judge("yes", "no", FAULT), [])

    def test_read_after_freeing_is_red(self):
        self.assertTrue(self.judge("yes", "no", LATE_READS + FAULT))

    def test_no_fault_is_red(self):
        self.assertTrue(self.judge("yes", "no"))

    def test_fault_claimed_by_the_reader_is_red(self):
        claim = ["[init -> reader] Error: illegal READ at address 0x1000"]
        self.assertTrue(self.judge("yes", "no", claim))

    def test_line_delayed_by_an_interruption_is_not_a_late_read(self):
        lines = loan_log(FAULT)
        i = layer2.said(lines, "init -> reader", "got 4 " + "cd" * 16)[0]
        end = layer2.said(lines, "init -> lender", "memory freed")[0]
        lines.insert(end + 1, lines.pop(i))
        values = {"LOAN_REVOKE": "yes", "READER_OBEY": "no", "TOKEN": "cd" * 16}
        self.assertEqual(layer2.judge_loan(lines, values), [])

    def test_twin_that_reads_on_is_green(self):
        self.assertEqual(self.judge("no", "no", LATE_READS, "memory kept"), [])

    def test_twin_that_stops_reading_is_red(self):
        self.assertTrue(self.judge("no", "no", (), "memory kept"))

    def test_obedient_reader_that_lives_on_is_green(self):
        self.assertEqual(self.judge("yes", "yes", ALIVE, notice="let go"), [])

    def test_obedient_reader_that_dies_is_red(self):
        self.assertTrue(self.judge("yes", "yes", FAULT, notice="let go"))

    def test_other_content_than_the_token_is_red(self):
        values = {"LOAN_REVOKE": "yes", "READER_OBEY": "no", "TOKEN": "ef" * 16}
        self.assertTrue(layer2.judge_loan(loan_log(FAULT), values))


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
