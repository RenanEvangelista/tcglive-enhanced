#!/bin/bash
# cp_into.sh <dest> : copies scratch_blk/*/__data into <dest>, skipping identical ones. Idempotent.
SB="$HOME/scratch_blk"; DEST="$1"; n=0; sk=0
while IFS= read -r src; do
  rel=${src#$SB/}; dst="$DEST/$rel"
  if [ -f "$dst" ] && [ "$(stat -c%s "$dst")" = "$(stat -c%s "$src")" ]; then sk=$((sk+1)); continue; fi
  mkdir -p "$(dirname "$dst")"; cp -f "$src" "$dst" && n=$((n+1))
done < <(find "$SB" -name __data)
echo "copied:$n already_ok:$sk"
