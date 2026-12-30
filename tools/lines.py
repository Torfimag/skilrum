"""Reads the log from QEMU. The programs under test may lie, so it is read strictly."""

import re
from typing import NamedTuple

SENDER = re.compile(rb"\[(init(?: -> [A-Za-z0-9_]+)*)\] (.*)", re.DOTALL)
COLOUR = re.compile(rb"\x1b\[[0-9;]*m")

# The first is for memory that is not there, the second for memory that is there but
# not for this use.
FAULT = re.compile(r"(Error: )?(illegal \w+|\w+ violation) ")


class Line(NamedTuple):
    sender: str  # "" for the kernel, and for anything that is not well-formed
    text: str
    raw: bytes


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
