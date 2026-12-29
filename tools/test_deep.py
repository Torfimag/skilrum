"""Tests of the judges for the deep checks. They must turn red when needed."""

import unittest

import deep


def outcomes(*summaries, baseline="Success"):
    rows = [{"scenario": "Baseline", "summary": baseline}]
    rows += [{"scenario": {"Mutant": {"name": "x"}}, "summary": s} for s in summaries]
    return {"outcomes": rows}


class Mutants(unittest.TestCase):
    caught = ["CaughtMutant"] * 60

    def test_all_caught_is_green(self):
        self.assertEqual(deep.judge_mutants(outcomes(*self.caught, "Unviable"))[0], [])

    def test_one_missed_is_red(self):
        self.assertTrue(deep.judge_mutants(outcomes(*self.caught, "MissedMutant"))[0])

    def test_nothing_tried_is_red(self):
        self.assertTrue(deep.judge_mutants(outcomes())[0])
        self.assertTrue(deep.judge_mutants(outcomes(*["Unviable"] * 60))[0])

    def test_tests_that_fail_from_the_start_are_red(self):
        self.assertTrue(deep.judge_mutants(outcomes(*self.caught, baseline="Failure"))[0])


class Fuzzing(unittest.TestCase):
    line = "stat::number_of_executed_units: 5000\n"

    def test_enough_runs_is_green(self):
        self.assertEqual(deep.judge_fuzzing(self.line, 5000), [])

    def test_too_few_or_no_runs_is_red(self):
        self.assertTrue(deep.judge_fuzzing(self.line, 5001))
        self.assertTrue(deep.judge_fuzzing("", 1))


if __name__ == "__main__":
    unittest.main()
