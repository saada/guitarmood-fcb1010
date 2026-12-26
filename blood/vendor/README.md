# Blood's ui packages, our own copy

The official packages of Blood 0.0.23 (tag `v0.0.23`, commit `f3fc22cb0beab5bef698feaf274a7d472deb61af`,
github.com/anomalyco/blood), under Blood's MIT license (`LICENSE`). The Wayland protocol files in `ui/linux/protocols` and
`ui/linux/third_party` keep their own notices at the top of each file.

**Why a copy:** on Linux, `ui` doesn't build as a downloaded package: Blood refuses wgpu's headers and inline assembly in downloaded
C code (anomalyco/blood#229). As workspace members these packages are treated as our own code, so **those limits don't apply to their
C**. Only these packages are here for that reason; every other package stays external. When #229 is fixed, delete this folder and
`../vendor-ui.sh`, and give `ui` a `source: .Blood` again.

**What changed:** no code. `../vendor-ui.sh` made the copy from Blood's cache and leaves out tests and the Windows and iOS code. In
each `package.blood` it takes out the lines about tests and fixes the file paths. `../vendor-ui.sh check` compares the copy with the cache.

| Package | Version | blake3 (from the lock file) |
|---|---|---|
| abi | 0.1.0 | f9a57b009d47427fc1678da5dcbe7cc8b981ed3a5f03338f38d9924e60764cc8 |
| ui | 0.1.0 | 2d8c5fc9a8c72a319e504cd822a4dd6c45770d2f3694f727d7c91d4114fbfb63 |
| ui.app | 0.1.0 | 477c6b5bb9afb53cc66b83e156c159160a6330dd7b17dea0114ee75511226115 |
| ui.authority | 0.1.0 | 613d3f8d55b589eae9b87fd98fce8b25b562a39602a05a841ed8c19d49ddc0eb |
| ui.doc | 0.1.0 | 187b736f6b32b12071c0f5373afdd78f5b774c75e3a2ff429779bffe9fe9ab9a |
| ui.handoff | 0.1.0 | c3098304e9dc99dd2c52e1e2fc5e83862a224d84109d8b65fb6fee332f3f81b6 |
| ui.render_plan | 0.1.0 | 3e1f4cd4ddf16c6c14880968f32f58c99181f683270e21d395464a37cce6a38e |
| ui.tokens | 0.1.0 | d275be61948974cf0b468b96c8951d0096cb70eac0be945800abdc2e294dfe42 |

To draw, build with `BLOOD_CC` set to the wgpu wrapper from `ui/README.md`. Without it everything still builds, but no window opens.
