# AI use

What was asked, to which model, and what came out of it. Newest last.

| Date | Model | Used for | Result |
|---|---|---|---|
| 2026-12-25 | Claude (Anthropic) | Draft of the 19 rules, the test setup and the start files of this repository | Rules approved by the maintainer |
| 2026-12-25 | ChatGPT (OpenAI), version not noted | Three questions about the design, the rules and the tests | Found that the viewer would see what the user types, two rules that could not both hold, and tests that could pass for the wrong reason |
| 2026-12-25 | DeepSeek, version not noted | The same three questions | Found that links and file names needed stricter rules. Two claims about Genode were wrong |
| 2026-12-26 | Claude (Anthropic), version not noted | Five clarifications of the rules R5, R6, R8, R10 and R17 | Approved by the maintainer, version 2.0 of the rules |
| 2026-12-28 | Claude Opus 5.6 (Anthropic) | Layer 2: test programs, boot images, conductor, and everything else in the first pull request | Written, run and tested by Claude. Five planted faults were caught. Read and merged by the maintainer |
| 2026-12-29 | Claude Opus 5.6 (Anthropic) | P1.1: the Rust logic, the boundary to C++, mutation testing and fuzzing | Written, run and tested by Claude. Four planted faults were caught. Not yet read by a person |
| 2026-12-30 | Claude Opus 5.6 (Anthropic) | P2.2: the document viewer, its Rust code, the checks that read the screen, and the first page of the manual | Written, run and tested by Claude. Planted faults led to a stricter check. Not yet read by a person |

Neither ChatGPT nor DeepSeek noticed that the user must be able to see which
file is currently shared (rule R18).

**For new entries:** note the exact model version, and save questions and
answers for anything that shapes a trusted component.
