"""Tests for tool_chain.py: another compiler must be noticed, in any of its files."""

import io
import pathlib
import tarfile
import tempfile
import unittest

import tool_chain

CC1PLUS = "libexec/gcc/x86_64-pc-elf/14.2.0/cc1plus"
FILES = {
    "bin/genode-x86-g++": b"driver",
    "bin/genode-x86-ld": b"linker",
    CC1PLUS: b"compiler",
    "lib/gcc/x86_64-pc-elf/14.2.0/libgcc.a": b"library",
    "x86_64-pc-elf/bin/as": b"assembler",
    "bin/genode-riscv-g++": b"for another processor",
}


class ToolChain(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)
        for name, content in FILES.items():
            self.write(name, content)
        self.published = tool_chain.total(tool_chain.installed(self.root))

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    def check(self, strict=True):
        return tool_chain.check(self.root, strict, self.published)

    def test_the_published_one(self):
        problems, note, found = self.check()
        self.assertEqual((problems, found), ([], self.published))
        self.assertIn("Genode Labs, 5 files", note)

    def test_a_change_in_any_file_is_noticed(self):
        for name, content in FILES.items():
            self.write(name, b"something else")
            noticed = bool(self.check()[0])
            self.assertEqual(noticed, name != "bin/genode-riscv-g++", name)
            self.write(name, content)
        self.assertEqual(self.check()[0], [])

    def test_one_file_more_or_less_is_noticed(self):
        extra = "lib/gcc/x86_64-pc-elf/14.2.0/specs"  # tells the compiler to do other things
        self.write(extra, b"")
        self.assertTrue(self.check()[0])
        (self.root / extra).unlink()
        (self.root / "x86_64-pc-elf/bin/as").unlink()
        self.assertTrue(self.check()[0])

    def test_where_it_is_allowed_it_is_said(self):
        self.write(CC1PLUS, b"built here")
        problems, note, _ = self.check(strict=False)
        self.assertEqual(problems, [])
        self.assertIn("NOT THE ONE FROM GENODE LABS", note)
        self.assertIn("Say so in the pull request", note)

    def test_none_at_all_is_red_everywhere(self):
        (self.root / CC1PLUS).unlink()
        for strict in (True, False):
            self.assertIn("no tool chain", self.check(strict)[0][0])

    def test_the_sum_is_the_same_from_the_archive(self):
        path = self.root / "archive.tar.xz"
        with tarfile.open(path, "w:xz") as archive:
            for name, content in FILES.items():
                member = tarfile.TarInfo(tool_chain.ARCHIVE_ROOT + name)
                member.size = len(content)
                archive.addfile(member, io.BytesIO(content))
        self.assertEqual(tool_chain.total(tool_chain.in_archive(path)), self.published)

    def test_links_in_the_archive_count_as_what_they_lead_to(self):
        path = self.root / "archive.tar.xz"
        names = ("bin/x86_64-pc-elf-g++", "x86_64-pc-elf/bin/g++")
        with tarfile.open(path, "w:xz") as archive:
            member = tarfile.TarInfo(tool_chain.ARCHIVE_ROOT + "bin/genode-x86-g++")
            member.size = 6
            archive.addfile(member, io.BytesIO(b"driver"))
            for name, kind, target in (
                (names[0], tarfile.LNKTYPE, tool_chain.ARCHIVE_ROOT + "bin/genode-x86-g++"),
                (names[1], tarfile.SYMTYPE, "../../bin/genode-x86-g++"),
            ):
                member = tarfile.TarInfo(tool_chain.ARCHIVE_ROOT + name)
                member.type, member.linkname = kind, target
                archive.addfile(member)
        sums = tool_chain.in_archive(path)
        self.assertEqual(len(sums), 3)
        self.assertEqual(len(set(sums.values())), 1)


if __name__ == "__main__":
    unittest.main()
