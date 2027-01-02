# Skilrum (working name)

A secure, capability-based desktop operating system, built on the
Genode OS Framework. Nothing in Skilrum has ambient authority: a program can
only reach what it has explicitly been granted, and plugging a cable in
grants nothing.

> **Status: early design and proof-of-concept. Not usable yet, and not
> safe for real data.** Releases 0.1–0.5 are experiments with minimal
> maintenance; 0.6 is the first release meant for real use. See the
> roadmap in the planning repository.

"Skilrum" is a working name and may change before the first release.

## What this is

- A desktop where the thing that opens a file cannot reach the network,
  and the thing with the network cannot read your files.
- Built in Rust on top of Genode. One thin layer (`rt/`) knows Genode;
  everything else is written against our own interfaces.
- The goal for milestone 1 is a standalone desktop. Networking, servers
  and organisations come later.

## Repository layout

Here now:

- `test` — runs the checks, see below.
- `components/` — our own programs for Genode. So far the file broker, which
  is trusted, and the document viewer, which is not.
- `tests/genode/` — test programs that run on Genode's own kernel.
- `logic/` — rules and decisions in Rust that do not need Genode.
- `text/` — turns a file into rows for the viewer, in Rust.
- `boundary/` — where C++ calls the Rust code, with the C++ headers. The
  only Rust with `unsafe`. `boundary/text/` is for the viewer and is built
  apart from the rest.
- `tests/boundary/` — random input through that boundary.
- `tools/` — the conductor, which builds, starts QEMU and judges, and the check
  of the rights map.
- `docs/` — the 19 rules (`regler.md`), what each program may reach
  (`rattighetskarta.md`) and how it may use it (`kontrakt.md`), all in
  Swedish, the log and decision records.
- `docs/manual/` — the technical manual, in Swedish. One page per program.
- `third_party/genode/` — a locked copy of what we need from Genode.
- `genode-derived/` — for code derived from Genode's source; see the
  licence note below. Empty.

Later:

- `rt/` — the only layer that knows Genode's interfaces.
- `components/` — also the file picker, the other half of the permission
  core.
- `poc/` — the 0.1 proof-of-concept and the "break out" challenge.

## Building

There is nothing to use yet, only checks to run. The target is Sculpt OS
26.10 on x86-64.

| Command | Checks | Needs |
|---|---|---|
| `./test 1` | Formatting, warnings, tests, dependencies, rule coverage, and that the manual is up to date | [rustup](https://rustup.rs), `cargo-deny`, Python 3.9 |
| `./test deep` | Changes the logic in small ways to see that a test notices, and sends random input through the boundary | As below, and `clang`, `libclang-rt-18-dev`, `cargo-mutants` |
| `./test 2` | Test programs on Genode's own kernel in QEMU | Ubuntu 24.04 on x86-64, `qemu-system-x86`, `expect`, `tcl`, `libfl2`, `e2fsprogs`, Genode's tool chain |
| `./test 3` | The same on a real computer | Not built. Reports failure, not success |

```bash
cargo install cargo-deny --locked
./test 1

sudo apt install qemu-system-x86 expect tcl libfl2 e2fsprogs
tools/install_tool_chain
./test 2
```

What `./test 2` shows so far. The viewer shows a file in a window, and the
test reads the text from the picture of the screen. The viewer gets no key
presses, lives on when the file is taken back, and copes with a refusal and
with a file that lies about its length. The file broker reads one file from a
folder on a disk image and lends a copy. It refuses links, folders, empty
files and files over one megabyte. A program in the place of the viewer cannot
reach the other files, cannot change its copy, and loses it half a second
after it is told to let go, whatever it does. When to lend and take back is
decided by the Rust logic. There is no file picker yet, so the file always has
the same name, and nothing has been tried on a real computer. Most refusals
have a twin with exactly that right, which must succeed.

What each program may reach is written in a map, `docs/rattighetskarta.md`.
`./test 2` compares it with the configuration before the system starts, and with
what Genode reports while it runs. Anything more than the map says is red, and so
is anything less. See `docs/manual/regelkontroll.md`, in Swedish.

## Licence

Our own code is dual-licensed under **MIT OR Apache-2.0** (see
`LICENSE-MIT` and `LICENSE-APACHE`). Code under `genode-derived/` is
derived from Genode's source and carries **Genode's licence (AGPLv3
with the Genode exception)**; it is kept in separate directories and is
never mixed into files under our own licence. Third-party components and
their licences are listed in `NOTICE`.

## Use of AI

This project is built with heavy use of an AI assistant, and that is
stated openly. AI-written code is allowed where its use is disclosed and
a human can explain what it does. Design conversations are written by
people. There are no autonomous agents acting on the project. See
`AI.md`.

## Contributing

Open an issue and agree on the change first. Keep contributions small
(around 200 lines). We use the Developer Certificate of Origin (DCO);
there is no CLA. See `CONTRIBUTING.md`.

## Security

Please report vulnerabilities as described in `SECURITY.md`, not in
public issues.
