"""Reads the format that Genode has for configurations and reports, strictly.

Genode skips what it does not understand, so a word that is spelled wrong looks to it like
something that is not there. Here that is an error. What is read has the same meaning as in
Genode's own reader, 'util/hid.h'.
"""

import re

WORD = re.compile(r"[a-z][a-z0-9_-]*")
ATTRIBUTE = re.compile(r"([a-z][a-z0-9_-]*):(?: (.*))?", re.DOTALL)


class Node:
    """One node. 'text' is the quoted lines in it, which only a report has."""

    def __init__(self, kind, line):
        self.kind = kind
        self.line = line  # where it begins, for messages
        self.attributes = {}
        self.children = []
        self.text = ""

    def all(self, kind):
        """Return the children of this kind."""
        return [child for child in self.children if child.kind == kind]

    def get(self, name, default=None):
        """Return an attribute."""
        return self.attributes.get(name, default)


def _segments(line, number):
    """Yield (position, kind, text) for each part of a line. The kind is one of the signs
    "+" and ":", or "" for something that belongs to the node before it."""
    position = 0
    rest = line
    while rest:
        space = len(rest) - len(rest.lstrip(" "))
        sign = rest[space : space + 1]
        alone = rest[space + 1 : space + 2] in ("", " ")
        if sign == "." and alone:
            return  # a comment, to the end of the line
        if sign == "x" and alone:
            raise ValueError("line {}: something is switched off: {}".format(number, line))
        if sign == ":" and alone:
            yield position + space + 2, ":", rest[space + 2 :]
            return
        part, bar, after = rest.partition("|")
        if sign == "+" and alone:
            yield position + space + 2, "+", part[space + 2 :]
        elif part.strip(" "):
            yield position + space, "", part
        position += len(part) + len(bar)
        rest = after


def _add_attribute(node, text, number):
    match = ATTRIBUTE.fullmatch(text.strip(" "))
    if not match:
        raise ValueError("line {}: cannot read {!r}".format(number, text.strip(" ")))
    name, value = match.group(1), (match.group(2) or "").strip(" ")
    if name in node.attributes:
        raise ValueError("line {}: {} is there twice".format(number, name))
    node.attributes[name] = value


def _new_node(text, number):
    """Return a node from its kind and perhaps its name, or its first attribute."""
    text = text.strip(" ")
    kind = WORD.match(text)
    if not kind or text[kind.end() : kind.end() + 1] not in ("", " "):
        raise ValueError("line {}: cannot read {!r}".format(number, text))
    node = Node(kind.group(), number)
    rest = text[kind.end() :].strip(" ")
    if ATTRIBUTE.fullmatch(rest):
        _add_attribute(node, rest, number)
    elif rest:
        node.attributes["name"] = rest
    return node


def read(text):
    """Return the outermost node, or raise ValueError. The last line must be "-"."""
    lines = text.rstrip("\n").split("\n")
    if lines[-1] != "-":
        raise ValueError("the end is missing")
    if any(ord(sign) < 32 or ord(sign) == 127 for line in lines for sign in line):
        raise ValueError("there is a control character")

    top = None
    open_nodes = []  # (position, node), each one inside the one before it
    for number, line in enumerate(lines[:-1], 1):
        if top is None:
            first, bar, rest = line.partition("|")
            top = _new_node(first, number)
            open_nodes = [(0, top)]
            line = " " * len(first + bar) + rest
        for position, kind, part in _segments(line, number):
            if kind == "+":
                while open_nodes and open_nodes[-1][0] >= position:
                    open_nodes.pop()
                if not open_nodes:
                    raise ValueError("line {}: outside of everything".format(number))
                node = _new_node(part, number)
                open_nodes[-1][1].children.append(node)
                open_nodes.append((position, node))
            elif kind == ":":
                open_nodes[-1][1].text += part + "\n"
            else:
                _add_attribute(open_nodes[-1][1], part, number)
    if top is None:
        raise ValueError("there is nothing")
    return top
