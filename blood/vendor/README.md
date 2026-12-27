# Blood's ui packages, our own copy

The official packages of Blood 0.0.23 (tag `v0.0.23`, commit `f3fc22cb0beab5bef698feaf274a7d472deb61af`,
github.com/anomalyco/blood), under Blood's MIT license (`LICENSE`). The Wayland protocol files in `ui/linux/protocols` and
`ui/linux/third_party` keep their own notices at the top of each file.

**Why a copy:** on Linux, `ui` doesn't build as a downloaded package: Blood refuses wgpu's headers and inline assembly in downloaded
C code (anomalyco/blood#229). As workspace members these packages are treated as our own code, so **those limits don't apply to their
C**. Only these packages are here for that reason; every other package stays external. When #229 is fixed, delete this folder and
`../vendor-ui.sh`, and give `ui` a `source: .Blood` again.

**What changed:** `changes.patch`, all of it in `ui/linux`; the rest of the code is as it came. `../vendor-ui.sh` makes the copy from
Blood's cache, leaves out tests and the Windows and iOS code, takes the lines about tests out of each `package.blood`, fixes its file
paths, and puts the patch on. `../vendor-ui.sh check` says what differs from that; `../vendor-ui.sh patch` writes the patch again after a change.

1. **The display's own scale** (`wayland_linux.c`, `shell_linux.c`, `shell_linux.h`, `protocols_linux.c`). The original draws at a whole
   number of dots per point, so a display at 1.6 gets a picture at 2 that the compositor shrinks: 56 % more dots than the display has, and softer
   text. Ours asks for the scale with `wp_fractional_scale_v1` and gives the size in points to `wp_viewporter`, so there is one dot for each
   of the display's. Where the compositor lacks either, the original's way is used, untouched. The four files they need in
   `ui/linux/third_party` are wayland-scanner's, from `/usr/share/wayland-protocols`. In `wgpu_linux.c`, the points are spread over the dots
   there really are, so glyphs stay on whole dots at such a scale.
2. **Less work per dot** (`wgpu_linux.c`, `shaders.wgsl.inc`), with the same picture: at most 4 of 255 apart, but for single dots on a stroke's cut end.
   A solid rect over the whole window becomes the color the frame starts as, and what lies under it isn't drawn. A big plain rect is one flat color plus
   four strips for its corners, border and edges, and any rect's bare middle ends the shader at once. Solid triangles and rects replace instead
   of mixing. A straight stroke is a box along itself, not the box round it. A picture is cut to its clip before its dots are drawn.
3. **No hitch from growing text** (`text_linux.c`, `GLYPH_SINGLE_BIN_PX`). Text over 48 dots high sits on whole dots sideways, as it does up and down;
   the original does so over 128. The numbers on the highway made four pictures of every size they grew through, filled the atlas twice a second,
   and drawing everything again took 12 ms of that frame.
4. **Sideways scrolling** (`wayland_linux.c`, `shell_linux.h`). The original drops the wheel's sideways axis. Ours sends both ways of a pointer frame
   as one event, and marks a touchpad's as precise, as the Mac's side does.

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
