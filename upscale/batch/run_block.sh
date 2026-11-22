#!/bin/bash
set -e
BLK=$1
IN=/mnt/user-data/uploads/Documents/TCGLive_Upscale/_staging/in.tar
BC=/home/claude/bigrun/cache_$BLK
OUT=/home/claude/bigrun/out_$BLK
# --- GUARD: in.tar must exist, have entries and be 1024 (nothing > 2.5MB) ---
[ -s "$IN" ] || { echo "ABORTED: in.tar missing/empty at $IN"; exit 1; }
NENT=$(tar -tf "$IN" | wc -l)
[ "$NENT" -gt 0 ] || { echo "ABORTED: in.tar has 0 entries (nothing new or incomplete prep)"; exit 1; }
BIG=$(tar -tvf "$IN" | awk '$3+0>2500000{print $NF}' | head -3)
[ -z "$BIG" ] || { echo "ABORTED: in.tar contains already-2K bundle(s) (>2.5MB): $BIG"; exit 1; }
echo "in.tar OK: $NENT entries, all 1024"
rm -rf "$BC" "$OUT"; mkdir -p "$BC" "$OUT"
tar -xf "$IN" -C "$BC"
# build symlink-free list and split a/b
ls "$BC" | sort > /home/claude/bigrun/cards_$BLK.txt
python3 - "$BLK" "$BC" <<EOF
import sys,os
blk,bc=sys.argv[1],sys.argv[2]
cards=sorted(os.listdir(bc))
a=open(f'/home/claude/bigrun/la_{blk}.txt','w'); b=open(f'/home/claude/bigrun/lb_{blk}.txt','w')
for i,c in enumerate(cards): (a if i%2==0 else b).write(c+"\n")
a.close(); b.close(); print("cartas:",len(cards))
EOF
cd /home/claude/kit
TCGUP_ENV=/tmp/final/env nohup python3 -I run_batch.py --cache "$BC" --out "$OUT/a" --config configs/v1_hibrido_bc7.json --list /home/claude/bigrun/la_$BLK.txt > /home/claude/bigrun/a_$BLK.log 2>&1 &
TCGUP_ENV=/tmp/final/env nohup python3 -I run_batch.py --cache "$BC" --out "$OUT/b" --config configs/v1_hibrido_bc7.json --list /home/claude/bigrun/lb_$BLK.txt > /home/claude/bigrun/b_$BLK.log 2>&1 &
echo "workers launched block $BLK"
