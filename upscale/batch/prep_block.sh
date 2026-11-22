#!/bin/bash
# prep_block.sh - monta in.tar ATOMICO e validado (roda no dispositivo).
# Uso: prep_block.sh <cache_dir> <docs_dir> [max_bundle_bytes]
# in.tar final: conteudo valido (N cartas 1024) OU vazio (nada novo / abortou).
# Nunca um tar "errado-mas-plausivel". Nao depende de permissao de delete.
set -u
C="$1"; D="$2"; MAX="${3:-2500000}"; S="$D/_staging"
mkdir -p "$S"
: > "$S/in.tar"
TMPL="$S/.list.tmp"; TMPJ="$S/.ja2k.tmp"; TMPT="$S/.in.tmp.tar"
: > "$TMPL"; : > "$TMPJ"; : > "$TMPT"
python3 - "$C" "$D" "$MAX" "$TMPL" "$TMPJ" <<'PY'
import os,sys,re,csv
C,D,MAX,TMPL,TMPJ=sys.argv[1],sys.argv[2],int(sys.argv[3]),sys.argv[4],sys.argv[5]
full=re.compile(r'_ptbr_\d+$')
done=set(r['card_id'] for r in csv.DictReader(open(os.path.join(D,'card_map.csv')))
         if r['state']=='processada_2k')
todo=[]; ja2k=[]
for n in sorted(os.listdir(C)):
    if not full.search(n): continue
    b=os.path.join(C,n)
    if not os.path.isdir(b): continue
    for h in os.listdir(b):
        p=os.path.join(b,h,'__data')
        if os.path.isfile(p):
            if n not in done:
                (ja2k if os.path.getsize(p)>MAX else todo).append(f"{n}/{h}/__data")
            break
open(TMPL,'w').write("".join(x+"\n" for x in todo))
open(TMPJ,'w').write("".join(x.split('/')[0]+"\n" for x in ja2k))
print(f"SCAN todo={len(todo)} ja2k={len(ja2k)}")
PY
[ $? -eq 0 ] || { echo "ERRO: scan falhou (in.tar vazio)"; exit 1; }
NLIST=$(wc -l < "$TMPL"); NJA=$(wc -l < "$TMPJ")
cat "$TMPL" > "$S/list.txt"; cat "$TMPJ" > "$S/ja2k.txt"
if [ "$NLIST" -eq 0 ]; then
  echo "NENHUMA carta 1024 nova. (ja2k mal-rotuladas: $NJA)" | tee "$S/report.txt"; exit 0; fi
tar -cf "$TMPT" -C "$C" -T "$TMPL" || { echo "ERRO: tar falhou (in.tar vazio)"; exit 1; }
NTAR=$(tar -tf "$TMPT" | wc -l)
[ "$NTAR" -eq "$NLIST" ] || { echo "ERRO: tar $NTAR != lista $NLIST (in.tar vazio)"; exit 1; }
BIG=$(tar -tvf "$TMPT" | awk -v m="$MAX" '$3+0>m{print $NF}' | head -3)
[ -z "$BIG" ] || { echo "ERRO: ja-2K entrou no tar: $BIG (in.tar vazio)"; exit 1; }
cat "$TMPT" > "$S/in.tar"
SZ=$(stat -c%s "$S/in.tar")
echo "OK: $NLIST cartas 1024 em in.tar ($SZ bytes, $NTAR entradas). ja2k=$NJA" | tee "$S/report.txt"
