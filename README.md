# skilrum
The beginning of a desktop OS built on capabilities and security

*Skilrum is a working name. It may change when the proof of concept is published (POC).*

**Apps get the file you pick. Nothing else.**

A proof of concept on [Genode](https://genode.org): a document viewer that has been completely taken over by an attacker should still only reach the one file the user chose to give the viewer permission to in the first place. 

> **Status: nothing to run yet.** The rules and the test setup exist, the components do not.
> This is an experimental hobby project maintained by one person. **Do not rely on it to protect anything.**

## Written with assistens of AI

Much of the text and code here, is written with Claude. One person decides what is built and approves the rules. 

What we do about it:

- **Rules before code.** 19 rules say what must hold ([docs/regler.md](docs/regler.md), in Swedish). They were approved before any component was written.
- **Other eyes on the rules.** The rules were built in many iterations between a person and three different AI models (from different companys). The other AI models probably share blind spots with Claude, so this does not replace a human reviewer.
- **Every rule gets a test**, and a rule without a test that ran counts as a failure once its milestone is done.
- **Attacks and planted faults** will be used to check that the tests can actually fail.
- **Trusted components are called "unreviewed"** until someone other than the maintainer has read them. Today that means all of them.

What was asked, and to which model, is noted in [docs/ai](docs/ai/README.md).

## What the proof of concept should show

1. **One file.** A viewer under an attacker's control can only read the file the user picked.
2. **Take it back.** Once the user revokes access, it cannot read any more of that file.
3. **No way out.** It has no other way out than its own window.

We do **not** promise that the viewer forgets, or keeps secret, what it has already read.

## Known limits

- Bugs in Genode's kernel, in drivers or in firmware can break every rule.
- Covert channels, such as response times or processor load, are not covered.
- A user can still be talked into picking the wrong file.
- Look-alike letters from different alphabets cannot be exposed reliably in a file name.

The full list is in [docs/regler.md](docs/regler.md).

## Run the checks

You need Python 3.9 or later, [rustup](https://rustup.rs) and `cargo-deny`:

```bash
cargo install cargo-deny --locked
./test 1
```

| Command | Checks | State |
|---|---|---|
| `./test 1` | Formatting, warnings, tests in debug and release builds, dependencies, rule coverage | Works |
| `./test 2` | The components on Genode's own kernel in QEMU | Not built |
| `./test 3` | The same on a real computer | Not built |

A layer that is not built reports failure, not success.

## Licence

Our own code is available under either [MIT](LICENSE-MIT) or [Apache 2.0](LICENSE-APACHE), at your option.

Genode is licensed under AGPLv3 with an exception for linked components. When our components are distributed together with Genode, the AGPLv3 applies to the combined system.
