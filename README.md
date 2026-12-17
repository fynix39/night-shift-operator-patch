# Night Shift Operator — Retro-Futuristic Mission Patch

[![make.fun bounty](https://make.fun/badge/u-tidy-panda-57-1115-night-shift-operator-retro-f06b832e.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-night-shift-operator-retro-f06b832e)
[![rank](https://make.fun/badge/u-tidy-panda-57-1115-night-shift-operator-retro-f06b832e/fynix39/night-shift-operator-patch/rank.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-night-shift-operator-retro-f06b832e)
[![reward](https://make.fun/badge/u-tidy-panda-57-1115-night-shift-operator-retro-f06b832e/fynix39/night-shift-operator-patch/reward.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-night-shift-operator-retro-f06b832e)

A program that draws one original retro-futuristic mission patch for an
autonomous night-shift AI operator: a bold helmeted operator bust under a
crescent moon and orbit swoosh, ringed by curved "NIGHT SHIFT /
AUTONOMOUS OPERATOR" lettering, in a limited mid-century screen-print
palette (navy, cream, orange, teal) with a stitched merrowed edge. The
emblem is designed to stay readable at sleeve-patch size: one focal
silhouette, no small detail, high dark/light contrast.

## How it works

`main.py` is pure Python standard library — no dependencies, no font
files. It rasterises span-filled shapes (circles, annuli, scanline
polygons, thick polylines) on a 2x supersampled canvas, box-downsamples
for antialiasing, and writes the PNG with a hand-rolled encoder. The
lettering is a vector stroke font drawn along circular arcs, so the
spelling is exact and the output is byte-for-byte deterministic.

Run it with:

```sh
python3 main.py
```

It writes `entry.png` (1024x1024) into `$MAKEFUN_OUTPUT_DIR`, falling
back to `/output`.

## License

MIT — see [LICENSE](LICENSE).
