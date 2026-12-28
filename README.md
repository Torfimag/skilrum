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

- `rt/` — the only layer that knows Genode's interfaces.
- `components/` — our own components (the permission core).
- `genode-derived/` — code derived from Genode's source; see its own
  licence note below.
- `poc/` — the 0.1 proof-of-concept and the "break out" challenge.
- `tools/beroenden.py` — the dependency checker that keeps the plan
  ordered.
- `docs/manual/` — the technical manual.

## Building

Not yet. The 0.1 proof-of-concept build instructions will be added here
when it is ready. It targets Sculpt OS 26.10 on x86-64.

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
