"""Runs the rule check (R1) on the real system: our programs, with everything around them.

The system boots with one more init around it and the program "recorder" beside it, which
writes down what Genode says about the programs. See tests/genode/run/recorder.inc.
tools/rights.py and tools/running.py do the comparing, and tools/planted.py has the errors
that they must find.
"""

import secrets

import broker
import genode
import planted
import rights
import running
import screen
import window
from lines import said

RECORDER = "init -> recorder"


def map_text():
    return (genode.ROOT / "docs/rattighetskarta.md").read_text("utf-8")


# --- Decisions. No side effects, so they can be tested. ----------------------


def read(lines):
    """Return (problems, what the recorder wrote), for 'running.check_running'."""
    kinds = {"report system -> state": "outer", "report system -> inner -> state": "inner"}
    kinds["threads"] = "threads"
    ends = {"outer": "end report", "inner": "end report", "threads": "end threads"}
    recorded, problems = {"outer": [], "inner": [], "threads": []}, []
    kind, part = None, []
    for line in lines:
        if line.sender != RECORDER or line.text == "ready":
            continue
        if kind is None and line.text in kinds:
            kind, part = kinds[line.text], []
        elif kind is None:
            problems.append("the recorder says: " + line.text)
        elif line.text == ends[kind]:
            recorded[kind].append("".join(x + "\n" for x in part))
            kind = None
        elif kind == "threads":
            part.append(line.text)
        elif line.text.startswith("| "):
            part.append(line.text[2:])
        else:
            problems.append("cannot read what was recorded: " + line.text)
    return problems, recorded


def without_recorder(lines):
    """Return the lines as if the system was not inside one more init."""
    begin = "init -> system"
    return [
        (
            line._replace(sender="init" + line.sender[len(begin) :])
            if line.sender == begin or line.sender.startswith(begin + " -> ")
            else line
        )
        for line in lines
    ]


def unseen(problems, reasons):
    """Return problems for what the check should have said about a twin, but did not."""
    return [
        "the twin failed: nothing was said about {}".format(" ".join(reason))
        for reason in reasons
        if not any(all(word in problem for word in reason) for problem in problems)
    ]


# The twin has a viewer that is not locked to one processor, has the usual priority and more
# memory, and a program more that reads the folder. Both checks must say so by themselves.
TWIN_CONFIGURATION = [
    ("viewer:", "has ram 13M"),
    ("viewer:", "not locked"),
    ("viewer:", "priority"),
    ("inner init: starts more", "spy"),
]
TWIN_RUNNING = [
    ("viewer:", "has ram", "13M"),
    ("inner -> viewer:", "not on just the last processor"),
    ("inner -> viewer:", "priority"),
    ("inner: runs more", "spy"),
    ("documents:", "has 2 sessions"),
]


def judge(lines, values):
    """Judge what the recorder wrote, and that the system works as it does without it."""
    problems, found = read(lines)
    more = running.check_running(map_text(), found, int(values["CORES"]))
    if values["TWIN"] == "yes":
        return problems + unseen(more, TWIN_RUNNING)
    return problems + more + broker.judge_together(without_recorder(lines), values)


def judge_configuration(texts, values):
    """Judge the configuration of a scenario with all the real programs."""
    problems = check_configuration(texts, values)
    if values["TWIN"] == "yes":
        return unseen(problems, TWIN_CONFIGURATION)
    return problems


# --- Running things ----------------------------------------------------------


def check_configuration(texts, values):
    recorded = values["RECORD"] == "yes"
    words = genode.place_words()
    return rights.check_configuration(
        texts["map"], texts["outer"], texts["inner"], words, recorded
    )


def configuration(image, name, values):
    """Return the texts that a boot image was made with, as 'planted.missed' wants them."""
    outer = "system.config" if values["RECORD"] == "yes" else "config"
    return {
        "map": map_text(),
        "outer": genode.configuration(image, name, outer),
        "inner": genode.configuration(image, name, "inner.config"),
    }


def plant_all(texts, values, lines):
    """Plant every error in the real configuration and in the real report.

    Return (problems, how many there are).
    """
    problems = planted.missed(
        planted.CONFIGURATION, texts, lambda wrong: check_configuration(wrong, values)
    )
    _, found = read(lines)
    if not all(found.values()):
        return problems + ["nothing was recorded to plant errors in"], ""

    def check(wrong):
        recorded = {kind: [wrong[kind]] for kind in found}
        return running.check_running(wrong["map"], recorded, int(values["CORES"]))

    last = {"map": texts["map"], **{kind: some[-1] for kind, some in found.items()}}
    problems += planted.missed(planted.RUNNING, last, check)
    note = "{} in the configuration and {} in what Genode reports, each one found"
    return problems, note.format(len(planted.CONFIGURATION), len(planted.RUNNING))


def scenarios():
    """Return (name, run script, values, finished, judge). New secrets each time."""

    def system_done(lines):
        return said(lines, "init -> system -> desk", "done")

    def system(**named):
        last = secrets.token_hex(16)
        # Nothing changes after the picture, so the last report is written long before the end.
        steps = ["picture | name: only", "wait | ms: 3000"]
        expected = {"only": (0, last)}
        page = screen.page(last.encode())
        return broker.together(page, steps, expected, CORES="2", RECORD="yes", **named)

    return [
        ("rights as the map says, while it runs", "document", system(), system_done, judge),
        (
            "twin: more rights than the map says",
            "document",
            system(TWIN="yes"),
            system_done,
            judge,
        ),
    ]
