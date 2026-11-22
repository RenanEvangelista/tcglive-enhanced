# tweaks — globalgamemanagers patches

Quality/performance tweaks that live in the game's `QualitySettings`, inside
`...\Pokemon TCG Live_Data\globalgamemanagers`.

## patch_quality.py

Enables/adjusts **MSAA (anti-aliasing)** and **vSync** with a surgical byte-patch.

```bash
# show current values and the detected offsets (changes nothing)
python patch_quality.py --file "<globalgamemanagers>" --show

# MSAA 8x on both quality levels, vSync off
python patch_quality.py --file "<globalgamemanagers>" --aa 8 --vsync 0

# vSync on, Ultra level only
python patch_quality.py --file "<globalgamemanagers>" --vsync 1 --level ultra

# revert (uses the .bak created on the first patch)
python patch_quality.py --file "<globalgamemanagers>" --restore
```

- `--aa` accepts `0, 2, 4, 8` (MSAA). `--vsync` accepts `0` or `1`.
- Creates a `.bak` backup automatically the first time.
- Before writing, it checks that **only** the intended bytes would change; if
  anything else would change, it aborts without writing.

### Why a surgical patch (and not rewriting the file)

Re-serializing the whole `globalgamemanagers` with UnityPy **changes the file
size** and can corrupt other objects (this build's `PlayerSettings`, for example,
has a typetree quirk). So we overwrite only the 4 bytes of each field's integer,
in place — nothing else is touched.

### Offsets are not hardcoded (important)

Field offsets change with **every game build**. The script **locates them
automatically**, for any build: it sets the field to a sentinel value, asks UnityPy
to re-serialize just the `QualitySettings` object, and diffs the bytes to find the
exact offset. Then it applies the patch there. In other words: it survives game
updates.

## What each tweak does

- **antiAliasing (MSAA):** smooths jagged edges. `8` = 8x. On an iGPU (e.g. Radeon
  Vega) the cost is low because the scene is light.
- **vSyncCount:** `0` unlocks the ~60fps cap (goes to your display's native rate,
  good with FreeSync/G-Sync); `1` enables vSync. This is the tweak for making the
  game feel smoother on a high-refresh monitor.

## Investigation notes (for reference)

Things we found by inspecting this build's `globalgamemanagers`, which help decide
what can and can't be changed:

- **Resolution** is NOT here — it lives in the Windows registry (PlayerPrefs):
  `HKEY_CURRENT_USER\Software\The Pokémon Company International\Pokémon Trading Card Game Live`,
  keys `Screenmanager Resolution Width/Height_h<hash>`.
- **Color space:** the build renders in **Linear** (`m_ActiveColorSpace = 1`) — the
  correct basis for color.
- **HDR display output:** `useHDRDisplay = False` **and** `allowHDRDisplaySupport =
  False`, with `m_ColorGamuts = [0]` (sRGB only). That means HDR support was **not
  compiled** into this build; flipping the flag via patch does not add the missing
  shaders — real HDR would require a game rebuild. (See history in GUIA.)
- `QualitySettings` for this build: 2 levels (`Medium`, `Ultra`).

> As always: make a backup, test, and use `--restore` if you don't like it.
