"""Errors that the rule check must find. There are two kinds.

Planted errors, one or more for each thing that the check is to see. They are put in the real
configuration and in Genode's real report, never in something that was written to be judged. A
planted error counts only if it could be put in at exactly one place, and if the check is red
for the reason that is given here.

Small changes, one for each word in the configuration, in Genode's report and in the kernel's
list of threads, and for each cell in the map. Nobody has chosen them, so they also find what
nobody thought of. Those that say nothing about who gets what are listed here, and the list
must be exactly right.
"""

import re
from typing import NamedTuple

import rights


class Error(NamedTuple):
    what: str
    where: str  # "map", "outer", "inner" or "threads"
    program: str  # where in the file, or "" for outside of every program
    old: str
    new: str
    reason: tuple  # words that must be in the same problem


ROUTE = "  + route"


def more(what, where, program, rule, *reason):
    """A program gets one more rule."""
    new = ROUTE + "\n    + " + rule
    return Error(what, where, program, ROUTE, new, (program + ":", *reason))


CONFIGURATION = [
    # services
    more("broker may draw", "inner", "broker", "service Gui | + parent | label: broker",
        "more than the map says", "Gui"),
    more("broker may ask its parent for anything", "inner", "broker", "any-service | + parent",
        "open to anything"),
    more("viewer may ask any program for its files", "inner", "viewer",
        "service ROM | + any-child", "open to anything"),
    more("inner has its own memory maps", "outer", "inner", "service RM | + parent",
        "more than the map says", "RM"),
    Error("viewer may open more logs", "inner", "viewer", "LOG | unscoped_label: viewer |",
        "LOG |", ("viewer:", "more than the map says", "LOG with any name")),
    Error("viewer has no window", "inner", "viewer",
        "    + service Gui | + parent | label: viewer\n", "",
        ("viewer:", "less than the map says", "Gui")),
    Error("inner hands on any window", "outer", "inner", "Gui | label: viewer |", "Gui |",
        ("inner:", "more than the map says", "Gui with any name")),
    Error("two answers to one question", "inner", "broker", "Timer | + parent | label: broker",
        "Timer | + parent | label: broker | + child viewer", ("broker:", "cannot judge")),
    Error("a rule for all programs", "inner", "", "config | prio_levels: 2",
        "config | prio_levels: 2\n+ default-route | + any-service | + parent",
        ("default-route",)),
    # the file system
    more("viewer reaches the folder", "inner", "viewer",
        "service File_system | label: documents -> / | + parent | label: broker -> /",
        "more than the map says", "File_system", "documents"),
    more("broker reaches another folder", "inner", "broker",
        "service File_system | label: other -> / | + parent | label: other -> /",
        "more than the map says", "File_system", "other"),
    Error("broker does not reach the folder", "inner", "broker",
        "    + service File_system | label: documents -> / | + parent | label: broker -> /\n",
        "", ("broker:", "less than the map says", "File_system")),
    Error("the folder can be changed", "outer", "documents", "ram: 16M | writeable: no",
        "ram: 16M | writeable: yes", ("documents:", "more", "writeable: yes")),
    Error("nobody says that the folder is only for reading", "outer", "documents",
        "ram: 16M | writeable: no", "ram: 16M", ("documents:", "less", "writeable: no")),
    Error("broker may change the folder", "outer", "documents", "root: /",
        "root: / | writeable: yes", ("documents:", "more", "policy")),
    Error("the file server lets in everybody", "outer", "documents", "+ policy |",
        "+ default-policy | root: /\n    + policy |", ("documents:", "more", "default-policy")),
    Error("the disk can be changed", "outer", "disk", "writeable: no", "writeable: yes",
        ("disk:", "more", "writeable: yes")),
    # the clock
    Error("broker has the clock of another program", "inner", "broker",
        "Timer | + parent | label: broker", "Timer | + parent | label: viewer",
        ("broker:", "more than the map says", "Timer", "viewer")),
    more("the font server has a clock", "inner", "viewer_font",
        "service Timer | + parent | label: viewer_font", "more than the map says", "Timer"),
    # files of the programs, and who may ask for the user's file
    more("broker reaches another file", "inner", "broker",
        "service ROM | label_last: viewer | + parent", "more than the map says", "ROM",
        "viewer"),
    more("broker reaches every file", "inner", "broker", "service ROM | + parent",
        "more than the map says", "ROM with any name"),
    more("the font server can ask for the user's file", "inner", "viewer_font",
        "service ROM | label: file | + child broker | label: viewer", "more than the map says",
        "ROM", "broker"),
    Error("viewer says another name to broker", "inner", "viewer",
        "+ child broker | label: viewer", "+ child broker",
        ("viewer:", "more than the map says", "file")),
    Error("broker is another program", "inner", "broker", "+ binary broker", "+ binary viewer",
        ("broker:", "is the program")),
    # quotas
    *(
        Error(
            "{} has another {}".format(program, word),
            "inner",
            program,
            old,
            new,
            (program + ":", word, "the map says"),
        )
        for program, word, old, new in (
            ("broker", "ram", "ram: 3M", "ram: 4M"),
            ("broker", "caps", "caps: 120", "caps: 100"),
            ("viewer", "ram", "ram: 12M", "ram: 13M"),
            ("viewer", "caps", "caps: 400", "caps: 401"),
            ("viewer_font", "ram", "ram: 4M", "ram: 5M"),
        )
    ),
    Error("inner has more memory", "outer", "inner", "ram: 64M", "ram: 65M", ("inner:", "ram")),
    Error("broker has the quota written in another way", "inner", "broker", "ram: 3M",
        "ram: 3M\n  + resource RAM | quantum: 9M", ("broker:", "cannot judge", "resource")),
    # other ways to the documents
    more("the screen reaches the folder", "outer", "nitpicker",
        "service File_system | + child documents", "more than the map says", "documents"),
    more("the clock reaches the disk", "outer", "timer", "service Block | + child disk",
        "more than the map says", "disk"),
    more("the screen reaches the image", "outer", "nitpicker",
        "service ROM | label_last: folder.raw | + parent", "more than the map says",
        "folder.raw"),
    more("inner reaches the image", "outer", "inner",
        "service ROM | label_last: folder.raw | + parent", "more than the map says",
        "folder.raw"),
    Error("one more program around inner", "outer", "", "\n+ start disk |",
        "\n+ start spy | caps: 100 | ram: 1M\n  + route | + service Block | + child disk"
        "\n+ start disk |",
        ("starts more than the map says", "spy")),
    Error("one more program in inner", "inner", "", "\n+ start viewer_font |",
        "\n+ start spy | caps: 100 | ram: 1M\n+ start viewer_font |",
        ("starts more than the map says", "spy")),
    Error("the font server does not start", "inner", "", "\n+ start viewer_font |",
        "\n+ start fonts |", ("starts less than the map says", "viewer_font")),
    # is somebody watching
    Error("nobody watches broker", "inner", "broker",
        "  + heartbeat | restart_after_skipped: 2\n", "", ("broker:", "is watched")),
    Error("nobody watches viewer", "inner", "viewer",
        "  + heartbeat | restart_after_skipped: 20\n", "", ("viewer:", "is watched")),
    Error("broker is watched but never started again", "inner", "broker",
        "restart_after_skipped: 2", "restart_after_skiped: 2", ("broker:", "is watched")),
    Error("inner never asks", "inner", "", "+ heartbeat | rate_ms: 100\n", "",
        ("are alive as []",)),
    Error("inner seldom asks", "inner", "", "rate_ms: 100\n", "rate_ms: 1000\n",
        ("are alive as", "1000")),
    # one processor for the viewer (BR203)
    Error("viewer is not locked", "inner", "viewer", "  + affinity | xpos: 63 | ypos: 1\n", "",
        ("viewer:", "not locked")),
    Error("the lock is in words that Genode does not know", "inner", "viewer",
        "xpos: 63 | ypos: 1", "x: 63 | y: 1", ("viewer:", "does not know the word")),
    Error("half of the lock is in words that Genode does not know", "inner", "viewer",
        "xpos: 63 | ypos: 1", "xpos: 63 | y: 1", ("viewer:", "does not know the word")),
    Error("viewer has another processor", "inner", "viewer", "xpos: 63", "xpos: 0",
        ("viewer:", "not locked to just the last")),
    Error("viewer has both halves of a core", "inner", "viewer", "xpos: 63 | ypos: 1",
        "xpos: 63 | ypos: 0 | width: 1 | height: 2",
        ("viewer:", "not locked to just the last")),
    Error("viewer has both rows", "inner", "viewer", "xpos: 63 | ypos: 1", "xpos: 63",
        ("viewer:", "not locked to just the last")),
    Error("the map of processors has one row", "inner", "", "width: 64 | height: 2",
        "width: 64 | height: 1", ("has the processors", "'h': 1")),
    Error("there is no map of processors", "inner", "",
        "+ affinity-space | width: 64 | height: 2\n", "",
        ("has the processors as they are",)),
    # processor time
    Error("viewer has as much time as the others", "inner", "viewer", " | priority: -1", "",
        ("viewer:", "priority")),
    Error("broker has the least time", "inner", "broker", "ram: 3M", "ram: 3M | priority: -1",
        ("broker:", "priority")),
    Error("there is no order between the programs", "inner", "", "config | prio_levels: 2",
        "config", ("viewer:", "priority")),
    # fonts
    Error("the font server has another file", "inner", "viewer_font",
        "      + rom VeraMono.ttf\n", "      + rom VeraMono.ttf\n      + rom viewer\n",
        ("viewer_font:", "more", "rom | name: viewer")),
    Error("the font server has another file system", "inner", "viewer_font",
        "      + rom VeraMono.ttf\n", "      + rom VeraMono.ttf\n      + fs\n",
        ("viewer_font:", "more than the map says: fs")),
    Error("the fonts can be changed", "inner", "viewer_font", "root: /font",
        "root: /font | writeable: yes", ("viewer_font:", "more", "writeable: yes")),
    Error("the font server lets in broker", "inner", "viewer_font", "    + policy |",
        "    + policy | label_prefix: broker | root: /font\n    + policy |",
        ("viewer_font:", "more", "label_prefix: broker")),
    # the screen
    Error("viewer gets the keys", "outer", "nitpicker", "focus: none", "focus: click",
        ("nitpicker:", "more", "focus: click")),
    Error("nobody says who gets the keys", "outer", "nitpicker", " | focus: none", "",
        ("nitpicker:", "less", "focus: none")),
    Error("viewer's window is higher up", "outer", "nitpicker", "layer: 3", "layer: 1",
        ("nitpicker:", "more", "layer: 1")),
    Error("somebody more takes pictures of the screen", "outer", "nitpicker",
        "+ capture | + default-policy",
        "+ capture | + default-policy | + policy | label: inner -> viewer",
        ("nitpicker:", "more", "policy")),
    Error("everybody gets a window", "outer", "nitpicker", "    + policy |",
        "    + default-policy | domain: viewer\n    + policy |",
        ("nitpicker:", "more", "default-policy")),
    # what Genode skips
    Error("a word that is spelled wrong", "inner", "viewer", "Gui | + parent | label: viewer",
        "Gui | + parent | lable: viewer", ("viewer:", "cannot judge")),
    Error("something that is switched off", "inner", "viewer", "  + route", "  x route",
        ("switched off",)),
    Error("viewer manages the computer", "inner", "viewer", "ram: 12M",
        "ram: 12M | managing_system: yes", ("viewer:", "cannot judge", "managing_system")),
    Error("broker has a setting that is not in the map", "inner", "broker",
        "take_back_after_ms: 0", "take_back_after_ms: 0 | trust: all",
        ("broker:", "trust: all", "the map says")),
    # the map itself
    Error("a right is not in the map", "map", "",
        "| broker | Timer | allt | timer | 1 | Klocka | Ta tillbaka i tid |\n", "",
        ("broker:", "more than the map says", "Timer")),
    Error("a right is only in the map", "map", "", "| broker | Timer |",
        "| broker | PD | `helper` | kärnan | 1 | x | x |\n| broker | Timer |",
        ("broker:", "less than the map says", "helper")),
    Error("the map gives viewer a picture of the screen", "map", "", "| broker | Timer |",
        "| viewer | Capture | allt | nitpicker | 1 | x | x |\n| broker | Timer |",
        ("other services than it says", "Capture")),
    Error("the map has a setting that is not there", "map", "", "| disk | `writeable` |",
        "| disk | `secret` | yes | x |\n| disk | `writeable` |",
        ("nobody looks at", "disk secret")),
    Error("the map does not say who gets the keys", "map", "",
        "| nitpicker | `focus` för viewer |", "| nitpicker | `foucs` för viewer |",
        ("does not say", "focus")),
    Error("the map has another limit", "map", "", "| broker | 3M | 120 |",
        "| broker | 2M | 120 |", ("broker:", "ram", "2M")),
    Error("a table in the map has another heading", "map", "",
        "| Program | Filer |\n|---|---|\n| viewer", "| Program | Fil |\n|---|---|\n| viewer",
        ("unknown heading",)),
]

SESSION = '    + session {} | state: OK | label: {} | + args | : writeable=0, label="{}"\n'


def asks(what, where, program, service, told, asked, *reason):
    """A program in a report has asked for one more thing."""
    new = "  + requested\n" + SESSION.format(service, told, asked)
    return Error(what, where, program, "  + requested\n", new, (program + ":", *reason))


def gives(what, where, program, service, told, asked, *reason):
    """A program in a report has answered somebody more."""
    new = "  + provided\n" + SESSION.format(service, told, asked)
    return Error(what, where, program, "  + provided\n", new, (program + ":", *reason))


def thread(what, program, old, new, *reason):
    """A thread, "ep" in this program, is somewhere else or has another priority."""
    begin = "thread init -> system -> {} | ep | at ".format(program)
    return Error(what, "threads", "", begin + old, begin + new, (program + ":", *reason))


# What Genode reports is the same kind of text, with "child" instead of "start".
RUNNING = [
    # services
    asks("broker has a window", "inner", "broker", "Gui", "broker", "broker ->",
        "more than the map says", "Gui"),
    asks("viewer has one more log", "inner", "viewer", "LOG", "viewer -> spy", "viewer -> spy",
        "more than the map says", "LOG"),
    asks("inner has its own memory maps", "outer", "inner", "RM", "inner ->", "inner ->",
        "more than the map says", "RM"),
    Error("viewer has no window", "inner", "viewer", "+ session Gui |", "+ session Gux |",
        ("viewer:", "does not use what the map says", "Gui")),
    Error("viewer waits for its window", "inner", "viewer", "session Gui | state: OK",
        "session Gui | state: CREATING", ("viewer:", "still waits for Gui")),
    asks("viewer has one more window", "inner", "viewer", "Gui", "viewer", "viewer -> spy",
        "has 2 sessions at once", "Gui"),
    asks("viewer has one more clock", "inner", "viewer", "Timer", "viewer", "viewer ->",
        "has 5 sessions at once", "Timer"),
    Error("a word that nobody has read what it means", "inner", "viewer", "binary: viewer",
        "binary: viewer | managing: yes", ("viewer:", "cannot judge managing")),
    # the file system
    gives("somebody else reads the folder", "outer", "documents", "File_system",
        "inner -> broker -> /", "inner -> broker -> /", "may not ask it"),
    asks("broker opens the folder twice", "inner", "broker", "File_system", "broker -> /",
        "broker -> documents -> /", "has 2 sessions at once", "File_system"),
    Error("nobody answers about the folder", "outer", "documents",
        "+ session File_system | state: OK", "+ session File_system | state: CLOSING",
        ("documents:", "does not answer")),
    asks("viewer reaches the folder", "inner", "viewer", "File_system", "broker -> /",
        "viewer -> documents -> /", "more than the map says", "File_system"),
    Error("broker may change the folder", "outer", "inner", "writeable=0", "writeable=1",
        ("inner:", "asks for writeable=1")),
    Error("broker asks to change the folder", "inner", "broker", "writeable=0", "writeable=1",
        ("broker:", "writeable")),
    Error("disk is asked for something new", "outer", "disk", "tx_buf_size=", "odd=1, tx_buf_size=",
        ("disk:", "may not ask it", "odd=1")),
    Error("broker does not reach the folder", "inner", "broker", "+ session File_system |",
        "+ session Files |", ("broker:", "does not use what the map says", "File_system")),
    # what they ask with
    Error("viewer may manage the computer", "inner", "viewer",
        'label="viewer", ram_quota=196608', 'label="viewer", managing_system=yes, ram_quota=196608',
        ("viewer:", "managing_system")),
    Error("viewer asks for more processor time", "inner", "viewer",
        'label="viewer", priority=0x8000', 'label="viewer", priority=0x0',
        ("viewer:", "priority")),
    Error("broker is asked for its clock in two ways", "inner", "broker",
        'label="broker -> "', 'label="broker -> ", label="viewer -> "',
        ("broker:", "twice", "label")),
    # the clock
    Error("broker has the clock of another program", "inner", "broker",
        "session Timer | state: OK | label: broker",
        "session Timer | state: OK | label: viewer",
        ("broker:", "Timer", "told to parent as 'viewer'")),
    asks("the font server has a clock", "inner", "viewer_font", "Timer", "viewer_font",
        "viewer_font ->", "more than the map says", "Timer"),
    # files of the programs, and who may ask for the user's file
    asks("broker has another file", "inner", "broker", "ROM", "broker -> folder.raw",
        "broker -> folder.raw", "more than the map says", "folder.raw"),
    gives("broker lends to somebody else", "inner", "broker", "ROM", "viewer_font",
        "viewer_font -> file", "may not ask it", "viewer_font"),
    gives("broker lends twice", "inner", "broker", "ROM", "viewer", "viewer -> file",
        "may not ask it"),
    Error("broker is another program", "inner", "broker", "binary: broker", "binary: viewer",
        ("broker:", "is the program")),
    # quotas
    Error("broker has more memory", "inner", "broker", "assigned: 3M", "assigned: 4M",
        ("broker:", "ram", "4M")),
    Error("broker has more capabilities", "inner", "broker", "assigned: 120", "assigned: 121",
        ("broker:", "caps", "121")),
    Error("viewer has more memory", "inner", "viewer", "assigned: 12M", "assigned: 16M",
        ("viewer:", "ram", "16M")),
    Error("inner has less memory", "outer", "inner", "assigned: 64M", "assigned: 32M",
        ("inner:", "ram", "32M")),
    # other ways to the documents
    asks("the screen reaches the folder", "outer", "nitpicker", "File_system", "nitpicker -> /",
        "nitpicker -> /", "more than the map says", "File_system"),
    gives("somebody else reads the disk", "outer", "disk", "Block", "nitpicker ->",
        "nitpicker ->", "may not ask it"),
    asks("the clock has the image", "outer", "timer", "ROM", "timer -> folder.raw",
        "timer -> folder.raw", "more than the map says", "folder.raw"),
    Error("one more program in inner", "inner", "", "\n+ child broker |",
        "\n+ child spy | binary: spy\n+ child broker |",
        ("runs more than the map says", "spy")),
    Error("broker has stopped", "inner", "broker", "binary: broker",
        "binary: broker | exited: 1", ("broker:", "does not run")),
    # where the kernel has put the threads, and their priority
    thread("viewer runs on another processor", "inner -> viewer", "1 0 |", "0 0 |",
        "not on just the last processor"),
    thread("viewer may run on two processors", "inner -> viewer", "1 0 | size 1 1",
        "1 0 | size 2 1", "not on just the last processor"),
    thread("the helper of viewer runs on another processor", "inner -> viewer -> view", "1 0 |",
        "0 0 |", "not on just the last processor"),
    thread("viewer has the usual priority", "inner -> viewer", "1 0 | size 1 1 | priority 5",
        "1 0 | size 1 1 | priority 10", "lowest priority"),
    Error("viewer has one more helper", "threads", "",
        "thread init -> system -> inner -> broker | ep | at 0 0 | size 1 1 |",
        "thread init -> system -> inner -> viewer -> spy | ep | at 1 0 | size 1 1 | priority 5"
        " | UNATTACHED\nthread init -> system -> inner -> broker | ep | at 0 0 | size 1 1 |",
        ("the kernel runs more than the map says", "viewer -> spy")),
    Error("somebody runs outside the system", "threads", "",
        "thread init -> timer | ep |",
        "thread init -> spy | ep | at 0 0 | size 1 1 | priority 10 | UNATTACHED\n"
        "thread init -> timer | ep |",
        ("the kernel runs more", "init -> spy")),
    Error("somebody runs as a part of the kernel", "threads", "",
        "thread core | irq |",
        "thread core -> spy | ep | at 0 0 | size 1 1 | priority 10 | UNATTACHED\n"
        "thread core | irq |",
        ("the kernel runs more", "core -> spy")),
]


def plant(text, error):
    """Return the text with the error in it, or raise ValueError."""
    start = 0
    end = len(text)
    if error.program:
        begin = "\n+ {} {} |".format(
            "child" if "\n+ child " in text else "start", error.program
        )
        if text.count(begin) != 1:
            raise ValueError("there is not one program " + error.program)
        start = text.index(begin) + 1
        end = min(x for x in (text.find("\n+ ", start), text.find("\n-", start)) if x >= 0) + 1
    part = text[start:end]
    if part.count(error.old) != 1:
        raise ValueError("found {} times".format(part.count(error.old)))
    return text[:start] + part.replace(error.old, error.new) + text[end:]


def missed(errors, texts, check):
    """Plant each error and run 'check(texts)'. Return problems for those that it misses.

    'texts' is {where: text}. First the check must be green without any error.
    """
    problems = ["red without an error: " + problem for problem in check(texts)]
    for error in errors:
        try:
            wrong = {**texts, error.where: plant(texts[error.where], error)}
        except ValueError as reason:
            problems.append("cannot plant {!r}: {}".format(error.what, reason))
            continue
        found = check(wrong)
        if not any(all(word in problem for word in error.reason) for problem in found):
            problems.append("missed {!r}, found {}".format(error.what, found))
    return problems


# --- A small change of every word --------------------------------------------

# Values that say nothing about who gets what, as (program, how the line starts, word). The
# program "desk" is only in the tests, and its configuration is what the user does.
WITHOUT_MEANING = {
    ("documents", "+ vfs | + rump", "ram"),
    ("disk", "+ policy", "block_size"),
    ("viewer_font", "+ dir", "size_px"),
    ("viewer_font", "+ dir", "cache"),
    ("nitpicker", "+ background", "color"),
    ("desk", "+ start", "ram"),
    ("desk", "+ start", "caps"),
}
TEXT_IN_THE_MAP = {"Vad det ger", "Varför", "Underlag", "Vad det betyder"}

WORD_AND_VALUE = re.compile(r"([a-z_]+): (\S[^|]*?)(?=\s*(?:\||$))")


def _another(value):
    """Return a value that is a little different, and has the same form if it is a number."""
    if value.startswith("0x"):
        return "0x0" if int(value, 16) else "0x8000"  # the two priorities that there are
    if value.startswith('"'):
        return value[:-1] + 'x"'
    number = re.fullmatch(r"(#0+|)(\d+)([KM]?)", value)
    if number:
        return number.group(1) + str(int(number.group(2)) + 1) + number.group(3)
    return {"yes": "no", "no": "yes"}.get(value, value + "x")


def _has_meaning(program, line, word):
    return not any(
        (program, word) == (p, w) and line.strip().startswith(start)
        for p, start, w in WITHOUT_MEANING
    )


def changes_of_words(text):
    """Yield (what, new text, if it has a meaning) for every word in a configuration."""
    lines = text.split("\n")
    program, scene = "", False  # scene: in the configuration of the test program
    for n, line in enumerate(lines):
        if not line.strip() or line == "-":
            continue
        start = re.match(r"\+ start (\S+)", line)
        program = start.group(1) if start else program
        scene = program == "desk" and (scene or line.startswith("  + config"))
        scene = scene and not line.startswith("  + route")
        if scene:
            continue

        def changed(what, *new, meaning=True):
            whole = "\n".join([*lines[:n], *new, *lines[n + 1 :]])
            return "{} in {!r}".format(what, line.strip()), whole, meaning

        yield changed("without the line")
        yield changed("the line twice", line, line)
        yield changed("one more word", line + " | odd: 1")
        for found in WORD_AND_VALUE.finditer(line):
            word, value = found.groups()
            before, after = line[: found.start()], line[found.end() :]
            # a value without meaning may be another one, but the word must still be there
            yield changed(
                "another " + word,
                "{}{}: {}{}".format(before, word, _another(value), after),
                meaning=_has_meaning(program, line, word),
            )
            yield changed("misspelled " + word, before + word + "q: " + value + after)
            rest = before.rstrip(" |") + " " + after.lstrip()
            yield changed("without " + word, rest.rstrip())


def changes_of_cells(text):
    """Yield (what, new text) for every cell in the map that the check goes by."""
    lines = text.split("\n")
    # what nobody gets is not in any configuration. tools/test_rights.py looks after it
    headers = {tuple(h) for kind, (h, _) in rights.TABLES.items() if kind != "forbidden"}
    header = None
    for n, line in enumerate(lines):
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if not line.startswith("|"):
            header = None
        elif header is None:
            header = cells
        elif tuple(header) in headers and not set(line) <= set("|-: "):

            def changed(what, *new):
                whole = "\n".join([*lines[:n], *new, *lines[n + 1 :]])
                return "{} in {!r}".format(what, line[:60]), whole

            yield changed("without the row")
            yield changed("the row twice", line, line)
            for k, cell in enumerate(cells):
                names = [found.end(1) for found in re.finditer(r"`([^`]+)`", cell)]
                others = [cell[:end] + "x" + cell[end:] for end in names] or [_another(cell)]
                for other in others if header[k] not in TEXT_IN_THE_MAP else []:
                    row = "| " + " | ".join([*cells[:k], other, *cells[k + 1 :]]) + " |"
                    yield changed("another {}, {}".format(header[k], other[:40]), row)


# What is counted in a report, and how much memory a session was paid for with. None of it
# says who gets what. What a program may use in all is "assigned", and that is compared.
COUNTED = {"quota", "used", "avail", "ram", "caps"}
PAID = {"ram_quota", "cap_quota", "tx_buf_size", "buffer_size"}
ANY_NAME = ("+ session Timer", "+ session Gui")  # a program in inner may call them anything
# these must be in their place, and these must have the lowest priority
LOCKED = re.compile(r"thread init -> system -> inner -> viewer( -> \S+)?")
LOWEST = re.compile(r"thread init -> system -> inner -> viewer(_font| -> \S+)?")

ARGUMENTS = re.compile(r"(?<=: )[, ]*\w+=.*$")
ARGUMENT = re.compile(r'(\w+)=("[^"]*"|[^\s,"]+)')


def changes_of_a_report(text, inner):
    """Yield (what, new text, if it has a meaning) for every word in a report.

    A whole line is only doubled or left out when the map says how many there are, and that
    is not so for the files of a program, which it may open as often as it likes.
    """
    lines = text.split("\n")
    program = ""
    for n, line in enumerate(lines):
        if not line.strip() or line == "-":
            continue
        child = re.match(r"\+ child (\S+)", line)
        program = child.group(1) if child else program

        def changed(what, *new, meaning=True):
            whole = "\n".join([*lines[:n], *new, *lines[n + 1 :]])
            return "{} in {!r}".format(what, line.strip()[:90]), whole, meaning

        if "+ session ROM" not in line and line != "state":
            yield changed("without the line")
            yield changed("the line twice", line, line)
        arguments = ARGUMENTS.search(line) if "| + args" in line else None
        words = line[: line.index("| + args")] if arguments else line
        rest = line[len(words) :]
        yield changed("one more word", words.rstrip() + " | odd: 1 " + rest)
        for found in WORD_AND_VALUE.finditer(words):
            word, value = found.groups()
            before, after = line[: found.start()], line[found.end() :]
            free = word in COUNTED or (program, word) == ("desk", "assigned")
            yield changed(
                "another " + word,
                "{}{}: {}{}".format(before, word, _another(value), after),
                meaning=not free,
            )
            yield changed("misspelled " + word, before + word + "q: " + value + after)
        if not arguments:
            continue
        yield changed("one more argument", line + ", odd=1")
        for found in ARGUMENT.finditer(line, arguments.start()):
            word, value = found.groups()
            before, after = line[: found.start()], line[found.end() :]
            free = word in PAID or (
                inner and word == "label" and line.strip().startswith(ANY_NAME)
            )
            yield changed(
                "another " + word,
                "{}{}={}{}".format(before, word, _another(value), after),
                meaning=not free,
            )
            yield changed("misspelled " + word, before + word + "q=" + value + after)
            yield changed("twice " + word, line + ", " + found.group())


def changes_of_threads(text):
    """Yield (what, new text, if it has a meaning) for every thread in the kernel's list."""
    lines = text.split("\n")
    for n, line in enumerate(lines):
        if not line.strip():
            continue
        label, name, place, size, priority, state = line.rsplit(" | ", 5)
        locked, lowest = bool(LOCKED.fullmatch(label)), bool(LOWEST.fullmatch(label))

        def changed(what, *new, meaning=True):
            whole = "\n".join([*lines[:n], " | ".join(new), *lines[n + 1 :]])
            return "{} in {!r}".format(what, line), whole, meaning

        yield changed("another label", label + "x", name, place, size, priority, state)
        yield changed("another state", label, name, place, size, priority, state + "x")
        yield changed("one more word", line, "odd")
        for new in ("at 0 0", "at 1 1"):
            yield changed(new, label, name, new, size, priority, state, meaning=locked)
        for new in ("size 2 1", "size 1 2"):
            yield changed(new, label, name, place, new, priority, state, meaning=locked)
        usual = "priority 10"
        yield changed(usual, label, name, place, size, usual, state, meaning=lowest)


def small_changes(texts, recorded):
    """Return every small change, as (what is changed, where, what, new text, if it means anything).

    'texts' is the map and both configurations, and 'recorded' what was written down last.
    """
    changes = [
        ("texts", where, *change)
        for where in ("outer", "inner")
        for change in changes_of_words(texts[where])
    ]
    changes += [("texts", "map", *change, True) for change in changes_of_cells(texts["map"])]
    for where in ("outer", "inner"):
        report = changes_of_a_report(recorded[where], where == "inner")
        changes += [("recorded", where, *change) for change in report]
    changes += [("recorded", "threads", *x) for x in changes_of_threads(recorded["threads"])]
    return changes


def unnoticed(changes, texts, recorded, check):
    """Make every small change, one at a time. Return (problems, a sentence about it).

    A change that has a meaning must make 'check(texts, recorded)' red, and one without must
    not.
    """
    problems = []
    for kind, where, what, new, meaning in changes:
        if kind == "texts":
            red = check({**texts, where: new}, recorded)
        else:
            red = check(texts, {**recorded, where: new})
        if bool(red) != meaning:
            text = "not noticed, {} {}: {}" if meaning else "is not without meaning, {} {}: {}"
            problems.append(text.format(kind, where, what))
    free = sum(not meaning for *_, meaning in changes)
    note = "{} words and cells changed. {} are values without meaning, the rest are noticed"
    return problems, note.format(len(changes), free)


# --- A system that is not a test ---------------------------------------------


def without_desk(outer):
    """Return the configuration around the inner init without the test program.

    This is what a real system looks like before it has got its drivers. ValueError if
    something is not there to be taken out.
    """
    start = outer.find("\n+ start desk |")
    if start < 0:
        raise ValueError("there is no test program")
    end = min(x for x in (outer.find("\n+ ", start + 1), outer.find("\n-", start + 1)) if x > 0)
    outer = outer[:start] + outer[end:]
    for line in (
        "+ service Capture",
        "+ service Event",
        "+ capture | + default-policy",
        "+ event",
    ):
        outer, number = re.subn(r"(?m)^ *" + re.escape(line) + r" *\n", "", outer)
        if number != 1:
            raise ValueError("found {} times: {}".format(number, line))
    return outer
