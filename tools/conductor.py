"""Runs the checks for one layer and decides: green or red.

Principle: anything missing, skipped or impossible to read is red.
Only the standard library is used, and Python 3.9 is enough.
"""

import datetime
import json
import pathlib
import re
import subprocess

import deep
import genode
import layer2
import manual

ROOT = pathlib.Path(__file__).resolve().parent.parent
MILESTONES = ["F", "P0", "P1", "P2", "P3", "P4", "P5"]
TIME_LIMIT = 1800  # seconds per step

NOT_BUILT = {
    "3": "Layer 3 (real computer) is not built yet. It is planned for P4.4.",
}

# Steps that say how much they tried, also when they are green.
WITH_A_NUMBER = ("rule coverage", "manual", "mutations", "fuzzing", "tool chain")
WITH_A_NUMBER += ("planted errors", "small changes")

RULE_ROW = re.compile(r"^\|\s*\**R(\d+)\**\s*\|.*\|\s*(?:P\d–)?(P\d)\s*\|\s*$")
RULE_COUNT = re.compile(r"^Antal regler: (\d+)$", re.MULTILINE)
RULE_TEST = re.compile(r"\bfn\s+(r(\d+)_\w+)")
TEST_LINE = re.compile(r"^test (\S+)(?: - should panic)? \.\.\. (.+)$")


# --- Decisions. No side effects, so they can be tested. ----------------------


def read_rules(text):
    """Return {rule number: milestone when its test must exist}."""
    rules = {}
    for line in text.splitlines():
        match = RULE_ROW.match(line)
        if match:
            number = int(match.group(1))
            if number in rules:
                raise ValueError("rule R{} is listed twice".format(number))
            rules[number] = match.group(2)
    if not rules:
        raise ValueError("no rules found")
    missing = set(range(1, max(rules) + 1)) - set(rules)
    if missing:
        raise ValueError("cannot read rule " + rule_names(missing))
    # Without this, removing the last rule would go unnoticed.
    count = RULE_COUNT.search(text)
    if not count or int(count.group(1)) != len(rules):
        raise ValueError("the number of rules does not match 'Antal regler'")
    return rules


def rule_names(numbers):
    return ", ".join("R{}".format(n) for n in sorted(numbers))


def judge_cargo_test(output):
    """Return (problems, names of tests that passed)."""
    problems = []
    passed = set()
    for line in output.splitlines():
        match = TEST_LINE.match(line)
        if not match:
            continue
        name, result = match.groups()
        if result == "ok":
            passed.add(name.split("::")[-1])
        else:
            problems.append("{}: {}".format(name, result))
    if not passed and not problems:
        problems.append("no test ran")
    return problems, passed


def judge_rules(rules, milestone, tests_in_code, passed):
    """Return problems with rule coverage.

    tests_in_code: {test name: rule number}. milestone: the last finished one.
    """
    problems = []
    if milestone not in MILESTONES:
        return ["unknown milestone: {!r}".format(milestone)]
    for name, number in sorted(tests_in_code.items()):
        if number not in rules:
            problems.append("{} refers to a rule that does not exist".format(name))
        if name not in passed:
            problems.append("{} exists but did not run and pass".format(name))
    done = MILESTONES.index(milestone)
    due = {n for n, m in rules.items() if MILESTONES.index(m) <= done}
    uncovered = due - set(tests_in_code.values())
    if uncovered:
        problems.append("no test for " + rule_names(uncovered))
    return problems


# --- Running things ----------------------------------------------------------


def run(command):
    """Return (exit code, output). A missing program or a timeout is an error."""
    try:
        done = subprocess.run(
            command,
            cwd=str(ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=TIME_LIMIT,
        )
    except FileNotFoundError:
        return 127, "{} is not installed".format(command[0])
    except subprocess.TimeoutExpired:
        return 124, "stopped after {} seconds".format(TIME_LIMIT)
    return done.returncode, done.stdout.decode("utf-8", "replace")


def find_rule_tests():
    found = {}
    for path in sorted(ROOT.rglob("*.rs")):
        if "target" in path.relative_to(ROOT).parts:
            continue
        for name, number in RULE_TEST.findall(path.read_text(encoding="utf-8")):
            found[name] = int(number)
    return found


def first_line(command):
    code, output = run(command)
    lines = output.strip().splitlines()
    return lines[0] if code == 0 and lines else "unknown"


def layer_1(_):
    """Yield (step, problems, output, hashes)."""

    def simple(command):
        code, output = run(command)
        return ([] if code == 0 else ["exit code {}".format(code)]), output, {}

    yield ("conductor",) + simple(
        ["python3", "-m", "unittest", "discover", "-s", "tools", "-p", "test_*.py"]
    )
    yield ("format",) + simple(["cargo", "fmt", "--all", "--check"])
    yield ("warnings",) + simple(
        ["cargo", "clippy", "--workspace", "--all-targets", "--locked", "--"]
        + ["-D", "warnings"]
    )

    passed_everywhere = None
    for step, extra in (("tests, debug", []), ("tests, release", ["--release"])):
        code, output = run(["cargo", "test", "--workspace", "--locked"] + extra)
        problems, passed = judge_cargo_test(output)
        if code != 0:
            problems.append("exit code {}".format(code))
        if passed_everywhere is None:
            passed_everywhere = passed
        else:
            passed_everywhere &= passed
        yield step, problems, output, {}

    yield ("dependencies",) + simple(["cargo", "deny", "--locked", "check"])

    try:
        rules = read_rules((ROOT / "docs/regler.md").read_text(encoding="utf-8"))
        milestone = (ROOT / "docs/milstolpe").read_text(encoding="utf-8").strip()
        tests = find_rule_tests()
        problems = judge_rules(rules, milestone, tests, passed_everywhere)
        note = "{} of {} rules have a test of the logic. Last finished milestone: {}".format(
            len(set(tests.values()) & set(rules)), len(rules), milestone
        )
    except (OSError, ValueError) as error:
        problems, note = [str(error)], ""
    yield "rule coverage", problems, note, {}

    try:
        problems, names = manual.check()
        note = "a page for each of " + ", ".join(names)
    except (OSError, ValueError) as error:
        problems, note = [str(error)], ""
    yield "manual", problems, note, {}


def versions(layer):
    if layer == "deep":
        return dict(deep.versions(), python=first_line(["python3", "--version"]))
    if layer == "2":
        return dict(genode.versions(), python=first_line(["python3", "--version"]))
    return {
        "rustc": first_line(["rustc", "--version"]),
        "cargo-deny": first_line(["cargo", "deny", "--version"]),
        "python": first_line(["python3", "--version"]),
    }


LAYERS = {"1": layer_1, "deep": deep.steps, "2": layer2.steps}


def main(arguments):
    if len(arguments) != 1 or arguments[0] not in ("1", "deep", "2", "3"):
        print("Usage: ./test 1 | deep | 2 | 3")
        return 2
    layer = arguments[0]
    if layer in NOT_BUILT:
        print("RED  " + NOT_BUILT[layer])
        return 1

    started = datetime.datetime.now(datetime.timezone.utc)
    report = {
        "layer": layer,
        "started": started.isoformat(timespec="seconds"),
        "commit": first_line(["git", "rev-parse", "HEAD"]),
        "uncommitted_changes": run(["git", "status", "--porcelain"])[1].strip() != "",
        "versions": versions(layer),
        "steps": [],
    }

    name = "layer{}-{}".format(layer, started.strftime("%Y%m%d-%H%M%S"))
    folder = ROOT / "results" / name  # for logs. The report lies next to it.
    folder.mkdir(parents=True, exist_ok=True)

    green = True
    for step, problems, output, hashes in LAYERS[layer](folder):
        print("{}  {}".format("RED  " if problems else "green", step))
        if problems:
            green = False
            for problem in problems:
                print("       - " + problem)
            for line in output.strip().splitlines()[-25:]:
                print("       | " + line)
        elif step.startswith(WITH_A_NUMBER):
            print("       " + output)
        report["steps"].append({"step": step, "problems": problems, "sha256": hashes})

    report["result"] = "green" if green else "red"
    if not any(folder.iterdir()):
        folder.rmdir()
    path = folder.with_name(name + ".json")
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("\n{}. Saved in results/{}".format("GREEN" if green else "RED", path.name))
    return 0 if green else 1
