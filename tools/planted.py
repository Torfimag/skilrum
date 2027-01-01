"""Planted errors, one or more for each thing that the rule check is to see.

They are put in the real configuration and in Genode's real report, never in something that
was written to be judged. A planted error counts only if it could be put in at exactly one
place, and if the check is red for the reason that is given here.
"""

from typing import NamedTuple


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
        "ram: 16M | writeable: yes", ("documents:", "only for reading")),
    Error("nobody says that the folder is only for reading", "outer", "documents",
        "ram: 16M | writeable: no", "ram: 16M", ("documents:", "only for reading")),
    Error("broker may change the folder", "outer", "documents", "root: /",
        "root: / | writeable: yes", ("documents:", "lets in")),
    Error("the file server lets in everybody", "outer", "documents", "+ policy |",
        "+ default-policy | root: /\n    + policy |", ("documents:", "lets in")),
    Error("the disk can be changed", "outer", "disk", "writeable: no", "writeable: yes",
        ("disk:", "lets in")),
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
        "\n+ start spy | caps: 100 | ram: 1M\n  + route | + service Block | + child disk\n+ start disk |",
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
        ("alive every 100 ms",)),
    Error("inner seldom asks", "inner", "", "rate_ms: 100\n", "rate_ms: 1000\n",
        ("alive every 100 ms",)),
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
        "width: 64 | height: 1", ("two rows",)),
    Error("there is no map of processors", "inner", "",
        "+ affinity-space | width: 64 | height: 2\n", "", ("two rows",)),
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
        ("viewer_font:", "something else than fonts")),
    Error("the font server has another file system", "inner", "viewer_font",
        "      + rom VeraMono.ttf\n", "      + rom VeraMono.ttf\n      + fs\n",
        ("viewer_font:", "something else than fonts")),
    Error("the fonts can be changed", "inner", "viewer_font", "root: /font",
        "root: /font | writeable: yes", ("viewer_font:", "lets in")),
    Error("the font server lets in broker", "inner", "viewer_font", "    + policy |",
        "    + policy | label_prefix: broker | root: /font\n    + policy |",
        ("viewer_font:", "lets in")),
    # the screen
    Error("viewer gets the keys", "outer", "nitpicker", "focus: none", "focus: click",
        ("nitpicker:", "keys")),
    Error("nobody says who gets the keys", "outer", "nitpicker", " | focus: none", "",
        ("nitpicker:", "keys")),
    Error("everybody gets a window", "outer", "nitpicker", "    + policy |",
        "    + default-policy | domain: viewer\n    + policy |",
        ("nitpicker:", "cannot judge")),
    # what Genode skips
    Error("a word that is spelled wrong", "inner", "viewer", "Gui | + parent | label: viewer",
        "Gui | + parent | lable: viewer", ("viewer:", "cannot judge")),
    Error("something that is switched off", "inner", "viewer", "  + route", "  x route",
        ("switched off",)),
    Error("viewer manages the computer", "inner", "viewer", "ram: 12M",
        "ram: 12M | managing_system: yes", ("viewer:", "cannot judge", "managing_system")),
    # the map itself
    Error("a right is not in the map", "map", "",
        "| viewer | Timer | viewer | timer | Klocka | Dialogbiblioteket | P2 |\n", "",
        ("viewer:", "more than the map says", "Timer")),
    Error("a right is only in the map", "map", "", "| broker | Timer | broker | timer |",
        "| broker | Gui | broker | nitpicker | x | x | P2 |\n| broker | Timer | broker | timer |",
        ("broker:", "less than the map says", "Gui")),
    Error("a right is for a later step", "map", "",
        "| viewer | Timer | viewer | timer | Klocka | Dialogbiblioteket | P2 |",
        "| viewer | Timer | viewer | timer | Klocka | Dialogbiblioteket | P3 |",
        ("viewer:", "more than the map says", "Timer")),
    Error("the map has another limit", "map", "", "| broker | 3M | 120 |",
        "| broker | 2M | 120 |", ("broker:", "ram", "2M")),
    Error("a table in the map has another heading", "map", "",
        "| Program | Filer |\n|---|---|\n| viewer", "| Program | Fil |\n|---|---|\n| viewer",
        ("two tables of each kind",)),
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
    # the file system
    gives("somebody else reads the folder", "outer", "documents", "File_system",
        "inner -> broker -> /", "inner -> broker -> /", "has 2 sessions"),
    asks("viewer reaches the folder", "inner", "viewer", "File_system", "broker -> /",
        "viewer -> documents -> /", "more than the map says", "File_system"),
    Error("broker may change the folder", "outer", "inner", "writeable=0", "writeable=1",
        ("documents:", "more than reading")),
    Error("broker does not reach the folder", "inner", "broker", "+ session File_system |",
        "+ session Files |", ("broker:", "does not use what the map says", "File_system")),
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
        "has 2 sessions"),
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
