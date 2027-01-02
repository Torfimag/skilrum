"""Compares the rights map with the configuration and with what Genode reports (rule R1).

docs/rattighetskarta.md says what every program may reach. It is compared with

- the configuration of both inits, before anything runs, and
- what the inits and the kernel say while the programs run.

The result is red if something is more than the map says, and also if it is less. What is
not understood is red too. docs/manual/regelkontroll.md says what this does not see.
"""

import re
from typing import NamedTuple

import hid

# Every program gets these, each one only the session that is its own.
OWN = ("PD", "CPU", "LOG")
LINKER = "ld.lib.so"

KERNEL_OFFERS = {"ROM", "PD", "CPU", "LOG", "RM", "IO_MEM", "IO_PORT", "IRQ", "TRACE"}


class Right(NamedTuple):
    """One service in a row of the map."""

    program: str
    service: str
    asks: str  # the name that it must ask with, "name ->" if more may follow, or ANY or NONE
    source: str
    most: int  # how many sessions it has at the same time


class Limit(NamedTuple):
    ram: str
    caps: str
    lowest: bool  # the least processor time when others need it
    last: bool  # only the last processor
    watched: str  # answers that may be missing before it is started again, or "0"


class Part(NamedTuple):
    """Some of the programs, by the three kinds of tables in the map."""

    rights: tuple
    files: dict
    limits: dict


class Map(NamedTuple):
    inside: Part  # in the inner init, and that init itself
    outside: Part  # around it
    tests: Part  # only in the tests: what plays the screen, the mouse and the keyboard
    settings: dict  # {(program, word, about whom): value}. "hos x" is what it asks x for


class Given(NamedTuple):
    """What the one who answers is told instead of the name that the program asked with."""

    how: str = ""  # "label" for the whole name, "identity" for the beginning, or "" if nothing
    name: str = ""


class Route(NamedTuple):
    """One rule in a configuration: who answers when a program asks for something."""

    service: str
    how: str  # how the name is compared: "label", "label_last", ... or "" if it is not
    name: str
    to: str  # "parent" or the name of a program
    given: Given

    def __str__(self):
        name = " {} {!r}".format(self.how, self.name) if self.how else " with any name"
        given = ", as {}: {}".format(*self.given) if self.given.how else ""
        return "{}{} from {}{}".format(self.service, name, self.to, given)


# --- The map -----------------------------------------------------------------

_RIGHTS = ["Tjänst", "Frågar efter", "Från", "Antal", "Vad det ger", "Varför"]
_LIMITS = ["Minne", "Kapabiliteter", "Turordning", "Processorer", "Övervakas", "Underlag"]
PLANNED, TEST = "Planerat program", "Testprogram"

# Every table that says what the programs have, and how many there must be of it. Without
# this, a table with a changed heading would only be skipped.
TABLES = {
    "rights": (["Program", *_RIGHTS], 2),
    "files": (["Program", "Filer"], 2),
    "limits": (["Program", *_LIMITS], 2),
    "test rights": ([TEST, *_RIGHTS], 1),
    "test files": ([TEST, "Filer"], 1),
    "settings": (["Program", "Inställning", "Värde", "Vad det betyder"], 1),
    "allowed": (["Var", "Tjänster som får finnas"], 1),
    "forbidden": (["Ingen får", "Namn i Genode"], 1),
}
WITHOUT_MEANING = [["Program", "Angriparen kan", "Men inte", "Det som hindrar"]]

KERNEL = "kärnan"
ANY, NONE = "allt", "inget namn"
WHERE = ("I `inner`", "Runt `inner`")
PRIORITY = {"Lägst": True, "Vanlig": False}
PROCESSOR = {"Bara den sista": True, "Alla": False}


def tables(text):
    """Yield (header, rows) for every table."""
    rows = []
    for line in text.splitlines() + [""]:
        if line.startswith("|") and line.rstrip().endswith("|"):
            rows.append([cell.strip() for cell in line.strip().strip("|").split("|")])
        elif rows:
            if len(rows) > 1 and all(re.fullmatch(r":?-+:?", cell) for cell in rows[1]):
                yield rows[0], rows[2:]
            rows = []


def _names(cell):
    """Return the names in a cell, which are the words in backticks."""
    return tuple(re.findall(r"`([^`]+)`", cell))


def _limit(row):
    """Return the limits in a row. Every word must be one that is known."""
    _, ram, caps, priority, processors, watched, _ = row
    good = re.fullmatch(r"\d+[MK]", ram) and re.fullmatch(r"\d+", caps)
    watched = "0" if watched == "Nej" else watched
    if not (good and priority in PRIORITY and processors in PROCESSOR and watched.isdigit()):
        raise ValueError("cannot read the limits of " + row[0])
    return Limit(ram, caps, PRIORITY[priority], PROCESSOR[processors], watched)


def _rights(rows):
    """Return the rights in the rows of a table."""
    rights = []
    for program, services, asks, source, most, _, _ in rows:
        name = re.fullmatch(r"`([^`]+)`( …)?", asks)
        if name:
            asks = name.group(1) + (" ->" if name.group(2) else "")
        elif asks not in (ANY, NONE):
            raise ValueError("{}: cannot read what it asks for: {!r}".format(program, asks))
        if not re.fullmatch(r"[1-9]\d*", most):
            raise ValueError("{}: cannot read how many: {!r}".format(program, most))
        rights += [Right(program, s, asks, source, int(most)) for s in services.split(", ")]
    return tuple(rights)


def _by_name(rows, what):
    found = {row[0]: row for row in rows}
    if len(found) != len(rows):
        raise ValueError("a program has two rows of " + what)
    return found


def _part(rights, files, limits=None):
    """Return the programs in one table of each kind. They must be about the same ones."""
    rights = _rights(rights)
    files = {name: _names(row[1]) for name, row in _by_name(files, "files").items()}
    if not {right.program for right in rights} <= set(files) or not all(files.values()):
        raise ValueError("a program in the map has no row of files")
    if limits is not None:
        limits = {name: _limit(row) for name, row in _by_name(limits, "limits").items()}
        if set(limits) != set(files):
            raise ValueError("the map does not have one row of limits for each program")
    return Part(rights, files, limits or {})


def _settings(rows):
    settings = {}
    for program, word, value, _ in rows:
        found = re.fullmatch(r"`(\w+)`(?: för (\w+)| (hos \w+))?", word)
        if not found or not re.fullmatch(r"\w+", value):
            raise ValueError("{}: cannot read the setting {!r}".format(program, word))
        key = (program, found.group(1), found.group(2) or found.group(3) or "")
        if key in settings:
            raise ValueError("the map has a setting twice: {}".format(key))
        settings[key] = value
    return settings


def _check_services(rights_map, allowed, forbidden):
    """Raise ValueError if the map gives somebody what it says that nobody gets."""
    rows = {row[0]: set(_names(row[1])) for row in allowed}
    if set(rows) != set(WHERE) or len(rows) != len(allowed) or not all(rows.values()):
        raise ValueError("the map does not say which services there may be")
    never = {name for row in forbidden for name in _names(row[1])}
    if not never or not all(_names(row[1]) for row in forbidden):
        raise ValueError("the map does not say what nobody gets")
    inside, outside = (rows[where] for where in WHERE)
    if inside & never:
        raise ValueError(
            "the map allows what it says that nobody gets: {}".format(sorted(inside & never))
        )
    for part, services in ((rights_map.inside, inside), (rights_map.outside, outside)):
        used = {right.service for right in part.rights} | {"ROM", *OWN}
        if used != services:
            text = "the map has other services than it says that there may be: {}"
            raise ValueError(text.format(sorted(used ^ services)))
    for right in rights_map.inside.rights:
        if {right.service, "{} {}".format(right.service, right.asks)} & never:
            raise ValueError("the map gives what it says that nobody gets: {}".format(right))
        if right.source == KERNEL and right.asks in (ANY, NONE):
            raise ValueError("the kernel would answer anything: {}".format(right))
        if right.asks == NONE and right.program != "inner":
            raise ValueError("only inner may ask without a name: {}".format(right))


def read_map(text):
    """Return the map, or raise ValueError."""
    kinds = {tuple(header): kind for kind, (header, _) in TABLES.items()}
    found = {kind: [] for kind in TABLES}
    for header, rows in tables(text):
        if tuple(header) in kinds:
            if any(len(row) != len(header) for row in rows):
                raise ValueError("a row in the map has the wrong number of cells")
            found[kinds[tuple(header)]].append(rows)
        elif header[0] in ("Program", TEST) and header not in WITHOUT_MEANING:
            raise ValueError("a table in the map has an unknown heading: {}".format(header))
    if any(len(found[kind]) != number for kind, (_, number) in TABLES.items()):
        raise ValueError(
            "the map does not have as many tables of each kind as it should: {}".format(
                {kind: len(some) for kind, some in found.items()}
            )
        )

    inside, outside = (
        _part(*rows) for rows in zip(found["rights"], found["files"], found["limits"])
    )
    tests = _part(found["test rights"][0], found["test files"][0])
    rights_map = Map(inside, outside, tests, _settings(found["settings"][0]))
    if "inner" not in inside.files:
        raise ValueError("the map does not have inner")
    everyone = [right[:3] for part in rights_map[:3] for right in part.rights]
    if len(set(everyone)) != len(everyone):
        raise ValueError("the map has the same right twice")
    _check_services(rights_map, found["allowed"][0], found["forbidden"][0])
    return rights_map


# --- What the map means in a configuration -----------------------------------

# The routes of a program are {route: how many sessions it may have at the same time}. That
# is None for its own files and its config, which it may open as often as it likes.


def around(rights_map):
    """Return the programs in the outer init, where the inner init is one of them."""
    inner, outside, tests = rights_map.inside, rights_map.outside, rights_map.tests
    return Part(
        outside.rights + tests.rights,
        {**outside.files, **tests.files, "inner": inner.files["inner"]},
        {**outside.limits, "inner": inner.limits["inner"]},
    )


def own(program):
    """Memory, threads and a log, each one only the session that is the program's own."""
    return {Route(x, "unscoped_label", program, "parent", Given()): 1 for x in OWN}


def modules(names):
    return {Route("ROM", "label_last", x, "parent", Given()): None for x in (LINKER, *names)}


def route_inside(right, programs):
    """Return the one route in the inner init that gives this right and nothing more.

    The one who answers is always told the name of the program, which the system writes.
    """
    program, service, asks, source, _ = right
    to = source if source in programs else "parent"
    if source == KERNEL:
        return Route(service, "label", asks, to, Given())
    if asks == ANY:
        return Route(service, "", "", to, Given("label", program))
    if asks.endswith("->"):
        if to == "parent":
            # the inner init would have to hand on a name that it does not know the end of
            raise ValueError("only a program in inner can answer this: {}".format(right))
        # the rest of the name is up to the program, and it is told too
        return Route(service, "label_prefix", asks, to, Given("identity", program))
    if service == "File_system" and to == "parent":
        folder = "{} -> /".format
        return Route(service, "label", folder(asks), to, Given("label", folder(program)))
    return Route(service, "label", asks, to, Given("label", program))


def route_outside(right):
    _, service, asks, source, _ = right
    to = "parent" if source == KERNEL else source
    if asks == ANY:
        return Route(service, "", "", to, Given())
    how = "label_last" if service == "ROM" else "unscoped_label"
    return Route(service, how, asks, to, Given())


def routes_inside(part):
    """Return {program: its routes} for the programs in the inner init."""
    programs = set(part.files) - {"inner"}
    routes = {name: {**own(name), **modules(part.files[name])} for name in programs}
    for right in part.rights:
        if right.program != "inner":
            routes[right.program][route_inside(right, programs)] = right.most
    return routes


def routes_of_inner(part, recorded):
    """Return what the inner init needs to hand on exactly that, and its own."""
    inside = routes_inside(part)
    routes = {**own("inner"), **modules(name for some in part.files.values() for name in some)}
    config = Given("label", "inner.config")
    routes[Route("ROM", "label", "config", "parent", config)] = None
    for program in inside:
        routes.update({Route(s, "label", program, "parent", Given()): 1 for s in OWN})
    for right in part.rights:
        program, service, asks, source, most = right
        if asks == NONE:
            # what it asks for itself has no name of its own, so no program in it can get it.
            # To report it has two clocks more
            most += 2 if recorded and service == "Timer" else 0
            routes[Route(service, "label", "", source, Given())] = most
        elif source == KERNEL:
            name = "{} -> {}".format(program, asks)
            routes[Route(service, "label", name, "parent", Given())] = most
        elif source not in inside:
            # the inner init asks with the name that it has given the program
            name = route_inside(right, inside).given.name
            routes[Route(service, "label", name, source, Given())] = most
    if recorded:
        routes[Route("Report", "label", "state", "parent", Given())] = 1
    return routes


def routes_outside(rights_map, recorded):
    """Return {program: its routes} for the programs in the outer init."""
    part = around(rights_map)
    routes = {name: {**own(name), **modules(files)} for name, files in part.files.items()}
    routes["inner"] = routes_of_inner(rights_map.inside, recorded)
    for right in part.rights:
        routes[right.program][route_outside(right)] = right.most
    return routes


def offered(rights_map, program):
    """Return the services that somebody in the map gets from this program."""
    rights = rights_map.inside.rights + around(rights_map).rights
    return {right.service for right in rights if right.source == program}


# --- The configuration -------------------------------------------------------


def strange(node, words=(), children=()):
    """Return the words in a node that nobody here looks at.

    Genode skips a word that it does not know, and says nothing. Here it is always red.
    """
    found = set(node.attributes) - set(words) | {n.kind for n in node.children} - set(children)
    return sorted(found | ({"text"} if node.text else set()))


def _services(nodes):
    """Return (problems, names) for the services in lists like 'provides'."""
    problems, names = [], []
    for node in nodes:
        odd = strange(node, (), ("service",)) + [
            word for service in node.children for word in strange(service, ("name",))
        ]
        if odd:
            problems.append("cannot judge {} in {}".format(", ".join(odd), node.kind))
        names += [service.get("name") for service in node.children]
    return problems, names


NAMES = ("label", "label_last", "label_prefix", "label_suffix", "unscoped_label")


def read_routes(start):
    """Return (problems, routes) for one program in a configuration."""
    problems, routes = [], []
    for node in start.all("route")[:1]:
        if node.attributes or node.text:
            problems.append("cannot judge the words beside route")
        for rule in node.children:
            wide = [n.kind for n in [rule, *rule.children] if n.kind.startswith("any-")]
            if wide:
                problems.append("a route that is open to anything: " + ", ".join(wide))
                continue
            how = [name for name in NAMES if name in rule.attributes]
            odd = set(rule.attributes) - {"name", *NAMES}
            target = rule.children[0] if len(rule.children) == 1 else None
            if (
                rule.kind != "service"
                or len(how) > 1
                or odd
                or rule.text
                or target is None
                or target.kind not in ("parent", "child")
                or target.children
                or target.text
                or set(target.attributes) - {"name", "label", "identity"}
                or (target.kind == "child") != ("name" in target.attributes)
                or {"label", "identity"} <= set(target.attributes)
            ):
                problems.append("cannot judge the route in line {}".format(rule.line))
                continue
            given = [
                Given(name, target.get(name))
                for name in ("label", "identity")
                if name in target.attributes
            ]
            routes.append(
                Route(
                    rule.get("name", ""),
                    how[0] if how else "",
                    rule.get(how[0]) if how else "",
                    target.get("name", "parent"),
                    given[0] if given else Given(),
                )
            )
    return problems, routes


def compare(what, expected, found):
    """Return problems for what is more and what is less than the map says."""
    found = list(found)
    problems = [
        "{} more than the map says: {}".format(what, x) for x in found if x not in expected
    ]
    problems += [
        "{} less than the map says: {}".format(what, x) for x in expected if x not in found
    ]
    twice = {x for x in found if found.count(x) > 1}
    return sorted(problems) + ["{} twice: {}".format(what, x) for x in sorted(twice)]


# The long words, and the short ones that Genode goes over to in its next version. A word
# that Genode does not know is skipped, and then the lock to one processor is gone.
PLACE = {"xpos": "x", "ypos": "y", "width": "w", "height": "h", "x": "x", "y": "y"}
PLACE.update({"w": "w", "h": "h"})


def read_place(node, known):
    """Return (problems, {"x", "y", "w", "h"}) from a place or a size."""
    problems, place = ["cannot judge " + kind for kind in strange(node, node.attributes)], {}
    for word, value in node.attributes.items():
        if word not in PLACE or not value.isdigit():
            problems.append("cannot judge {}: {}".format(word, value))
        elif word not in known:
            problems.append("this version of Genode does not know the word {!r}".format(word))
        elif PLACE[word] in place:
            problems.append("{} is there both as a long and as a short word".format(word))
        else:
            place[PLACE[word]] = int(value)
    return problems, place


def check_place(start, space, limit, known):
    """Return problems with which processors a program may use (BR203)."""
    nodes = start.all("affinity")
    if not limit.last:
        return ["locked to a processor, which the map does not say"] if nodes else []
    if len(nodes) != 1:
        return ["not locked to the last processor"]
    problems, place = read_place(nodes[0], known)
    if problems:
        return problems
    # Without a position Genode takes the whole row, and with one a single place.
    wanted = {"x": space.get("w", 0) - 1, "y": space.get("h", 0) - 1}
    size = (place.get("w", 1), place.get("h", 1))
    if {"x": place.get("x"), "y": place.get("y")} != wanted or size != (1, 1):
        return ["not locked to just the last processor: {}".format(nodes[0].attributes)]
    return []


START_HAS = ("binary", "provides", "config", "route", "heartbeat", "affinity")


def check_start(start, files, limit, levels):
    """Return problems with everything about a program except its routes and its place."""
    problems = []
    odd = strange(start, ("name", "ram", "caps", "priority"), START_HAS)
    for kind, words in (("binary", ("name",)), ("heartbeat", ("restart_after_skipped",))):
        odd += [word for node in start.all(kind) for word in strange(node, words)]
    if odd:
        problems.append("cannot judge " + ", ".join(odd))
    if len({node.kind for node in start.children}) != len(start.children):
        problems.append("has something twice")
    binaries = [node.get("name") for node in start.all("binary")]
    if binaries != [files[0]]:
        problems.append("is the program {}, and the map says {}".format(binaries, files[0]))
    if limit is None:
        return problems + ["has no " + x for x in ("ram", "caps") if x not in start.attributes]

    for word, expected in (("ram", limit.ram), ("caps", limit.caps)):
        if start.get(word) != expected:
            problems.append(
                "has {} {}, and the map says {}".format(word, start.get(word), expected)
            )

    lowest = str(1 - levels)
    priority = start.get("priority", "0")
    if priority != (lowest if limit.lowest else "0") or (limit.lowest and levels < 2):
        problems.append(
            "has priority {} of {} levels, and the map says {}".format(
                priority, levels, "the lowest" if limit.lowest else "the usual"
            )
        )

    watched = [node.attributes for node in start.all("heartbeat")]
    expected = [{"restart_after_skipped": limit.watched}] if limit.watched != "0" else []
    if watched != expected:
        problems.append("is watched as {}, and the map says {}".format(watched, expected))
    return problems


# What an init is to report when somebody writes it down.
REPORT = {word: "yes" for word in ("requested", "provided", "session_args")}
REPORT.update({"child_ram": "yes", "child_caps": "yes", "delay_ms": "500", "buffer": "64K"})


def check_init(config, routes, rights_map, part, known, services, settings, recorded):
    """Return problems with the configuration of one init.

    'routes' is what each program is to have, and 'services' is what the init may offer
    them from its own parent.
    """
    problems = []
    allowed = ("parent-provides", "start", "heartbeat", "affinity-space", "report")
    odd = strange(config, ("prio_levels",), allowed)
    odd += [x for node in config.all("heartbeat") for x in strange(node, ("rate_ms",))]
    if odd:
        problems.append("cannot judge " + ", ".join(odd))
    for kind in allowed:
        if kind != "start" and len(config.all(kind)) > 1:
            problems.append("has {} twice".format(kind))
    reports = [node.attributes for node in config.all("report")]
    if reports != ([REPORT] if recorded else []) or any(
        strange(node, REPORT) for node in config.all("report")
    ):
        problems.append("reports what it does, or does not, unlike it should")

    found, provided = _services(config.all("parent-provides"))
    problems += found + compare("offers from its parent", services, provided)

    levels = int(config.get("prio_levels", "1"))
    limits = [limit for name, limit in part.limits.items() if name in routes]
    watched = any(limit.watched != "0" for limit in limits)
    rates = [node.attributes for node in config.all("heartbeat")]
    rate = [{"rate_ms": settings.take("inner", "rate_ms")}] if watched else []
    if rates != rate:
        problems.append(
            "asks if its programs are alive as {}, and the map says {}".format(rates, rate)
        )

    locked = any(limit.last for limit in limits)
    space, wanted = {}, {}
    for node in config.all("affinity-space"):
        found, space = read_place(node, known)
        problems += found
    if locked:
        # a row for each processor of a core that counts as two, and more columns than any
        # computer has. The kernel makes it smaller
        wanted = {word[0]: int(settings.take("inner", word)) for word in ("width", "height")}
    if space != wanted:
        problems.append(
            "has the processors {}, and the map says {}".format(
                space or "as they are", wanted or "nothing"
            )
        )

    starts = config.all("start")
    problems += compare("starts", set(routes), [start.get("name") for start in starts])
    for start in starts:
        name = start.get("name")
        if name not in routes:
            continue
        limit = part.limits.get(name)
        found = check_start(start, part.files[name], limit, levels)
        if limit:
            found += check_place(start, space, limit, known)
        more, has = read_routes(start)
        found += more + compare("has", routes[name], has)
        more, offers = _services(start.all("provides"))
        found += more + compare("offers", offered(rights_map, name), offers)
        # without one Genode looks for it elsewhere, and only inner is to have it elsewhere
        if bool(start.all("config")) == (name == "inner"):
            found.append("has its config in the wrong place")
        elif name != "inner":
            expected = own_config(name, rights_map, settings)
            for node in start.all("config") if expected else []:
                found += differences(expected, node)
        problems += ["{}: {}".format(name, problem) for problem in found]
    return problems


# --- The configuration that each program has of its own ----------------------


class Settings:
    """The settings in the map. It remembers which ones were looked at."""

    def __init__(self, settings):
        self._settings = settings
        self._taken = set()

    def take(self, program, word, about=""):
        key = (program, word, about)
        if key not in self._settings:
            raise ValueError("the map does not say what the setting {} is".format(key))
        self._taken.add(key)
        return self._settings[key]

    def asked(self, program, word, server):
        """Say if the map says that the program asks the server for this. It may be left out."""
        about = "hos " + server
        value = (
            self.take(program, word, about)
            if (program, word, about) in self._settings
            else "no"
        )
        if value not in ("yes", "no"):
            raise ValueError("{} asks {} for {}: {}".format(program, server, word, value))
        return value == "yes"

    def unused(self):
        return [
            "has a setting that nobody looks at: " + " ".join(key)
            for key in sorted(set(self._settings) - self._taken)
        ]


class Expected(NamedTuple):
    """What a node is to be. A value is a text, or a pattern if it gives nobody anything."""

    kind: str
    words: dict
    children: tuple = ()

    def __str__(self):
        shown = [
            "{}: {}".format(word, "..." if isinstance(value, re.Pattern) else value)
            for word, value in self.words.items()
        ]
        return " | ".join([self.kind, *shown])

    def fits(self, node):
        return (
            node.kind == self.kind
            and not node.text
            and set(node.attributes) == set(self.words)
            and all(
                (
                    value.fullmatch(node.get(word))
                    if isinstance(value, re.Pattern)
                    else value == node.get(word)
                )
                for word, value in self.words.items()
            )
        )


def differences(expected, node):
    """Return problems for everything that is not as it is to be, and nothing is skipped."""
    found = str(Expected(node.kind, node.attributes))
    if not expected.fits(node):
        return ["has {!r}, and the map says {!r}".format(found, str(expected))]
    problems, left = [], list(expected.children)
    for child in node.children:
        fitting = next((x for x in left if x.fits(child)), None)
        if fitting is None:
            text = "has more than the map says: "
            problems.append(text + str(Expected(child.kind, child.attributes)))
        else:
            left.remove(fitting)
            problems += differences(fitting, child)
    return problems + ["has less than the map says: {}".format(x) for x in left]


# Settings that say nothing about who gets what. Only what they look like is checked.
# docs/manual/regelkontroll.md has the same list.
NUMBER, SIZE = re.compile(r"\d+"), re.compile(r"\d+[KM]")
COLOR = re.compile(r"#[0-9a-f]{6}")
FONTS = ("title", "text", "annotation", "monospace")  # what the dialog library asks for


def own_config(program, rights_map, settings):
    """Return what the configuration of a program is to be, or None for the test program.

    What the user does is in the configuration of the test program, so it is never the same.
    """
    inside = rights_map.inside
    fonts = [
        right.program
        for right in inside.rights
        if right.service == "File_system" and right.source == program
    ]
    if program in rights_map.tests.files:
        return None
    if program in ("timer", "viewer"):
        return Expected("config", {})
    if program == "broker":
        word = "take_back_after_ms"
        return Expected("config", {word: settings.take(program, word)})
    if program == "nitpicker":
        nodes = [Expected("background", {"color": COLOR})]
        if "Capture" in offered(rights_map, program):
            nodes.append(Expected("capture", {}, (Expected("default-policy", {}),)))
        if "Event" in offered(rights_map, program):
            nodes.append(Expected("event", {}))
        for client in [r.program for r in inside.rights if r.source == program]:
            words = ("layer", "content", "label", "hover", "focus")
            domain = {word: settings.take(program, word, client) for word in words}
            policy = {"label": "inner -> " + client, "domain": client}
            nodes += [
                Expected("domain", {"name": client, **domain}),
                Expected("policy", policy),
            ]
        return Expected("config", {}, tuple(nodes))
    if program == "documents":
        words = {word: settings.take(program, word) for word in ("fs", "writeable")}
        files = Expected("vfs", {}, (Expected("rump", {**words, "ram": SIZE}),))
        # the policy does not say "writeable", and then it is "no"
        policy = Expected("policy", {"label": "inner -> broker -> /", "root": "/"})
        return Expected("config", {}, (files, policy))
    if program == "disk":
        (image,) = [r.asks for r in rights_map.outside.rights if r[:2] == (program, "ROM")]
        policy = {"label": "documents ->", "file": "/" + image, "block_size": NUMBER}
        policy["writeable"] = settings.take(program, "writeable")
        files = Expected("vfs", {}, (Expected("rom", {"name": image}),))
        return Expected("config", {}, (files, Expected("policy", policy)))
    if fonts:
        for client in fonts:
            # it does not matter what it asks for, because no policy here says "writeable"
            settings.asked(client, "writeable", program)
        names = [name for name in inside.files[program] if name.endswith(".ttf")]
        font = {"name": "regular", "size_px": NUMBER, "cache": SIZE}
        font["path"] = re.compile("/({})".format("|".join(map(re.escape, names))))
        sizes = [Expected("dir", {"name": x}, (Expected("ttf", font),)) for x in FONTS]
        files = [Expected("rom", {"name": name}) for name in names]
        files.append(Expected("dir", {"name": "font"}, tuple(sizes)))
        policies = [Expected("policy", {"label_prefix": x, "root": "/font"}) for x in fonts]
        return Expected("config", {}, (Expected("vfs", {}, tuple(files)), *policies))
    raise ValueError("nobody has said what the configuration of {} is to be".format(program))


def without_tests(rights_map):
    """Return the map for a real system, where the test program must not be.

    Its drivers are to have Capture and Event then, and they are not in the map yet. Until
    they are, nobody may have them.
    """
    return rights_map._replace(tests=Part((), {}, {}))


def check_configuration(
    map_text, outer_text, inner_text, known, recorded=False, instead=None, real=False
):
    """Compare the map with the configuration of both inits. Return problems.

    'known' is the words for a place that this version of Genode understands. 'recorded'
    says that the inits are to report what they do, which needs a little more. 'instead' is
    settings that a test has changed, {(program, word, ""): value}. 'real' is for a system
    that is not a test.
    """
    try:
        rights_map = read_map(map_text)
        if real:
            rights_map = without_tests(rights_map)
        outer, inner = hid.read(outer_text), hid.read(inner_text)
        if not set(instead or {}) <= set(rights_map.settings):
            raise ValueError("a test changes a setting that the map does not have")
        settings = Settings({**rights_map.settings, **(instead or {})})
        inside, outside = rights_map.inside, around(rights_map)
        report = {"Report"} if recorded else set()
        hands_on = {r.service for r in routes_of_inner(inside, recorded)}
        checks = [
            (
                "outer init",
                check_init(
                    outer,
                    routes_outside(rights_map, recorded),
                    rights_map,
                    outside,
                    known,
                    KERNEL_OFFERS | report,
                    settings,
                    recorded,
                ),
            ),
            (
                "inner init",
                check_init(
                    inner,
                    routes_inside(inside),
                    rights_map,
                    inside,
                    known,
                    hands_on,
                    settings,
                    recorded,
                ),
            ),
        ]
        checks.append(("the map", settings.unused()))
    except ValueError as error:
        return [str(error)]
    return ["{}: {}".format(name, problem) for name, found in checks for problem in found]
