#!/usr/bin/env python3
"""Restaura bundles 2K já processados (do arquivo persistente) para o cache do jogo.

Use DEPOIS de uma atualização do jogo que tenha revertido cartas para 1024, para NÃO
reprocessar o que já foi feito. Para cada bundle salvo em ARCHIVE/<card_id>/<hash>/__data:
  - se o cache tem o MESMO <card_id>/<hash> e o arquivo atual NÃO é o 2K salvo,
    faz backup do original (se ainda não houver) e copia o 2K salvo por cima;
  - se o hash mudou (a atualização rebaixou/rebaixou a carta), PULA: essa carta precisa
    ser reprocessada (o mapa/run_batch cuidam disso).

Uso: python3 restore_processed.py --archive ARCHIVE_DIR --cache CACHE_DIR [--dry-run]
"""
import os,sys,argparse,shutil,hashlib
def sha256(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1<<20),b''): h.update(b)
    return h.hexdigest()
ap=argparse.ArgumentParser(); ap.add_argument('--archive',required=True); ap.add_argument('--cache',required=True); ap.add_argument('--dry-run',action='store_true')
a=ap.parse_args()
bk=os.path.join(a.cache,'_backup_originais'); rest=skip=same=0
for cid in sorted(os.listdir(a.archive)):
    d=os.path.join(a.archive,cid)
    if not os.path.isdir(d) or cid.startswith('_'): continue
    for h in os.listdir(d):
        saved=os.path.join(d,h,'__data')
        if not os.path.isfile(saved): continue
        live=os.path.join(a.cache,cid,h,'__data')
        if not os.path.exists(live): skip+=1; print(f"PULA {cid}: hash {h[:8]} não está no cache (reprocessar)"); continue
        if sha256(live)==sha256(saved): same+=1; continue  # já está o 2K
        bkf=os.path.join(bk,cid,h,'__data')
        print(("[dry] " if a.dry_run else "")+f"RESTAURA {cid}")
        if a.dry_run: rest+=1; continue
        if not os.path.exists(bkf):
            os.makedirs(os.path.dirname(bkf),exist_ok=True); shutil.copy2(live,bkf)
        shutil.copy2(saved,live+'.tmp'); os.replace(live+'.tmp',live)
        assert sha256(live)==sha256(saved); rest+=1
print(f"restauradas: {rest} | já em 2K: {same} | puladas (reprocessar): {skip}")
