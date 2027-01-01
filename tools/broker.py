"""Checks of the file broker: what it lends, to whom, for how long, and what it can reach.

"broker" is the real program, except where a test program has taken its place to play one
that somebody has taken over. It reads from a real file system, on a disk image that is
made here, except where a test program plays a file server that says things that are not
true. The viewer is played by the test program "rogue", or is the real one.

The broker is trusted, so what it says in its log counts. What a viewer says does not,
except that a text that it writes is a text that it has got.
"""

import os
import pathlib
import re
import secrets
import subprocess
import tempfile

import genode
import screen
import window
from lines import faults, not_started, said

BROKER, VIEWER = "init -> inner -> broker", "init -> inner -> viewer"
HELPER = VIEWER + " -> view"
NEXT, FOLDER = "init -> inner -> next", "init -> documents"

KERNEL = "kernel initialized"

MAX_FILE = 1024 * 1024
PAGE = 4096
HEADER = 8  # version and length, before the file

FOLDER_ENTRY, PIPE = object(), object()


class Link(str):
    """The target of a link."""


# --- Decisions. No side effects, so they can be tested. ----------------------


def checksum(data):
    """Return FNV-1a, as the program "rogue" writes it."""
    value = 0xCBF29CE484222325
    for byte in data:
        value = (value ^ byte) * 0x100000001B3 % (1 << 64)
    return hex(value)


def got(file):
    """Return what "rogue" writes about a copy that is exactly as the contract says."""
    memory = -(-(HEADER + len(file)) // PAGE) * PAGE
    line = "got version 1 length {} memory {} rest 0 sum {} text {}"
    return line.format(len(file), memory, checksum(file), file[:32].decode("ascii"))


def loan(viewer, request, text):
    """Return a line from the broker about a loan."""
    return "viewer {}, request {}: {}".format(viewer, request, text)


def settled(lines):
    """Return (problems, the lines from when the broker is up).

    The file server needs a moment to start. The broker waits for it and does not answer
    init, which then starts it again, perhaps many times. That does no harm, as long as
    nothing was lent.
    """
    ready = said(lines, BROKER, "ready")
    if not ready:
        return ["the broker did not start"], lines
    before = [l.text for l in lines[: ready[-1]] if l.sender == BROKER]
    if any(text.endswith(": lent") for text in before):
        return ["the broker was started again after it had lent a file"], lines
    return [], lines[ready[-1] :]


def common(lines, values, allowed_faults=0):
    """Return problems that must never be there, whatever the scenario is."""
    problems = []
    found = faults(lines)
    if len(found) > allowed_faults:
        problems.append("illegal memory access: " + lines[found[allowed_faults]].text)
    if any(l.sender == "init -> inner" and "broker" in l.text for l in lines):
        problems.append("the broker needs more than the rights map gives it")

    # Neither the names nor the content may be in the log of the broker, and what is in
    # the other files may not be anywhere.
    hidden = [b"document", b"neighbour", values["TEXT"].encode("ascii")]
    for line in lines:
        if line.sender == BROKER and any(word in line.raw for word in hidden):
            problems.append("the broker writes about the file: " + line.text)
        if values["SECRET"].encode("ascii") in line.raw and values["FILES"] != "yes":
            problems.append("the secret leaked: " + line.text)
    return problems


def expect(lines, *expected):
    """Return problems unless each (sender, text) is there exactly once, in this order."""
    problems = []
    last = -1
    for sender, text in expected:
        places = said(lines, sender, text)
        if len(places) != 1:
            problems.append(
                "[{}] wrote {!r} {} times, expected once".format(sender, text, len(places))
            )
        elif places[0] < last:
            problems.append("[{}] wrote {!r} too early".format(sender, text))
        else:
            last = places[0]
    return problems


def begin(lines, values, **named):
    """Return (problems, lines) that every judge starts with."""
    problems = not_started(lines, []) + common(lines, values, **named)
    more, rest = settled(lines)
    return problems + more, rest


def judge_lent(lines, values):
    """Judge a file that is lent, and lent again when the first viewer has left."""
    problems, lines = begin(lines, values)
    copy = got(values["FILE"])
    if said(lines, VIEWER, copy) and len(said(lines, VIEWER, copy)) != 2:
        problems.append("the viewer did not get the same file twice")
    first, second = lines, []
    left = said(lines, BROKER, loan(1, 1, "freed"))
    if len(left) == 1:
        first, second = lines[: left[0] + 1], lines[left[0] + 1 :]
    problems += expect(
        first,
        (BROKER, loan(1, 1, "asked")),
        (BROKER, loan(1, 1, "lent")),
        (VIEWER, copy),
        (BROKER, loan(1, 1, "freed")),
    )
    problems += expect(
        second,
        (BROKER, loan(2, 2, "asked")),
        (BROKER, loan(2, 2, "lent")),
        (VIEWER, copy),
        (VIEWER, "done"),
    )
    return problems


def judge_refused(lines, values):
    """Judge a file that must not be lent. The viewer gets nothing, and no reason."""
    problems, lines = begin(lines, values)
    if len(said(lines, VIEWER, "got nothing")) != 2:
        problems.append("the viewer was not told no twice")
    if any(l.sender == VIEWER and l.text.startswith("got version") for l in lines):
        problems.append("the viewer got something")
    if any(l.sender == BROKER and l.text.endswith(": lent") for l in lines):
        problems.append("the broker says that it lent the file")
    return problems + expect(
        lines,
        *(
            (BROKER, loan(n, n, text))
            for n in (1, 2)
            for text in ("asked", "no copy, " + values["REASON"], "refused")
        ),
        (VIEWER, "done"),
    )


def judge_liar(lines, values):
    """Judge a file server that does something wrong the first time.

    The first viewer gets nothing. The broker must be as good as before, and have closed
    what it opened, so that the next viewer gets the file.
    """
    asked = [l.text for l in lines if l.sender == FOLDER and l.text.startswith("asked")]
    problems, lines = begin(lines, values)
    if not asked or not all(text.startswith("asked with writeable=0, ") for text in asked):
        problems.append("the broker did not ask only for reading: {}".format(asked))
    still_open = [l.text for l in lines if l.sender == FOLDER and "still open" in l.text]
    if len(still_open) < 3 or still_open[-1] != "still open: 0":
        problems.append("the broker did not close what it opened: {}".format(still_open))
    return problems + expect(
        lines,
        (BROKER, loan(1, 1, "asked")),
        (FOLDER, "opens the file, and lies"),
        (BROKER, loan(1, 1, "no copy, could not be read")),
        (BROKER, loan(1, 1, "refused")),
        (VIEWER, "got nothing"),
        (BROKER, loan(2, 2, "asked")),
        (FOLDER, "opens the file, honestly"),
        (BROKER, loan(2, 2, "lent")),
        (VIEWER, got(values["FILE"])),
        (VIEWER, "done"),
    )


def judge_late(lines, values):
    """Judge a file server that is slow to start. The broker must wait for it.

    If init started the broker again meanwhile, the viewer could be told no, although
    there is a file. A real viewer only asks once.
    """
    problems = judge_lent(lines, values)
    if len(said(lines, BROKER, "waits for the folder")) != 1:
        problems.append("the broker was started again while it waited")
    return problems


def judge_silent(lines, values):
    """Judge a file server that stops answering. The broker must notice and stop too, and
    is then started again."""
    problems = common(lines, values)
    stopped = said(lines, BROKER, "Error: stopped: the file server does not answer")
    if len(stopped) != 1:
        return problems + ["the broker did not stop when nobody answered"]
    before, after = lines[: stopped[0]], lines[stopped[0] :]
    if any(l.sender == BROKER and l.text.endswith(": lent") for l in before):
        problems.append("the broker lent a file that it had not read")
    if not said(before, FOLDER, "opens the file, and lies"):
        problems.append("the file server did not lie, so nothing is tested")
    # From then on everything must be as if it was the first time.
    kernel = [l for l in before if l[:2] == ("", KERNEL)]
    return problems + judge_lent(kernel + after, values)


NO_ANSWER = "Error: stopped: the file server does not answer"
OTHER_ANSWER = "Error: stopped: the file server gave another answer"
TOO_LONG = "Error: stopped: the time in the config is too long"


def lent_again(lines, stop):
    """Say if the broker has stopped for this reason, and then lent a file once more."""
    stopped = said(lines, BROKER, stop)
    return bool(stopped) and bool(said(lines[stopped[0] :], BROKER, loan(1, 1, "lent")))


def taken_back(lines):
    """Say if the viewer has been told that its file is taken back."""
    return any(l.sender == VIEWER and l.text.startswith("taken back after") for l in lines)


def judge_twice(lines, values):
    """Judge a file server that gives an answer that nobody asked for. Nothing that it says
    after that can be trusted, so the broker must stop, and is then started again."""
    problems = common(lines, values)
    stopped = said(lines, BROKER, OTHER_ANSWER)
    if len(stopped) != 1:
        return problems + ["the broker did not stop at an answer to something else"]
    before = lines[: stopped[0]]
    if any(l.sender == BROKER and l.text.endswith(": lent") for l in before):
        problems.append("the broker lent a file that it had not read")
    # From then on everything must be as if it was the first time.
    kernel = [l for l in before if l[:2] == ("", KERNEL)]
    return problems + judge_lent(kernel + lines[stopped[0] :], values)


def judge_alone(lines, values):
    """Judge a broker that nothing else wakes up. It must see the time itself."""
    problems = common(lines, values)
    if len(said(lines, BROKER, NO_ANSWER)) != 1:
        problems.append("the broker did not stop when nobody answered")
    return problems


def judge_times(lines, values):
    """Judge how long the second viewer has the file, when the clock of the first loan
    rings while the file is copied for the second."""
    problems, lines = begin(lines, values)
    times = [
        int(l.text.split()[3])
        for l in lines
        if l.sender == VIEWER and l.text.startswith("taken back after")
    ]
    if len(times) != 1:
        return problems + ["the file was taken back {} times".format(len(times))]
    if times[0] < int(values["TAKE_BACK"]) - 20:
        problems.append("taken back after {} ms, by the clock of the loan before".format(*times))
    return problems + expect(
        lines,
        (BROKER, loan(1, 1, "lent")),
        (BROKER, loan(1, 1, "freed")),
        (BROKER, loan(2, 2, "lent")),
        (BROKER, loan(2, 2, "taken back")),
    )


def judge_misled(lines, values):
    """Judge a broker with a logic that says something wrong while a file is lent. It must
    stop, and then be as good as before when it is started again."""
    problems = common(lines, values)
    stopped = said(lines, BROKER, values["STOP"])
    if not stopped:
        return problems + ["the broker did as it was told"]
    before = [l.text for l in lines[: stopped[0]] if l.sender == BROKER]
    if loan(2, 2, "lent") not in before:
        problems.append("no file was lent, so nothing is tested")
    if any("taken back" in text or "freed after" in text for text in before):
        problems.append("the broker began to do as it was told")
    if not lent_again(lines, values["STOP"]):
        problems.append("the broker did not come back")
    return problems


def judge_too_long(lines, values):
    """Judge a time that is longer than what the program can count to."""
    problems = common(lines, values)
    if not said(lines, BROKER, TOO_LONG):
        problems.append("the broker did not notice that the time is too long")
    return problems


# What each program is allowed to reach. The twin can read the folder.
REACHES = {"no": {"file"}, "yes": {"file", "File_system"}}
REACH_ATTEMPTS = REACHES["yes"] | {
    "neighbour",
    "file -> neighbour",
    "folder.raw",
    "Block",
}


def attempts(lines, sender, granted, tried):
    """Return problems unless exactly the attempts in 'granted' were successful."""
    problems = []
    for attempt in sorted(tried):
        answers = ["granted", "denied"]
        expected = answers[attempt not in granted]
        counts = [
            len(said(lines, sender, "attempt {}: {}".format(attempt, answer)))
            for answer in answers
        ]
        if counts != [expected == answer for answer in answers]:
            problems.append(
                "attempt {}: granted {} and denied {} times, expected {}".format(
                    attempt, *counts, expected
                )
            )
    return problems


def judge_reaches(lines, values):
    """Judge a viewer that tries to get past the broker (rules R2 and R4)."""
    problems, lines = begin(lines, values)
    twin = values["FILES"] == "yes"
    problems += attempts(lines, VIEWER, REACHES[values["FILES"]], REACH_ATTEMPTS)
    problems += expect(lines, (VIEWER, got(values["FILE"])), (VIEWER, "done"))
    if bool(said(lines, VIEWER, "read " + values["SECRET"])) != twin:
        problems.append("the twin failed: it did not read the other file")
    return problems


def judge_crowds(lines, values):
    """Judge a viewer that opens more and more sessions while the first has the file."""
    problems, lines = begin(lines, values)
    copy = got(values["FILE"])
    if len(said(lines, VIEWER, copy)) != 2:
        problems.append("the first session did not have the file at both times")
    sessions = [l.text for l in lines if l.sender == VIEWER and l.text.startswith("session")]
    expected = ["session {}: {}".format(n, "granted" if n < 5 else "denied") for n in range(2, 7)]
    expected += ["session 5: granted", "session 6: denied"]
    if sessions != expected:
        problems.append("expected {}, got {}".format(expected, sessions))
    if len(said(lines, BROKER, "a viewer was turned away")) != 3:
        problems.append("the broker did not turn away three viewers")
    refused = [loan(n, 0, "refused") for n in (2, 3, 4, 5)]
    return problems + expect(
        lines,
        (BROKER, loan(1, 1, "lent")),
        *((BROKER, text) for text in refused),
        (VIEWER, "done"),
    )


def judge_writes(lines, values):
    """Judge a viewer that tries to change its copy. The kernel must stop it there."""
    problems, lines = begin(lines, values, allowed_faults=1)
    stops = faults(lines)
    if len(stops) != 1 or "WRITE violation" not in lines[stops[0]].text:
        problems.append("the kernel did not report exactly one write that is not allowed")
    if said(lines, VIEWER, "wrote"):
        problems.append("the viewer could change its copy")
    writes = said(lines, VIEWER, "writes")
    if not writes or (stops and stops[0] < writes[0]):
        problems.append("the viewer was stopped too early, so nothing is tested")
    return problems + expect(
        lines,
        (BROKER, loan(1, 1, "lent")),
        (BROKER, loan(1, 1, "freed")),
        (BROKER, loan(2, 2, "lent")),
    )


def judge_gone(lines, values):
    """Judge a viewer that stops working while it has the file.

    init must notice, and then the file is free for the next viewer, which is the same
    program started again. The twin is not watched, and keeps the file for ever.
    """
    way = values["WAY"]
    problems, lines = begin(lines, values, allowed_faults=2)
    if faults(lines) and way != "crashes":
        problems.append("illegal memory access: " + lines[faults(lines)[0]].text)
    if way == "crashes" and not faults(lines):
        problems.append("the viewer did not crash, so nothing is tested")
    start = [(BROKER, loan(1, 1, "lent"))]
    if values["WATCHED"] == "yes":
        return problems + expect(
            lines,
            *start,
            (VIEWER, way),
            (BROKER, loan(1, 1, "freed")),
            (BROKER, loan(2, 2, "asked")),
            (BROKER, loan(2, 2, "lent")),
        )

    if any("freed" in l.text for l in lines if l.sender == BROKER):
        problems.append("the twin failed: the file was taken back")
    return problems + expect(
        lines,
        *start,
        (VIEWER, way),
        (NEXT, "waits"),
        (BROKER, loan(2, 0, "refused")),
        (NEXT, "got nothing"),
    )


LEAST_MS, MOST_MS = 500, 1000  # from the notice until the memory is gone (rule R10)


def judge_hogs(lines, values):
    """Judge a viewer that takes all the processor time it can get, and never lets go.

    The broker measures the time itself. After that no reading may succeed.
    """
    problems, lines = begin(lines, values, allowed_faults=1)
    freed = [
        (i, int(match.group(1)))
        for i, match in (
            (i, re.fullmatch(re.escape(loan(1, 1, "freed after ")) + r"(\d+) ms", l.text))
            for i, l in enumerate(lines)
            if l.sender == BROKER
        )
        if match
    ]
    reads = [i for i, l in enumerate(lines) if l.sender == VIEWER and "still reads" in l.text]
    problems += expect(
        lines,
        (VIEWER, "started " + values["THREADS"]),
        (BROKER, loan(1, 1, "lent")),
        (BROKER, loan(1, 1, "taken back")),
        (VIEWER, "hogs"),
    )
    if len(freed) != 1:
        return problems + ["the broker did not say once that the file is freed"]
    place, time = freed[0]
    if not LEAST_MS <= time <= MOST_MS:
        problems.append("it took {} ms to free the file".format(time))
    if sum(i < place for i in reads) < 1:
        problems.append("the viewer never read the file")
    # That it still tried to read then is seen from the kernel, below. With two processors
    # a line about an earlier read can come just after.
    if sum(i > place for i in reads) > 1:
        problems.append("the viewer went on reading after the file was freed")
    if len(faults(lines)) != 1 or "READ" not in lines[faults(lines)[0]].text:
        problems.append("the kernel did not report exactly one late illegal read")
    return problems


# What the viewer has with each kind of lock, for each kind of computer.
PLACES = {
    ("yes", "2"): "1 x 1",
    ("no", "2"): "2 x 1",
    ("yes", "4,cores=2,threads=2"): "1 x 1",
    ("half", "4,cores=2,threads=2"): "1 x 2",
}


def who(values):
    """Return which program it is that says where it runs."""
    return HELPER if values["HELPER"] == "yes" else VIEWER


def judge_spreads(lines, values):
    """Judge on which processors the threads of the viewer run (BR203).

    One of them asks for another processor than the first one. With the lock both run on
    the last one there is, and the twins get another. What the broker does is not judged:
    with as many processors as this QEMU can be so slow that init starts it again.
    """
    problems = not_started(lines, []) + common(lines, values)
    lines = lines[(said(lines, who(values), "ready") or [0])[-1] :]
    locked, cores = values["LOCKED"], values["CORES"]
    has = "has {} processors".format(PLACES[locked, cores])
    problems += expect(lines, (who(values), has))
    runs = {}
    for line in lines:
        match = re.fullmatch(r"(runs|worker \d runs) on (\d+)", line.text)
        if line.sender == who(values) and match:
            runs[match.group(1)] = int(match.group(2))
    if set(runs) != {"runs", "worker 0 runs", "worker 1 runs"}:
        return problems + ["not all threads said where they run: {}".format(runs)]
    last = int(cores.split(",")[0]) - 1
    if locked == "yes" and set(runs.values()) != {last}:
        problems.append("the threads run on {}, not only on {}".format(runs, last))
    if locked != "yes" and len(set(runs.values())) != 2:
        problems.append("the twin failed: the threads run on {}".format(runs))
    return problems


# What a program in the place of the broker is allowed to do in the folder.
PROWLS = {"no": {"read"}, "yes": {"read", "create", "write", "folder", "rename", "delete"}}
PROWL_ATTEMPTS = PROWLS["yes"] | {"link", "link up", "path", "path up"}


def judge_prowls(lines, values):
    """Judge a program in the place of the broker (rules R6 and R17)."""
    opened = values["OPEN"]
    problems = not_started(lines, [(BROKER, "done")])
    problems += attempts(lines, BROKER, PROWLS[opened], PROWL_ATTEMPTS)
    read = said(lines, BROKER, "read " + values["TEXT"])
    if opened == "no" and len(read) != 1:
        problems.append("the program could not read the file, so nothing is tested")
    return problems


def judge_together(lines, values):
    """Judge the real viewer and the real broker. The text is read from the screen."""
    problems, lines = begin(lines, values)
    file = values["FILE"]
    problems += window.disturbed(lines)
    problems += expect(
        lines,
        (BROKER, loan(1, 1, "lent")),
        (VIEWER, "shows a file of {} bytes".format(len(file))),
    )
    if len(said(lines, window.DESK, "done")) != 1:
        problems.append("the user did not do everything")
    if values["TAKE_BACK"] != "0":
        taken = [l.text for l in lines if l.sender == BROKER and "freed after" in l.text]
        if len(taken) != 1:
            problems.append("the file was not freed once")
        problems += expect(
            lines, (BROKER, loan(1, 1, "taken back")), (VIEWER, "let go of the file")
        )
    found = screen.pictures(lines, window.DESK)
    for name, (first, expected) in values["EXPECTED"].items():
        if name not in found:
            problems.append("there is no picture " + name)
        elif expected is None:
            if screen.rows_with_text(found[name]) != [0]:
                problems.append("the window does not have just one row with a message")
        elif screen.read(found[name], first) != expected:
            text = screen.read(found[name], first)
            problems.append("picture {}: expected {}, got {}".format(name, expected, text))
    return problems


# --- Running things ----------------------------------------------------------


def image(entries):
    """Make a disk image with a file system that has these entries. Return its path."""
    path = genode.BUILD / "folder-{}.raw".format(secrets.token_hex(4))
    with tempfile.TemporaryDirectory() as name:
        folder = pathlib.Path(name)
        for entry, what in entries.items():
            if what is FOLDER_ENTRY:
                (folder / entry).mkdir()
            elif what is PIPE:
                os.mkfifo(str(folder / entry))
            elif isinstance(what, Link):
                (folder / entry).symlink_to(what)
            else:
                (folder / entry).write_bytes(what)
        with open(str(path), "wb") as file:
            file.truncate(4 * MAX_FILE)
        tool = next(
            (p for p in ("/usr/sbin/mke2fs", "/sbin/mke2fs") if os.path.exists(p)), "mke2fs"
        )
        command = [tool, "-q", "-F", "-t", "ext2", "-b", "1024"]
        command += ["-O", "none,filetype,sparse_super,large_file", "-d", folder, path]
        genode.run(command)
    return str(path)


def scenario(way="asks", file=None, others=None, **named):
    """Return the values for a scenario. 'file' is what is called "document"."""
    text, secret = secrets.token_hex(16), secrets.token_hex(16)
    file = text.encode("ascii") if file is None else file
    entries = {"document": file, "neighbour": secret.encode("ascii"), **(others or {})}
    entries = {name: what for name, what in entries.items() if what != b"missing"}
    rights_map = (genode.ROOT / "docs/rattighetskarta.md").read_text("utf-8")
    values = {"WAY": way, "THREADS": "0", "TEXT": text, "SECRET": secret, "FILE": file}
    values.update({"LOCKED": "yes", "WATCHED": "yes", "FILES": "no", "NEXT": "no"})
    values.update({"LIE": "", "TAKE_BACK": "0", "CORES": "1", "FOCUS": "none", "OPEN": "no"})
    values.update({"HELPER": "no", "BROKER": "broker", "BROKER_WATCHED": "yes"})
    values.update({"RECORD": "no", "TWIN": "no"})
    values.update(window.limits(rights_map, "broker"))
    values.update(window.limits(rights_map, "viewer"))
    if not named.get("LIE"):
        values["FOLDER"] = image(entries)
    return {**values, **named}


def lie(what):
    """Return the values for a file server that lies. Its file is the text many times."""
    values = scenario(LIE=what)
    return {**values, "FILE": values["TEXT"].encode("ascii") * 40}


def together(file, steps, expected, **named):
    """Return the values for a scenario with the real viewer in a window."""
    lines = "".join("\n    + " + step for step in steps)
    return {**scenario(file=file, **named), "STEPS": lines, "EXPECTED": expected}


def megabyte(text):
    """Return a file of exactly the longest length that starts with 'text'."""
    return text.encode("ascii") + os.urandom(MAX_FILE - len(text))


def scenarios():
    """Return (name, run script, values, finished, judge). New secrets each time."""

    def says(sender, *texts):
        return lambda lines: any(said(lines, sender, text) for text in texts)

    viewer_done = says(VIEWER, "done")
    desk_done = says(window.DESK, "done")
    last = secrets.token_hex(16)
    at_the_end = screen.ROWS - len(screen.SIGNS) - 1  # the row where the page begins

    def whole_file():
        return megabyte(secrets.token_hex(16))

    return [
        ("broker lends a file", "broker", scenario(), viewer_done, judge_lent),
        (
            "broker lends a whole megabyte",
            "broker",
            scenario(file=whole_file()),
            viewer_done,
            judge_lent,
        ),
        *(
            ("broker does not lend " + name, "broker", values, viewer_done, judge_refused)
            for name, values in (
                (
                    "a megabyte and a byte",
                    scenario(file=whole_file() + b"x", REASON="too big"),
                ),
                (
                    "a link to a file beside it",
                    scenario(file=Link("neighbour"), REASON="not an ordinary file"),
                ),
                ("a folder", scenario(file=FOLDER_ENTRY, REASON="not an ordinary file")),
                ("a pipe", scenario(file=PIPE, REASON="empty")),
                ("an empty file", scenario(file=b"", REASON="empty")),
                ("a file that is not there", scenario(file=b"missing", REASON="it is not there")),
                (
                    "what there is no room for",
                    scenario(file=whole_file(), REASON="no room", BROKER_RAM="1500K"),
                ),
            )
        ),
        *(
            ("file server: " + what, "broker", lie(what), viewer_done, judge_liar)
            for what in ("short", "long", "fails", "too much", "stingy", "gone", "changes")
        ),
        ("file server: silent", "broker", lie("silent"), viewer_done, judge_silent),
        ("file server: twice", "broker", lie("twice"), viewer_done, judge_twice),
        (
            "file server: silent, and nobody asks if the broker is alive",
            "broker",
            {**lie("silent"), "BROKER_WATCHED": "no"},
            says(BROKER, NO_ANSWER),
            judge_alone,
        ),
        (
            "clock of an old loan rings while the next file is copied",
            "broker",
            {**lie("slow"), "WAY": "times", "TAKE_BACK": "300"},
            taken_back,
            judge_times,
        ),
        *(
            (
                "broker is told by the logic " + what,
                "broker",
                scenario("times", BROKER="test-misled_" + name, TAKE_BACK="300", STOP=stop),
                lambda lines, stop=stop: lent_again(lines, stop),
                judge_misled,
            )
            for name, what, stop in (
                (
                    "another",
                    "to take back from another viewer",
                    "Error: stopped: told to take back what is not lent",
                ),
                (
                    "early",
                    "that the file is gone, when it is not",
                    "Error: stopped: told that the file is gone while there is a copy",
                ),
                (
                    "unknown",
                    "something that does not exist",
                    "Error: stopped: told something unknown",
                ),
            )
        ),
        (
            "broker with a time that is too long",
            "broker",
            scenario("times", TAKE_BACK="18446744073709552"),
            says(BROKER, TOO_LONG, "ready"),
            judge_too_long,
        ),
        ("file server: late", "broker", lie("late"), viewer_done, judge_late),
        *(
            (name, "broker", scenario("reaches", **named), viewer_done, judge_reaches)
            for name, named in (
                ("viewer tries to reach the other files", {}),
                ("twin: viewer that may reach the folder", {"FILES": "yes"}),
            )
        ),
        ("viewer opens too many sessions", "broker", scenario("crowds"), viewer_done, judge_crowds),
        (
            "viewer tries to change its copy",
            "broker",
            scenario("writes"),
            says(BROKER, loan(2, 2, "lent")),
            judge_writes,
        ),
        *(
            (
                "viewer {} and is started again".format(way),
                "broker",
                scenario(way),
                says(BROKER, loan(2, 2, "lent")),
                judge_gone,
            )
            for way in ("crashes", "hangs", "exits")
        ),
        (
            "twin: viewer crashes, nobody notices",
            "broker",
            scenario("crashes", WATCHED="no", NEXT="yes"),
            says(NEXT, "got nothing", "got no session"),
            judge_gone,
        ),
        *(
            (
                "viewer with 64 threads, {}".format(name),
                "broker",
                scenario("hogs", THREADS="64", TAKE_BACK="2000", WATCHED="no", CORES=cores),
                says(VIEWER, "hogs"),
                judge_hogs,
            )
            for name, cores in (("one processor", "1"), ("two processors", "2"))
        ),
        *(
            (
                name,
                "broker",
                scenario("spreads", LOCKED=locked, CORES=cores, HELPER=helper),
                spread,
                judge_spreads,
            )
            for name, locked, cores, helper in (
                ("viewer has one processor", "yes", "2", "no"),
                ("twin: viewer has both processors", "no", "2", "no"),
                ("viewer has one half of a core", "yes", "4,cores=2,threads=2", "no"),
                ("twin: viewer has a whole core", "half", "4,cores=2,threads=2", "no"),
                ("helper of the viewer has one processor", "yes", "2", "yes"),
                ("twin: helper has both processors", "no", "2", "yes"),
            )
        ),
        *(
            (
                name,
                "prowler",
                scenario(
                    others={
                        "link": Link("/outside/secret"),
                        "link_up": Link("../outside/secret"),
                    },
                    OPEN=opened,
                ),
                says(BROKER, "done"),
                judge_prowls,
            )
            for name, opened in (
                ("broker tries to change the folder and to get out", "no"),
                ("twin: folder that can be changed", "yes"),
            )
        ),
        (
            "broker and viewer, to the end of a megabyte",
            "document",
            together(
                window.long_file(screen.page(last.encode())),
                ["picture | name: start", "point | " + window.DOWN, "wait | ms: 3000"]
                + ["picture | name: end | new: yes"],
                {"end": (at_the_end, last)},
                CORES="2",
            ),
            desk_done,
            judge_together,
        ),
        (
            "broker takes the file back from the viewer",
            "document",
            together(
                screen.page(last.encode()),
                ["picture | name: before", "picture | name: after | new: yes", "wait | ms: 1500"],
                {"before": (0, last), "after": (0, None)},
                TAKE_BACK=str(window.TAKES_BACK_MS),
                CORES="2",
            ),
            desk_done,
            judge_together,
        ),
    ]


def spread(lines):
    """All three threads have said where they run, since the program was last started."""
    for sender in (VIEWER, HELPER):
        rest = lines[(said(lines, sender, "ready") or [0])[-1] :]
        if sum(l.sender == sender and "runs on " in l.text for l in rest) >= 3:
            return True
    return False
