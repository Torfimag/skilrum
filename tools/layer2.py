"""Layer 2: runs our programs on Genode's own kernel in QEMU and judges the log.

The programs under test may lie. Therefore:
- The log is read as bytes and split only at line feeds. A line counts as coming
  from a program only if it *begins* with the name that the log service puts there.
- Nothing is judged before every program has started.
- Every "denied" has a twin that must succeed. If the twin fails, the test is
  broken and the result is red.
- An empty log, a timeout and a crash are red.
"""

import re
import secrets
import select
import subprocess
import time
from typing import NamedTuple

import font
import genode

BOOT_LIMIT = 60  # seconds. Normal is under 10, without hardware support

QEMU = ["qemu-system-x86_64", "-machine", "q35", "-cpu", "Skylake-Client"]
QEMU += ["-m", "512", "-display", "none", "-net", "none", "-no-reboot"]
QEMU += ["-serial", "stdio", "-append", "serial"]

SENDER = re.compile(rb"\[(init(?: -> [A-Za-z0-9_]+)*)\] (.*)", re.DOTALL)
CORE = re.compile(r"Cpu apic_id=0x[0-9a-f]+ ")
COLOUR = re.compile(rb"\x1b\[[0-9;]*m")

# The first is for memory that is not there, the second for memory that is there but
# not for this use.
FAULT = re.compile(r"(Error: )?(illegal \w+|\w+ violation) ")


class Line(NamedTuple):
    sender: str  # "" for the kernel, and for anything that is not well-formed
    text: str
    raw: bytes


# --- Decisions. No side effects, so they can be tested. ----------------------


def parse(log):
    """Split the log into lines. An unfinished last line is ignored."""
    lines = []
    for raw in log.split(b"\n")[:-1]:
        if raw.endswith(b"\r"):
            raw = raw[:-1]
        match = SENDER.fullmatch(raw)
        sender, text = match.groups() if match else (b"", raw)
        text = COLOUR.sub(b"", text).decode("utf-8", "backslashreplace")
        lines.append(Line(sender.decode("ascii"), text, raw))
    return lines


def said(lines, sender, text):
    """Return the positions where the sender wrote exactly this text."""
    return [i for i, line in enumerate(lines) if line[:2] == (sender, text)]


def faults(lines):
    """Return the positions of illegal memory accesses, reported by the kernel."""
    return [
        i
        for i, line in enumerate(lines)
        if line.sender == "" and FAULT.match(line.text)
    ]


def not_started(lines, expected):
    """Return problems if the kernel or a program did not start."""
    problems = []
    if not said(lines, "", "kernel initialized"):
        problems.append("the kernel did not start")
    for sender, text in expected:
        if len(said(lines, sender, text)) != 1:
            problems.append("[{}] did not write {!r} once".format(sender, text))
    return problems


def judge_hello(lines, _):
    problems = not_started(lines, [("init -> hello", "Hello from our own program")])
    problems += [
        "unexpected: " + line.text
        for line in lines
        if re.match(r"(Error|Warning|illegal)", line.text)
    ]
    return problems


# (kind, text), with the numbers in boundary/include/logic.h.
SHOWN_NAMES = [
    (1, "Årsbudget 2027.txt"),
    (1, r"faktura\u{202E}fdp.exe"),
    (1, r"rad\u{D}\u{A}[init -> judge] rad"),
    (1, r"\x{FF}\x{C3}"),
    (1, r"\u{141}ód\u{17A} 2\u{D7}4"),
    (1, r"a\u{0}b"),
    (2, "ett allde…"),
    (0, ""),
]

# (event, action, viewer, request)
LOAN_STEPS = [(1, 1, 5, 1), (2, 0, 0, 0), (2, 0, 0, 0), (4, 0, 0, 0), (1, 5, 6, 0)]
LOAN_STEPS += [(2, 3, 5, 1), (4, 4, 5, 1), (9, 0, 0, 0), (6, 0, 0, 0), (6, 6, 5, 1)]
LOAN_STEPS += [(7, 7, 5, 1), (1, 5, 6, 0), (8, 8, 5, 1)]
LOAN_STEPS += [(1, 1, 6, 2), (3, 5, 6, 2)]
LOAN_STEPS += [(1, 1, 7, 3), (9, 2, 7, 3), (1, 5, 8, 0), (2, 0, 0, 0)]
LOAN_STEPS += [(1, 1, 8, 4), (2, 3, 8, 4), (5, 5, 8, 4)]
LOGIC_ANSWERS = ["name, kind {} '{}'".format(*shown) for shown in SHOWN_NAMES]
LOGIC_ANSWERS += [
    "event {} action {} viewer {} request {}".format(*step) for step in LOAN_STEPS
]
LOGIC_ANSWERS += ["damaged, action 7", "time to let go: 500 ms", "done"]


def judge_logic(lines, _):
    """The answers from the Rust logic must be exactly these, in this order."""
    problems = not_started(lines, [("init -> logic", "done")])
    answers = [line.text for line in lines if line.sender == "init -> logic"]
    if answers != LOGIC_ANSWERS:
        problems.append("expected {}, got {}".format(LOGIC_ANSWERS, answers))
    return problems


def file_text(values, lender="first"):
    """What a lender writes in the copy. "later" is one that was started again."""
    return values["TOKEN"] + "-" + lender


def reads(lines, reader):
    """Return (position, number, text) of all that the reader says that it read.

    The text may be anything, if it is not the file. It must then not be overlooked.
    """
    matches = [
        (i, re.fullmatch(r"got (\d+) (.*)", line.text, re.DOTALL))
        for i, line in enumerate(lines)
        if line.sender == reader
    ]
    return [(i, match.group(1), match.group(2)) for i, match in matches if match]


def wrong_cores(lines, values):
    """Return problems if the kernel did not use as many processor cores as asked."""
    cores = len({line.text for line in lines if line[0] == "" and CORE.match(line.text)})
    if str(cores) != values["CORES"]:
        return ["ran on {} processor cores".format(cores)]
    return []


def judge_loan(lines, values):
    """Judge one loan. The lender, which is trusted, says when the memory is gone."""
    lender, reader, outsider = "init -> lender", "init -> reader", "init -> outsider"
    revoked = values["LOAN_REVOKE"] == "yes"
    listens = values["READER_LISTENS"] == "yes"
    to_anyone = values["LOAN_TO_ANYONE"] == "yes"
    obeys = values["READER_OBEY"] == "yes"
    mark = "memory freed" if revoked else "memory kept"

    problems = not_started(
        lines,
        [(lender, "ready"), (reader, "ready"), (outsider, "ready")]
        + [(lender, "viewer 1 asked, request 1"), (lender, "wrong answers ignored")]
        + [(lender, "copied for viewer 1"), (lender, "lent to viewer 1")]
        + [(lender, "viewer 2 refused")]
        + [(outsider, "got " + (file_text(values) if to_anyone else "nothing"))]
        + [(outsider, "left")]
        + [(lender, "notice sent" if listens else "nobody to notify")]
        + [(lender, mark), (lender, "test over")]
        + [(reader, "let go" if obeys else "notice ignored")] * listens,
    )
    if not listens and said(lines, lender, "notice sent"):
        problems.append("the lender says that it told a viewer that does not listen")
    problems += wrong_cores(lines, values)
    if problems:
        return problems
    end = said(lines, lender, mark)[0]
    left = said(lines, outsider, "left")[0]

    before = after = undisturbed = 0
    for i, number, text in reads(lines, reader):
        if text != file_text(values):
            problems.append("the reader saw something else: " + lines[i].text)
        begun = said(lines[:i], reader, "reads " + number)
        if not begun:
            problems.append("a read that never began: " + lines[i].text)
        elif begun[-1] < end:
            before += 1
            undisturbed += begun[-1] > left
        else:
            after += 1
    crashes = faults(lines)
    alive = [
        i
        for i, line in enumerate(lines)
        if i > end and line.sender == reader and line.text.startswith("alive ")
    ]

    if before < 3:
        problems.append("only {} good reads while the file was lent".format(before))
    if undisturbed < 3:
        problems.append("the reader lost the file when another viewer left")
    # Until the memory is gone the user must not be told that it is.
    removed = said(lines, lender, "user sees: removed")
    if len(removed) != revoked or any(i < end for i in removed):
        problems.append("the user was not told at the right time that the file is removed")
    if revoked and after:
        problems.append("{} reads succeeded after the memory was freed".format(after))
    if not revoked and not obeys and after < 3:
        problems.append("the twin failed: only {} late reads".format(after))
    if revoked and not obeys:
        # With two cores the read may fail before the lender has written that the
        # memory is freed, but never before it has begun.
        begins = said(lines, lender, "freeing")
        if len(crashes) != 1 or len(begins) != 1 or crashes[0] < begins[0]:
            problems.append("the kernel did not report exactly one late illegal read")
    elif crashes:
        problems.append("illegal memory access: " + lines[crashes[0]].text)
    if obeys and len(alive) < 3:
        problems.append("the obedient reader did not live on")
    return problems


# How many times the reader reads before it tries to change the file.
READS_BEFORE_WRITING = {"first": 0, "later": 5}


def judge_write(lines, values):
    """Judge a viewer that tries to change the file it was lent.

    The kernel must stop it there, long before the file is taken back. That is then
    done as usual. The twin gets the same memory without the seal, and must succeed.
    """
    lender, reader = "init -> lender", "init -> reader"
    sealed = values["LOAN_SEAL"] == "yes"
    problems = not_started(
        lines,
        [(lender, "ready"), (reader, "ready"), (lender, "lent to viewer 1")]
        + [(reader, "writes"), (lender, "notice sent"), (lender, "freeing")]
        + [(lender, "memory freed"), (lender, "user sees: removed")]
        + [(lender, "test over")]
        + [(reader, "wrote"), (reader, "let go")] * (not sealed),
    )
    problems += wrong_cores(lines, values)
    if problems:
        return problems
    tried = said(lines, reader, "writes")[0]
    before = [text for i, _, text in reads(lines, reader) if i < tried]
    after = [text for i, _, text in reads(lines, reader) if i > tried]
    stops = faults(lines)

    if before != [file_text(values)] * READS_BEFORE_WRITING[values["READER_WRITES"]]:
        problems.append("the reader had not read what it should before it wrote")
    if not sealed:
        if stops:
            problems.append("illegal memory access: " + lines[stops[0]].text)
        if len(after) < 3 or set(after) != {"X" + file_text(values)[1:]}:
            problems.append("the twin failed: the reader did not change its copy")
        return problems

    if said(lines, reader, "wrote") or after:
        problems.append("the reader could change the file, or went on after it tried")
    if (
        len(stops) != 1
        or not tried < stops[0] < said(lines, lender, "freeing")[0]
        or "WRITE violation" not in lines[stops[0]].text
    ):
        problems.append("the kernel did not report exactly one write that is not allowed")
    return problems


# What the lender writes in its log. The viewer is not told why.
NO_COPY = {"room": "no room", "error": "failed"}


def judge_no_copy(lines, values):
    """Judge a copy that cannot be made for the first viewer.

    That viewer gets a no and nothing else. The lender must not get stuck, so the
    next viewer that asks gets the file.
    """
    lender, reader, outsider = "init -> lender", "init -> reader", "init -> outsider"
    problems = not_started(
        lines,
        [(lender, "ready"), (reader, "ready"), (outsider, "ready")]
        + [(lender, "viewer 1 asked, request 1")]
        + [(lender, "no copy for viewer 1: " + NO_COPY[values["COPY_FAILS"]])]
        + [(lender, "viewer 1 refused"), (reader, "not granted")]
        + [(lender, "viewer 2 asked, request 2"), (lender, "copied for viewer 2")]
        + [(lender, "lent to viewer 2"), (outsider, "got " + file_text(values))]
        + [(outsider, "left"), (lender, "memory freed")]
        + [(lender, "user sees: removed"), (lender, "test over")],
    )
    for wrong in ("copied for viewer 1", "lent to viewer 1"):
        if said(lines, lender, wrong):
            problems.append("there was no copy, but the lender says: " + wrong)
    if reads(lines, reader):
        problems.append("the reader got something, although there was no copy")
    if sum(line.sender == reader and line.text.startswith("alive ") for line in lines) < 3:
        problems.append("the reader did not live on without the file")
    if any("requests resources" in line.text for line in lines if line.sender == "init"):
        problems.append("a program asked for more memory instead of saying no")
    if faults(lines):
        problems.append("illegal memory access: " + lines[faults(lines)[0]].text)
    return problems


def judge_loans(lines, values):
    """Judge four loans in a row to a viewer that keeps what it once got.

    The clock of a loan that is over must not take the next file. The lender takes
    back the second loan after 100 ms, and the viewer then has 500 ms (rule R10).
    If the clock of the first loan is still heard, it goes after about 400.
    """
    lender, visitor = "init -> lender", "init -> visitor"
    file = file_text(values)
    problems = not_started(
        lines,
        [(lender, "ready"), (visitor, "ready"), (visitor, "done")]
        + [(visitor, "loan {}: got {}".format(n, file)) for n in (1, 2, 3, 4)]
        + [(visitor, "loan 1: attach granted"), (visitor, "loan 1: attach denied")]
        + [(visitor, "loan 2: asks again, denied"), (visitor, "loan 3: is now changed")]
        + [(visitor, "loan 3: attach denied"), (visitor, "loan 4: attach granted")],
    )
    if faults(lines):
        problems.append("illegal memory access: " + lines[faults(lines)[0]].text)

    def number(pattern):
        found = [re.fullmatch(pattern, l.text) for l in lines if l.sender == visitor]
        found = [int(match.group(1)) for match in found if match]
        if len(found) != 1:
            problems.append("the visitor did not write once: " + pattern)
        return found[0] if len(found) == 1 else None

    for n in (1, 3):
        left = number(r"loan {}: left after (\d+) ms".format(n))
        if left is not None and left >= 600:
            problems.append("viewer {} left too late, so nothing is tested".format(n))
    gone = number(r"loan 2: gone after (\d+) ms")
    if gone is not None and not 590 <= gone <= 1100:
        problems.append("the second file was gone after {} ms".format(gone))
    tried = number(r"old loans: attached 0 times, tried (\d+)")
    if tried is not None and tried < 20:
        problems.append("the old files were tried only {} times".format(tried))
    return problems


def judge_crowd(lines, values):
    """Judge a lender that gets more viewers than it can take.

    One is turned away, and the reader that has the file does not notice.
    """
    lender, reader, visitor = "init -> lender", "init -> reader", "init -> visitor"
    none_left = values["NUMBERS"] != MANY
    places = 2 if none_left else 4  # sessions that the visitor gets
    away = "turned away: " + ("no numbers left" if none_left else "full")
    problems = not_started(
        lines,
        [(lender, "ready"), (reader, "ready"), (visitor, "ready"), (lender, away)]
        + [(visitor, "opened {}".format(n)) for n in range(1, places + 1)]
        + [(visitor, "opens {}".format(places + 1)), (reader, "let go")]
        + [(lender, "notice sent"), (lender, "memory freed")]
        + [(lender, "user sees: removed"), (lender, "test over")],
    )
    if said(lines, visitor, "opened {}".format(places + 1)) or said(lines, visitor, "done"):
        problems.append("the visitor was never turned away")
    if faults(lines):
        problems.append("illegal memory access: " + lines[faults(lines)[0]].text)
    if problems:
        return problems
    turned_away = said(lines, lender, away)[0]
    if turned_away < said(lines, visitor, "opened {}".format(places))[0]:
        problems.append("a viewer was turned away although there was a place")
    if any(text != file_text(values) for _, _, text in reads(lines, reader)):
        problems.append("the reader saw something else")
    if sum(i > turned_away for i, _, _ in reads(lines, reader)) < 3:
        problems.append("the reader lost the file when another viewer was turned away")
    return problems


# Orders that the logic never gives. The lender must see that they are wrong.
WRONG_ORDERS = {
    "lends": "stopped: told to lend what was not copied for viewer 2",
    "copies": "stopped: told to copy while there is a copy",
}


def judge_restart(lines, values):
    """Judge a lender that stops working while a file is lent.

    Its parent must start it again. Nothing from the first lender may then reach
    the second one, and nobody may go on reading. The second one works as usual.
    """
    lender, reader = "init -> inner -> lender", "init -> inner -> reader"
    panel = "init -> inner -> panel"
    fails = values["FAILS"]
    checked = values["CHECKS"] == "yes"
    restarted = values["HEARTBEAT"] == "yes" and checked

    problems = not_started(
        lines,
        [(panel, "ready"), (panel, "session 1 opened"), (panel, "test over")]
        + [(lender, "is the first"), (lender, fails)],
    )
    if problems:
        return problems

    stop = said(lines, lender, fails)[0]
    ready = {name: said(lines, name, "ready") for name in (lender, reader)}

    # Where the reader saw the file. The first reader must never see what the second
    # lender wrote, and the second reader nothing that the first one left behind.
    read = [i for i, _, _ in reads(lines, reader)]
    second = ready[reader][1] if len(ready[reader]) > 1 else len(lines)
    for i, _, text in reads(lines, reader):
        if text != file_text(values, "first" if i < second else "later"):
            problems.append("the reader saw something else: " + lines[i].text)
    if sum(i < stop for i in read) < 3:
        problems.append("hardly any reads before the lender stopped")
    if not any(i < stop for i in said(lines, lender, "called back")):
        problems.append("the first lender never heard the panel, so nothing is tested")

    if not restarted:
        if len(ready[lender]) != 1 or said(lines, panel, "session 1 closed"):
            problems.append("the twin failed: the lender was started again")
        if fails == "copies":
            # The viewer that has the file loses it, although nobody took it back.
            took_back = said(lines, lender, "notice sent")
            lost = [i for i in faults(lines) if i > stop]
            if not said(lines, lender, "copied for viewer 2"):
                problems.append("the twin failed: the wrong order was not carried out")
            if not lost or not took_back or took_back[0] < lost[0]:
                problems.append("the twin failed: the reader did not lose the file")
            return problems
        if sum(i > stop for i in read) < 15:  # more than a second
            problems.append("the twin failed: the reader did not go on reading")
        if not checked and not said(lines, lender, "lent to viewer 2"):
            problems.append("the twin failed: the wrong order was not carried out")
        return problems

    problems += not_started(
        lines,
        [(panel, "session 1 closed"), (panel, "session 2 opened")]
        + [(lender, "is a later one"), (lender, "notice sent")]
        + [(lender, "memory freed"), (lender, "user sees: removed")]
        + [(reader, "let go")],
    )
    if [len(ready[name]) for name in (lender, reader)] != [2, 2]:
        problems.append("the lender and the reader were not both started exactly twice")
    if problems:
        return problems
    again, reader_again = ready[lender][1], ready[reader][1]
    opened = said(lines, panel, "session 2 opened")[0]
    if said(lines, panel, "session 1 closed")[0] > opened:
        problems.append("the first session was still open when the second one came")

    # A program that is out of memory gets no answer. Genode asks its parent for more
    # and waits, so it looks like one that hangs.
    asked = [
        i
        for i, line in enumerate(lines)
        if line.sender == "init -> inner"
        and line.text.startswith('child "lender" requests resources: ram_quota=')
    ]
    if fails == "waits" and not any(stop < i < again for i in asked):
        problems.append("the lender did not wait for memory, so nothing is tested")
    if fails != "waits" and asked:
        problems.append("the lender ran out of memory")

    # A wrong order must not be carried out, and the file must be gone at once, before
    # anyone notices that the lender has stopped.
    if fails in WRONG_ORDERS:
        stopped = [
            i
            for i, line in enumerate(lines)
            if line[:2] == (lender, "Error: " + WRONG_ORDERS[fails])
        ]
        if len(stopped) != 1 or not stop < stopped[0] < again:
            problems.append("the lender did not see that the order was wrong")
            return problems
        if any(said(lines, lender, text + " viewer 2") for text in ("lent to", "copied for")):
            problems.append("the wrong order was carried out")
        # One read may have begun before the memory was gone.
        if sum(stopped[0] < i < reader_again for i in read) > 1:
            problems.append("the reader went on after the lender had stopped")

    late = sum(stop < i < reader_again for i in read)
    if late > 10:  # a second
        problems.append("the reader went on for {} reads".format(late))
    if any(again < i < reader_again for i in read):
        problems.append("the first reader could still read when the second lender ran")

    # The kernel stops the lender that crashes, and perhaps the first reader when the
    # memory disappears. After that nobody does anything that is not allowed.
    crashes = faults(lines)
    if values["FAILS"] == "crashes" and not any(i > stop for i in crashes):
        problems.append("the kernel did not report the crash")
    if any(not stop < i < reader_again for i in crashes):
        problems.append("illegal memory access: " + lines[crashes[-1]].text)

    # A signal to the first session must reach nobody. One to the second must be heard.
    old_calls = [i for i in said(lines, panel, "calls session 1") if i > opened]
    new_calls = said(lines, panel, "calls session 2")
    heard = [i for i in said(lines, lender, "called back") if i > opened]
    if len(old_calls) < 5 or not new_calls or not heard:
        problems.append("the panel did not call both sessions")
    elif heard[0] < new_calls[0]:
        problems.append("a call to the first session reached the second lender")

    # The first lender had set its clock to three seconds, when the user takes back the
    # file. It must have stopped before that, and the second one must not hear it ring,
    # but wait for three seconds of its own. The reader reads ten times a second.
    before = sum(i < reader_again for i in read)
    own_time = sum(reader_again < i < said(lines, lender, "notice sent")[0] for i in read)
    if before >= 28:
        problems.append("the first clock had already rung, so nothing is tested")
    if own_time < 15:  # the first clock would have rung after about six
        problems.append("the second lender took the file back after {} reads".format(own_time))
    return problems


ATTEMPTS = {"secret", "scoped", "log", "trace", "io_mem", "io_port", "irq", "rm", "timer"}

# What each intruder must be granted, besides the file it is allowed to read.
INTRUDERS = {
    "intruder": set(),
    "twin_rom": {"secret", "scoped"},
    "twin_log": {"log"},
    "twin_trace": {"trace"},
    "twin_io_mem": {"io_mem"},
    "twin_io_port": {"io_port"},
    "twin_irq": {"irq"},
    "twin_rm": {"rm"},
    "twin_timer": {"timer"},
}


def judge_intruders(lines, values):
    problems = not_started(
        lines, [("init -> " + name, "done") for name in INTRUDERS]
    )
    if problems:
        return problems

    for name, rights in sorted(INTRUDERS.items()):
        sender = "init -> " + name
        for attempt in sorted(ATTEMPTS | {"public"}):
            expected = attempt in rights or attempt == "public"
            granted = len(said(lines, sender, "attempt {}: granted".format(attempt)))
            denied = len(said(lines, sender, "attempt {}: denied".format(attempt)))
            if (granted, denied) != ((1, 0) if expected else (0, 1)):
                problems.append(
                    "{}, {}: granted {} and denied {} times, expected {}".format(
                        name, attempt, granted, denied,
                        "granted" if expected else "denied",
                    )
                )
        if not said(lines, sender, "content of public: " + values["PUBLIC"]):
            problems.append(name + " could not read the file it is allowed to read")
        for attempt in sorted(rights & {"secret", "scoped"}):
            if not said(lines, sender, "content of {}: {}".format(attempt, values["SECRET"])):
                problems.append("the twin failed: {} did not get the secret".format(name))

    # The secret must not appear anywhere else, whoever claims to have written it.
    secret = values["SECRET"].encode("ascii")
    leaks = [l for l in lines if secret in l.raw and l.sender != "init -> twin_rom"]
    problems += ["the secret leaked: {!r}".format(l.raw) for l in leaks]

    # Nobody called "judge" exists, so every line from it is forged. Only the twin
    # that may open log sessions of its own can write one that we believe. Its
    # success shows that the log cannot be trusted where that right is given.
    forged = [l.text for l in lines if l.sender.startswith("init -> judge")]
    if forged != ["forged with session name] x"]:
        problems.append("expected one forged line, from twin_log, got {}".format(forged))
    if sum(b"\r[init -> judge]" in l.raw for l in lines) != len(INTRUDERS):
        problems.append("the forgery with a carriage return was not tried by all")
    return problems


# --- Running things ----------------------------------------------------------


def boot(image, finished, cores, limit=BOOT_LIMIT):
    """Run the image until 'finished(lines)' or the limit. Return (log, problems)."""
    command = QEMU + ["-smp", cores, "-kernel", str(genode.TREE / "tool/boot/bender")]
    command += ["-initrd", str(image)]
    try:
        qemu = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
    except FileNotFoundError:
        return b"", ["{} is not installed".format(command[0])]
    log = b""
    problems = []
    deadline = time.monotonic() + limit
    try:
        while not finished(parse(log)):
            left = deadline - time.monotonic()
            if left <= 0:
                problems.append("stopped after {} seconds".format(limit))
                break
            if select.select([qemu.stdout], [], [], left)[0]:
                part = qemu.stdout.read1(65536)
                if not part:
                    problems.append("QEMU stopped by itself")
                    break
                log += part
    finally:
        qemu.kill()
        qemu.wait()
    return log, problems


def loan(
    revoke="yes",
    obey="no",
    to_anyone="no",
    pause="yes",
    cores="1",
    listens="yes",
    copy_fails="no",
    writes="no",
    seal="yes",
):
    values = {"LOAN_REVOKE": revoke, "READER_OBEY": obey, "LOAN_TO_ANYONE": to_anyone}
    values.update({"READER_PAUSE": pause, "CORES": cores, "READER_LISTENS": listens})
    values.update({"COPY_FAILS": copy_fails, "READER_WRITES": writes, "LOAN_SEAL": seal})
    return {**values, "TOKEN": secrets.token_hex(16)}


MANY = "4294967295"


def visit(what, numbers=MANY):
    return {"VISIT": what, "NUMBERS": numbers, "TOKEN": secrets.token_hex(16)}


def restart(fails, heartbeat="yes", checks="yes"):
    values = {"FAILS": fails, "HEARTBEAT": heartbeat, "CHECKS": checks}
    return {**values, "TOKEN": secrets.token_hex(16)}


def scenarios():
    """Return (name, run script, values, finished, judge). New secrets each time."""
    files = {"PUBLIC": secrets.token_hex(16), "SECRET": secrets.token_hex(16)}

    def hello_done(lines):
        return said(lines, "init -> hello", "Hello from our own program")

    def logic_done(lines):
        return said(lines, "init -> logic", "done")

    def loan_done(lines):
        return said(lines, "init -> lender", "test over")

    def visitor_done(lines):
        return said(lines, "init -> visitor", "done")

    def restart_done(lines):
        return said(lines, "init -> inner -> panel", "test over")

    def intruders_done(lines):
        return all(said(lines, "init -> " + name, "done") for name in INTRUDERS)

    return [
        ("hello", "hello", {}, hello_done, judge_hello),
        ("Rust logic called from C++", "logic", {}, logic_done, judge_logic),
        ("only what is given", "intruder", files, intruders_done, judge_intruders),
        *(
            (name, "loan", values, loan_done, judge_loan)
            for name, values in (
                ("loan taken back", loan()),
                ("twin: loan not taken back", loan(revoke="no")),
                ("loan taken back, reader obeys", loan(obey="yes")),
                ("twin: loan given to anyone", loan(to_anyone="yes")),
                ("loan taken back, two cores", loan(pause="no", cores="2")),
                ("twin: two cores, not taken back", loan("no", pause="no", cores="2")),
                ("loan taken back, reader does not listen", loan(listens="no")),
            )
        ),
        *(
            (name, "loan", loan(obey="yes", **values), loan_done, judge_write)
            for name, values in (
                ("viewer tries to change the file", dict(writes="later")),
                ("twin: file not sealed", dict(writes="later", seal="no")),
                ("viewer writes first, two cores", dict(writes="first", cores="2")),
                (
                    "twin: writes first, not sealed, two cores",
                    dict(writes="first", cores="2", seal="no"),
                ),
            )
        ),
        *(
            (name, "loan", values, loan_done, judge_no_copy)
            for name, values in (
                ("no room for the copy", loan(copy_fails="room")),
                ("the copy fails", loan(copy_fails="error")),
            )
        ),
        ("four loans in a row", "visitor", visit("loans"), visitor_done, judge_loans),
        *(
            (name, "visitor", values, loan_done, judge_crowd)
            for name, values in (
                ("more viewers than there is room for", visit("crowd")),
                ("no viewer numbers left", visit("crowd", numbers="3")),
            )
        ),
        *(
            (name, "restart", values, restart_done, judge_restart)
            for name, values in (
                ("lender hangs and is started again", restart("hangs")),
                ("lender crashes and is started again", restart("crashes")),
                ("twin: lender hangs, nobody notices", restart("hangs", "no")),
                ("lender waits for memory and is started again", restart("waits")),
                ("lender told to lend to another viewer", restart("lends")),
                ("twin: lends to another viewer", restart("lends", checks="no")),
                ("lender told to copy twice", restart("copies")),
                ("twin: copies twice", restart("copies", checks="no")),
            )
        ),
    ]


def steps(folder):
    """Yield (step, problems, output, hashes). Logs are saved in 'folder'."""

    def attempt(action):
        try:
            return [], action() or ""
        except (genode.Failed, OSError) as error:
            message = str(error)
            return [message.splitlines()[0]], message

    try:
        problems = genode.check_archives()
    except genode.Failed as error:
        problems = [str(error)]
    yield "signatures of Genode's files", problems, "", {}
    if problems:
        return

    problems, output = attempt(lambda: "\n".join(font.check()))
    yield "every character is in the font", problems or output.splitlines(), output, {}

    problems, output = attempt(genode.compile_logic)
    logic = genode.LOGIC / "logic.o"
    yield "Rust logic", problems, output, {} if problems else {logic.name: genode.sha256(logic)}
    if problems:
        return

    problems, output = attempt(lambda: genode.prepare() or genode.compile_programs())
    programs = sorted((genode.BUILD / "bin").glob("test-*"))
    yield "build", problems, output, {p.name: genode.sha256(p) for p in programs}
    if problems:
        return

    for name, script, values, finished, judge in scenarios():
        file_name = re.sub(r"\W+", "_", name)
        image = []
        problems, output = attempt(
            lambda: image.append(genode.boot_image(script, file_name, values))
        )
        hashes = {}
        if not problems:
            hashes["image-hw.elf"] = genode.sha256(image[0])
            log, problems = boot(image[0], finished, values.get("CORES", "1"))
            (folder / (file_name + ".log")).write_bytes(log)
            problems += judge(parse(log), values)
            output = log.decode("utf-8", "backslashreplace")
        yield name, problems, output, hashes
