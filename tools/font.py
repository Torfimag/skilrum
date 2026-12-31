"""Checks that Genode's font has every character that our logic shows as it is.

Rule R8 demands a code for a character in a file name that the font lacks. The list of
characters is in logic/tests/name.rs, where another test makes sure that exactly those
are shown as they are. The viewer has a longer list for what is in the file.
"""

import re
import struct
import tarfile

import genode

ARCHIVE = "raw/ttf-bitstream-vera-minimal"
FONTS = ("Vera.ttf", "VeraMono.ttf")


def shown_characters(source):
    """Return the characters, from the text of logic/tests/name.rs."""
    letters = re.search(r'^const LETTERS: &str = "(.+)";$', source, re.M).group(1)
    ascii_part = [chr(code) for code in range(0x20, 0x7F) if chr(code) != "\\"]
    return ascii_part + list(letters)


def shown_in_files(source):
    """Return the characters, from the text of text/tests/text.rs."""
    signs = re.search(r'^const SIGNS: &str = "(.+)";$', source, re.M).group(1)
    return [chr(code) for code in range(0x20, 0x7F)] + list(signs)


def pictures(font):
    """Return {character: outline as bytes} for a TrueType font.

    The outline is empty for a character without a picture. A character that the
    font lacks, or for which it has only the picture of a missing one, is left out.
    """
    count = struct.unpack_from(">H", font, 4)[0]
    tables = {}
    for i in range(count):
        tag, _, offset, _ = struct.unpack_from(">4sLLL", font, 12 + 16 * i)
        tables[tag.decode("ascii")] = offset

    long_offsets = struct.unpack_from(">h", font, tables["head"] + 50)[0]

    def outline(glyph):
        if long_offsets:
            start, end = struct.unpack_from(">2L", font, tables["loca"] + 4 * glyph)
        else:
            halves = struct.unpack_from(">2H", font, tables["loca"] + 2 * glyph)
            start, end = (2 * half for half in halves)
        return font[tables["glyf"] + start : tables["glyf"] + end]

    result = {}
    for code, glyph in unicode_map(font, tables["cmap"]).items():
        if glyph != 0:
            result[chr(code)] = outline(glyph)
    return result


def unicode_map(font, cmap):
    """Return {code: number of the picture} from the table for Unicode (format 4)."""
    count = struct.unpack_from(">H", font, cmap + 2)[0]
    records = [struct.unpack_from(">HHL", font, cmap + 4 + 8 * i) for i in range(count)]
    base = cmap + next(r[2] for r in records if r[:2] == (3, 1))
    kind, _, _, double = struct.unpack_from(">4H", font, base)
    if kind != 4:
        raise ValueError("unexpected kind of table: {}".format(kind))
    n = double // 2
    ends = struct.unpack_from(">{}H".format(n), font, base + 14)
    starts = struct.unpack_from(">{}H".format(n), font, base + 16 + double)
    deltas = struct.unpack_from(">{}H".format(n), font, base + 16 + 2 * double)
    offsets_at = base + 16 + 3 * double
    offsets = struct.unpack_from(">{}H".format(n), font, offsets_at)

    result = {}
    for i in range(n):
        for code in range(starts[i], min(ends[i], 0xFFFE) + 1):
            glyph = code
            if offsets[i]:
                at = offsets_at + 2 * i + offsets[i] + 2 * (code - starts[i])
                glyph = struct.unpack_from(">H", font, at)[0]
            if glyph or not offsets[i]:
                result[code] = (glyph + deltas[i]) & 0xFFFF
    return result


def judge(characters, drawn):
    """Return problems. Each character needs a picture, and one of its own."""
    problems = []
    missing = [c for c in characters if c not in drawn]
    if missing:
        problems.append("not in the font: " + "".join(missing))
    seen = {}
    for c in characters:
        picture = drawn.get(c)
        if picture == b"" and c != " ":
            problems.append("cannot be seen: U+{:04X}".format(ord(c)))
        elif picture and picture in seen:
            problems.append("looks the same: {} and {}".format(seen[picture], c))
        seen.setdefault(picture, c)
    return problems


def read_fonts():
    """Return {name: font as bytes} from the signed archive."""
    with tarfile.open(str(genode.archives()[archive_name()])) as archive:
        files = {m.name.split("/")[-1]: m for m in archive.getmembers() if m.isfile()}
        return {name: archive.extractfile(files[name]).read() for name in FONTS}


def archive_name():
    return "{}/{}".format(ARCHIVE, genode.VERSIONS[ARCHIVE])


def check():
    """Return problems for all of Genode's fonts."""
    problems = []
    for path, find in (
        ("logic/tests/name.rs", shown_characters),
        ("text/tests/text.rs", shown_in_files),
    ):
        characters = find((genode.ROOT / path).read_text(encoding="utf-8"))
        for name, font in read_fonts().items():
            found = judge(characters, pictures(font))
            problems += ["{}, {}: {}".format(path, name, p) for p in found]
    return problems
