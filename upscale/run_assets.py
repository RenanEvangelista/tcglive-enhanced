import os, sys, json, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tcgup import asset_pipeline as A, pipeline

ap = argparse.ArgumentParser()
ap.add_argument("--list", required=True)      # json: [[folder,type,hash],...]
ap.add_argument("--cache", required=True)     # /mnt/user-data/uploads/pokemon_Pokemon TCG Live
ap.add_argument("--out", required=True)
ap.add_argument("--config", required=True)
ap.add_argument("--previews", action="store_true")
a = ap.parse_args()
cfg = json.load(open(a.config))
jobs = json.load(open(a.list))
os.makedirs(a.out, exist_ok=True)
man = open(os.path.join(a.out, "manifest.jsonl"), "a")
prev = os.path.join(a.out, "previews") if a.previews else None
print(f"{len(jobs)} assets a processar | config {cfg['version']}", flush=True)
ok = skip = err = 0
for i, (folder, typ, h) in enumerate(jobs, 1):
    src = f"{a.cache}/{folder}/{h}/__data"
    dst = f"{a.out}/bundles/{folder}/{h}/__data"
    try:
        r = A.process_asset(src, dst, cfg, typ, preview_dir=prev)
        man.write(json.dumps(r) + "\n"); man.flush(); ok += 1
        print(f"[{i}/{len(jobs)}] {folder} ok {r['out']} comp={r['comp_psnr']}", flush=True)
    except pipeline.Skip as e:
        man.write(json.dumps({"asset": folder, "profile": typ, "hash": h, "status": "skip", "reason": str(e)}) + "\n"); man.flush(); skip += 1
        print(f"[{i}/{len(jobs)}] {folder} SKIP: {e}", flush=True)
    except Exception as e:
        man.write(json.dumps({"asset": folder, "profile": typ, "hash": h, "status": "erro", "reason": f"{type(e).__name__}: {e}"}) + "\n"); man.flush(); err += 1
        print(f"[{i}/{len(jobs)}] {folder} ERRO: {type(e).__name__}: {e}", flush=True)
print(f"FIM: ok={ok} skip={skip} erros={err}", flush=True)
