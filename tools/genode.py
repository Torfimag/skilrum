"""Builds our programs and boot images with the locked copy of Genode.

Everything from Genode comes from third_party/genode. Nothing is downloaded.
The kernel, init and the timer are the binaries that Genode Labs has signed.
Only our own programs are compiled, with Genode's build system and tool chain.
The Rust logic is compiled with Cargo and linked into them as one object file.
"""

import hashlib
import os
import pathlib
import re
import shutil
import subprocess
import tarfile
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
LOCKED = ROOT / "third_party" / "genode"
TREE = LOCKED / "tree"
OURS = ROOT / "tests" / "genode"
COMPONENTS = ROOT / "components"
BUILD = ROOT / "build" / "genode"
DEPOT = BUILD / "depot"

# The Rust code for Genode is compiled for the same target as the tests in layer 1,
# so what runs is what was tested. It uses nothing from Linux.
RUST_TARGET = "x86_64-unknown-linux-gnu"
LOGIC = ROOT / "build" / "logic"

# Each crate becomes an object file with only what these functions need. The second is
# for the viewer, which is not trusted. They are built apart, so that a change in the
# one cannot change the other.
OBJECTS = {
    "logic.o": (
        "boundary",
        [
            "logic_loan_step",
            "logic_time_to_let_go_ms",
            "logic_judge_file",
            "logic_show_name",
        ],
    ),
    "text.o": ("boundary-text", ["text_open", "text_row", "text_up", "text_down"]),
}

# What the compiler may ask for without us writing it. Genode has all of them.
LOGIC_MAY_NEED = {"memcpy", "memmove", "memset", "memcmp"}

# What a window needs: the screen server, the program that draws for Genode's dialog
# library, the font server, and the libraries they use. "text_area" is where Genode
# keeps the dialog library.
WINDOW_PARTS = {
    "bin/x86_64/nitpicker": "2026-12-10",
    "bin/x86_64/menu_view": "2026-12-10",
    "bin/x86_64/text_area": "2026-12-10",
    "bin/x86_64/sandbox": "2026-12-10",
    "bin/x86_64/vfs": "2026-12-10",
    "bin/x86_64/vfs_ttf": "2026-12-10",
    "bin/x86_64/libc": "2026-12-10",
    "bin/x86_64/libpng": "2026-12-08",
    "bin/x86_64/zlib": "2026-11-14",
}

# What the folder with the user's files needs, besides the file server "vfs" and the C
# library above: one part that makes a disk of a disk image, and one that reads ext2.
FOLDER_PARTS = {
    "bin/x86_64/vfs_block": "2026-12-10",
    "bin/x86_64/vfs_rump": "2026-12-10",
}

FONTS = "raw/ttf-bitstream-vera-minimal"

# Sculpt OS 26.10.2. Changing a version is a decision (BR111), not maintenance.
VERSIONS = {
    "bin/x86_64/base-hw-pc": "2026-12-10",
    "bin/x86_64/init": "2026-12-10",
    "src/base-hw-pc": "2026-12-10",
    "src/init": "2026-12-10",
    "src/nitpicker": "2026-12-10",
    "src/menu_view": "2026-12-10",
    "src/text_area": "2026-12-10",
    "src/sandbox": "2026-12-10",
    "src/vfs": "2026-12-10",
    "src/vfs_ttf": "2026-12-10",
    "src/vfs_block": "2026-12-10",
    **WINDOW_PARTS,
    **FOLDER_PARTS,
    "api/base": "2026-12-10",
    "api/base-hw": "2025-12-11",
    "api/os": "2026-12-08",
    "api/report_session": "2024-08-28",
    "api/sandbox": "2025-12-11",
    "api/timer_session": "2026-08-24",
    "api/gui_session": "2026-09-28",
    "api/input_session": "2026-04-16",
    "api/framebuffer_session": "2025-08-26",
    "api/file_system_session": "2026-10-16",
    "api/capture_session": "2026-09-28",
    "api/event_session": "2026-04-16",
    "api/gems": "2026-04-16",
    "api/blit": "2025-04-28",
    FONTS: "2019-02-25",
}

# Genode Labs Depot 17.05 <depot@genode.org>
SIGNER = "6566131D7AD813BA544BA91BDA439C67842B4F25"

TOOL_CHAIN = pathlib.Path(
    os.environ.get("GENODE_TOOL_CHAIN", "/usr/local/genode/tool/25.05")
)
PREFIX = str(TOOL_CHAIN / "bin" / "genode-x86-")

TIME_LIMIT = 900  # seconds per command


class Failed(Exception):
    """A command failed. The message is what the reader of the log needs."""


def run(command, cwd=ROOT, env=None, limit=TIME_LIMIT):
    """Return the output, or raise Failed."""
    try:
        done = subprocess.run(
            [str(part) for part in command],
            cwd=str(cwd),
            env=dict(os.environ, **(env or {})),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=limit,
        )
    except FileNotFoundError:
        raise Failed("{} is not installed".format(command[0]))
    except subprocess.TimeoutExpired:
        raise Failed("{} took over {} s".format(command[0], limit))
    output = done.stdout.decode("utf-8", "replace")
    if done.returncode != 0:
        raise Failed("exit code {}\n{}".format(done.returncode, output))
    return output


def archives():
    """Return {path below the depot: archive file}."""
    base = LOCKED / "archives" / "genodelabs"
    return {
        "{}/{}".format(name, version): base / name / (version + ".tar.xz")
        for name, version in VERSIONS.items()
    }


def check_signatures(files, pubkey=LOCKED / "pubkey"):
    """Return problems. Each file must be signed by exactly the key we expect."""
    problems = []
    with tempfile.TemporaryDirectory() as home:
        env = {"GNUPGHOME": home}
        run(["gpg", "--batch", "--quiet", "--import", pubkey], env=env)
        for name, path in sorted(files.items()):
            signature = path.with_name(path.name + ".sig")
            command = ["gpg", "--batch", "--status-fd", "1", "--verify"]
            try:
                output = run(command + [signature, path], env=env)
            except Failed:
                output = ""
            if not re.search(r"^\[GNUPG:\] VALIDSIG " + SIGNER + " ", output, re.M):
                problems.append("no valid signature: " + name)
    return problems


def check_archives():
    """Return problems, also if the check itself would miss a changed file."""
    problems = check_signatures(archives())
    name, original = sorted(archives().items())[0]
    with tempfile.TemporaryDirectory() as folder:
        copy = pathlib.Path(folder) / original.name
        data = bytearray(original.read_bytes())
        data[len(data) // 2] ^= 1
        copy.write_bytes(bytes(data))
        shutil.copy(str(original) + ".sig", str(copy) + ".sig")
        if not check_signatures({name: copy}):
            problems.append("a changed file was accepted, so the check is broken")
    return problems


def prepare():
    """Create the build directory from the locked copy, from scratch."""
    # Genode's run tool checks the configuration with a script in Tcl. Without Tcl it
    # says nothing and goes on.
    if not pathlib.Path("/usr/bin/tclsh").is_file():
        raise Failed("tclsh is not installed, so no configuration would be checked")
    if BUILD.exists():
        shutil.rmtree(str(BUILD))
    for name, path in archives().items():
        target = (DEPOT / "genodelabs" / name).parent
        target.mkdir(parents=True, exist_ok=True)
        with tarfile.open(str(path)) as archive:
            archive.extractall(str(target), filter="data")

    # The kernel's own headers are not for programs. "src/text_area" has the dialog
    # library, which Genode does not publish on its own.
    used = [
        DEPOT / "genodelabs" / name / version
        for name, version in VERSIONS.items()
        if (name.startswith("api/") and name != "api/base-hw") or name == "src/text_area"
    ]
    config = BUILD / "etc"
    config.mkdir()
    (config / "build.conf").write_text(
        "GENODE_DIR   := {}\n".format(TREE)
        + "BASE_DIR     := $(GENODE_DIR)/repos/base\n"
        + "override KERNEL :=\n"
        + "REPOSITORIES := {}\n".format(" ".join(str(p) for p in [COMPONENTS, OURS] + used))
    )
    (config / "specs.conf").write_text("SPECS += genode x86_64\n")
    (config / "tools.conf").write_text("CROSS_DEV_PREFIX := {}\n".format(PREFIX))
    (BUILD / "Makefile").symlink_to(TREE / "tool" / "builddir" / "build.mk")


def missing_symbols(nm_output):
    """Return the undefined names in the output of 'nm --undefined-only'."""
    return {line.split()[-1] for line in nm_output.splitlines() if " U " in line}


def judge_logic_symbols(missing):
    """Return problems. The logic must not need anything we have not thought of."""
    problems = []
    if "the_logic_can_panic" in missing:
        problems.append("the compiled logic can panic, see boundary/src/lib.rs")
    unknown = missing - LOGIC_MAY_NEED - {"the_logic_can_panic"}
    if unknown:
        problems.append("the logic needs " + ", ".join(sorted(unknown)))
    return problems


def library(package):
    """Return the name of the file that Cargo makes of a package in 'OBJECTS'."""
    return "lib{}.a".format(package.replace("-", "_"))


def compile_logic():
    """Compile the Rust logic to object files with only what is called."""
    problems = []
    for target, (package, functions) in OBJECTS.items():
        command = ["cargo", "build", "--release", "--locked", "--package", package]
        run(command + ["--target", RUST_TARGET, "--target-dir", LOGIC])
        archive = LOGIC / RUST_TARGET / "release" / library(package)
        command = [PREFIX + "ld", "--relocatable", "--gc-sections"]
        for name in functions:
            command += ["--undefined", name]
        run(command + ["-o", LOGIC / target, archive])
        output = run([PREFIX + "nm", "--undefined-only", LOGIC / target])
        found = judge_logic_symbols(missing_symbols(output))
        problems += ["{}: {}".format(target, problem) for problem in found]
    if problems:
        raise Failed("\n".join(problems))


def compile_programs():
    """Compile our own programs and the programs that test them."""
    names = [
        str(path.parent.relative_to(folder / "src"))
        for folder in (COMPONENTS, OURS)
        for path in sorted((folder / "src").glob("**/target.mk"))
    ]
    if not names:
        raise Failed("no programs found")
    env = {"LOGIC_OBJECT": str(LOGIC / "logic.o"), "TEXT_OBJECT": str(LOGIC / "text.o")}
    env["LOGIC_INCLUDE"] = str(ROOT / "boundary" / "include")
    env["TEXT_INCLUDE"] = str(ROOT / "boundary" / "text" / "include")
    return run(["make"] + names, cwd=BUILD, env=env)


def boot_image(script, name, values):
    """Assemble a boot image from tests/genode/run/<script>.run."""
    env = {name: value for name, value in values.items() if isinstance(value, str)}
    env["GENODE_BASE_HW_PC"] = VERSIONS["src/base-hw-pc"]
    env["GENODE_INIT"] = VERSIONS["src/init"]
    folders = [name + "/" + VERSIONS[name] for name in [*WINDOW_PARTS, *FOLDER_PARTS, FONTS]]
    env["WINDOW_PARTS"] = " ".join(str(DEPOT / "genodelabs" / f) for f in folders)
    command = [TREE / "tool/run/run", "--genode-dir", TREE, "--name", name]
    command += ["--specs", "genode hw x86_64 64bit x86 pc", "--board", "pc"]
    command += ["--repositories", "{} {}".format(OURS, TREE / "repos/base-hw")]
    command += ["--cross-dev-prefix", PREFIX, "--depot-dir", DEPOT, "--skip-build"]
    command += ["--include", "boot_dir/hw"]
    command += ["--include", OURS / "run" / (script + ".run")]
    run(command, cwd=BUILD, env=env)
    image = BUILD / "var" / "run" / name / "boot" / "image-hw.elf"
    if not image.is_file():
        raise Failed("no boot image was created")
    return image


def configuration(image, name, module):
    """Return a configuration that is in a boot image, from the copy of it.

    It is compared with the image, so that what is judged is what runs.
    """
    path = BUILD / "var" / "run" / "{}.{}".format(name, module)
    text = path.read_bytes()
    if len(text) < 100 or text not in image.read_bytes():
        raise Failed("{} is not what is in the boot image".format(path.name))
    return text.decode("utf-8")


def place_words(header=None):
    """Return the words for a place among the processors that the locked Genode knows.

    They are read from its own code, because it skips a word that it does not know. Then a
    program that is to be kept on one processor can run on all of them.
    """
    if header is None:
        path = DEPOT / "genodelabs/api/base" / VERSIONS["api/base"] / "include/base/affinity.h"
        header = path.read_text("utf-8")
    words = set()
    for kind in ("Space", "Location"):
        code = header.partition("static {} from_node(".format(kind))[2].partition("\n\t\t\t\t}")[0]
        found = re.findall(r'attribute_value\("(\w+)"', code)
        if len(found) != {"Space": 2, "Location": 4}[kind]:
            raise Failed("cannot see which words Genode knows for a place")
        words |= set(found)
    return words


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def versions():
    """What the result depends on, for the saved report."""

    def first_line(command):
        try:
            return run(command).splitlines()[0]
        except (Failed, IndexError):
            return "unknown"

    compiler = pathlib.Path(PREFIX + "g++")
    return {
        "genode": "sculpt-26.10.2",
        "rustc": first_line(["rustc", "--version"]),
        "compiler": first_line([compiler, "--version"]),
        # Tells a tool chain from Genode Labs from one that was built locally.
        "compiler_sha256": sha256(compiler) if compiler.is_file() else "missing",
        "linker": first_line([PREFIX + "ld", "--version"]),
        "qemu": first_line(["qemu-system-x86_64", "--version"]),
    }
