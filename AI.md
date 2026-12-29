# Use of AI in this project

Skilrum (working name) is built with heavy, deliberate use of an AI
assistant. This file explains exactly how AI is used, what humans are 
responsible for, and the limits we hold to, so that anyone reviewing 
or trusting the system can judge it fairly.

## Summary

- AI writes most of the code, the tests, and the technical manual.
- Humans make every decision, and read the permission core line by line.
- There are no autonomous agents acting on the project.
- Design conversations are written by people.
- All of this is disclosed; nothing about the AI's role is hidden.

## What the AI does

- **Writes code** against our own interfaces, from a human's description
  of a whole task.
- **Writes and runs tests**, including in an emulator, and reports what
  it changed in the permissions.
- **Writes the technical manual** alongside the code, and keeps its
  tables in step with the code.
- **Researches and drafts** design documents, which a human then decides
  on.

## What humans do

- **Decide.** Every requirement, trade-off, and release's contents is a
  human decision, recorded in the decision register.
- **Read the permission core line by line**, in every release. The
  permission core is the small set of components that hand out rights
  (for the proof-of-concept: the file broker, the file chooser, and the
  C++ shell). For the rest of the code, a human understands what each
  component is allowed to do and does, at component level, from the
  manual.
- **Arrange independent review.** An outside reviewer reads the
  permission core before release 0.6, the first release meant for real
  use.

## Rules

1. **AI-written code is allowed where its use is disclosed and a human
   can explain what it does.** For the permission core, that means every
   line; for the rest, what each component is allowed to do and does.
2. **Design conversations are written by people.** The reasoning behind a
   decision is a human's, even when the AI drafted the options.
3. **No autonomous agents.** No agent acts on the project on its own. The
   AI runs when a person asks it to, on a task that person set.
4. **Contributions are held to a stricter line:** a contributor must be
   able to explain *every line* they submit, AI-written or not (see
   CONTRIBUTING.md). The difference from our own non-core code is stated
   openly here.

## How AI changes reach the repository

The assistant works on branches of its own and opens pull requests. Its
commits end with `Assisted-by: Claude`. For now they reach GitHub through
the owner's account, and a separate account is being set up. Nothing is
merged without a human deciding to merge it.

## Why we are open about this

A security system has to be trusted, and trust depends on knowing how the
thing was made. Being explicit also lets reviewers put their effort where 
it matters most: the small, human-read permission core.

## Risks, and what we do about them

The same assistant writes the code, the tests, and the manual, so a blind
spot could appear in all three at once. Against that:

- **Twin tests:** each behaviour is tested in at least two independent
  places.
- **Injected faults**, to check the tests catch real mistakes. So far the
  assistant has chosen them itself. From milestone P2 a different AI does.
- **A human reads the permission core**, where a mistake matters most.
- **Independent external review** before release 0.6.
