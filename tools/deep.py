"""The slow checks of layer 1: are the tests good enough, and does random input hold?

- Mutation testing changes the logic in small ways, one at a time. Every change
  must make some test fail. A change that nobody notices is a hole in the tests.
- Fuzzing sends random input through the C++ header into the Rust code. It is run
  twice: with a build that shows the fuzzer which code it reaches, and then all
  it found once more with exactly the object file that is linked for Genode.
"""

import json
import os
import re

import genode

ROOT = genode.ROOT
WORK = ROOT / "build" / "deep"
HARNESS = ROOT / "tests" / "boundary"
SECONDS = int(os.environ.get("FUZZ_SECONDS", "60"))

CXX = ["clang++", "-std=c++20", "-O1", "-g", "-Wall", "-Wextra", "-Werror"]
CXX += ["-fsanitize=fuzzer,address,undefined", "-fno-sanitize-recover=all"]

# What cargo-fuzz uses to let libFuzzer see which Rust code is reached.
COVERAGE = "-Cpasses=sancov-module -Ccodegen-units=1"
for option in ["level=4", "inline-8bit-counters", "pc-table", "trace-compares"]:
    COVERAGE += " -Cllvm-args=-sanitizer-coverage-" + option


def judge_mutants(outcomes):
    """Return (problems, summary) from the file outcomes.json of cargo-mutants."""
    count = {}
    problems = []
    for outcome in outcomes["outcomes"]:
        if outcome["scenario"] == "Baseline":
            if outcome["summary"] != "Success":
                problems.append("the tests fail without any change")
            continue
        summary = outcome["summary"]
        count[summary] = count.get(summary, 0) + 1
        if summary == "MissedMutant":
            problems.append("nobody noticed: " + outcome["scenario"]["Mutant"]["name"])
    caught = count.get("CaughtMutant", 0) + count.get("Timeout", 0)
    if caught < 50:
        problems.append("only {} changes were tried and caught".format(caught))
    return problems, ", ".join("{} {}".format(n, k) for k, n in sorted(count.items()))


def inputs(output):
    """Return the number of inputs that libFuzzer says it has tried."""
    match = re.search(r"stat::number_of_executed_units:\s+(\d+)", output)
    return int(match.group(1)) if match else 0


def judge_fuzzing(output, least):
    """Return problems. A fuzzer that hardly ran has not shown anything."""
    if inputs(output) < least:
        return ["fewer than {} inputs were tried".format(least)]
    return []


def mutants():
    folder = WORK / "mutants"
    folder.mkdir(parents=True, exist_ok=True)
    try:
        genode.run(
            ["cargo", "mutants", "--workspace", "--output", folder, "--jobs", "2"]
            + ["--no-shuffle", "--colors", "never"]
        )
    except genode.Failed as error:
        if not re.match(r"exit code [23]\n", str(error)):
            raise
    text = (folder / "mutants.out" / "outcomes.json").read_text(encoding="utf-8")
    return judge_mutants(json.loads(text))


def fuzz(results, harness, object_file, most, seconds, least):
    """Try random input on one of the object files, at most 'most' bytes each.

    Fewer than 'least' inputs in a second is too few, but only ten seconds count.
    """
    source = HARNESS / (harness + ".cc")
    seeds = HARNESS / ("seeds" + harness[len("fuzz") :])
    corpus = WORK / ("corpus" + harness[len("fuzz") :])
    corpus.mkdir(parents=True, exist_ok=True)
    package = genode.OBJECTS[object_file][0]

    env = {"RUSTFLAGS": COVERAGE, "CARGO_PROFILE_RELEASE_LTO": "false"}
    command = ["cargo", "build", "--release", "--locked", "--package", package]
    command += ["--target", genode.RUST_TARGET, "--target-dir", WORK / "instrumented"]
    genode.run(command, env=env)
    folder = WORK / "instrumented" / genode.RUST_TARGET / "release"
    library = folder / genode.library(package)
    genode.run(CXX + [source, library, "-o", WORK / harness])

    command = [WORK / harness, "-max_len={}".format(most), "-timeout=10"]
    command += ["-print_final_stats=1", "-artifact_prefix={}/".format(results)]
    output = genode.run(
        command + ["-max_total_time={}".format(seconds), corpus, seeds],
        limit=seconds + 300,
    )
    problems = judge_fuzzing(output, least * min(seconds, 10))

    # The same input once more, now with exactly what runs on Genode.
    genode.compile_logic()
    used = WORK / (harness + "-used")
    genode.run(CXX + [source, genode.LOGIC / object_file, "-o", used])
    command[0] = used
    output_used = genode.run(command + ["-runs=0", corpus, seeds])
    problems += judge_fuzzing(output_used, 100)
    if problems:
        return problems, output[-2000:] + output_used[-1000:]
    return [], "{} inputs, of which {} were kept and tried on the code for Genode".format(
        inputs(output), inputs(output_used)
    )


def steps(folder):
    """Yield (step, problems, output, hashes)."""
    for name, check in (
        ("mutations", mutants),
        (
            "fuzzing the logic, {} s".format(SECONDS),
            lambda: fuzz(folder, "fuzz", "logic.o", 420, SECONDS, 10000),
        ),
        (
            # Shorter, because this is not a part of the trusted core.
            "fuzzing the text, {} s".format(SECONDS // 4),
            lambda: fuzz(folder, "fuzz_text", "text.o", 600, SECONDS // 4, 1000),
        ),
    ):
        try:
            problems, output = check()
        except (genode.Failed, OSError, ValueError, KeyError) as error:
            problems, output = [str(error).splitlines()[0]], str(error)
        yield name, problems, output, {}


def versions():
    def first_line(command):
        try:
            return genode.run(command).splitlines()[0]
        except (genode.Failed, IndexError):
            return "unknown"

    return {
        "rustc": first_line(["rustc", "--version"]),
        "cargo-mutants": first_line(["cargo", "mutants", "--version"]),
        "clang": first_line(["clang++", "--version"]),
    }
