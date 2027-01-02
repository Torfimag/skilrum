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
INNER = "init -> system -> inner -> "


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
    same = ["same " + name.partition(" ")[2] for name in kinds if name != "threads"]
    for line in lines:
        if line.sender != RECORDER or line.text in ("ready", *same):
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


def shown(lines, values):
    """Return problems unless the viewer showed the file, so that the rights were used.

    When the file is taken back there is only a row with a message, and no text is expected.
    """
    found = screen.pictures(lines, "init -> system -> desk")
    problems = []
    for name, (first, expected) in values["EXPECTED"].items():
        if name not in found:
            problems.append("there is no picture " + name)
        elif expected is None and screen.rows_with_text(found[name]) != [0]:
            problems.append("the viewer still shows the file in the picture " + name)
        elif expected is not None and screen.read(found[name], first) != expected:
            problems.append("the viewer did not show the file in the picture " + name)
    return problems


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
    ("inner:", "has 2 sessions at once", "File_system"),
]


def judge(lines, values):
    """Judge what the recorder wrote, in a system that did what it is for."""
    problems, found = read(lines)
    more = running.check_running(map_text(), found, int(values["CORES"]))
    if values["TWIN"] == "yes":
        return problems + unseen(more, TWIN_RUNNING)
    return problems + more + shown(lines, values)


def judge_taken_back(lines, values):
    """Judge the same thing when the file is taken back while it is written down.

    The viewer keeps its session, which has nothing in it any more. Nobody gets anything
    instead. An init only reports when something has changed, and here that is the memory
    that the broker got back. So there must be a report after that.
    """
    problems = judge(lines, values)
    at = 0
    for sender, text in (
        (INNER + "broker", ": taken back"),
        (INNER + "broker", ": freed"),
        (RECORDER, " system -> inner -> state"),
    ):
        after = [i for i, x in enumerate(lines) if i >= at and x[0] == sender and text in x[1]]
        if not after:
            return problems + ["{} did not say {!r} in its turn".format(sender, text)]
        at = after[0]
    return problems


def judge_configuration(texts, values):
    """Judge the configuration of a scenario with all the real programs."""
    problems = check_configuration(texts, values)
    if values["TWIN"] == "yes":
        return unseen(problems, TWIN_CONFIGURATION)
    return problems


# --- Running things ----------------------------------------------------------


def check_configuration(texts, values, real=False):
    recorded = values["RECORD"] == "yes"
    words = genode.place_words()
    # the only setting that a scenario may change, because the file is to be taken back in it
    instead = {}
    if values["TAKE_BACK"] != "0":
        instead = {("broker", "take_back_after_ms", ""): values["TAKE_BACK"]}
    return rights.check_configuration(
        texts["map"], texts["outer"], texts["inner"], words, recorded, instead, real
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
    last, found = _recorded(texts, lines)
    if not found:
        return problems + ["nothing was recorded to plant errors in"], ""
    problems += planted.missed(planted.RUNNING, last, lambda wrong: _check(wrong, values))
    note = "{} in the configuration and {} in what Genode reports, each one found"
    return problems, note.format(len(planted.CONFIGURATION), len(planted.RUNNING))


def change_all(texts, values, lines):
    """Make a small change of every word and of every cell. Return (problems, a sentence)."""
    last, found = _recorded(texts, lines)
    if not found:
        return ["nothing was recorded to change"], ""

    def check(wrong, recorded):
        # what nobody has changed is known to be green, and then it is not judged again
        found = [] if wrong is texts else check_configuration(wrong, values)
        if not found and (wrong is texts or wrong["map"] != texts["map"]):
            found = _check({**recorded, "map": wrong["map"]}, values)
        return found

    return planted.unnoticed(planted.small_changes(texts, last), texts, last, check)


def without_the_test(texts, values):
    """Judge the configuration as if it were a real system. Return problems.

    The test program must be found, and what gives it the screen. Without them it is green.
    The drivers of a real system are to have those services, and they are not in the map yet.
    """
    found = check_configuration(texts, values, real=True)
    expected = (("starts more", "desk"), ("nitpicker:", "offers more", "Capture"))
    expected += (("nitpicker:", "offers more", "Event"),)
    problems = [
        "a real system may have {}: {}".format(words[-1], found)
        for words in expected
        if not any(all(word in problem for word in words) for problem in found)
    ]
    try:
        without = {**texts, "outer": planted.without_desk(texts["outer"])}
    except ValueError as error:
        return problems + [str(error)]
    return problems + [
        "without the test program: " + problem
        for problem in check_configuration(without, values, real=True)
    ]


def _recorded(texts, lines):
    """Return the map with the last of each thing that was recorded, and if there was any."""
    _, found = read(lines)
    last = {kind: some[-1] for kind, some in found.items() if some}
    return {"map": texts["map"], **last}, len(last) == len(found)


def _check(texts, values):
    recorded = {kind: [texts[kind]] for kind in ("outer", "inner", "threads")}
    return running.check_running(texts["map"], recorded, int(values["CORES"]))


def scenarios():
    """Return (name, run script, values, finished, judge). New secrets each time."""

    last = secrets.token_hex(16)

    def system_done(lines):
        return said(lines, "init -> system -> desk", "done")

    def system(steps=("picture | name: only",), expected={"only": (0, last)}, **named):
        # Nothing changes after the picture, so the last report is written long before the end.
        steps = [*steps, "wait | ms: 3000"]
        page = screen.page(last.encode())
        return broker.together(page, steps, expected, CORES="2", RECORD="yes", **named)

    taken_back = system(
        ["picture | name: before", "picture | name: after | new: yes"],
        {"before": (0, last), "after": (0, None)},
        TAKE_BACK=str(window.TAKES_BACK_MS),
    )

    return [
        ("rights as the map says, while it runs", "document", system(), system_done, judge),
        (
            "rights as the map says, when the file is taken back",
            "document",
            taken_back,
            system_done,
            judge_taken_back,
        ),
        (
            "twin: more rights than the map says",
            "document",
            system(TWIN="yes"),
            system_done,
            judge,
        ),
    ]
