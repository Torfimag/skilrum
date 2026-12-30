"""Reads what is on the screen, from the pictures that the program "desk" writes.

A program can write anything in its log, also that it shows a file. So the text is read
from the picture. No other program is used to recognise letters. The file that is shown
begins with one row for each character, where the character fills the whole row. A later
sign is known by looking exactly like one of those, at the same place in the row.
"""

import re
import struct
import zlib
from typing import NamedTuple

# Where the rows of the file are in the window of the viewer, in pixels. If the window
# changes, no text can be read and the tests are red. Then look at the pictures.
LEFT, TOP, ROW_HEIGHT, SIGN_WIDTH = 19, 36, 14, 7.225
ROWS = 30

SIGNS = "0123456789abcdef" + r"\xu{}FE"  # what can be read
WIDTH = 32  # signs in a row that is read
NOTHING = (1,) * 6 * ROW_HEIGHT  # the pixels where there is no sign, all light


class Picture(NamedTuple):
    width: int
    height: int
    rows: dict  # {y: number with one bit for each pixel, the leftmost first}

    def light(self, x, y):
        return self.rows.get(y, 0) >> (self.width - 1 - x) & 1


def pictures(lines, sender):
    """Return {name: picture} for all that are whole."""
    found = {}
    name = picture = None
    for line in lines:
        if line.sender != sender:
            continue
        start = re.fullmatch(r"picture (\w+) (\d+) (\d+)", line.text)
        row = re.fullmatch(r"row (\d+) ([0-9a-f]+)", line.text)
        if start:
            name = start.group(1)
            picture = Picture(int(start.group(2)), int(start.group(3)), {})
        elif row and picture and 4 * len(row.group(2)) == picture.width:
            picture.rows[int(row.group(1))] = int(row.group(2), 16)
        elif picture and line.text == "end " + name:
            found[name] = picture
            picture = None
    return found


def page(text):
    """Return the beginning of a file whose next row can be read: 'text', as bytes."""
    return b"".join(sign.encode() * WIDTH + b"\n" for sign in SIGNS) + text + b"\n"


def _sign(picture, row, column):
    """Return the pixels of one sign. The edges are left out, where two signs meet."""
    left = LEFT + round(column * SIGN_WIDTH)
    top = TOP + row * ROW_HEIGHT
    return tuple(
        picture.light(x, y)
        for y in range(top, top + ROW_HEIGHT)
        for x in range(left, left + 6)
    )


def read(picture, first=0):
    """Return the text after the rows of 'page', which start at row 'first'.

    A sign that is not exactly like one of them becomes a question mark. So does every
    sign in a column where one of them is missing or where two look the same, because
    then the page is not the one that was meant.
    """
    text = ""
    for column in range(WIDTH):
        known = {_sign(picture, first + i, column): s for i, s in enumerate(SIGNS)}
        known.pop(NOTHING, None)
        sign = known.get(_sign(picture, first + len(SIGNS), column), "?")
        text += sign if len(known) == len(SIGNS) else "?"
    return text


def rows_with_text(picture):
    """Return the numbers of the rows where there is something dark in the window."""
    return [
        row
        for row in range(ROWS)
        if any(
            not picture.light(x, y)
            for y in range(TOP + row * ROW_HEIGHT, TOP + (row + 1) * ROW_HEIGHT)
            for x in range(LEFT, LEFT + round(80 * SIGN_WIDTH))
        )
    ]


def png(picture):
    """Return the picture as a file that a person can look at."""

    def chunk(kind, data):
        sum_ = zlib.crc32(kind + data)
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", sum_)

    size = picture.width // 8
    rows = (picture.rows.get(y, 0).to_bytes(size, "big") for y in range(picture.height))
    header = struct.pack(">IIBBBBB", picture.width, picture.height, 1, 0, 0, 0, 0)
    data = zlib.compress(b"".join(b"\0" + row for row in rows))
    parts = [(b"IHDR", header), (b"IDAT", data), (b"IEND", b"")]
    return b"\x89PNG\r\n\x1a\n" + b"".join(chunk(*part) for part in parts)
