# Cutest Cat Portrait — Milo

![badge](https://make.fun/badge/u-mfnakmal-cutest-cat-photo-contest-a8f65d39.svg)
![rank](https://make.fun/badge/u-mfnakmal-cutest-cat-photo-contest-a8f65d39/Shanumameyra/cutest-cat-portrait/rank.svg)
![reward](https://make.fun/badge/u-mfnakmal-cutest-cat-photo-contest-a8f65d39/Shanumameyra/cutest-cat-portrait/reward.svg)

Entry for the make.fun bounty **Cutest Cat Photo Contest**
(`u-mfnakmal-cutest-cat-photo-contest-a8f65d39`, $2 pool, free entry).

## The picture

`main.py` renders one original illustration — **Milo**, a ginger kitten with
huge glossy eyes, peeking out of a woven basket with his paws draped over
the rim, a pink ball of yarn beside him and a tiny butterfly overhead —
warm cream background, soft bokeh, caption "♥ Milo ♥".

![Milo the kitten](entry.png)

## How it works

Pure Python standard library, no Pillow, no network, no files read:

- A seeded LCG (fixed seed `20261206`) drives the decorative jitter only;
  the kitten is fixed geometry, so every run is byte-identical.
- A small software rasterizer (ellipses, polygons, arcs, thick lines) draws
  at 2x supersampling (2048x2048) and downsamples to 1024x1024.
- A minimal deterministic PNG encoder (stdlib `zlib`) writes
  `/output/entry.png` — no timestamps, no ancillary chunks.

## Run it

```sh
python3 main.py   # writes /output/entry.png (1024x1024, ~41 KB)
```

Verified: two consecutive runs produce identical sha256; the PNG is a
whole 1024x1024 RGB image, well under the 1 MiB gate.

## License

MIT — see [LICENSE](LICENSE).
