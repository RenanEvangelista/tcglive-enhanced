# batch — orquestração de lote (blindada)

Scripts que processam cartas em blocos entre a máquina do jogo e o ambiente de
upscale, com validações pra evitar lixo/confusão (ex.: um `in.tar` velho ou
meio-montado ser usado por engano).

## Fluxo por bloco

1. **`prep_block.sh <cache> <docs> [max]`** (no dispositivo) — varre a cache,
   separa cartas 1024 a fazer das já-2K mal-rotuladas, e monta `_staging/in.tar`
   de forma **atômica e validada**:
   - trunca `in.tar` pra vazio no início (não depende de permissão de delete);
   - só preenche o `in.tar` final depois de validar contagem e tamanhos;
   - rejeita qualquer bundle > `max` (padrão 2.5 MB = já-2K entrando por engano);
   - em qualquer falha/timeout, `in.tar` fica **vazio** (nunca errado-mas-plausível).

2. **`run_block.sh <n>`** (no ambiente de upscale) — **trava de entrada**: aborta
   se `in.tar` estiver ausente, vazio, ou contiver bundle já-2K. Só então extrai
   e dispara os 2 workers (`run_batch.py`, config `v1_hibrido_bc7`).

3. **`pack_out.py <n>`** — empacota a saída em partes (`out.part.NN`) + `rows.tsv`,
   pra transporte de volta (contorna limite de tamanho do commit).

4. **`cp_into.sh <dest>`** (no dispositivo) — instala `scratch_blk/*/__data` no
   destino (cache ou `processed/`), **idempotente** (pula arquivos iguais).

5. **`map_append.py <docs> <cache>`** (no dispositivo) — marca as cartas como
   `processada_2k` no `card_map` em modo **UPSERT** (atualiza existentes +
   adiciona novas; csv e json em sincronia). Elimina o descompasso de rótulo que
   fazia cartas prontas reaparecerem como "novas".

## Por que essas travas

Um episódio real: `prep` sofreu timeout no meio e deixou um `in.tar` antigo (de
outro lote, com bundles 2K) no lugar — que *parecia* válido. As travas acima
tornam isso impossível de passar silenciosamente: ou o `in.tar` está correto, ou
está vazio e o `run_block` recusa.
