# Security policy

## Project status

**Skilrum (working name) is early software.** Releases 0.1–0.5 are
experiments with minimal maintenance and known, unfixed issues; they are
not safe for real data. Release 0.6 is the first intended for real use.
Please keep this in mind when assessing risk.

## Reporting a vulnerability

**Please report vulnerabilities privately, not in public issues.**

- Contact: <to be filled in — two named people, per our coordinated-
  disclosure plan>.
- Encrypt your report if you can; a public key will be published here.
- Please include what you found, how to reproduce it, and the version or
  commit affected.

We follow **coordinated disclosure**: we will work with you on a fix and
a disclosure date, and credit you unless you prefer otherwise.

## What to expect

These are targets, refined as the project grows:

- **Acknowledgement** of your report within a few days.
- **An initial assessment** (is it a vulnerability, how serious) shortly
  after.
- **A fix or mitigation** on a timeline that matches the severity,
  delivered through the normal signed update path.

## Supported versions

Security fixes are provided for the current release line. The intention
is **at least five years of support per long-term-support release**; the
exact period for each release will be stated here. Computers below the
minimum supported version receive reduced rights by design until
updated. 

## Scope

**In scope:** the operating system and its trusted components (the
permission core, the screen server's labelling, approvals, the key and
traffic-control services), the update path, and our own applications.

**Documented limitations and inherited issues:** known shortcuts we have
recorded, and weaknesses in Genode itself, are tracked separately. Please
also report Genode issues to Genode. Our documentation states which
weaknesses are inherited and which are ours.

## A note on regulation

While this project is non-commercial open source, the EU Cyber
Resilience Act's obligations do not yet bind it. We nonetheless aim to
follow good coordinated-disclosure practice, keep a software bill of
materials, and document how we handle vulnerabilities, so that the
project is ready if that status changes.
