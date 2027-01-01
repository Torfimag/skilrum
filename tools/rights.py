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

STEPS = ("P2",)  # the steps of the plan that the map is about and that are built

# An init asks its programs this often if they are alive. The times in docs/kontrakt.md are
# measured with it, and the map counts in answers that are missing.
HEARTBEAT_MS = "100"

# Every program gets these, each one only the session that is its own.
OWN = ("PD", "CPU", "LOG")
LINKER = "ld.lib.so"

KERNEL_OFFERS = {"ROM", "PD", "CPU", "LOG", "RM", "IO_MEM", "IO_PORT", "IRQ", "TRACE"}


class Right(NamedTuple):
    """One service in a row of the map."""

    program: str
    service: str
    name: str
    source: str


class Limit(NamedTuple):
    ram: str
    caps: str
    lowest: bool  # the least processor time when others need it
    last: bool  # only the last processor
    watched: str  # answers that may be missing before it is started again, or "0"


class Part(NamedTuple):
    """The programs in one init, by the three kinds of tables in the map."""

    rights: tuple
    files: dict
    limits: dict


class Map(NamedTuple):
    inside: Part  # in the inner init, and that init itself
    outside: Part  # around it
    passed_on: frozenset  # the services that the map says that the inner init hands on


class Route(NamedTuple):
    """One rule in a configuration: who answers when a program asks for something."""

    service: str
    how: str  # how the name is compared: "label", "label_last", ... or "" if it is not
    name: str
    to: str  # "parent" or the name of a program
    given: str  # what the one who answers is told instead, or ""

    def __str__(self):
        name = " {} {!r}".format(self.how, self.name) if self.how else " with any name"
        given = ", as " + self.given if self.given else ""
        return "{}{} from {}{}".format(self.service, name, self.to, given)


# --- The map -----------------------------------------------------------------

RIGHTS = ["Program", "Tjänst", "Namn", "Från", "Vad det ger", "Varför", "Steg"]
FILES = ["Program", "Filer"]
LIMITS = ["Program", "Minne", "Kapabiliteter", "Processor", "Kärna", "Övervakas", "Underlag"]

KERNEL, ANY, PASSED_ON = "kärnan", "alla", "bara namnen ovan"
NOBODY = "Vad ingen av dem får"  # the heading of what no program in the inner init has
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


def _limit(row):
    """Return the limits in a row. Every word must be one that is known."""
    _, ram, caps, priority, processor, watched, _ = row
    good = re.fullmatch(r"\d+[MK]", ram) and re.fullmatch(r"\d+", caps)
    watched = "0" if watched == "Nej" else watched
    if not (good and priority in PRIORITY and processor in PROCESSOR and watched.isdigit()):
        raise ValueError("cannot read the limits of " + row[0])
    return Limit(ram, caps, PRIORITY[priority], PROCESSOR[processor], watched)


def read_map(text):
    """Return the map for the steps that are built, or raise ValueError."""
    found = {"rights": [], "files": [], "limits": []}
    for header, rows in tables(text):
        for kind, expected in (("rights", RIGHTS), ("files", FILES), ("limits", LIMITS)):
            if header == expected:
                if any(len(row) != len(header) for row in rows):
                    raise ValueError("a row in the map has the wrong number of cells")
                found[kind].append(rows)
    # Without this, a table with a changed header would only be skipped.
    if any(len(rows) != 2 for rows in found.values()):
        raise ValueError(
            "the map must have two tables of each kind, this has {}".format(
                {kind: len(rows) for kind, rows in found.items()}
            )
        )

    passed_on, parts = None, []
    for rows, files, limits in zip(found["rights"], found["files"], found["limits"]):
        rights = []
        for program, services, name, source, _, _, step in rows:
            if not re.fullmatch(r"P\d", step):
                raise ValueError("{}: unknown step {!r}".format(program, step))
            if step not in STEPS:
                continue
            if name == PASSED_ON:
                if passed_on is not None or program != "inner":
                    raise ValueError("only inner may hand things on, and in one row")
                passed_on = frozenset(services.split(", "))
                continue
            rights += [Right(program, s, name, source) for s in services.split(", ")]

        # a program is built if it has a right, or if a program that is built uses it
        names = {row[0]: tuple(re.findall(r"`([^`]+)`", row[1])) for row in files}
        built = {r.program for r in rights} | {r.source for r in rights} & set(names)
        if len(names) != len(files) or not built <= set(names) or not all(names.values()):
            raise ValueError("the map does not have one row of files for each program")
        rows = {row[0]: row for row in limits}
        if len(rows) != len(limits) or not built <= set(rows):
            raise ValueError("the map does not have one row of limits for each program")
        parts.append(
            Part(
                tuple(rights),
                {name: names[name] for name in built},
                {name: _limit(rows[name]) for name in built},
            )
        )
    if passed_on is None:
        raise ValueError("the map does not say what inner may hand on")
    nobody = set(
        re.findall(r"`([A-Z_]+)`", text.partition("\n## " + NOBODY)[2].partition("\n\n---")[0])
    )
    given = passed_on | {right.service for right in parts[0].rights}
    if not nobody or nobody & given:
        raise ValueError(
            "the map gives what it says that nobody gets: {}".format(nobody & given)
        )
    if len(set(parts[0].rights + parts[1].rights)) != len(parts[0].rights + parts[1].rights):
        raise ValueError("the map has the same right twice")
    return Map(parts[0], parts[1], passed_on)


# --- What the map means in a configuration -----------------------------------


def around(rights_map):
    """Return the programs in the outer init, where the inner init is one of them."""
    inner, outside = rights_map.inside, rights_map.outside
    return outside._replace(
        files={**outside.files, "inner": inner.files["inner"]},
        limits={**outside.limits, "inner": inner.limits["inner"]},
    )


def own(program):
    """Memory, threads and a log, each one only the session that is the program's own."""
    return {Route(service, "unscoped_label", program, "parent", "") for service in OWN}


def modules(names):
    return {Route("ROM", "label_last", name, "parent", "") for name in (LINKER, *names)}


def route_inside(right, programs):
    """Return the one route in the inner init that gives this right and nothing more.

    The one who answers is always told a name that the system has chosen.
    """
    program, service, name, source = right
    to = source if source in programs else "parent"
    if source == KERNEL:
        return Route(service, "label", name, to, "")
    if name == program:
        return Route(service, "", "", to, "label: " + program)
    if service == "File_system" and to == "parent":
        folder = "{} -> /".format
        return Route(service, "label", folder(name), to, "label: " + folder(program))
    if service == "File_system":
        # which folder to open is up to the program. All of them are fonts
        return Route(service, "label_prefix", name + " ->", to, "identity: " + program)
    return Route(service, "label", name, to, "label: " + program)


def route_outside(right):
    program, service, name, source = right
    to = "parent" if source == KERNEL else source
    if name == ANY:
        return Route(service, "", "", to, "")
    return Route(service, "label_last" if service == "ROM" else "unscoped_label", name, to, "")


def routes_inside(part):
    """Return {program: its routes} for the programs in the inner init."""
    programs = set(part.files) - {"inner"}
    routes = {name: own(name) | modules(part.files[name]) for name in programs}
    for right in part.rights:
        if right.program != "inner":
            routes[right.program].add(route_inside(right, programs))
    return routes


def routes_of_inner(part, recorded):
    """Return what the inner init needs to hand on exactly that, and its own."""
    inside = routes_inside(part)
    files = {name for names in part.files.values() for name in names}
    routes = own("inner") | modules(files)
    routes.add(Route("ROM", "label", "config", "parent", "label: inner.config"))
    for program in inside:
        routes |= {Route(s, "label", program, "parent", "") for s in OWN}
    for right in part.rights:
        program, service, name, source = right
        if program == "inner":
            # what it asks for itself has no name of its own, so no program in it can get it
            routes.add(Route(service, "label", "", source, ""))
        elif source == KERNEL:
            routes.add(Route(service, "label", "{} -> {}".format(program, name), "parent", ""))
        elif source not in inside:
            asks = route_inside(right, inside).given.partition(": ")[2]
            routes.add(Route(service, "label", asks, source, ""))
    if recorded:
        routes.add(Route("Report", "label", "state", "parent", ""))
    return routes


# What the tests have instead of drivers for a screen, a mouse and a keyboard.
DESK = Part(
    (
        Right("desk", "Capture", ANY, "nitpicker"),
        Right("desk", "Event", ANY, "nitpicker"),
        Right("desk", "Timer", ANY, "timer"),
    ),
    {"desk": ("test-desk",)},
    {},
)


def routes_outside(rights_map, recorded):
    """Return {program: its routes} for the programs in the outer init."""
    routes = {"inner": routes_of_inner(rights_map.inside, recorded)}
    for part in (rights_map.outside, DESK):
        for program, files in part.files.items():
            routes[program] = own(program) | modules(files)
        for right in part.rights:
            routes[right.program].add(route_outside(right))
    return routes


def offered(rights_map, program):
    """Return the services that somebody in the map gets from this program."""
    rights = rights_map.inside.rights + rights_map.outside.rights + DESK.rights
    return {right.service for right in rights if right.source == program}


# --- The configuration -------------------------------------------------------

NAMES = ("label", "label_last", "label_prefix", "label_suffix", "unscoped_label")


def read_routes(start):
    """Return (problems, routes) for one program in a configuration."""
    problems, routes = [], []
    for node in start.all("route")[:1]:
        for rule in node.children:
            wide = [n.kind for n in [rule, *rule.children] if n.kind.startswith("any-")]
            if wide:
                problems.append("a route that is open to anything: " + ", ".join(wide))
                continue
            how = [name for name in NAMES if name in rule.attributes]
            strange = set(rule.attributes) - {"name", *NAMES}
            target = rule.children[0] if len(rule.children) == 1 else None
            if (
                rule.kind != "service"
                or len(how) > 1
                or strange
                or target is None
                or target.kind not in ("parent", "child")
                or target.children
                or set(target.attributes) - {"name", "label", "identity"}
                or (target.kind == "child") != ("name" in target.attributes)
                or {"label", "identity"} <= set(target.attributes)
            ):
                problems.append("cannot judge the route in line {}".format(rule.line))
                continue
            given = [
                "{}: {}".format(name, target.get(name))
                for name in ("label", "identity")
                if name in target.attributes
            ]
            routes.append(
                Route(
                    rule.get("name", ""),
                    how[0] if how else "",
                    rule.get(how[0]) if how else "",
                    target.get("name", "parent"),
                    given[0] if given else "",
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
    problems, place = [], {}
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


START_HAS = {"binary", "provides", "config", "route", "heartbeat", "affinity"}


def check_start(start, files, limit, levels):
    """Return problems with everything about a program except its routes and its place."""
    problems = []
    once = {node.kind for node in start.children}
    strange = (once - START_HAS) | (set(start.attributes) - {"name", "ram", "caps", "priority"})
    if strange:
        problems.append("cannot judge " + ", ".join(sorted(strange)))
    if len(once) != len(start.children):
        problems.append("has something twice")
    binaries = [node.get("name") for node in start.all("binary")] or [start.get("name")]
    if binaries != [files[0]]:
        problems.append("is the program {}, and the map says {}".format(binaries, files[0]))
    if limit is None:
        return problems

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


def check_init(config, routes, rights_map, part, known, services):
    """Return problems with the configuration of one init.

    'routes' is what each program is to have, and 'services' is what the init may offer
    them from its own parent.
    """
    problems = []
    allowed = {"parent-provides", "start", "heartbeat", "affinity-space", "report"}
    strange = {n.kind for n in config.children} - allowed | set(config.attributes) - {
        "prio_levels"
    }
    if strange:
        problems.append("cannot judge " + ", ".join(sorted(strange)))
    for kind in allowed - {"start"}:
        if len(config.all(kind)) > 1:
            problems.append("has {} twice".format(kind))

    provided = [s.get("name") for n in config.all("parent-provides") for s in n.children]
    problems += compare("offers from its parent", services, provided)

    levels = int(config.get("prio_levels", "1"))
    watched = {
        name for name, limit in part.limits.items() if name in routes and limit.watched != "0"
    }
    rates = [node.attributes for node in config.all("heartbeat")]
    if watched and rates != [{"rate_ms": HEARTBEAT_MS}]:
        problems.append(
            "does not ask if its programs are alive every {} ms".format(HEARTBEAT_MS)
        )

    space = {}
    for node in config.all("affinity-space"):
        found, space = read_place(node, known)
        problems += found
    if any(limit.last for name, limit in part.limits.items() if name in routes):
        # a row for each processor of a core that counts as two, and more columns than any
        # computer has. The kernel makes it smaller
        if space != {"w": 64, "h": 2}:
            problems.append("does not have a map of processors with 64 columns and two rows")

    starts = config.all("start")
    problems += compare("starts", set(routes), [start.get("name") for start in starts])
    for start in starts:
        name = start.get("name")
        if name not in routes:
            continue
        files = {**part.files, **DESK.files}[name]
        limit = part.limits.get(name)
        found = check_start(start, files, limit, levels)
        if limit:
            found += check_place(start, space, limit, known)
        more, has = read_routes(start)
        found += more + compare("has", routes[name], has)
        offers = [s.get("name") for n in start.all("provides") for s in n.children]
        found += compare("offers", offered(rights_map, name), offers)
        # without one Genode looks for it elsewhere, and only inner is to have it elsewhere
        if bool(start.all("config")) == (name == "inner"):
            found.append("has its config in the wrong place")
        problems += ["{}: {}".format(name, problem) for problem in found]
    return problems


# --- The programs from Genode that decide who gets what ----------------------


def _config(config, name):
    """Return the configuration of a program in an init, or an empty one."""
    for start in config.all("start"):
        if start.get("name") == name and start.all("config"):
            return start.all("config")[0]
    return hid.Node("config", 0)


def check_policy(config, expected):
    """Return problems unless there is exactly one policy, and it is exactly this."""
    policies = [node for node in config.children if node.kind in ("policy", "default-policy")]
    found = [{"kind": node.kind, **node.attributes} for node in policies]
    for policy in found:
        policy.pop("block_size", None)  # says nothing about who gets what
    if found != [{"kind": "policy", **expected}] or any(node.children for node in policies):
        return ["lets in {}, and the map says {}".format(found, expected)]
    return []


def check_screen(config, clients):
    """Return problems with who gets a window, and with what comes to it (rule R19)."""
    problems = []
    strange = {n.kind for n in config.children} - {
        "capture",
        "event",
        "background",
        "domain",
        "policy",
    }
    if strange or config.attributes:
        problems.append("cannot judge {}".format(sorted(strange | set(config.attributes))))
    policies = {node.get("label"): node for node in config.all("policy")}
    wanted = {"inner -> " + client for client in clients}
    problems += compare(
        "gives a window to", wanted, [n.get("label") for n in config.all("policy")]
    )
    for label in sorted(wanted & set(policies)):
        policy = policies[label]
        if set(policy.attributes) != {"label", "domain"} or policy.children:
            problems.append("cannot judge the policy for " + label)
        domains = [n for n in config.all("domain") if n.get("name") == policy.get("domain")]
        if len(domains) != 1 or domains[0].get("focus") != "none":
            problems.append("does not keep the keys from " + label)
    return problems


def check_folder(config):
    """Return problems with the file server of the user's files. It must only read."""
    problems = check_policy(config, {"label": "inner -> broker -> /", "root": "/"})
    files = [node for vfs in config.all("vfs") for node in vfs.children]
    if [(n.kind, n.get("fs"), n.get("writeable")) for n in files] != [("rump", "ext2fs", "no")]:
        problems.append("does not have just one file system that is only for reading")
    return problems


def check_disk(config, image):
    policy = {"label": "documents ->", "file": "/" + image, "writeable": "no"}
    problems = check_policy(config, policy)
    files = [node for vfs in config.all("vfs") for node in vfs.children]
    if [(n.kind, n.attributes) for n in files] != [("rom", {"name": image})]:
        problems.append("does not have just the image")
    return problems


def check_fonts(config, client):
    """Return problems with a font server. It must have fonts, and nothing else."""
    problems = check_policy(config, {"label_prefix": client, "root": "/font"})

    def strange(node):
        if node.kind == "dir":
            return [x for child in node.children for x in strange(child)]
        path = {"rom": "name", "ttf": "path"}.get(node.kind)
        good = path and node.get(path, "").endswith(".ttf") and not node.children
        return [] if good else [node.kind]

    found = [x for vfs in config.all("vfs") for node in vfs.children for x in strange(node)]
    if found or len(config.all("vfs")) != 1:
        problems.append("has something else than fonts: {}".format(found))
    return problems


def check_configuration(map_text, outer_text, inner_text, known, recorded=False):
    """Compare the map with the configuration of both inits. Return problems.

    'known' is the words for a place that this version of Genode understands. 'recorded'
    says that the inits are to report what they do, which needs a little more.
    """
    try:
        rights_map = read_map(map_text)
        outer, inner = hid.read(outer_text), hid.read(inner_text)
    except ValueError as error:
        return [str(error)]

    inside, outside = rights_map.inside, around(rights_map)
    report = {"Report"} if recorded else set()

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
                rights_map.passed_on | report,
            ),
        ),
    ]
    needs = {r.service for r in routes_of_inner(inside, False) if r.how != "unscoped_label"}
    needs |= set(OWN)
    checks.append(("the map", compare("inner hands on", needs, rights_map.passed_on)))
    for name, config in (("outer init", outer), ("inner init", inner)):
        if bool(config.all("report")) != recorded:
            checks.append((name, ["reports what it does, or does not, unlike it should"]))

    windows = [r.program for r in inside.rights if r.service == "Gui"]
    checks.append(("nitpicker", check_screen(_config(outer, "nitpicker"), windows)))
    checks.append(("documents", check_folder(_config(outer, "documents"))))
    for right in rights_map.outside.rights:
        if right.program == "disk" and right.service == "ROM":
            checks.append(("disk", check_disk(_config(outer, "disk"), right.name)))
    for right in inside.rights:
        if right.service == "File_system" and right.source in inside.files:
            fonts = check_fonts(_config(inner, right.source), right.program)
            checks.append((right.source, fonts))
    return ["{}: {}".format(name, problem) for name, found in checks for problem in found]
