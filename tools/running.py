"""Compares the rights map with what Genode says while the programs run (rule R1).

The inits report which programs they run, with what, and who has asked whom for what. The
kernel says where every thread is and with what priority. The only thing that comes from
the programs is the names that they ask with. tools/recorded.py gets hold of it.

A right that nobody uses is not seen here, only in the configuration: see tools/rights.py.
"""

import re
from typing import NamedTuple

import hid
from rights import Settings, around, compare, offered, read_map, routes_inside
from rights import routes_outside, strange

AROUND = "init -> system"  # what is around both inits when they are recorded

# When a program is started again, the one who answered it has the old session for a moment.
CLOSING = {"CLOSING", "CLOSED"}
# The other states that Genode has. Nobody has anything in them, or not yet.
STATES = {"CREATING", "DENIED", "INSUFFICIENT_RAM", "INSUFFICIENT_CAP", "AVAIL"}
STATES |= {"OK", "UPGRADING", *CLOSING}

# What each service may be asked with. A new word is red until somebody has read what it means.
# "writeable" and "priority" are compared with the map. An amount is how much memory the
# program pays for the session with, which is never more than it has.
AMOUNT = re.compile(r"\d+[KM]?")
ALWAYS = {"label": re.compile(r'"[^"]*"'), "ram_quota": AMOUNT, "cap_quota": AMOUNT}
ALSO = {
    "CPU": {"priority": re.compile(r"0x[0-9a-f]+")},
    "File_system": {"writeable": re.compile(r"[01]"), "tx_buf_size": AMOUNT},
    "Block": {"tx_buf_size": AMOUNT},
    "Report": {"buffer_size": AMOUNT},
}
ARGUMENT = re.compile(r'\s*(\w+)=("[^"]*"|[^\s,"]+)\s*')

# What runs around the system when it is recorded, and only then: the kernel and the test.
AROUND_IT = {"kernel", "core", "init", "init -> timer", "init -> recorder", AROUND}

# Every word that can be in a report. A new one is red until somebody has read what it means.
CHILD = ("name", "binary", "state", "exited", "skipped_heartbeats")
KINDS = ("ram", "caps", "requested", "provided")
QUOTA = ("assigned", "requested", "quota", "used", "avail")
SESSION = ("name", "state", "label", "ram", "caps")


class Session(NamedTuple):
    service: str
    asked: str  # the name that the program asked with. Genode puts its own name first
    told: str  # the name that the one who answers was told
    arguments: dict
    state: str  # "OK" when it can be used


def odd_words(child, starting=False):
    """Return the words about a program in a report that nobody here looks at.

    Each kind must be there once. One that is just 'starting' has no memory to tell about.
    """
    found = strange(child, CHILD, KINDS)
    number = {kind: len(child.all(kind)) for kind in KINDS}
    if starting:
        number = {kind: n for kind, n in number.items() if kind not in ("ram", "caps")}
    found += ["{} of {}".format(n, kind) for kind, n in number.items() if n != 1]
    for kind in KINDS:
        for node in child.all(kind):
            if kind in ("ram", "caps"):
                found += strange(node, QUOTA)
                continue
            found += strange(node, (), ("session",))
            for session in node.children:
                found += strange(session, SESSION, ("args",))
                found += [word for args in session.children for word in args.attributes]
    return found


def read_arguments(text):
    """Return {word: value} for what a session was asked for with, or raise ValueError."""
    found, parts = {}, text.strip()
    parts = parts[1:] if parts.startswith(",") else parts  # Genode leaves one at times
    at = 0
    while True:
        match = ARGUMENT.match(parts, at)
        if not match or parts[match.end() : match.end() + 1] not in ("", ","):
            raise ValueError("cannot read {!r}".format(text))
        word, value = match.groups()
        if word in found:
            # Genode goes by the first one, and who knows what the next one does
            raise ValueError("{} is there twice: {!r}".format(word, text))
        found[word] = value
        at = match.end() + 1
        if match.end() == len(parts):
            return found


def _sessions(child, kind):
    """Return the sessions that a program has asked for, or that it has given others."""
    found = []
    for node in [session for part in child.all(kind) for session in part.children]:
        try:
            arguments = read_arguments("".join(part.text for part in node.all("args")))
        except ValueError as error:
            raise ValueError("{}: {}".format(child.get("name"), error)) from None
        found.append(
            Session(
                node.get("name", ""),
                arguments.get("label", "").strip('"').strip(),
                node.get("label", ""),
                arguments,
                node.get("state", ""),
            )
        )
    return found


def told(route, asked):
    """Return the name that the one who answers is told, if a program asks like this."""
    how, name = route.given
    if how == "label":
        return name
    if how == "identity":
        return "{} -> {}".format(name, asked.split(" -> ")[-1])
    return asked


def matches(route, program, service, asked):
    """Say if a rule is about this, as Genode compares it."""
    if route.service != service:
        return False
    if route.how == "unscoped_label":
        return asked == route.name
    if route.how == "label_last":
        return asked.split(" -> ")[-1] == route.name
    if not route.how:
        return True
    begin = program + " ->"
    if not asked.startswith(begin):
        return False
    scoped = asked[len(begin) :].strip()
    return (
        scoped.startswith(route.name) if route.how == "label_prefix" else scoped == route.name
    )


def may_ask(routes, server, session):
    """Say if any program has a rule that leads to this session with 'server'."""
    return any(
        route.to == server
        and matches(route, program, session.service, session.asked)
        and told(route, session.asked) == session.told
        for program, some in routes.items()
        for route in some
    )


def check_arguments(name, session, rights_map):
    """Return problems with what a session was asked for with.

    This is what the program wants. What it gets is up to the one who answers, and to the
    init, which decides the priority itself and takes away what the configuration does not
    allow. But a program that wants something new is something to look at.
    """
    service, asked = session.service, session.asked.split(" -> ")
    forms = {**ALWAYS, **ALSO.get(service, {})}
    problems = [
        "asks {} for {}={}, and nobody has read what that means".format(service, word, value)
        for word, value in session.arguments.items()
        if word not in forms or not forms[word].fullmatch(value)
    ]
    # the inner init asks for its programs, and then their names come after its own
    program = asked[1] if name == "inner" and len(asked) > 1 and asked[1] else name
    limits = {**rights_map.outside.limits, **rights_map.inside.limits}
    if service == "CPU" and not problems:
        lowest = program in limits and limits[program].lowest
        if bool(int(session.arguments.get("priority", "0x0"), 16)) != lowest:
            problems.append(
                "asks for the priority {}, and the map says {}".format(
                    session.arguments.get("priority"), "the lowest" if lowest else "the usual"
                )
            )
    if service == "File_system":
        settings = Settings(rights_map.settings)
        servers = [
            right.source
            for right in rights_map.inside.rights + rights_map.outside.rights
            if (right.program, right.service) == (program, service)
        ]
        wants = "1" if any(settings.asked(program, "writeable", x) for x in servers) else "0"
        if len(servers) != 1 or session.arguments.get("writeable") != wants:
            problems.append(
                "asks for writeable={}, and the map says {}".format(
                    session.arguments.get("writeable"), wants
                )
            )
    return problems


def _just_starting(child):
    """Say if a program has no memory yet, as when it is started again.

    Genode leaves out both lines then, because there is nothing to tell about.
    """
    return not child.all("ram") and not child.all("caps")


def check_child(child, routes, files, limit, offers, last, rights_map):
    """Return (problems, [(route, session)]) for one program in a report."""
    name = child.get("name")
    starting = _just_starting(child) and not last
    problems, used = ["cannot judge " + word for word in odd_words(child, starting)], []
    if child.get("binary") != files[0]:
        problems.append("is the program " + str(child.get("binary")))
    if last and ({"state", "exited"} & set(child.attributes)):
        problems.append("does not run: {}".format(child.attributes))
    for word, expected in (("ram", limit and limit.ram), ("caps", limit and limit.caps)):
        found = [node.get("assigned") for node in child.all(word)]
        if limit and found != [expected] and not starting:
            problems.append("has {} {}, and the map says {}".format(word, found, expected))

    for session in _sessions(child, "requested"):
        service, asked = session.service, session.asked
        problems += check_arguments(name, session, rights_map)
        if session.state not in STATES:
            problems.append("cannot judge the state {!r}".format(session.state))
        if (
            service == "ROM"
            and asked == name + " -> config" == session.told
            and name != "inner"
        ):
            continue  # its own, which the init has itself
        if service == "ROM" and asked == name + " -> session_requests" and not session.told:
            if not offers:
                problems.append("waits for somebody to ask it, but the map does not say that")
            continue
        if service == "ROM" and asked == name:
            asked = files[0]  # this is how a program gets its own binary
        rules = [route for route in routes if matches(route, name, service, asked)]
        if len(rules) != 1:
            text = "has more than the map says: {} {!r}"
            problems.append(text.format(service, session.asked))
            continue
        if told(rules[0], asked) != session.told:
            text = "{} {!r} is told to {} as {!r}"
            problems.append(text.format(service, session.asked, rules[0].to, session.told))
        if last and session.state != "OK":
            problems.append("still waits for {} {!r}".format(service, session.asked))
        used.append((rules[0], session))
    for route, most in routes.items():
        here = [s for found, s in used if found == route and s.state not in CLOSING]
        if most is not None and (len(here) > most or last and here and len(here) < most):
            text = "has {} sessions at once, and the map says {}: {}"
            problems.append(text.format(len(here), most, route))
    if last:
        unused = set(routes) - {route for route, _ in used}
        problems += ["does not use what the map says: {}".format(x) for x in sorted(unused)]
    return problems, used


def check_report(text, routes, rights_map, part, last):
    """Return problems with one report. Only the last one must have everything."""
    top = hid.read(text)
    problems = []
    if top.kind != "state" or top.attributes or {n.kind for n in top.children} - {"child"}:
        return ["cannot judge the report: {} {}".format(top.kind, top.attributes)]
    names = [child.get("name") for child in top.children]
    problems += compare("runs", set(routes), names)

    asked = []
    for child in top.children:
        name = child.get("name")
        if name not in routes:
            continue
        files = part.files[name]
        offers = offered(rights_map, name)
        found, used = check_child(
            child, routes[name], files, part.limits.get(name), offers, last, rights_map
        )
        problems += ["{}: {}".format(name, problem) for problem in found]
        asked += [(route.to, session) for route, session in used]

    for child in top.children:
        name = child.get("name")
        wanted = [_essence(session) for to, session in asked if to == name]
        for session in _sessions(child, "provided"):
            one = _essence(session)
            closing = session.state in CLOSING
            if one in wanted and not closing and (session.state == "OK" or not last):
                wanted.remove(one)
            elif session.state not in STATES:
                problems.append("{}: cannot judge the state {!r}".format(name, session.state))
            elif not (closing and may_ask(routes, name, session)):
                problems.append(
                    "{}: answers somebody that may not ask it: {}".format(name, one)
                )
        if last and wanted:
            problems.append("{}: does not answer {}".format(name, wanted))
    return problems


def _essence(session):
    """Return what is the same about a session for the one who asks and the one who answers.

    The amounts are not, because the init in between takes its part.
    """
    forms = {**ALWAYS, **ALSO.get(session.service, {})}
    words = [
        "{}={}".format(word, value)
        for word, value in sorted(session.arguments.items())
        if forms.get(word) is not AMOUNT
    ]
    return " ".join([session.service, repr(session.told), "with", *words])


THREAD = re.compile(
    r"thread (?P<label>.*) \| .* \| at (?P<x>-?\d+) (?P<y>-?\d+) \| size (?P<w>\d+) (?P<h>\d+)"
    r" \| priority (?P<priority>\d+) \| (?P<state>UNATTACHED|DEAD)"
)


def check_threads(text, rights_map, cores, last):
    """Return problems with where the kernel has put the threads, and with what priority.

    The kernel goes on listing the threads of a program that has been started again, as
    dead and without a place. They cannot run, so they do not count.
    """
    places, problems = {}, []
    for line in text.splitlines():
        match = THREAD.fullmatch(line)
        if not match:
            problems.append("cannot read: " + line)
        elif match["state"] == "DEAD" or match["label"] in AROUND_IT:
            continue
        elif not match["label"].startswith(AROUND + " -> "):
            problems.append("the kernel runs more than the map says: " + match["label"])
        else:
            label = match["label"][len(AROUND + " -> ") :]
            places.setdefault(label, []).append({k: int(match[k]) for k in "xywh"})
            places[label][-1]["priority"] = int(match["priority"])

    inside, outside = rights_map.inside, rights_map.outside
    limits = {
        "inner -> " + name: limit for name, limit in inside.limits.items() if name != "inner"
    }
    for right in inside.rights:
        if right.service == "CPU":  # a helper, which is under the same limits
            program = "inner -> " + right.program
            limits["{} -> {}".format(program, right.asks)] = limits[program]
    limits.update(outside.limits, inner=inside.limits["inner"])
    everything = set(limits) | set(rights_map.tests.files)
    problems += compare(
        "the kernel runs", everything if last else everything & set(places), places
    )

    usual = [
        p["priority"]
        for n, some in places.items()
        for p in some
        if n in limits and not limits[n].lowest
    ]
    for name in sorted(set(limits) & set(places)):
        for place in places[name]:
            where = {k: place[k] for k in "xywh"}
            if limits[name].last and where != {"x": cores - 1, "y": 0, "w": 1, "h": 1}:
                problems.append("{}: is not on just the last processor: {}".format(name, where))
            if limits[name].lowest and place["priority"] >= min(usual, default=0):
                problems.append("{}: has not the lowest priority".format(name))
    return sorted(set(problems))


def check_running(map_text, recorded, cores):
    """Compare the map with everything that was recorded. Return problems.

    'recorded' is {"outer": [...], "inner": [...], "threads": [...]}, in the order that it
    was written. Nothing may ever be more than the map says. Everything in the map must be
    there at the end.
    """
    try:
        rights_map = read_map(map_text)
    except ValueError as error:
        return [str(error)]
    inside, outside = rights_map.inside, around(rights_map)

    checks = {
        "outer": lambda text, last: check_report(
            text, routes_outside(rights_map, True), rights_map, outside, last
        ),
        "inner": lambda text, last: check_report(
            text, routes_inside(inside), rights_map, inside, last
        ),
        "threads": lambda text, last: check_threads(text, rights_map, cores, last),
    }
    problems = []
    for kind, check in checks.items():
        texts = recorded.get(kind, [])
        if not texts:
            problems.append("{}: nothing was recorded".format(kind))
        for i, text in enumerate(texts):
            try:
                found = check(text, i == len(texts) - 1)
            except ValueError as error:
                found = ["cannot read what was recorded: {}".format(error)]
            problems += ["{}: {}".format(kind, problem) for problem in found]
    return list(dict.fromkeys(problems))
