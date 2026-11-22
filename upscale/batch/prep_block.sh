#!/bin/bash
# prep_block.sh - build in.tar ATOMICALLY and validated (runs on the device).
# Usage: prep_block.sh <cache_dir> <docs_dir> [max_bundle_bytes]
# Final in.tar state: valid content (N 1024 cards) OR empty (nothing new / aborted).
# Never a "wrong-but-plausible" tar. Does not depend on delete permission.
set -u
C="$1"; D="$2"; MAX="${3:-2500000}"; S="$D/_staging"
mkdir -p "$S"
: > "$S/in.tar"               # truncate to EMPTY (allowed without delete); only filled at the end
TMPL="$S/.list.tmp"; TMPJ="$S/.ja2k.tmp"; TMPT="$S/.in.tmp.tar"
: > "$TMPL"; : > "$TMPJ"; : > "$TMPT"
python3 - "$C" "$D" "$MAX" "$TMPL" "$TMPJ" <<'PY'
import os,sys,re,csv
C,D,MAX,TMPL,TMPJ=sys.argv[1],sys.argv[2],int(sys.argv[3]),sys.argv[4],sys.argv[5]
full=re.compile(r'_ptbr_\d+$')
done=set(r['card_id'] for r in csv.DictReader(open(os.path.join(D,'card_map.csv')))
         if r['state']=='processada_2k')
todo=[]; ja2k=[]   # ja2k = already-2K but mislabeled (only needs a map fix)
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
[ $? -eq 0 ] || { echo "ERROR: scan failed (in.tar stays empty)"; exit 1; }
NLIST=$(wc -l < "$TMPL"); NJA=$(wc -l < "$TMPJ")
cat "$TMPL" > "$S/list.txt"; cat "$TMPJ" > "$S/ja2k.txt"
if [ "$NLIST" -eq 0 ]; then
  echo "No new 1024 cards. (mislabeled already-2K: $NJA)" | tee "$S/report.txt"; exit 0; fi
tar -cf "$TMPT" -C "$C" -T "$TMPL" || { echo "ERROR: tar failed (in.tar empty)"; exit 1; }
NTAR=$(tar -tf "$TMPT" | wc -l)
[ "$NTAR" -eq "$NLIST" ] || { echo "ERROR: tar $NTAR != list $NLIST (in.tar empty)"; exit 1; }
BIG=$(tar -tvf "$TMPT" | awk -v m="$MAX" '$3+0>m{print $NF}' | head -3)
[ -z "$BIG" ] || { echo "ERROR: already-2K bundle in the tar: $BIG (in.tar empty)"; exit 1; }
cat "$TMPT" > "$S/in.tar"     # only now fill the final in.tar (content already validated)
SZ=$(stat -c%s "$S/in.tar")
echo "OK: $NLIST 1024 cards in in.tar ($SZ bytes, $NTAR entries). ja2k=$NJA" | tee "$S/report.txt"
