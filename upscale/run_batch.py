#!/usr/bin/env python3
"""Processa em lote os bundles de cartas de uma cópia do cache do Unity.

Uso:
  python3 run_batch.py --cache CACHE_DIR --out RUN_DIR --config configs/v1_hibrido_bc7.json
          [--only nome1,nome2 | --list arquivo.txt] [--limit N] [--previews]

- CACHE_DIR: pasta com a mesma estrutura do cache (<carta>/<hash>/__data). Use uma CÓPIA.
- RUN_DIR:   recebe bundles/<carta>/<hash>/__data, manifest.jsonl, metrics.csv, config.json.
- Retomável: cartas já presentes no manifest com o mesmo sha256 de origem e a mesma config são puladas.
"""
import os, sys, json, csv, argparse, time, glob, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tcgup import pipeline

ap = argparse.ArgumentParser()
ap.add_argument("--cache", required=True); ap.add_argument("--out", required=True); ap.add_argument("--config", required=True)
ap.add_argument("--only"); ap.add_argument("--list"); ap.add_argument("--limit", type=int); ap.add_argument("--previews", action="store_true")
a = ap.parse_args()
cfg = json.load(open(a.config)); os.makedirs(a.out, exist_ok=True)
cfg_path = os.path.join(a.out, "config.json")
if os.path.exists(cfg_path) and json.load(open(cfg_path)) != cfg:
    sys.exit(f"ERRO: {a.out} já foi usado com outra config. Use outra pasta de execução.")
json.dump(cfg, open(cfg_path, "w"), indent=2, ensure_ascii=False)

wanted = None
if a.only: wanted = set(a.only.split(","))
if a.list: wanted = set(l.strip() for l in open(a.list) if l.strip())
files = sorted(glob.glob(os.path.join(a.cache, "*", "*", "__data")))
if wanted is not None: files = [f for f in files if pipeline.card_name_from_path(f) in wanted]

man_path = os.path.join(a.out, "manifest.jsonl"); done = {}
if os.path.exists(man_path):
    for l in open(man_path):
        r = json.loads(l)
        if r.get("status") == "ok": done[r["card"]] = r["src_sha256"]

todo = []
for f in files:
    n = pipeline.card_name_from_path(f)
    if not pipeline.CARD_RE.match(n): continue
    if done.get(n) == pipeline.sha256(f): continue
    todo.append(f)
if a.limit: todo = todo[:a.limit]
print(f"{len(files)} bundles na origem | {len(done)} já feitos | {len(todo)} a processar | config {cfg['version']}", flush=True)

man = open(man_path, "a"); t0 = time.time(); ok = skip = err = 0
for i, f in enumerate(todo, 1):
    rel = os.path.relpath(f, a.cache); dst = os.path.join(a.out, "bundles", rel)
    try:
        r = pipeline.process_bundle(f, dst, cfg, os.path.join(a.out, "previews") if a.previews else None)
        r["status"] = "ok"; r["rel"] = rel; ok += 1
    except pipeline.Skip as e:
        r = dict(card=pipeline.card_name_from_path(f), rel=rel, status="skip", reason=str(e)); skip += 1
    except Exception as e:
        r = dict(card=pipeline.card_name_from_path(f), rel=rel, status="erro", reason=repr(e), trace=traceback.format_exc()[-800:]); err += 1
    man.write(json.dumps(r, ensure_ascii=False) + "\n"); man.flush()
    el = time.time() - t0
    print(f"[{i}/{len(todo)}] {r['card']} {r['status']} {r.get('reason','')} | {el/i:.0f}s/carta, faltam ~{el/i*(len(todo)-i)/60:.0f} min", flush=True)
man.close()

# metrics.csv com o estado final (última linha por carta)
rows = {}
for l in open(man_path):
    r = json.loads(l); rows[r["card"]] = r
keys = ["card","status","format","model","fidelity_psnr","color_shift","sharpness_gain","texture_retention","halo_rate","esrgan_coverage","comp_psnr","t_total_s","dst_bytes","rel","reason"]
with open(os.path.join(a.out, "metrics.csv"), "w", newline="") as fh:
    w = csv.DictWriter(fh, keys, extrasaction="ignore"); w.writeheader()
    for r in sorted(rows.values(), key=lambda r: r["card"]): w.writerow(r)
print(f"FIM: ok={ok} pulados={skip} erros={err} | manifest: {man_path}")
sys.exit(1 if err else 0)
