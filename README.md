# tcglive-enhanced

Melhorias de qualidade visual e desempenho para o **Pokémon TCG Live** (PC),
feitas por cima dos próprios arquivos locais do jogo — sem tocar no servidor,
sem rede, e de forma reversível.

Duas frentes:

1. **Upscale de texturas** (`upscale/`) — as artes das cartas e assets
   (tapete, sleeve, moeda, logo de coleção) são reprocessadas de 1024 para
   2048 com um pipeline híbrido (Real-ESRGAN nas bordas + Lanczos nas áreas
   lisas, recompressão BC7). Resultado: texto e arte bem mais nítidos.
2. **Ajustes de qualidade/desempenho** (`tweaks/`) — liga MSAA (anti-aliasing)
   e permite alternar o vSync, com patch cirúrgico no `globalgamemanagers`.

> ⚠️ **Nota legal / escopo.** Este repositório contém **apenas código e
> documentação** — ferramentas que *você* roda na *sua* cópia do jogo. Ele
> **não** inclui nenhum asset do jogo: nem texturas de cartas, nem bundles 2K,
> nem binários do Pokémon TCG Live. Esses arquivos são propriedade da The
> Pokémon Company / Nintendo; mantenha-os só na sua máquina. O `.gitignore`
> já bloqueia a entrada deles no repo. Use para fins pessoais.

---

## Como funciona (resumo)

O jogo guarda as artes como AssetBundles num cache local, baixados sob demanda:

```
%LOCALAPPDATA%Low\Unity\pokemon_Pokemon TCG Live\<card_id>\<hash>\__data
```

O pipeline lê esse `__data`, extrai a textura, faz o upscale, recomprime e
grava de volta. Uma cópia 2K durável fica arquivada em `processed/` (fora do
repo) para reinstalar depois de um update do jogo ou numa máquina nova.

Os `tweaks` operam no `globalgamemanagers` (em
`...\Pokemon TCG Live_Data\globalgamemanagers`), que guarda o `QualitySettings`.

## Pré-requisitos

- Python 3.10+
- Pacotes: `pip install -r upscale/requirements.txt` (UnityPy, numpy, Pillow)
- Modelo Real-ESRGAN: veja `models/README.md`

Atalho: `bash upscale/setup_env.sh` prepara o ambiente.

## Uso rápido

### Upscale das cartas
```bash
# 1. gera/atualiza o mapa a partir do cache do jogo
python upscale/build_map.py --cache "<caminho do cache>" --out card_map.csv

# 2. processa um lote (resumível pelo manifest)
python upscale/run_batch.py --cache "<cache>" --out ./out \
    --config upscale/configs/v1_hibrido_bc7.json --list lista.txt

# 3. instala no cache (com backup) e arquiva a versão 2K
python upscale/install_cache.py --in ./out --cache "<cache>" --archive ./processed
```
`configs/v1_hibrido_bc7.json` é o perfil aprovado das cartas.
`restore_processed.py` reinstala tudo a partir de `processed/` (ex.: PC novo,
ou depois que o jogo recriar os bundles).

### Anti-aliasing e vSync
```bash
GGM="<...>\Pokemon TCG Live_Data\globalgamemanagers"

python tweaks/patch_quality.py --file "$GGM" --show        # ver estado atual
python tweaks/patch_quality.py --file "$GGM" --aa 8 --vsync 0   # MSAA 8x
python tweaks/patch_quality.py --file "$GGM" --restore     # reverter
```
Detalhes e o raciocínio técnico em `tweaks/README.md`.

## Levar para outro PC / recuperar após perda

O que importa versionar é **este código** — ele reproduz tudo. Na máquina nova:

1. `git clone` deste repo + prepare o ambiente (`setup_env.sh`).
2. Abra o jogo uma vez para ele baixar as cartas que você usa (ou todas que
   quiser navegando pela coleção).
3. Rode o pipeline — ele acha os hashes **daquela** instalação e processa.

> Os bundles 2K de `processed/` são indexados por `hash`, e o hash pode diferir
> entre instalações. Por isso o caminho limpo em outra máquina é **reprocessar**
> (rápido e determinístico), não copiar os 11 GB. Guarde esses 11 GB num HD
> externo/nuvem só como atalho de tempo, não como dependência.

## Estrutura

```
upscale/        pipeline de cartas e assets
  tcgup/        engine (pipeline, bc3, bc7, esrgan, compat, mipmaps)
  configs/      perfis de upscale + thresholds de validação
  run_batch.py, run_assets.py, build_map.py, install_cache.py, restore_processed.py
  evaluate.py, compare_runs.py, review_sheet.py   # QA/métricas
tweaks/         patch_quality.py (AA + vSync) e notas técnicas
docs/           GUIA.md + referência de métricas dos perfis testados
models/         instruções do modelo Real-ESRGAN
```

## Reversão / segurança

- Cartas: `install_cache.py` guarda backup; `processed/` é a cópia durável.
- `globalgamemanagers`: `patch_quality.py` cria `.bak` e só altera os bytes
  previstos (tamanho do arquivo intacto); `--restore` volta ao original.
