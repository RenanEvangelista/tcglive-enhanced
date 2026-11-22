# batch — block orchestration (hardened)

Scripts that process cards in blocks between the game machine and the upscale
environment, with validations to avoid garbage/confusion (e.g. an old or
half-built `in.tar` being used by mistake).

## Per-block flow

1. **`prep_block.sh <cache> <docs> [max]`** (on the device) — scans the cache,
   separates the 1024 cards to do from the already-2K mislabeled ones, and builds
   `_staging/in.tar` **atomically and validated**:
   - truncates `in.tar` to empty at the start (does not rely on delete permission);
   - only fills the final `in.tar` after validating count and sizes;
   - rejects any bundle > `max` (default 2.5 MB = an already-2K one slipping in);
   - on any failure/timeout, `in.tar` stays **empty** (never wrong-but-plausible).

2. **`run_block.sh <n>`** (in the upscale environment) — **input guard**: aborts if
   `in.tar` is missing, empty, or contains an already-2K bundle. Only then does it
   extract and launch the 2 workers (`run_batch.py`, config `v1_hibrido_bc7`).

3. **`pack_out.py <n>`** — packs the output into parts (`out.part.NN`) + `rows.tsv`,
   for transfer back (works around the commit size limit).

4. **`cp_into.sh <dest>`** (on the device) — installs `scratch_blk/*/__data` into the
   destination (cache or `processed/`), **idempotent** (skips identical files).

5. **`map_append.py <docs> <cache>`** (on the device) — marks the cards as
   `processada_2k` in `card_map`, UPSERT-style (updates existing + adds new; csv and
   json kept in sync). Eliminates the label drift that made finished cards reappear
   as "new".

## Why these guards

A real incident: `prep` timed out mid-run and left an old `in.tar` (from another
batch, with 2K bundles) in place — which *looked* valid. The guards above make that
impossible to pass silently: either `in.tar` is correct, or it's empty and
`run_block` refuses it.
