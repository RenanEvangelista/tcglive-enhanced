# Guide: upscaling Pokémon TCG Live cards (1024 → 2048, hybrid Real-ESRGAN, BC7)

This guide is for **agents** (and people) who will process the cards in batches. Section 12 describes the planned extension to playmat, card sleeves, coins and set logos, and section 13 covers mipmaps. It describes the process from scratch, why each decision was made, how to validate, install and revert, and how to **evaluate changes** to the pipeline before applying them to every card.

Everything here was tested on 2026-11-17 with the client that uses **Unity 6000.3.5f2**, on 5 cards from 4 generations. The result was visually approved by the project owner and worked in the game.

> **Warning.** Modifying client files likely violates The Pokémon Company's terms of use, and the risk of account punishment is not zero, even for visual-only changes. The pipeline changes **only textures** in the local cache. Do not touch game logic, memory, network or the executables. Always make a backup. The kit deletes nothing.

---

## 1. One-screen summary

| Item | Value |
|---|---|
| Where the cards are | `C:\Users\<user>\AppData\LocalLow\Unity\pokemon_Pokemon TCG Live\<card>\<hash>\__data` |
| File format | AssetBundle **UnityFS v8**, Unity **6000.3.5f2**, LZ4 blocks |
| Original texture | `Texture2D` with the same name as the folder (e.g. `sv1_ptbr_186`), **1024×1024, DXT5 (format 12), no mipmaps** |
| Quirk | The card (63×88 mm, ratio 0.716) is **stretched horizontally** to fill the square |
| Output | **2048×2048, BC7 (format 25)**, 1 mip, pixels inside the bundle itself, uncompressed bundle |
| Upscale | Undo the stretch → **Real-ESRGAN `realesr-general-x4v3` on edges/text only + Lanczos elsewhere + anti-halo** → stretch back |
| Time | ~36 s per card on 2 CPU cores (no GPU) |
| Size | ~0.3–0.9 MB → ~5.5–6.5 MB per bundle |
| Approved config | `configs/v1_hibrido_bc7.json` |

---

## 2. Kit layout

```
kit/
  GUIA.md                  this guide
  setup_env.sh             sets up the environment (pinned UnityPy & deps + 3 models with SHA-256)
  run_batch.py             batch processing (resumable), writes bundles + manifest.jsonl + metrics.csv
  evaluate.py              applies thresholds and generates avaliacao.md / avaliacao.json (OK/REVIEW/BLOCKED verdict)
  compare_runs.py          compares candidate vs reference on the golden set (ACCEPT/REVIEW/REJECT)
  review_sheet.py          visual sheet (original vs result) of the flagged cards
  install_cache.py         installs into the real cache with backup, SHA-256 check and --restore
  configs/
    v1_hibrido_bc7.json    APPROVED CONFIG (default for the batch)
    v1_hibrido_dxt5.json   same thing in DXT5 (the game's original format)
    ref_lanczos_bc7.json   reference: Lanczos only (no AI)
    ref_esrgan_puro_bc7.json  reference: pure ESRGAN, no mask or anti-halo
    cand_anime_bc7.json    example candidate (anime model), rejected in evaluation
    v2_hibrido_bc7_mip.json   REJECTED in game: v1 + mipmaps, aniso 4x, bias −0.5 (section 13)
    thresholds.json        thresholds and regression tolerances (calibrated, section 8)
  referencia_golden/        manifests, metrics, evaluations and sheets from the 4 calibration runs (section 8.2)
  tcgup/
    compat.py              loads UnityPy with stubs (pure-Python LZ4, embedded CommonString table)
    esrgan.py              Real-ESRGAN SRVGGNetCompact in NumPy (no PyTorch)
    pth_load.py            reads PyTorch .pth without PyTorch
    bc3.py / bc7.py        DXT5 and BC7 (mode 6) encoders/decoders in NumPy
    mipmaps.py             mipmap chain in the Unity layout (section 13)
    pipeline.py            per-card processing + metrics + validation
    sheets.py              visual sheet composition
    selftest.py            self-test run by setup
```

---

## 3. Setting up the environment

Requirements: Python ≥ 3.10 with `numpy`, `Pillow`, `opencv-python` (cv2) and `attrs`, plus `git` and `curl` with GitHub access. **No pip, PyTorch or GPU needed.**

```bash
cd kit
./setup_env.sh ./env          # clones UnityPy/fsspec/tpk_ar at pinned commits, downloads 3 models, runs the self-test
```

The output must end with `SELFTEST OK`. The environment path is saved in `kit/.env_path`. You can also set it with `TCGUP_ENV=/path`.

**Why so many workarounds?** The original environment had no pip access. So:
- **UnityPy** (`af1503d…`), **fsspec** and **tpk_ar** come straight from GitHub (they are pure Python).
- Compiled dependencies are stubbed. **LZ4** is decoded in pure Python, which is enough to read. For writing, the bundle is saved uncompressed.
- UnityPy's `.tpk` file lives in Git LFS and is not fetched by the clone. The game bundles already ship the TypeTree, so only Unity's **CommonString table** is missing — it's embedded in `compat.py`.
- **etcpak** (the BC encoder) is unavailable. So DXT5 and BC7 were written in NumPy. BC7 was checked against Pillow's DDS decoder and produced identical pixels.
- **PyTorch** is unavailable. So the SRVGGNetCompact network was reimplemented in NumPy, and the `.pth` weights are read without torch.

If your environment has pip, `pip install UnityPy` also works: `compat.py` uses the real UnityPy when it's installed. Even so, **keep the kit's encoders** so results stay reproducible.

---

## 4. Operating modes

**Mode A, local:** the kit runs on the same machine as the game (Windows with Python, or WSL pointing at `/mnt/c/...`).
1. Copy the whole cache to a working folder. Processing **always** reads from a copy.
2. Run `run_batch.py` on the copy.
3. Run `evaluate.py` and `review_sheet.py`, and do the human review.
4. **Close the game** and run `install_cache.py --cache <real cache> --run <run>`.

**Mode B, remote agent:** the agent runs in a container and accesses the PC through device tools, such as `device_list_dir`, `device_stage_files`, `device_commit_files` and `device_bash`.
1. List the card folders with `device_list_dir` (pattern `^[a-z0-9-]+_[a-z]{2,4}_[0-9]+[a-z]?$`; ignore those ending in `_t`, which are 256×256 thumbnails) and record each `__data`'s `mtimeMs`. Note: many folders exist without `__data`, because the game only downloads the card when it's shown. Skip those.
2. Bring the files over with `device_stage_files`, at most **50 per call**, keeping the `<card>/<hash>/__data` structure in a local `cache/` folder.
3. Run `run_batch.py`, `evaluate.py` and `review_sheet.py` in the container.
4. **Backup before swapping:** with `device_bash`, copy the card folders to `<cache>/_backup_originais/<card>/<hash>/` (`cp -rp`) **only if the backup doesn't already exist**, and check with `sha256sum`.
5. Install with `device_commit_files`, passing `expectedMtimeMs` (the `mtimeMs` from step 1). If the file changed since staging, the write is refused — which is what we want.
6. Check the SHA-256 on the device against `dst_sha256` from `manifest.jsonl`.
7. To revert, copy `_backup_originais` back (`cp -p`) or run `install_cache.py --restore` if there's Python on the PC.

> On the tested device, `device_bash` runs in a Linux VM with no internet, so pip doesn't work there. Do the heavy processing in the container and use `device_bash` only to copy, back up and check hashes.

---

## 5. Batch flow (step by step)

```bash
# 1) process (resumable; you can interrupt and run again)
python3 run_batch.py --cache ./cache --out ./runs/v1_bc7 --config configs/v1_hibrido_bc7.json --previews

# 2) evaluate
python3 evaluate.py ./runs/v1_bc7            # generates runs/v1_bc7/avaliacao.md and avaliacao.json

# 3) review visually (flagged cards, or a sample if none were flagged)
python3 review_sheet.py ./runs/v1_bc7        # generates runs/v1_bc7/revisao.png

# 4) install (game closed), dry run first
python3 install_cache.py --cache "<real cache>" --run ./runs/v1_bc7 --dry-run
python3 install_cache.py --cache "<real cache>" --run ./runs/v1_bc7

# undo everything:
python3 install_cache.py --cache "<real cache>" --restore
```

Tips:
- Use `--only a,b,c`, `--list file.txt` or `--limit N` to process part of the batch.
- **Start with 20–50 cards** from varied sets, evaluate, and only then process the rest.
- `--previews` writes PNGs (original and result) to `runs/<x>/previews/`. It's required for the visual sheets and for `compare_runs --sheet`. It costs ~3–4 MB per card, so on the full batch keep it to a sample.
- Each run folder is tied to one config. To change the config, use another folder (the script refuses to mix).
- `manifest.jsonl` is the source of truth, with one line per attempt: `status` = `ok`/`skip`/`erro`, source and destination hashes, and the metrics.

---

## 6. What the pipeline does to each card (and why)

1. **Identify.** The card's name is the folder name. Inside the bundle, the `Texture2D` with that name is the whole card. There are also `<set>_wp_..._<n>` (512×512, foil background), `<set>_etch_...` (1024×1024, emboss mask) and two `MaterialManifest` (MonoBehaviour). **Only the card texture is changed.** The manifests reference the textures **by name** (`_c`, `_w`), and the material is assembled at display time. So changing the texture size breaks no reference.
2. **Decode DXT5** (`bc3.decode`) and **flip vertically**, because Unity stores the image bottom-up.
3. **Undo the stretch:** 1024×1024 → **733×1024** (Lanczos). Upscaling on the real geometry stops the model from treating stretched letters as legitimate shapes.
4. **Hybrid upscale** (`pipeline.upscale_card`):
   - `lan` = Lanczos 2× (1466×2048).
   - `esr` = Real-ESRGAN 4× (2932×4096) downscaled with INTER_AREA to 2×.
   - **Anti-halo:** clamps `esr` to the local range (3×3 neighborhood) of `lan`, with ±4/255 slack. This removes the colored (orange-ish) halos that ESRGAN creates around edges.
   - **Edge mask:** Sobel gradient of luminance at the original resolution, `clip((g − 0.25) / 0.35)`, 3×3 dilation and σ 1.2 blur. It's ~1 on text and outlines and ~0 on smooth areas and subtle textures.
   - `output = mask·esr + (1 − mask)·lan`. Pure ESRGAN erased the brushed-metal pattern of the text box and the grain of the golden cards. The mask preserves those details.
5. **Stretch back** to 2048×2048 (Lanczos) and **flip** again.
6. **Encode.** BC7 mode 6 with 2 endpoint-refinement rounds, or DXT5 per the config.
7. **Write.** The pipeline updates `m_Width`, `m_Height`, `m_TextureFormat`, `m_CompleteImageSize` and `m_MipCount=1`, and **zeroes `m_StreamData`**, which puts the pixels inside the SerializedFile instead of the `.resS`. The old data stays in `.resS`, unused. The bundle is saved with `packer="none"`.
8. **Validate** (`pipeline.validate`). If any item fails, the card becomes `erro` and nothing is written:
   - same `path_id`s, same types and same Unity version;
   - every other object with identical TypeTree, and the other textures with identical bytes;
   - the card texture with the right size and format, and bytes matching what was encoded.
   The write is atomic (`.tmp` then `rename`).

### Formats
- **DXT5 (BC3):** the game's original format. On the 2048 source, PSNR is ~37.5 dB and visible blocks appear in gradients when zooming.
- **BC7 (mode 6):** same size (8 bits per pixel, 4 MB at 2048) and ~46 dB PSNR. Works on any DirectX 11+ GPU. Tested in game and it worked.
- **RGBA32:** lossless, but uses 16 MB of VRAM per card. Not recommended.
- **Mipmaps:** the original has none, and the approved config (v1) doesn't generate them either. The `v2_hibrido_bc7_mip` config does, but was tested in game and rejected (see section 13).

---

## 7. Metrics (without a high-resolution reference image)

There is no "true 2048 card" to compare against. So each metric measures a **symptom** and is tied to an **action**. All are computed by `pipeline.py` on the 1466×2048 image, before the final stretch.

| Metric | How it's computed | Good | Problem it indicates |
|---|---|---|---|
| `fidelity_psnr` | result downscaled (INTER_AREA) to 733×1024, compared with the original | high (≥30.5) | the model invented or altered content |
| `color_shift` | largest per-channel mean difference (0–255 scale) | ≤0.9 | the model shifted color or saturation |
| `sharpness_gain` | mean gradient in the edge region (mask > 0.5), result ÷ Lanczos | ≥1.05 | text and edges didn't get sharper |
| `texture_retention` | Laplacian std in smooth areas (mask < 0.05), result ÷ Lanczos | 0.85–1.25 | <0.85: texture erased; >1.25: texture invented |
| `halo_rate` | fraction of edge pixels where **raw** ESRGAN exceeds the Lanczos local range by more than 8/255 | ≤0.35 | diagnostic: the art style doesn't match the model |
| `esrgan_coverage` | mean of the mask | (informative) | how much of the card uses ESRGAN |
| `comp_psnr` | decoded texture compared with the texture before compression | BC7 ≥40, DXT5 ≥33 | encoder problem |

---

## 8. Continuous evaluation: golden set, thresholds and change protocol

### 8.1 Golden set
A fixed set of cards, used to compare **any** change. The initial (approved) one:

| Card | Why it's here |
|---|---|
| `sv1_ptbr_186` Pokégear 3.0 | Common Trainer, lots of text, brushed metal, strong gradients |
| `sv6_ptbr_095` Munkidori | Common Pokémon, illustrated art and text |
| `swsh9_ptbr_186` golden Ultra Ball | Golden card: shimmer, grain, text over gold |
| `me1_ptbr_186` Wally's Compassion | Watercolor full art, white outlined text over the art |
| `sm2_ptbr_169` golden Fighting Energy | Almost only gradients and shimmer ("don't-break-it" test) |

The reference numbers are in `referencia_golden/v1_bc7/manifest.jsonl`. The output is deterministic: reprocessing the golden set with the approved config must reproduce the same `dst_sha256` (e.g. `sv1_ptbr_186` → `d2d8b5c99474…`). If it doesn't, the environment differs, and that must be investigated before the batch.

Expand the set when a new card type appears, such as Special Illustration cards, another language or another generation. Whoever expands it must reprocess the **reference** with the same config.

### 8.2 Calibration results (golden-set medians)

| Run | fidelity | color | sharpness | texture | comp | time/card | evaluation |
|---|---|---|---|---|---|---|---|
| **v1-hibrido-bc7 (approved)** | 34.64 | 0.43 | 1.069 | 0.995 | 46.2 | 36 s | OK |
| ref-lanczos-bc7 | 40.69 | 0.08 | 1.000 | 1.000 | 47.8 | 8 s | SHARPNESS ×4 |
| ref-esrgan-puro-bc7 | 31.75 | 1.30 | 1.140 | 0.481 | 44.6 | 36 s | COLOR ×4, TEXTURE ×4 |
| cand-anime-bc7 | 35.60 | 0.92 | 1.002 | 0.995 | 45.8 | 23 s | COLOR ×3, SHARPNESS ×4 |

The thresholds in `configs/thresholds.json` were chosen so the approved version passes everything and the bad variants are flagged for the right reason. **They are thresholds calibrated on 5 cards.** After the first 50 cards of the real batch, revise them by looking at the distribution in `metrics.csv` and the visual sheet.

### 8.3 Protocol when an agent wants to change something
Applies to the model, mask parameters, anti-halo, encoder or format.

1. Create a new config in `configs/` with a new `version`. **Never edit the approved config.**
2. Run the candidate **on the golden set**, with `--previews`, in a new folder.
3. `python3 evaluate.py runs/<candidate>`: the verdict must be **OK**.
4. `python3 compare_runs.py runs/<reference> runs/<candidate> --sheet runs/<candidate>/comparacao.png`:
   - **ACCEPT:** no metric got worse beyond tolerance and some improved;
   - **REVIEW:** there's improvement and worsening in equal measure (a trade-off);
   - **REJECT:** more regressions than improvements.
5. **Mandatory human review of the visual sheet** before promoting. Good metric with bad image is a rejection.
6. When promoting: save the candidate as the new reference, record the change at the end of this guide, and only then run the batch.
7. To replace already-installed cards with a new version, use `install_cache.py` with the new run. The backup of the **true original** is preserved, because it's never overwritten.

### 8.4 Decision table (flag → what to try)

| Flag | First try | Second try |
|---|---|---|
| FIDELITY | `blend.esrgan_weight` 1.0 → 0.8 | model `realesr-general-wdn-x4v3` |
| COLOR | confirm `anti_halo.enabled=true` | back to `realesr-general-x4v3` (anime saturates more) |
| SHARPNESS (coverage ≥0.15) | `blend.grad_low` 0.25 → 0.18 | `anti_halo.margin` 4 → 8 |
| TEXTURE < 0.85 | `blend.grad_low` 0.25 → 0.32 | `blend.dilate_px` 3 → 1 |
| TEXTURE > 1.25 | enable `anti_halo` | `blend.esrgan_weight` → 0.8 |
| HALO high | keep anti-halo (already handles it) | try `realesr-animevideov3` on those cards only |
| COMPRESSION | `bc7_refine` 2 → 4 | check with Pillow's DDS decoder |
| validation error | **do not install**; read the `trace` in the manifest | — |

**Mixing by card type** is allowed. For example: if the golden cards need a different config, generate a list (`--list golden.txt`), run it with its own config and install that run separately. Document which config applies to which list.

---

## 9. Known pitfalls

- **Game open:** close it before installing or restoring.
- **The game updates cards:** if a card changes on the server, its `__data` changes. `install_cache.py` only swaps if the current hash is the processed one (or the backup is exactly the source). Otherwise, skip and reprocess.
- **Folders without `__data`:** cards not yet downloaded. Open the collection in game to download them, then copy the cache again.
- **`_t`** are 256×256 thumbnails. Out of scope, because upscaling doesn't pay off.
- **`__info`** holds only date, version and file name, no checksum. No need to touch it, but the backup copies it for safety.
- **Visual comparisons:** **never downscale the crops** to fit a sheet. Downscaling 2× takes the image back to 1024 resolution and hides all the upscale gain (and the DXT5 blocks too). This has happened twice in this project. The kit sheets (`tcgup/sheets.py`) show 1:1 crops of the 2× image and the original bilinear-upscaled, as the game does.
- **Space:** ~550 cards × ~6 MB ≈ 3.5 GB extra in the cache.
- **Time:** ~36 s per card on 2 cores (~5.5 h for 550). You can parallelize by splitting `--list` into parts and running several runs, each with its own folder, then installing each.
- **Another Unity version:** if the game updates the engine (check the version in the new bundles), run the golden set and test one card in game before the batch.

---

## 10. Agent checklist

- [ ] `setup_env.sh` finished with `SELFTEST OK`
- [ ] Working on a **copy** of the cache
- [ ] Config = `configs/v1_hibrido_bc7.json` (or a candidate approved via protocol 8.3)
- [ ] Pilot of 20–50 cards → `evaluate.py` OK → visual sheet reviewed by a human
- [ ] Full batch → `evaluate.py` → flagged cards reviewed
- [ ] Game closed → `install_cache.py --dry-run` → `install_cache.py`
- [ ] Hashes checked and the user told how to revert (`--restore`)

## 11. Change history of the approved config

| Date | Version | Change | Evidence |
|---|---|---|---|
| 2026-11-17 | v1-hibrido-bc7 | First version: hybrid general-x4v3 + anti-halo, BC7 | 5 cards visually approved and tested in game; Pokégear in BC7 confirmed in game |
| 2026-11-17 | 30-card pilot (v1-hibrido-bc7) | 30 cards from varied sets processed and installed | 29 ok, 0 errors, 1 skipped (alt art). Medians: fid 34.7 dB, texture 0.995, comp 44.7 dB. No validation errors |
| 2026-11-17 | Fix: alternate arts | pipeline now finds the 1024×1024 DXT5 texture even when its name ≠ folder (e.g. svalt_ptbr_174 → sv9_ptbr_052_alt) | svalt now processes |
| 2026-11-17 | Revised thresholds | sharpness_gain_min 1.05→1.03; color_shift_max 0.9→1.3 | reduces false positives on low-text cards; pilot became OK; ref-lanczos still caught |
| 2026-11-17 | MSAA 8× (globalgamemanagers) | antiAliasing 0→8 on both quality levels; 2-byte edit in the install folder | **Worked in game**: fixed the jagged card edges without blurring text (MSAA is geometry AA). Backup in _backup_globalgamemanagers |
| 2026-11-17 | vSyncCount 0→1 (globalgamemanagers) | unlocks the code's 60 FPS cap; 2-byte edit | **Worked**: native FPS rose to ~80. Diagnosis: the cap is shared memory bandwidth + CPU clocks, not GPU (71%) or VRAM. **Final user decision: cap at 60 again** (preference, turn-based game); MSAA 8× kept. .bat shortcuts left to toggle 60/80 |
| 2026-11-17 | v2-hibrido-bc7-mip (**rejected**) | v1 + mipmaps (12 levels, linear), trilinear, aniso 4, bias −0.5, ignore mip limit | Favorable simulation (13.4), but no visible difference in game; the observed jaggedness is geometry (13.8). Reverted to v1 |

---

## 12. Planned extension: playmat, card sleeves, coins and set logos

> **Status: researched, NOT yet implemented or tested in game.** The facts below were verified on 2026-11-17 by opening one package of each type. The current `pipeline.py` only processes cards (it requires `<set>_<lang>_<number>` and a 1024×1024 DXT5 texture), so each asset below needs its **own profile** and goes through the section 8.3 protocol before the batch.
>
> Other asset types were evaluated and **are out of scope**: attack and knockout effects (`attack_*`, `cards_*`; fast particles, invisible gain), board panels and the big board screen (`campaigns_*`, `board_*`; already 2048, some with mipmaps), avatars and clothing (textures in other packages, small on-screen character) and the interface in the install folder (program files, probably checked by the installer; higher risk).

### 12.1 Summary of the four assets

| Asset | Cache folders | Current texture | How it's stored | Suggested target | Priority |
|---|---|---|---|---|---|
| **Board playmat** | `tex_playmat_<id>` | 1024×1024, DXT5, no mipmaps | **Not stretched.** The art fills a horizontal band, and ~42% of the texture is transparent (alpha 0). The material (`mat_gameboard_playmat_<id>_landscape`) uses `_MainTex` with scale 1.25 and offset, so only ~80% of the texture shows, enlarged to full screen | **2048×2048 + mipmaps** (evaluate 4096) | **1** (biggest gain at 4K) |
| **Card sleeve** | `cs_<name>` (ignore `cs_<name>-t`, thumbnails) | 512×512, DXT5, no mipmaps | **Not stretched.** The card-shaped back is centered with light margins and alpha always 255 | **2048×2048 + mipmaps** | **2** (always visible, today at ¼ the front's resolution) |
| **Coin** | `cn_<name>` (ignore those ending in `-t`) | 512×512, DXT5, no mipmaps | Circular design. **Alpha is not a cutout:** values range 114 to 241, probably a shader shine mask. It must be preserved, not "cleaned" | **1024×1024 + mipmaps** | 3 (shows small) |
| **Set logo** | `expansion_<set>_<lang>` | 1024×328, DXT5, no mipmaps | Texture **plus a `Sprite` object** (`m_Rect` 1024×328, `m_PixelsToUnits` 100, central pivot). ~57% transparent | **2048×656** (with the Sprite fixed) | 4 (menus) |

In the sample, the coin package `cn_back_goldtcgl-d` and the sleeve `cs_30thcelebration_me5-5_etb` have **only** the Texture2D, which is simpler than a card. The playmat package `tex_playmat_cpn26-16` too. The diamond pattern (`TEX_Gameboard_ME_DiamondPattern`, 256×256, tiled 180×) and the playmat mask (2048×2048 DXT1, already with mipmaps) **do not** need treatment.

### 12.2 Differences from the card pipeline

1. **No stretch to undo.** None of the four is stretched. Upscale directly on the texture, only flipping vertically (Unity convention).
2. **Transparency:**
   - ESRGAN processes RGB only. Upscale the **alpha with Lanczos**, as already done for the cards.
   - **Playmat and logo:** fully transparent pixels have arbitrary RGB (compressor junk). Before ESRGAN, fill the RGB of the alpha-0 areas using the color of neighboring edges (dilation and simple inpainting). This keeps the model from making colored halos around the cutout. Afterwards, apply the upscaled alpha.
   - **Coin:** alpha is data. Upscale with Lanczos and **do not threshold**.
3. **Different scale factor:**
   - Sleeve 512 to 2048 = **4×**. Use the ESRGAN 4× output directly, no downscale. Since the source is small, the risk of inventing detail is higher, so watch `fidelity_psnr`.
   - Coin 512 to 1024 = 2×.
   - Playmat 1024 to 2048 = 2×, or to 4096 = 4×.
4. **Hybrid mask:** the same parameters (`grad_low` 0.25) are the starting point. Sleeve backs often have fine patterns (repeated logos, grain), so check `texture_retention` carefully.
5. **Mipmaps** (recommended for playmat, sleeves and coins, which show small or in perspective):
   - Generate the full chain, halving each level with Lanczos or box down to 4×4.
   - Encode **each level** in the same format (BC7 or DXT5) and concatenate the bytes from largest to smallest.
   - Update `m_MipCount` with the number of levels (12 for 2048), `m_CompleteImageSize` with the total bytes and `m_MipMap` with `true` if the field exists.
   - The package grows about 33%.
   - Validate by decoding level 0 and a small level.
6. **Set logo: fix the Sprite.** When doubling the texture:
   - multiply `m_Rect` and `m_RD.textureRect` by 2;
   - multiply `m_PixelsToUnits` by 2 (100 → 200), so the logo stays the same on-screen size;
   - keep `m_Pivot` and `m_Border`. The `m_RD` vertices are in world units and don't change if PixelsToUnits follows.

   Validate with `read_typetree()` before and after. **This is the highest-risk item for visual breakage** (logo shifted or cut), so test in game with a single logo before any batch.
7. **Validation:** same rule as the cards. Only the target texture (and the Sprite, for the logo) may change. Everything else in the package must be identical.

### 12.3 Suggested config profiles

Create in `configs/` (and generalize `pipeline.py` to read a `profile` field):

| Profile | Scale | Undo stretch | Alpha | Mipmaps | Format |
|---|---|---|---|---|---|
| `card` (current) | 2× | yes (733×1024) | Lanczos | no | BC7 |
| `playmat` | 2× (evaluate 4×) | no | Lanczos + fill RGB under alpha 0 | yes | BC7 |
| `sleeve` | 4× | no | Lanczos (always 255) | yes | BC7 |
| `coin` | 2× | no | Lanczos, **no threshold** | yes | BC7 |
| `expansion_logo` | 2× | no | Lanczos + fill RGB under alpha 0 | no | BC7, **with Sprite fix** |

### 12.4 Golden set and in-game tests

- Add **1 to 2 items of each type** to the golden set: the playmat `tex_playmat_cpn26-16`, the sleeve `cs_30thcelebration_me5-5_etb`, the coin `cn_back_goldtcgl-d` and the logo `expansion_sv10_ptbr`. Pick one more of a very different style (another color or design) for each type.
- In-game test order, **one item at a time, with backup** (`install_cache.py` works, since the `<folder>/<hash>/__data` structure is the same):
  1. **Playmat:** open a match with that playmat equipped and compare the art edges and the cutout outline.
  2. **Sleeve:** check the back in the opponent's hand and in the deck, at small size. Mipmaps should remove the jaggedness.
  3. **Coin:** do the start-of-match coin flip and check the shine, which depends on alpha.
  4. **Logo:** look in the shop or collection screen to see it's **in the same position and size**. If it's shifted, the Sprite fix is wrong.
- The section 7 metrics apply to all four. For the logo, mainly watch the letter sharpness. For the sleeve, fidelity, because of the 4× factor.

---

## 13. Mipmaps (plan and test case)

> **Status: tested in game on 2026-11-17, NOT approved.** The code is in the kit (`tcgup/mipmaps.py` and the config `configs/v2_hibrido_bc7_mip.json`), but the Pokégear test (`sv1_ptbr_186`) **showed no visible difference**, and the card was reverted to v1. The jaggedness that motivated the test is on the **card's edge (silhouette)**, not the image inside it. That's geometry aliasing, which mipmaps don't fix (see 13.8). The approved config remains `v1_hibrido_bc7`. Do not promote v2 without a new reason.

### 13.1 Why do it
The original cards (1024) already shipped without mipmaps (`m_MipCount = 1`). When the card shows small on the table (~150 px wide), the GPU samples the large texture skipping pixels. The result is broken text, jaggedness and shimmer when the card moves. Going to 2048, the GPU skips even more pixels, and the effect worsens. Mipmaps store downscaled copies of the texture (1024, 512, …, 1×1), and the GPU uses the right-sized copy. **Zoom changes nothing:** level 0 is still the 2048.

### 13.2 How it's done (`tcgup/mipmaps.py`)
- The full chain has **12 levels** for 2048 (2048 → 1). Each level is generated **straight from level 0** by area averaging (`INTER_AREA`) **in linear space**: the texture is sRGB (`m_ColorSpace = 1`), and averaging in sRGB darkens light text on a dark background.
- Each level is encoded in the texture's format (BC7/DXT5). The bytes are concatenated largest to smallest, which is Unity's layout. Levels smaller than 4×4 (2×2 and 1×1) occupy a 4×4 block, with the border replicated.
- The size grows **+33%**: texture from 4,194,304 → 5,592,432 bytes; Pokégear bundle from 5.5 → 6.9 MB.

### 13.3 Texture2D fields changed (beyond width, height, format and data)

| Field | Before | After | Why |
|---|---|---|---|
| `m_MipCount` | 1 | 12 | number of levels |
| `m_CompleteImageSize` | 4,194,304 | 5,592,432 | total bytes of all levels |
| `m_IgnoreMipmapLimit` | false | **true** | with mipmaps, a "half-resolution texture" quality setting would make the game load the card at 1024; this forces 2048 always |
| `m_TextureSettings.m_FilterMode` | 1 (bilinear) | **2 (trilinear)** | smooth blend between levels, no "jumps" when the card changes size in animations |
| `m_TextureSettings.m_Aniso` | 1 | **4** | the texture is stretched (1024 → 733 useful width); without anisotropic, the GPU picks the level by the more compressed axis and blurs the other |
| `m_TextureSettings.m_MipBias` | 0 | **−0.5** | pulls half a level toward the sharper side |

### 13.4 Simulation that justified the parameters
Card rendered at 150 px wide, sampled like the GPU does. "Shimmer" is the mean difference between two frames with the card shifted 0.35 px. "Distance from ideal" is the difference from a perfect downscale (area averaging). In both, lower is better. The image is in `referencia_golden/simulacao_mipmaps_pokegear.png`.

| Variant | Shimmer | Distance from ideal |
|---|---|---|
| no mipmaps (today) | 7.96 | 7.44 |
| mip trilinear | 2.11 | 6.33 (too blurry) |
| mip + bias −0.5 | 2.76 | 4.44 |
| mip + aniso 4× | 2.82 | 3.28 |
| **mip + aniso 4× + bias −0.5 (chosen)** | **3.40** | **2.56** |

### 13.5 Caveats
- **The game or driver may override the filter.** If the game's `QualitySettings` turn anisotropic off, the texture's `m_Aniso` is ignored, and the result lands like "mip + bias −0.5" in the table (still much better than today). In AMD Software you can force anisotropic in the game profile ("Anisotropic Filtering").
- Level 0 is **byte-for-byte identical** to the no-mipmap version. Any difference at zoom would indicate a loading problem, not the image.
- Validation: only the card's Texture2D changes (the fields above). All other objects stay identical, and each level is decoded and checked.

### 13.6 In-game test (Pokégear)
1. Close and reopen the game. Build or use a deck with Pokégear 3.0 and enter a match.
2. Compare the Pokégear **small in hand and on the table** against another card swapped without mipmaps (Munkidori, Ultra Ball, etc.). The text should be cleaner and nearly shimmer-free when moving.
3. Open the Pokégear at **zoom**: it must look the same as before (sharp, at 2048).
4. Revert: `_backup_bc7_sem_mip/voltar_para_bc7_sem_mip.bat` (back to BC7 without mipmaps). The game originals remain in `_backup_originais`.

### 13.7 Plan after confirmation
1. Run `v2_hibrido_bc7_mip` on the golden set, with `evaluate.py` and `compare_runs.py` against `v1`. The metrics are computed on level 0, so they should be **equal**; the mipmap gain is seen in game and in the simulation.
2. If approved in game: promote v2 to the default config, record it in the history (section 11) and use it in the batch.
3. For cards **already installed** on v1, just reprocess with v2 and run `install_cache.py` with the new run. The true-original backup is preserved.
4. Apply the same module to the section 12 assets (playmat, sleeves and coins), which also benefit from mipmaps.
5. Fine-tune if needed, via protocol 8.3:
   - looks **blurry** in game: `mip_bias` −0.5 → −0.75 or `aniso` 4 → 8;
   - still **shimmers**: `mip_bias` −0.5 → −0.25.

### 13.8 In-game result and lesson
- **No visible difference** on the small Pokégear versus v1. The 13.4 simulation measures the content **inside** the card, and in this case the game didn't show a relevant problem there (probably because of the game's or driver's own filter).
- The jaggedness the user saw is on the **tip and edge of the card**, i.e. the outline of the 3D object (the card's "quad" or mesh) against the board. That's **geometry aliasing**: it depends on anti-aliasing in rendering (the game's MSAA/FXAA/TAA, or supersampling), not the texture. **No texture or mipmap change fixes it.**
- Paths for that problem are outside asset scope: the game's own anti-aliasing or quality option, if it exists, or video-driver features. Do not change program code or config files.
- **Lesson for agents:** before building a solution, confirm **where** the artifact is (inside the image or on the object's outline). A user screenshot, zoomed on the problem, settles it.

### 13.9 ReShade (SMAA/FXAA) for the edge jaggedness — tested and discarded
- Context: on this PC (Ryzen 7 5700U, Vega 8) the game runs on **DirectX 11**. The game itself denies DX12 on integrated ATI GPUs (see `Player.log`: "D3D12 API denied by user filter"). The AMD driver anti-aliasing options had no effect.
- Tested: ReShade 6.8.0 **normal version**, never the "full add-on support" one in an online game, with SMAA and FXAA from the SweetFX pack and presets: threshold 0.05, 0.08 + CAS, 0.12 and luma 0.15.
- Result: SMAA smooths the card edges, but **always blurs the letters a little**, at any threshold. The user preferred without. ReShade was **removed entirely** (`dxgi.dll`, `ReShade.ini`, `ReShade.log`, presets and `reshade-shaders`).
- Conclusion: the card edge jaggedness stays as a game limitation. Do not propose ReShade, code mods or process injection for this again.

### 13.10 Supersampling via AMD VSR — tested, no effect
- Tested: enabling Virtual Super Resolution in AMD Software and picking a resolution above the monitor (QHD) in the game itself. **Did not work** on this PC.
- Final situation of the card-edge jaggedness: texture, mipmaps, driver anti-aliasing, ReShade (SMAA/FXAA) and VSR were all tried. The only remaining fix would be a **code mod** that enables Unity's anti-aliasing (MSAA) on the camera, which is invasive, violates the terms of use and breaks on every update. **User decision: accept it as a game limitation.** Do not propose again.

---

## 14. Current state of the user's machine and what to do when the game updates

> Record to resume the work in another conversation (Claude's memory is disabled on this account). Machine: Ryzen 7 5700U + Radeon Vega 8, external QHD 120 Hz monitor. Game on Unity 6000.3.5f2, DirectX 11.

### 14.1 What's applied now (2026-11-17)
1. **High-resolution cards (2048, BC7):** **34 cards** in the cache in BC7 2048 (config `v1-hibrido-bc7`): the 5 test ones + the 29 pilot. **413 downloaded originals** remain to process (+117 not yet downloaded). Map: `mapdata/`.
2. **MSAA 8× anti-aliasing + unlocked native FPS** — two edits in the same `Pokemon TCG Live_Data/globalgamemanagers`, each 2 bytes, file size unchanged:
   - `antiAliasing` 0 → **8** on both levels ("Medium" and "Ultra"): **fixed the jagged card edges** without blurring text (MSAA is geometry AA). Worked.
   - `vSyncCount` 0 → **1** on both levels: made the game ignore the code's 60 FPS cap and run **native**. The Vega 8 sustains **~80 FPS** (the chip's ceiling) in this game at QHD. Worked.
   - SHA of the final installed file: `81241fce…`.
3. **FPS: final user decision = capped at 60** (with MSAA 8×), installed `globalgamemanagers` = `antiAliasing` 8 + `vSyncCount` **0**, SHA `22b683f72596cd5a`. The real native ceiling is ~80 (unlockable), but the user preferred 60 for a turn-based game. Diagnosis of why it doesn't exceed ~80: **it's not the GPU or VRAM** — in Task Manager the GPU sat at 71% (headroom) and VRAM at ~1.3 GB; the ceiling comes from the integrated platform's **shared memory bandwidth** (Vega 8) + held-back CPU clocks (seen at 3.12 GHz). Levers for more FPS, if ever wanted: wall power + "Best performance" power plan and RAM in **dual channel**. The monitor's FreeSync covers any FPS below 120, so 60 or 80 are both tear-free. Lossless Scaling isn't needed.
4. **NOT applied / discarded:** card mipmaps (no effect, section 13), ReShade (blurred text, removed, 13.9), VSR (no effect, 13.10). AFMF doesn't exist on this GPU.

### 14.2 Backups on the user's disk (game folder and cache)
- Cache: `...\AppData\LocalLow\Unity\pokemon_Pokemon TCG Live\_backup_originais` (game original cards) and `_backup_dxt5_hibrido` (DXT5 version of the Pokégear).
- Install: `...\The Pokémon Company International\Pokémon Trading Card Game Live\_backup_globalgamemanagers\`. **Installed now = 60 FPS, MSAA 8×, vSync 0** (SHA `22b683f7…`). Shortcuts to toggle (close the game first):
  - `restaurar_original.bat` → factory (MSAA 0, vSync 0), SHA `0dc12956…`;
  - `voltar_para_msaa_sem_vsync.bat` → MSAA 8×, vSync 0 = **60 FPS** (current state), SHA `22b683f7…`;
  - `ir_para_80fps.bat` → MSAA 8× + vSync 1 = **~80 native FPS**, SHA `81241fce…` (file `globalgamemanagers_msaa_80fps`).

### 14.3 When you UPDATE the game — playbook
An update may replace `globalgamemanagers` (reverting MSAA to 0) and may downgrade the cache textures. Lossless Scaling and the AMD settings are **not** affected.

**Before updating (optional, recommended):** run `_backup_globalgamemanagers\restaurar_original.bat` to leave the game in factory state, avoiding the update verifier finding a modified file.

**After updating:**
1. **Check the Unity version.** If the new bundles are no longer `6000.3.5f2`, test 1 card and the MSAA before any batch (layouts and offsets may change).
2. **Reapply the MSAA and native FPS** (two fields in QualitySettings: `antiAliasing`→8 and `vSyncCount`→1). DO NOT reuse this build's offsets (antiAliasing at 220692/220896, vSyncCount at 220704/220908): a new build moves the position. Always relocate both fields by name (the script below already finds them by node name) and apply the 2-byte patch to each, with a backup first:
   ```python
   # with the kit environment (TCGUP_ENV) and the new globalgamemanagers at <p>
   from tcgup import compat; U=compat.load_unitypy()
   from UnityPy.helpers import TypeTreeHelper as TTH
   # download the types tpk once (the kit stubs it by default):
   #   curl -sSL -o <env>/src/UnityPy/UnityPy/resources/lzma.tpk \
   #     https://media.githubusercontent.com/media/K0lb3/UnityPy/master/UnityPy/resources/lzma.tpk
   env=U.load(p); qo=[o for o in env.objects if o.type.name=="QualitySettings"][0]
   offs=[]; orig=TTH.read_value
   def patched(n,r,c):
       if n.m_Name=="antiAliasing": offs.append(r.Position)
       return orig(n,r,c)
   TTH.read_value=patched; qo.read_typetree(); TTH.read_value=orig
   # byte-patch 0->8 (or 4/2) at the offsets, size unchanged; backup first
   ```
   Afterwards confirm `antiAliasing` reads [8,8] and that only those bytes changed. Install with a backup, as in 14.2. *(Note: `tweaks/patch_quality.py` now does all of this automatically — auto-locating offsets, patching and backing up.)*
3. **Reapply the textures:** if the game downgraded the cards to 1024, reprocess with the kit (section 5) and reinstall. The true-original backup is preserved.
4. **Lossless Scaling / AMD:** nothing to do; they persist.

### 14.4 MSAA performance tuning
If 120 FPS don't hold (the Lossless Scaling base number drops below 60), change `antiAliasing` from 8 to **4** or **2** (same 2-byte edit). 8× is the heaviest; 4× is usually the best balance on the Vega 8.

---


### 14.5 Archive of processed cards (to AVOID reprocessing after a game update)

The finished 2K bundles are copied to a **persistent archive** on the user's disk:
`Documents\TCGLive_Upscale\processed\<card_id>\<hash>\__data`. This exists in addition to the live copy in the game cache, which an update may overwrite.

**After a game update** (that reverts cards to 1024), instead of reprocessing everything:
1. `restore_processed.py --archive "Documents\TCGLive_Upscale\processed" --cache <cache>` (or the `device_bash` equivalent: copy back each saved `__data` whose `<card_id>/<hash>` still exists in the cache). This backs up the new original and puts the saved 2K on top. **Instant, no ESRGAN.**
2. Cards whose **hash changed** (the update downloaded new art) are skipped by the restore and enter the normal flow: `build_map` marks them `original` and `run_batch` reprocesses only those.

That way the heavy work (ESRGAN, ~50s/card) is only redone on the cards the game actually changed. Archive size: ~5.5 MB per card (the 442 ≈ 2.4 GB).

Golden rule when updating: run `restaurar_original.bat` (globalgamemanagers) before updating; after the update, reapply MSAA/vSync (14.3) and run `restore_processed.py` for the cards.


## 15. Master card map (index to avoid rework and to revert)

`build_map.py` generates an index of ALL card folders in the cache. The key is the **card_id** (e.g. `sv1_ptbr_186`), which is the game's own identifier: it's the folder name in the cache, the `Texture2D` name inside the bundle and the `_c` reference in the MaterialManifest. In other words, **the card_id is the link between the image and the game code** — no commercial name needed (the game's card database uses a proprietary binary format; the card_id is more precise for a technical index).

**Files generated in `mapdata/`:**
- `card_map.csv` — one line per folder (card and thumbnail) with: card_id, set, lang, number, **state**, has_data, hash, bytes, mtime, **sha256**, has_backup, cache path and backup path.
- `card_map.json` — indexed by card_id (cards only), with the associated thumbnail.
- `MAPA_resumo.md` — counts per set and in total.

**Each card's state (`state`):**
- `nao_baixada` — folder exists but no `__data` (the game only downloads when the card is seen). Can't be processed until downloaded.
- `original` — downloaded and still 1024 (to process).
- `processada_2k` — already 2K (detected by size > 2 MB).

**What it's for:**
- **Avoid rework:** `run_batch.py` is already resumable via each run's manifest; the map gives the global view — how many remain, which sets, what's already 2K. Process only the `original` ones.
- **Revert safely:** each card has its current `sha256` and `backup_rel` (`_backup_originais/<card_id>/<hash>/__data`). To check/revert a specific card, the map says exactly which file and which hash.
- **Track coverage:** rerun the map after downloading more cards in game (the 117 `nao_baixada`) or after each processed block, to see progress.

**How to (re)generate:**
- With the cache copied locally: `python3 build_map.py --cache <cache_dir> --out mapdata`.
- Via remote agent (cache not copied): run `mapdata/gerar_inventario_no_dispositivo.py` through `device_bash` passing the cache folder and a `.tsv` output path; then `build_map.py --inventory <tsv> --out mapdata`.

**Snapshot on 2026-11-17:** 564 cards (447 downloaded), **442 originals to process**, 5 already 2K (the test ones), 117 not yet downloaded.
