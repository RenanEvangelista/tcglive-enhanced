#!/usr/bin/env python3
"""
patch_quality.py - Adjust anti-aliasing (MSAA) and vSync in the Pokemon TCG Live
globalgamemanagers, with a surgical byte-patch (file size unchanged).

Why surgical: re-serializing the whole file with UnityPy changes its size and can
corrupt other objects (e.g. PlayerSettings). Here we only LOCATE each field's
offset (using UnityPy as the source of truth) and overwrite the 4 bytes of the
integer in place. Nothing else in the file is touched.

Offsets are NOT hardcoded: they change with every game build. The locator
(_find_offsets) discovers where vSyncCount and antiAliasing live on its own, for
any build, via a "diff probe": it sets the field to a sentinel, re-serializes just
the QualitySettings object and sees which bytes changed.

Usage:
  # show current state + detected offsets (changes nothing)
  python patch_quality.py --file <globalgamemanagers> --show

  # enable MSAA 8x and leave vSync off, on both quality levels
  python patch_quality.py --file <globalgamemanagers> --aa 8 --vsync 0

  # vSync on the Ultra level only
  python patch_quality.py --file <globalgamemanagers> --vsync 1 --level ultra

  # revert using the .bak backup created on the first patch
  python patch_quality.py --file <globalgamemanagers> --restore

Requires UnityPy (same environment as the upscale). See upscale/setup_env.sh.
"""
import argparse, copy, os, struct, sys, shutil

# Valid MSAA values for Unity's QualitySettings.antiAliasing
AA_VALID = {0, 2, 4, 8}   # 0 = off


def _load_unitypy():
    # 1) try the project's own shim (resolves UnityPy deps/CommonString)
    here = os.path.dirname(os.path.abspath(__file__))
    up = os.path.join(here, os.pardir, "upscale")
    if os.path.isdir(up) and up not in sys.path:
        sys.path.insert(0, up)
    try:
        from tcgup.compat import load_unitypy
        return load_unitypy()
    except Exception:
        pass
    # 2) UnityPy installed normally (pip install UnityPy)
    try:
        import UnityPy
        return UnityPy
    except ImportError:
        sys.exit("UnityPy not found. Activate the project environment "
                 "(upscale/setup_env.sh) or run 'pip install UnityPy'.")


def _qs(env):
    objs = [o for o in env.objects if o.type.name == "QualitySettings"]
    if not objs:
        sys.exit("QualitySettings not found in the file. "
                 "Is this really the globalgamemanagers?")
    return objs[0]


def _find_offsets(path):
    """Discover, for the current build, the absolute offset (in the file) of
    vSyncCount and antiAliasing for each quality level. Build-independent.

    Returns: (levels, offsets) where
      levels  = [{'name':..., 'vSyncCount':..., 'antiAliasing':...}, ...]
      offsets = {(field, level_index): offset_in_file}
    """
    UnityPy = _load_unitypy()
    env = UnityPy.load(path)
    qs = _qs(env)
    base = qs.byte_start
    raw0 = qs.get_raw_data()
    tree = qs.read_typetree()
    levels = [{"name": lv.get("name"),
               "vSyncCount": lv.get("vSyncCount"),
               "antiAliasing": lv.get("antiAliasing")}
              for lv in tree["m_QualitySettings"]]

    offsets = {}
    SENTINEL = 0x51525354
    for field in ("vSyncCount", "antiAliasing"):
        for i in range(len(levels)):
            env2 = UnityPy.load(path)       # start fresh for each probe
            qs2 = _qs(env2)
            t2 = copy.deepcopy(qs2.read_typetree())
            t2["m_QualitySettings"][i][field] = SENTINEL
            qs2.save_typetree(t2)
            data = env2.file.save()         # re-serialize (only to measure)
            env3 = UnityPy.load(data)
            raw1 = _qs(env3).get_raw_data()
            diffs = [k for k in range(min(len(raw0), len(raw1)))
                     if raw0[k] != raw1[k]]
            if not diffs:
                sys.exit(f"Could not locate {field} of level {i}.")
            offsets[(field, i)] = base + diffs[0]
    return levels, offsets


def _target_levels(level, levels):
    if level == "all":
        return list(range(len(levels)))
    for i, lv in enumerate(levels):
        if (lv["name"] or "").lower() == level.lower():
            return [i]
    sys.exit(f"Level '{level}' does not exist. Available: "
             + ", ".join(repr(lv['name']) for lv in levels))


def _read_int(data, off):
    return struct.unpack_from("<i", data, off)[0]


def cmd_show(path):
    levels, offsets = _find_offsets(path)
    print(f"File: {path} ({os.path.getsize(path)} bytes)")
    print(f"Quality levels: {len(levels)}")
    for i, lv in enumerate(levels):
        vo = offsets[("vSyncCount", i)]
        ao = offsets[("antiAliasing", i)]
        print(f"  [{i}] {lv['name']!r:10} "
              f"antiAliasing={lv['antiAliasing']} (offset {ao})  "
              f"vSyncCount={lv['vSyncCount']} (offset {vo})")


def cmd_patch(path, aa, vsync, level, no_backup):
    levels, offsets = _find_offsets(path)
    target = _target_levels(level, levels)

    data = bytearray(open(path, "rb").read())
    size0 = len(data)
    changes = []
    for i in target:
        if aa is not None:
            off = offsets[("antiAliasing", i)]
            before = _read_int(data, off)
            struct.pack_into("<i", data, off, aa)
            changes.append((levels[i]["name"], "antiAliasing", before, aa, off))
        if vsync is not None:
            off = offsets[("vSyncCount", i)]
            before = _read_int(data, off)
            struct.pack_into("<i", data, off, vsync)
            changes.append((levels[i]["name"], "vSyncCount", before, vsync, off))

    if not changes:
        sys.exit("Nothing to do: pass --aa and/or --vsync.")

    # safety: only the intended bytes may have changed, size unchanged
    orig = open(path, "rb").read()
    assert len(data) == size0, "size changed (it shouldn't)"
    expected = set()
    for _, _, _, _, off in changes:
        expected.update(range(off, off + 4))
    actual = {k for k in range(size0) if data[k] != orig[k]}
    if not actual <= expected:
        sys.exit("ABORTED: unexpected bytes would change. Nothing was written.")

    if not no_backup:
        bak = path + ".bak"
        if not os.path.exists(bak):
            shutil.copy2(path, bak)
            print(f"Backup created: {bak}")
        else:
            print(f"Backup already exists (kept): {bak}")

    open(path, "wb").write(data)
    print("Patch applied:")
    for name, field, before, after, off in changes:
        print(f"  {name:10} {field}: {before} -> {after} (offset {off})")
    print(f"File size: {size0} bytes (unchanged). "
          f"Bytes changed: {len(actual)}")


def cmd_restore(path):
    bak = path + ".bak"
    if not os.path.exists(bak):
        sys.exit(f"Backup not found: {bak}")
    shutil.copy2(bak, path)
    print(f"Restored from {bak}.")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", required=True, help="path to globalgamemanagers")
    ap.add_argument("--aa", type=int, choices=sorted(AA_VALID),
                    help="MSAA: 0 (off), 2, 4 or 8")
    ap.add_argument("--vsync", type=int, choices=[0, 1],
                    help="vSync: 0 (off, unlocks the fps cap) or 1 (on)")
    ap.add_argument("--level", default="all",
                    help="'all' (default) or the level name (e.g. Ultra, Medium)")
    ap.add_argument("--show", action="store_true",
                    help="only print current values and offsets, change nothing")
    ap.add_argument("--restore", action="store_true",
                    help="restore from the .bak backup")
    ap.add_argument("--no-backup", action="store_true",
                    help="do not create a .bak (not recommended)")
    a = ap.parse_args()

    if not os.path.isfile(a.file):
        sys.exit(f"File not found: {a.file}")
    if a.restore:
        cmd_restore(a.file)
    elif a.show or (a.aa is None and a.vsync is None):
        cmd_show(a.file)
    else:
        cmd_patch(a.file, a.aa, a.vsync, a.level, a.no_backup)


if __name__ == "__main__":
    main()
