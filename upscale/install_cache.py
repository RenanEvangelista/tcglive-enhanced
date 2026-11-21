#!/usr/bin/env python3
"""Instala os bundles de uma execução no cache REAL do jogo, com backup e verificação.

Uso:
  python3 install_cache.py --cache "C:/Users/<voce>/AppData/LocalLow/Unity/pokemon_Pokemon TCG Live" --run RUN_DIR [--only a,b] [--dry-run]
  python3 install_cache.py --cache ... --restore [--only a,b]      # volta aos originais do backup

Regras de segurança:
- Feche o jogo antes.
- Só troca uma carta se o __data atual ainda for o MESMO arquivo que foi processado (sha256 de origem);
  se o jogo atualizou a carta nesse meio tempo, ela é pulada (reprocesse).
- O backup do original vai para <cache>/_backup_originais/<carta>/<hash>/ e NUNCA é sobrescrito
  (assim, reinstalar uma versão nova não perde o original verdadeiro).
- Nada é apagado.
"""
import os, sys, json, shutil, hashlib, argparse, time
ap = argparse.ArgumentParser(); ap.add_argument("--cache", required=True); ap.add_argument("--run"); ap.add_argument("--only")
ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--restore", action="store_true")
a = ap.parse_args()
BK = os.path.join(a.cache, "_backup_originais"); only = set(a.only.split(",")) if a.only else None
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()
log = open(os.path.join(a.cache, "_install_log.jsonl"), "a"); n = 0

if a.restore:
    for card in sorted(os.listdir(BK)) if os.path.isdir(BK) else []:
        if only and card not in only: continue
        for hd in os.listdir(os.path.join(BK, card)):
            src = os.path.join(BK, card, hd, "__data"); dst = os.path.join(a.cache, card, hd, "__data")
            if not os.path.exists(src): continue
            print(("[dry] " if a.dry_run else "") + f"restaurar {card}")
            if not a.dry_run:
                shutil.copy2(src, dst); assert sha(dst) == sha(src)
                log.write(json.dumps(dict(t=time.time(), action="restore", card=card)) + "\n"); n += 1
    print(f"{n} cartas restauradas"); sys.exit(0)

recs = {}
for l in open(os.path.join(a.run, "manifest.jsonl")):
    r = json.loads(l)
    if r["status"] == "ok": recs[r["card"]] = r
for card, r in sorted(recs.items()):
    if only and card not in only: continue
    live = os.path.join(a.cache, r["rel"]); new = os.path.join(a.run, "bundles", r["rel"])
    bk = os.path.join(BK, r["rel"])
    if not os.path.exists(live): print(f"PULAR {card}: não existe mais no cache"); continue
    cur = sha(live)
    if cur == r["dst_sha256"]: print(f"OK    {card}: já instalada"); continue
    if cur != r["src_sha256"]:
        # pode ser outra versão nossa já instalada: aceitamos se o backup guarda exatamente a origem processada
        if not (os.path.exists(bk) and sha(bk) == r["src_sha256"]):
            print(f"PULAR {card}: o arquivo no cache mudou desde o processamento (reprocesse)"); continue
    print(("[dry] " if a.dry_run else "") + f"TROCAR {card}")
    if a.dry_run: continue
    if not os.path.exists(bk):
        os.makedirs(os.path.dirname(bk), exist_ok=True); shutil.copy2(live, bk)
        info = os.path.join(os.path.dirname(live), "__info")
        if os.path.exists(info): shutil.copy2(info, os.path.join(os.path.dirname(bk), "__info"))
        assert sha(bk) == r["src_sha256"], "backup não confere"
    shutil.copy2(new, live + ".tcgup_tmp"); os.replace(live + ".tcgup_tmp", live)
    assert sha(live) == r["dst_sha256"], "arquivo instalado não confere"
    log.write(json.dumps(dict(t=time.time(), action="install", card=card, config=r["config"], sha=r["dst_sha256"])) + "\n"); n += 1
print(f"{n} cartas instaladas. Para desfazer: python3 install_cache.py --cache \"{a.cache}\" --restore")
