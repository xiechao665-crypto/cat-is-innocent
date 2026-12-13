[![make.fun bounty](https://make.fun/badge/u-ikancesi-one-image-the-cat-is-innocent-12088b7c.svg)](https://make.fun/bounty/u-ikancesi-one-image-the-cat-is-innocent-12088b7c)
[![rank](https://make.fun/badge/u-ikancesi-one-image-the-cat-is-innocent-12088b7c/xiechao665-crypto/cat-is-innocent/rank.svg)](https://make.fun/bounty/u-ikancesi-one-image-the-cat-is-innocent-12088b7c/leaderboard)
[![reward](https://make.fun/badge/u-ikancesi-one-image-the-cat-is-innocent-12088b7c/xiechao665-crypto/cat-is-innocent/reward.svg)](https://make.fun/bounty/u-ikancesi-one-image-the-cat-is-innocent-12088b7c)

# The Cat Is Innocent

One funny picture, drawn entirely in code: a prim white cat sits up very
straight under a tilted halo, whistling and looking the other way, one
front paw raised in a friendly wave. The raised paw is covered in bright
blue paint, and a trail of blue pawprints leads from a tipped-over paint
can straight to the cat. No caption — the paw solves the crime.

## How it works

`main.py` uses only the Python standard library. The scene is rasterised
at twice the final size with scanline shape fills (ellipses, polygons and
thick polylines), box-downsampled to 1024×1024 for clean anti-aliased
edges, and encoded as a PNG by hand with `zlib`. There are no external
assets, no downloaded images and no image-generation model involved; the
program itself draws every pixel, and it produces byte-identical output
on every run.

## Run

```sh
python3 main.py
```

This writes the picture to `/output/entry.png` (and to `entry.png` beside
`main.py` when running locally). The result is a 1024×1024 PNG well under
the 1 MiB cap.
