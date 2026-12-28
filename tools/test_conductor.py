"""Tests of the conductor itself. It must turn red when something is wrong."""

import unittest

import conductor

RULES = """
Antal regler: 2

| Nr | Regel | Så testas den | Från |
|---|---|---|---|
| R1 | Text | Test med `\\|` i | P2 |
| **R2** | Text | Test | P2–P3 |
"""


class ReadRules(unittest.TestCase):
    def test_reads_number_and_last_milestone(self):
        self.assertEqual(conductor.read_rules(RULES), {1: "P2", 2: "P3"})

    def test_empty_file_is_an_error(self):
        with self.assertRaises(ValueError):
            conductor.read_rules("")

    def test_gap_in_the_numbers_is_an_error(self):
        with self.assertRaises(ValueError):
            conductor.read_rules(RULES.replace("**R2**", "R3"))

    def test_same_rule_twice_is_an_error(self):
        with self.assertRaises(ValueError):
            conductor.read_rules(RULES.replace("**R2**", "R1"))

    def test_last_rule_removed_is_an_error(self):
        without_last = RULES.replace("| **R2** | Text | Test | P2–P3 |\n", "")
        self.assertNotEqual(without_last, RULES)
        with self.assertRaises(ValueError):
            conductor.read_rules(without_last)


class JudgeCargoTest(unittest.TestCase):
    def test_passed(self):
        output = "test a::r1_x ... ok\ntest y - should panic ... ok"
        self.assertEqual(conductor.judge_cargo_test(output), ([], {"r1_x", "y"}))

    def test_empty_output_is_red(self):
        problems, _ = conductor.judge_cargo_test("")
        self.assertTrue(problems)

    def test_failed_is_red(self):
        problems, _ = conductor.judge_cargo_test("test a ... FAILED\ntest b ... ok")
        self.assertTrue(problems)

    def test_ignored_is_red(self):
        problems, _ = conductor.judge_cargo_test("test a ... ignored\ntest b ... ok")
        self.assertTrue(problems)


class JudgeRules(unittest.TestCase):
    rules = {1: "P2", 2: "P3"}

    def judge(self, milestone, tests, passed):
        return conductor.judge_rules(self.rules, milestone, tests, passed)

    def test_nothing_is_due_before_its_milestone(self):
        self.assertEqual(self.judge("P1", {}, set()), [])

    def test_rule_without_test_is_red_when_due(self):
        self.assertEqual(self.judge("P2", {}, set()), ["no test for R1"])

    def test_covered_rule_is_green(self):
        self.assertEqual(self.judge("P2", {"r1_a": 1}, {"r1_a"}), [])

    def test_rule_test_that_did_not_run_is_red(self):
        self.assertTrue(self.judge("P2", {"r1_a": 1}, set()))

    def test_unknown_rule_is_red(self):
        self.assertTrue(self.judge("F", {"r9_a": 9}, {"r9_a"}))

    def test_unknown_milestone_is_red(self):
        self.assertTrue(self.judge("P9", {}, set()))


class Running(unittest.TestCase):
    def test_missing_program_is_an_error(self):
        code, _ = conductor.run(["this-program-does-not-exist"])
        self.assertNotEqual(code, 0)

    def test_layer_that_is_not_built_is_red(self):
        for layer in conductor.NOT_BUILT:
            self.assertNotEqual(conductor.main([layer]), 0)


if __name__ == "__main__":
    unittest.main()
