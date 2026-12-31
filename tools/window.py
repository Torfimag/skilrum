"""Checks of the document viewer: what it shows, and what it can reach.

"viewer" is the real program, except where a test program has taken its place to play
one that somebody has taken over. The file broker is played by a test program. Fonts,
drawing and the screen are done by the same programs as in Sculpt OS.
"""

import random
import re
import secrets
import string

import genode
import screen
from lines import faults, not_started, said

DESK = "init -> desk"
BROKER, VIEWER = "init -> inner -> broker", "init -> inner -> viewer"

# The place to point at to go down.
DOWN = "x: 300 | y: 470"

# What the viewer cannot read as text, and how it must show that. The rest of the row
# is there because all of it has to be read.
ODD_BYTES = b"\xff\xe2\x80\xae\x000123456789abc"
ODD_BYTES_SHOWN = r"\x{FF}\u{202E}\u{0}0123456789abc"

MAX_FILE = 1024 * 1024
TAKES_BACK_MS = 15000  # long enough for the first picture, also on a slow computer


# What the run scripts give each program besides memory: how much processor time it gets
# when others need it, and which processors. The rights map must say the same.
PROCESSORS = {"viewer": "Lägst | Bara den sista", "broker": "Vanlig | Alla"}


def limits(rights_map, program):
    """Return the memory and the capabilities that the rights map gives a program."""
    pattern = r"^\| {} \| (\d+M) \| (\d+) \| {} \|"
    pattern = pattern.format(program, re.escape(PROCESSORS[program]))
    row = re.search(pattern, rights_map, re.M)
    if not row:
        raise ValueError("cannot read the limits of {} in the rights map".format(program))
    name = program.upper()
    return {name + "_RAM": row.group(1), name + "_CAPS": row.group(2)}


# --- Decisions. No side effects, so they can be tested. ----------------------


def disturbed(lines):
    """Return problems that must never be there, whatever the viewer shows."""
    problems = ["illegal memory access: " + lines[i].text for i in faults(lines)[:1]]
    asked = 'child "viewer" requests resources'
    if any(l.sender == "init -> inner" and l.text.startswith(asked) for l in lines):
        problems.append("the viewer needs more than the rights map gives it")
    return problems


def judge_shown(lines, values):
    """Judge a file that is shown. The text is read from the picture of the screen."""
    size = len(values["FILE"])
    problems = not_started(
        lines,
        [(BROKER, "ready"), (BROKER, "lent a file"), (DESK, "ready"), (DESK, "done")]
        + [(VIEWER, "shows a file of {} bytes".format(size))],
    )
    problems += disturbed(lines)

    # The broker sees a name that the system has put there, and nothing about the file.
    asked = [l.text for l in lines if l.sender == BROKER and l.text.startswith("asked")]
    pattern = r'asked with label="viewer", ram_quota=\d+, cap_quota=\d+'
    if len(asked) != 1 or not re.fullmatch(pattern, asked[0]):
        problems.append("the viewer asked in another way: {}".format(asked))

    found = screen.pictures(lines, DESK)
    for name, (first, expected) in values["EXPECTED"].items():
        if name not in found:
            problems.append("there is no picture " + name)
        elif screen.read(found[name], first) != expected:
            text = screen.read(found[name], first)
            problems.append("picture {}: expected {}, got {}".format(name, expected, text))
    return problems


def judge_taken_back(lines, values):
    """Judge a viewer that loses its file while it shows it. It must live on without."""
    problems = judge_shown(lines, values)
    problems += not_started(
        lines,
        [(BROKER, "notice sent"), (VIEWER, "let go of the file")]
        + [(BROKER, "memory freed")],
    )
    after = screen.pictures(lines, DESK).get("after")
    if not after:
        return problems + ["there is no picture after"]
    if problems:
        return problems
    if screen.rows_with_text(after) != [0]:
        problems.append("the window does not have just one row with a message")
    order = [(DESK, "end before"), (BROKER, "notice sent"), (VIEWER, "let go of the file")]
    order += [(BROKER, "memory freed"), (DESK, "end after")]
    places = [said(lines, *what)[0] for what in order]
    if places != sorted(places):
        problems.append("things did not happen in the right order, so nothing is tested")
    return problems


NO_FILE = {
    "nothing": "has no file to show: No file.",
    "nobody": "has no file to show: No file.",
    "lie": "has no file to show: The file could not be read.",
}


def judge_no_file(lines, values):
    """Judge a viewer that gets a no, or a copy that is not what it says."""
    problems = not_started(
        lines,
        [(BROKER, "ready"), (VIEWER, NO_FILE[values["GIVES"]])]
        + [(DESK, "ready"), (DESK, "done")],
    )
    problems += disturbed(lines)
    picture = screen.pictures(lines, DESK).get("only")
    if not picture or screen.rows_with_text(picture) != [0]:
        problems.append("the window does not have just one row with a message")
    return problems


def judge_keys(lines, values):
    """Judge what input reaches a program in the place of the viewer (rule R19).

    Without focus it sees the pointer and nothing else. The twin may have the focus,
    and must get what is typed with the button held in its window and after the click.
    """
    problems = not_started(
        lines, [(VIEWER, "ready"), (DESK, "ready"), (DESK, "done")]
    )
    got = [l.text[4:] for l in lines if l.sender == VIEWER and l.text.startswith("got ")]
    keys = "".join(text[4:] for text in got if text.startswith("key "))
    other = [text for text in got if not text.startswith(("key ", "pointer "))]

    # The last thing that happens is that the pointer moves here.
    if not got or got[-1] != "pointer 140 100":
        problems.append("the pointer did not reach the window, so nothing is tested")
    if values["FOCUS"] == "none":
        if keys:
            problems.append("the viewer got the keys " + keys)
        if other:
            # Good news, but then the manual is wrong and the viewer can be simpler.
            problems.append("the viewer got more than the pointer: {}".format(other))
        return problems
    typed = values["TYPED"]
    if keys != typed[len(typed) // 2 :] or other != ["button", "wheel -7"]:
        problems.append("the twin failed: got the keys {!r} and {}".format(keys, other))
    return problems


# What the program is allowed to do at the font server of the viewer, and at the twin.
FONT_RIGHTS = {"no": {"read"}}
FONT_RIGHTS["yes"] = FONT_RIGHTS["no"] | {"create", "folder", "delete"}
FONT_ATTEMPTS = FONT_RIGHTS["yes"] | {"write"}


def judge_fonts(lines, values):
    """Judge a program in the place of the viewer that tries to change the fonts."""
    opened = values["OPEN"]
    problems = not_started(lines, [(VIEWER, "done")])
    for attempt in sorted(FONT_ATTEMPTS):
        answer = "granted" if attempt in FONT_RIGHTS[opened] else "denied"
        expected = "attempt {}: {}".format(attempt, answer)
        if len(said(lines, VIEWER, expected)) != 1:
            problems.append("not found once: " + expected)
    return problems


# --- Running things ----------------------------------------------------------


def show(steps, file, expected=None, gives="file", takes_back=0):
    """Return the values for a scenario where the viewer is to show a file."""
    path = genode.BUILD / "content-{}".format(secrets.token_hex(4))
    path.write_bytes(file)
    values = {"CONTENT": str(path), "LENGTH": str(len(file)), "GIVES": gives}
    values.update({"TAKES_BACK": str(takes_back), "FOCUS": "none"})
    values["STEPS"] = "".join("\n    + " + step for step in steps)
    rights_map = (genode.ROOT / "docs/rattighetskarta.md").read_text("utf-8")
    values.update(limits(rights_map, "viewer"))
    return {**values, "FILE": file, "EXPECTED": expected or {}}


def long_file(end):
    """Return a file of exactly the longest length, with 'end' last.

    Most of it is lines of the usual length. Some is bytes that can be anything.
    """
    odd = bytes(random.randrange(256) for _ in range(64 * 1024)) + b"\n"
    left = MAX_FILE - len(end) - len(odd)
    lines = (secrets.token_hex(39) + "\n" for _ in range(left // 79 + 1))
    return "".join(lines).encode()[:left] + odd + end


def scenarios():
    """Return (name, run script, values, finished, judge). New secrets each time."""

    def desk_done(lines):
        return said(lines, DESK, "done")

    def viewer_done(lines):
        return said(lines, VIEWER, "done")

    first, last = secrets.token_hex(16), secrets.token_hex(16)
    picture = "picture | name: {}".format
    at_the_end = screen.ROWS - len(screen.SIGNS) - 1  # the row where the page begins

    def typed():
        return "".join(secrets.choice(string.ascii_lowercase) for _ in range(16))

    return [
        (
            "viewer shows a file",
            "viewer",
            show([picture("only")], screen.page(first.encode()), {"only": (0, first)}),
            desk_done,
            judge_shown,
        ),
        (
            "viewer shows what is not text as codes",
            "viewer",
            show([picture("only")], screen.page(ODD_BYTES), {"only": (0, ODD_BYTES_SHOWN)}),
            desk_done,
            judge_shown,
        ),
        (
            "viewer goes to the end of a megabyte",
            "viewer",
            show(
                [picture("start"), "point | " + DOWN, "wait | ms: 3000"]
                + [picture("end") + " | new: yes"],
                long_file(screen.page(last.encode())),
                {"end": (at_the_end, last)},
            ),
            desk_done,
            judge_shown,
        ),
        (
            "file taken back from the viewer",
            "viewer",
            show(
                [picture("before"), picture("after") + " | new: yes", "wait | ms: 1500"],
                screen.page(first.encode()),
                {"before": (0, first)},
                takes_back=TAKES_BACK_MS,
            ),
            desk_done,
            judge_taken_back,
        ),
        *(
            (
                name,
                "viewer",
                show([picture("only")], screen.page(first.encode()), gives=gives),
                desk_done,
                judge_no_file,
            )
            for name, gives in (
                ("viewer gets no file", "nothing"),
                ("viewer gets no session", "nobody"),
                ("viewer gets a copy with a false length", "lie"),
            )
        ),
        *(
            (name, "keys", {"FOCUS": focus, "TYPED": typed()}, desk_done, judge_keys)
            for name, focus in (
                ("no keys to the viewer", "none"),
                ("twin: the viewer may have the focus", "click"),
            )
        ),
        *(
            (name, "fonts", {"OPEN": opened, "FOCUS": "none"}, viewer_done, judge_fonts)
            for name, opened in (
                ("viewer tries to change the fonts", "no"),
                ("twin: font server that can be changed", "yes"),
            )
        ),
    ]
