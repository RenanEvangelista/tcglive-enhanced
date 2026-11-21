#!/usr/bin/env python3
"""Gera o mapa mestre das cartas: card_map.csv, card_map.json, MAPA_resumo.md.

card_id (ex.: sv1_ptbr_186) É o identificador do jogo: nome da pasta no cache =
nome da Texture2D no bundle = referência `_c` no MaterialManifest. O mapa liga cada
card_id ao seu arquivo no cache, hash, sha256, estado e backup — serve para evitar
retrabalho (saber o que já está em 2K) e para reverter com segurança.

Uso (um dos dois):
  python3 build_map.py --cache CACHE_DIR --out OUTDIR
  python3 build_map.py --inventory inventario.tsv --out OUTDIR
Onde CACHE_DIR tem a estrutura <card_id>/<hash>/__data (cópia do cache do Unity).
O modo --inventory consome o TSV gerado no dispositivo (ver GUIA, seção 15) quando o
cache não está todo copiado localmente.
"""
import os,re,csv,json,argparse,hashlib
from collections import Counter,defaultdict
RX=re.compile(r'^([a-z0-9-]+)_([a-z]{2,4})_([0-9]+[a-z]?)(_t)?$')
def sha256(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1<<20),b''): h.update(b)
    return h.hexdigest()
def from_cache(cache):
    bk=os.path.join(cache,'_backup_originais'); rows=[]
    for name in sorted(os.listdir(cache)):
        m=RX.match(name);
        if name.startswith('_') or not m or not os.path.isdir(os.path.join(cache,name)): continue
        d=os.path.join(cache,name); data=h=None
        for sub in os.listdir(d):
            p=os.path.join(d,sub,'__data')
            if os.path.isfile(p): data,h=p,sub; break
        rows.append(dict(card_id=name,type='thumb' if m.group(4) else 'card',set=m.group(1),lang=m.group(2),
            number=m.group(3),hash=h or '',has_data=bool(data),bytes=os.path.getsize(data) if data else 0,
            mtime_ms=int(os.path.getmtime(data)*1000) if data else 0,sha256=sha256(data) if data else '',
            has_backup=os.path.isdir(os.path.join(bk,name))))
    return rows
def from_inventory(tsv):
    rows=[]
    for r in csv.DictReader(open(tsv,encoding='utf-8'),delimiter='\t'):
        rows.append(dict(card_id=r['card_id'],type=r['type'],set=r['set'],lang=r['lang'],number=r['number'],
            hash=r['hash'],has_data=r['has_data']=='1',bytes=int(r['bytes']),mtime_ms=int(r['mtime_ms']),
            sha256=r['sha256'],has_backup=r['has_backup']=='1'))
    return rows
def build(rows,out):
    os.makedirs(out,exist_ok=True)
    for r in rows:
        if not r['has_data']: r['state']='nao_baixada'
        elif r['type']=='card' and r['bytes']>2_000_000: r['state']='processada_2k'
        else: r['state']='original'
        r['cache_rel']=f"{r['card_id']}/{r['hash']}/__data" if r['hash'] else ''
        r['backup_rel']=f"_backup_originais/{r['card_id']}/{r['hash']}/__data" if r['has_backup'] and r['hash'] else ''
    cards=[r for r in rows if r['type']=='card']; thumbs=[r for r in rows if r['type']=='thumb']
    cols=['card_id','type','set','lang','number','state','has_data','hash','bytes','mtime_ms','sha256','has_backup','cache_rel','backup_rel']
    with open(os.path.join(out,'card_map.csv'),'w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,cols,extrasaction='ignore'); w.writeheader()
        for r in sorted(rows,key=lambda r:(r['type'],r['set'],r['lang'],r['number'].zfill(4))): w.writerow(r)
    tids={r['card_id'] for r in thumbs}
    idx={r['card_id']:{**{k:r[k] for k in ['set','lang','number','state','has_data','hash','sha256','bytes','has_backup','cache_rel','backup_rel']},'thumb_present':(r['card_id']+'_t') in tids} for r in cards}
    json.dump({'note':'card_id = identificador do jogo. Estado 2K detectado por tamanho (>2MB).','cards':idx},
              open(os.path.join(out,'card_map.json'),'w',encoding='utf-8'),ensure_ascii=False,indent=1)
    per=defaultdict(Counter)
    for r in cards: per[r['set']][r['state']]+=1; per[r['set']]['total']+=1
    def c(k): return sum(r['state']==k for r in cards)
    L=["# Mapa das cartas — resumo","",f"- Pastas de carta: **{len(cards)}** | miniaturas: {len(thumbs)}",
       f"- Baixadas: **{sum(r['has_data'] for r in cards)}** | não baixadas: {c('nao_baixada')}",
       f"- **Originais a processar: {c('original')}** | já em 2K: {c('processada_2k')}",
       f"- Com backup: {sum(r['has_backup'] for r in cards)}","","## Por coleção","",
       "| coleção | total | original | 2K | não baixada |","|---|---|---|---|---|"]
    for s in sorted(per):
        x=per[s]; L.append(f"| {s} | {x['total']} | {x['original']} | {x['processada_2k']} | {x['nao_baixada']} |")
    open(os.path.join(out,'MAPA_resumo.md'),'w',encoding='utf-8').write("\n".join(L)+"\n")
    print(f"mapa: {len(cards)} cartas | {c('original')} originais | {c('processada_2k')} em 2K | {c('nao_baixada')} não baixadas -> {out}")
if __name__=="__main__":
    ap=argparse.ArgumentParser(); ap.add_argument('--cache'); ap.add_argument('--inventory'); ap.add_argument('--out',required=True)
    a=ap.parse_args()
    rows=from_cache(a.cache) if a.cache else from_inventory(a.inventory)
    build(rows,a.out)
