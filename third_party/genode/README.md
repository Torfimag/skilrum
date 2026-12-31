# Locked copy of Genode

What our components run on, and what we need to build for it. Nothing is fetched
from Genode during a build, so it can be repeated even if the source moves.

| Folder | What | Version | How it is checked |
|---|---|---|---|
| `archives/` | Kernel, init, timer, interfaces and fonts, and what a window needs: the screen server, the font server, the dialog library and the program that draws for it. Also what reads a folder on a disk image. As binaries, and most of it as source | Sculpt OS 26.10.2 | Signed by Genode Labs. `./test 2` checks every signature before it builds |
| `tree/` | Genode's build system and run tool, unchanged | Tag `sculpt-26.10.1`, commit `22f087701d07d414fc5a036182b472971d72cc47` | Not signed. Compare with the commit, see below |
| `pubkey` | Genode Labs Depot 17.05, `6566 131D 7AD8 13BA 544B A91B DA43 9C67 842B 4F25` | | From `repos/gems/sculpt/depot/genodelabs/` in the same commit |

The source of `libc`, `libpng`, `zlib` and `vfs_rump` is not here because of its size, see `NOTICE`.
Genode does not publish its dialog library on its own. It is in `src/text_area`, and
the binary in `bin/x86_64/text_area`.

The archives come from <https://depot.genode.org/genodelabs/>. The version of each
is listed in `tools/genode.py`. The programs we test on are the same binaries that
Sculpt uses, not our own build of the same source.

**Why 26.10.1 and 26.10.2?** The latest version that is tagged in Genode's source
tree is 26.10.1. The archives with the kernel and init are from 26.10.2.

Compare `tree/` with the original:

```bash
git clone --depth 1 --branch sculpt-26.10.1 https://codeberg.org/genodelabs/genode
diff -r third_party/genode/tree genode | grep -v '^Only in genode'   # no output = same
```

Nothing here is ours. The licence is Genode's, see `tree/LICENSE`. The fonts and the
boot helper have their own, see `NOTICE`.
