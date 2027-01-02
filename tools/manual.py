"""Checks that the manual has a page for each of our programs, and that it is up to date.

It sees that something is missing or is no longer so, never that an explanation is wrong.
The pages have to be read by a person (BR156).
"""

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
COMPONENTS = ROOT / "components" / "src"
PAGES = ROOT / "docs" / "manual"

SECTIONS = [
    "Vad det gör",
    "Får och får inte",
    "Flöde",
    "Inställningar",
    "Meddelanden och loggrader",
    "När det går fel",
    "Tester",
]
LOG, SETTINGS = "Meddelanden och loggrader", "Inställningar"

# What a program calls to write in its log. The last two are our own, in the broker.
WRITES = {"log", "warning", "error", "_log", "_stop"}

TOKEN = re.compile(
    r"""(?P<comment>/\*.*?\*/|//[^\n]*)|(?P<text>"(?:\\.|[^"\\])*")|(?P<sign>'(?:\\.|[^'\\])*')"""
    r"""|(?P<include>\#include[^\n]*)|(?P<word>[A-Za-z_]\w*)|(?P<dots>\.\.\.)|(?P<other>\S)""",
    re.DOTALL,
)


# --- Decisions. No side effects, so they can be tested. ----------------------


def tokens(code):
    """Return (kind, text) for everything in C++ code that is not a comment."""
    found = []
    for match in TOKEN.finditer(code):
        if match.lastgroup not in ("comment", "include"):
            text = match.group()
            if match.lastgroup == "text":
                text = text[1:-1].replace('\\"', '"').replace("\\\\", "\\")
            found.append((match.lastgroup, text))
    return found


def log_lines(code):
    """Return the fixed texts in each line that the code writes in the log.

    Each is (texts, whole). It is not whole if the code gets more of it from somewhere else.
    """
    found = []
    parts = tokens(code)
    for i, part in enumerate(parts[:-1]):
        if part[0] != "word" or part[1] not in WRITES or parts[i + 1][1] != "(":
            continue
        depth, texts, whole = 0, [], True
        for kind, text in parts[i + 1 :]:
            if kind == "other":
                depth += {"(": 1, ")": -1}.get(text, 0)
            if depth == 0:
                break
            if kind == "text":
                texts.append(text)
            whole &= kind != "dots"
        if texts:
            found.append((tuple(texts), whole))
    return found


def returned(code):
    """Return the texts that functions in the code return. They end up in the log or in a
    window."""
    found, returns = set(), False
    for kind, text in tokens(code):
        if (kind, text) == ("word", "return"):
            returns = True
        elif (kind, text) == ("other", ";"):
            returns = False
        elif returns and kind == "text" and text:
            found.add(text)
    return found


def settings(code):
    """Return the names of what the code reads from its configuration."""
    return set(re.findall(r'attribute_value\(\s*"(\w+)"', code))


def sections(page):
    """Return {heading: text}."""
    parts = re.split(r"^## (.+)$", page, flags=re.M)
    return dict(zip([heading.strip() for heading in parts[1::2]], parts[2::2]))


def spans(text):
    """Return what is marked as code, except whole blocks."""
    return re.findall(r"`([^`\n]+)`", re.sub(r"^```.*?^```$", "", text, flags=re.M | re.S))


def first_column(section):
    """Return the code in the first column of the first table in a section."""
    found = []
    for line in section.splitlines():
        if line.startswith("|"):
            found += spans(line.split("|")[1])
        elif found:
            break
    return found


def in_order(texts, line):
    """Say if all the texts are in the line, one after the other."""
    place = 0
    for text in texts:
        place = line.find(text, place)
        if place < 0:
            return False
        place += len(text)
    return True


def judge_page(name, code, head, page):
    """Return problems with the page of a program. 'head' is where its code begins."""
    if page is None:
        return ["has no page in the manual"]
    found = sections(page)
    problems = [
        "the page has no section " + s for s in SECTIONS if not found.get(s, "").strip()
    ]
    if problems:
        return problems

    lines = log_lines(code)
    if not lines:
        problems.append("writes nothing in the log, or the check cannot see it")
    everything = spans(page)
    for texts, _ in lines:
        if not any(in_order(texts, span) for span in everything):
            problems.append("the page does not say what this means: " + " … ".join(texts))
    for text in sorted(returned(code)):
        if text not in page:
            problems.append("the page does not have the text: " + text)
    for line in first_column(found[LOG]):
        if not any(whole and in_order(texts, line) for texts, whole in lines):
            problems.append("the page has a line that the program does not write: " + line)

    in_page = set(first_column(found[SETTINGS]))
    for setting in sorted(settings(code) ^ in_page):
        where = "the page" if setting in in_page else "the code"
        problems.append("a setting that is only in {}: {}".format(where, setting))

    for words in ("May:", "May not:", "docs/manual/{}.md".format(name)):
        if words not in head:
            problems.append("its code does not begin with " + words)
    return problems


# --- Reading the files -------------------------------------------------------


def check(components=COMPONENTS, pages=PAGES):
    """Return (problems, the names of the programs)."""
    names = sorted(path.parent.name for path in components.glob("*/target.mk"))
    problems = [] if names else ["no programs found"]
    for name in names:
        files = sorted(p for p in (components / name).iterdir() if p.suffix in (".cc", ".h"))
        code = "\n".join(path.read_text("utf-8") for path in files)
        main = (components / name / "main.cc").read_text("utf-8")
        page = pages / (name + ".md")
        text = page.read_text("utf-8") if page.is_file() else None
        found = judge_page(name, code, main.partition("*/")[0], text)
        problems += ["{}: {}".format(name, problem) for problem in found]
    return problems, names
