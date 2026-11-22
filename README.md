# tcglive-enhanced

Visual-quality and performance improvements for **Pokémon TCG Live** (PC), applied
on top of the game's own local files — no server access, no network, and fully
reversible.

Two fronts:

1. **Texture upscaling** (`upscale/`) — card art and assets (playmat, card sleeve,
   coin, set logo) are reprocessed from 1024 to 2048 with a hybrid pipeline
   (Real-ESRGAN on edges + Lanczos on smooth areas, re-encoded as BC7). Result:
   noticeably sharper text and art.
2. **Quality/performance tweaks** (`tweaks/`) — enables MSAA (anti-aliasing) and
   lets you toggle vSync, via a surgical byte-patch of `globalgamemanagers`.

> ⚠️ **Legal note / scope.** This repository contains **code, documentation and a
> few comparison images** — tools that *you* run on *your own* copy of the game. It
> does **not** distribute the game's assets: no card textures/bundles, no Pokémon
> TCG Live binaries (`.gitignore` blocks them). The few images in `docs/images/`
> are small crops used only to illustrate the before/after of the processing. Cards
> and artwork belong to The Pokémon Company / Nintendo; this is a personal project —
> **keep the repository private** and use it for your own purposes only.

---

## Results

### Upscaling: before × after
Same region, side by side — on the left the **original 1024** upscaled by the GPU
(what the game shows today), on the right the pipeline's **native 2048**. The gain
shows in text and fine detail; on painterly art it's subtler, but with no halos or
artifacts.

![Upscaling comparison, original 1024 vs 2048](docs/images/upscaling_antes_depois.png)

### Compression: DXT5 (stock) × BC7 (this pipeline)
Textures are re-packed as **BC7** instead of DXT5. The top three rows compare crops;
the bottom row shows the **compression error amplified 4×** (brighter = more error):
DXT5 has far more banding/noise, BC7 is nearly clean. On the Pokégear card, PSNR
rises from **37.5 dB (DXT5) to 46.3 dB (BC7)**.

![DXT5 vs BC7 compression comparison](docs/images/compressao_dxt5_vs_bc7.png)

### Anti-aliasing: off × on (MSAA 8x)
Same card (Gardevoir ex) tilted in the viewer, before and after enabling MSAA with
`tweaks/patch_quality.py`.

![Card with and without anti-aliasing](docs/images/antialiasing_contexto.png)

The effect is obvious when you zoom into the **card's outer edge against the
background** (a pure geometry edge): without AA it becomes a staircase of pixels;
with MSAA 8x it's a smooth line.

![Edge zoom: staircase without AA, smooth line with AA](docs/images/antialiasing_borda.png)

---

## How it works (overview)

The game stores art as AssetBundles in a local cache, downloaded on demand:

```
%LOCALAPPDATA%Low\Unity\pokemon_Pokemon TCG Live\<card_id>\<hash>\__data
```

The pipeline reads that `__data`, extracts the texture, upscales it, re-compresses
and writes it back. A durable 2K copy is archived in `processed/` (outside the repo)
so you can reinstall after a game update or on a new machine.

The `tweaks` operate on `globalgamemanagers` (at
`...\Pokemon TCG Live_Data\globalgamemanagers`), which holds `QualitySettings`.

## Requirements

- Python 3.10+
- Packages: `pip install -r upscale/requirements.txt` (UnityPy, numpy, Pillow)
- Real-ESRGAN model: see `models/README.md`

Shortcut: `bash upscale/setup_env.sh` sets up the environment.

## Quick start

### Upscaling cards
```bash
# 1. build/update the map from the game cache
python upscale/build_map.py --cache "<cache path>" --out card_map.csv

# 2. process a batch (resumable via the manifest)
python upscale/run_batch.py --cache "<cache>" --out ./out \
    --config upscale/configs/v1_hibrido_bc7.json --list list.txt

# 3. install into the cache (with backup) and archive the 2K version
python upscale/install_cache.py --in ./out --cache "<cache>" --archive ./processed
```
`configs/v1_hibrido_bc7.json` is the approved card profile.
`restore_processed.py` reinstalls everything from `processed/` (e.g. a new PC, or
after the game recreates the bundles).

### Anti-aliasing and vSync
```bash
GGM="<...>\Pokemon TCG Live_Data\globalgamemanagers"

python tweaks/patch_quality.py --file "$GGM" --show         # show current state
python tweaks/patch_quality.py --file "$GGM" --aa 8 --vsync 0    # MSAA 8x
python tweaks/patch_quality.py --file "$GGM" --restore      # revert
```
Details and the technical rationale are in `tweaks/README.md`.

## Moving to another PC / recovering after data loss

What matters is versioning **this code** — it reproduces everything. On the new
machine:

1. `git clone` this repo + set up the environment (`setup_env.sh`).
2. Open the game once so it downloads the cards you use (or all of them by browsing
   the collection).
3. Run the pipeline — it finds the hashes for **that** installation and processes.

> The 2K bundles in `processed/` are keyed by `hash`, and the hash can differ
> between installations. So the clean path on another machine is to **reprocess**
> (fast and deterministic), not to copy the 11 GB. Keep those 11 GB on an external
> drive / cloud only as a time-saver, not as a dependency.

## Layout

```
upscale/        card and asset pipeline
  tcgup/        engine (pipeline, bc3, bc7, esrgan, compat, mipmaps)
  configs/      upscale profiles + validation thresholds
  run_batch.py, run_assets.py, build_map.py, install_cache.py, restore_processed.py
  evaluate.py, compare_runs.py, review_sheet.py   # QA/metrics
  batch/        guarded block-orchestration helpers (see batch/README.md)
tweaks/         patch_quality.py (AA + vSync) and technical notes
docs/           GUIA.md + metric reference for the tested profiles
models/         Real-ESRGAN model instructions
```

## Reverting / safety

- Cards: `install_cache.py` keeps a backup; `processed/` is the durable copy.
- `globalgamemanagers`: `patch_quality.py` creates a `.bak` and changes only the
  intended bytes (file size unchanged); `--restore` returns to the original.
