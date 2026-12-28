# Contributing to Skilrum

Thank you for your interest. This is a small project with a strong
security goal, so contributions follow a few clear rules. They exist to
keep the trusted parts of the system small, understood, and reviewable.

## Before you write code

**Open an issue and agree on the change first.** We would rather discuss
an idea before you spend time on it, so that your work fits the design
and is likely to be accepted. Unsolicited large pull requests are hard
to take.

## Size

**Keep contributions small — around 200 lines.** Small changes are
easier to review, and review is where most of our effort goes. Larger
work should be split and discussed in the issue first.

## You must be able to explain every line

Whatever tools you used, **you must be able to explain every line you
submit**, and what it is allowed to do. This applies whether or not AI
helped you write it. If AI helped, say so in the pull request; that is
welcome and expected (see AI.md), but it does not remove your
responsibility to understand the code.

## Sign-off (DCO), no CLA

We use the **Developer Certificate of Origin**. Add a `Signed-off-by`
line to each commit:

    Signed-off-by: Your Name <you@example.com>

(`git commit -s` adds it for you.) By signing off you certify that you
have the right to submit the code under the project's licence. **There
is no CLA** — you keep the rights to your contribution.

## Licence of contributions

- Code that only *uses* Genode's interfaces is dual-licensed
  **MIT OR Apache-2.0**, like the rest of our own code.
- Code **derived from Genode's source** carries **Genode's licence
  (AGPLv3 with the Genode exception)** and lives only under
  `genode-derived/`, in its own files. Never mix the two in one file.
- New third-party dependencies must have a compatible licence and are
  listed in `NOTICE`.

## Code and documentation

- **Code and comments are in English.**
- **Document what you change.** Each component has a page in the manual;
  keep it in step with the code. A check turns red when a page and the
  code disagree.
- **Run the checks.** The test suite must pass before the default branch
  changes.

## Security issues

**Do not open a public issue for a vulnerability.** Report it privately
as described in SECURITY.md.

## A good first contribution

The parts of the system that are **not trusted** — shells, themes, the
dock, additional keyboard layouts — need less review and are a good place
to start. The trusted permission core is reviewed line by line, and
changes there are handled with more care.
