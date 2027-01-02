"""Says if the tool chain is the one that Genode Labs publishes.

The program g++ is small. It starts the real compiler, the assembler and the linker, which are
other files, and puts parts of the libraries in what it makes. So all of the files for x86 are
summed, with their names, and one more or one less is also a difference.

The sum is made from the archive that tools/install_tool_chain fetches, and it checks the
checksum that genode.org states. To make it again:

    python3 tools/tool_chain.py build/genode-tool-chain.tar.xz

On GitHub another tool chain is red. Elsewhere it is said, because CLAUDE.md allows one that
was built here from the same source, where the published one cannot be fetched.
"""

import hashlib
import os
import pathlib
import sys
import tarfile

PUBLISHED = "8469758b18efd43fa79184b3b1d542ec6686123f1c3d794cd1eed9e4fe327b04"

# What takes part in a build for x86. The rest is for other processors, or not for building.
PARTS = (
    "bin/genode-x86-",
    "bin/x86_64-pc-elf-",
    "libexec/gcc/x86_64-pc-elf/",
    "lib/gcc/x86_64-pc-elf/",
    "x86_64-pc-elf/",
)
ARCHIVE_ROOT = "/usr/local/genode/tool/25.05/"
# Without these it is not a tool chain, whatever the sum is.
NEEDED = ("bin/genode-x86-g++", "bin/genode-x86-ld", "libexec/gcc/x86_64-pc-elf/14.2.0/cc1plus")


def _sum(stream):
    found = hashlib.sha256()
    while block := stream.read(1 << 20):
        found.update(block)
    return found.hexdigest()


def total(sums):
    """Return one sum for {name: sum}."""
    lines = "".join("{}  {}\n".format(sums[name], name) for name in sorted(sums))
    return hashlib.sha256(lines.encode()).hexdigest()


def installed(root):
    """Return {name: sum} for the files of a tool chain that is installed."""
    sums = {}
    for folder, _, names in os.walk(root, followlinks=True):
        for path in (pathlib.Path(folder, name) for name in names):
            name = path.relative_to(root).as_posix()
            if name.startswith(PARTS):
                with path.open("rb") as stream:
                    sums[name] = _sum(stream)
    return sums


def in_archive(path):
    """Return {name: sum} for the same files in the archive, without unpacking it."""
    sums, links = {}, {}
    with tarfile.open(path) as archive:
        for member in archive:
            name = "/" + member.name.lstrip("./")
            name = name[len(ARCHIVE_ROOT) :] if name.startswith(ARCHIVE_ROOT) else ""
            if not name.startswith(PARTS) or member.isdir():
                continue
            if member.isfile():
                sums[name] = _sum(archive.extractfile(member))
            elif member.islnk():
                links[name] = ("/" + member.linkname.lstrip("./"))[len(ARCHIVE_ROOT) :]
            else:
                links[name] = os.path.normpath(
                    os.path.join(os.path.dirname(name), member.linkname)
                )
    for name, target in links.items():
        sums[name] = sums[target]
    return sums


def check(root, strict, published=None):
    """Return (problems, a sentence, the sum). 'strict' is when another one is not allowed."""
    sums = installed(root)
    missing = [name for name in NEEDED if name not in sums]
    if missing:
        return ["there is no tool chain in {}: no {}".format(root, missing[0])], "", "missing"
    found = total(sums)
    if found == (published or PUBLISHED):
        return [], "the one from Genode Labs, {} files".format(len(sums)), found
    text = "NOT THE ONE FROM GENODE LABS: the sum of its {} files is {}".format(
        len(sums), found
    )
    if strict:
        return [text], "", found
    return [], text + ". Say so in the pull request", found


if __name__ == "__main__":
    print(total(in_archive(sys.argv[1])))
