#!/bin/bash
# cp_into.sh <dest> : copia scratch_blk/*/__data p/ <dest>, pulando iguais. Idempotente.
SB="$HOME/scratch_blk"; DEST="$1"; n=0; sk=0
while IFS= read -r src; do
  rel=${src#$SB/}; dst="$DEST/$rel"
  if [ -f "$dst" ] && [ "$(stat -c%s "$dst")" = "$(stat -c%s "$src")" ]; then sk=$((sk+1)); continue; fi
  mkdir -p "$(dirname "$dst")"; cp -f "$src" "$dst" && n=$((n+1))
done < <(find "$SB" -name __data)
echo "copiados:$n ja_ok:$sk"
