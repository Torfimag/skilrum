# Locked copy of Genode

What our components run on, and what we need to build for it. Nothing is fetched
from Genode during a build, so it can be repeated even if the source moves.

| Folder | What | Version | How it is checked |
|---|---|---|---|
| `archives/` | Kernel, init, timer and interfaces, as binaries and as source | Sculpt OS 26.10.2 | Signed by Genode Labs. `./test 2` checks every signature before it builds |
| `tree/` | Genode's build system and run tool, unchanged | Genode 26.02, commit `0f275e7afaab44e9a45cecd0eac0b88691278477` | Not signed. Compare with the commit, see below |
| `pubkey` | Genode Labs Depot 17.05, `6566 131D 7AD8 13BA 544B A91B DA43 9C67 842B 4F25` | | From `repos/gems/sculpt/depot/genodelabs/` in the same commit |

The archives come from <https://depot.genode.org/genodelabs/>. The version of each
is listed in `tools/genode.py`. The programs we test on are the same binaries that
Sculpt uses, not our own build of the same source.

**The build system is older than the rest.** The 26.10 version is only published at
Codeberg, which could not be reached when this copy was made. It works, but replace
it with the 26.10 version when possible.

Compare `tree/` with the original:

```bash
git clone https://github.com/genodelabs/genode && git -C genode checkout 0f275e7
diff -r third_party/genode/tree genode | grep -v '^Only in genode'   # no output = same
```

Nothing here is ours. The licence is Genode's, see `tree/LICENSE` and `NOTICE`.
