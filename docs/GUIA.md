# Guia: upscale das cartas do Pokémon TCG Live (1024 → 2048, híbrido Real-ESRGAN, BC7)

Este guia é para **agents** (e pessoas) que vão processar as cartas em lote. A seção 12 descreve a extensão planejada para tapete, capas de carta, moedas e logos de coleção, e a seção 13 trata dos mipmaps. Ele descreve o processo do zero, por que cada decisão foi tomada, como validar, instalar e reverter, e como **avaliar mudanças** no pipeline antes de aplicá-las a todas as cartas.

Tudo aqui foi testado em 17/11/2026 com o cliente que usa **Unity 6000.3.5f2**, em 5 cartas de 4 gerações. O resultado foi aprovado visualmente pelo dono do projeto e funcionou no jogo.

> **Aviso.** Alterar arquivos do cliente provavelmente viola os termos de uso da The Pokémon Company, e o risco de punição da conta não é zero, mesmo para mudanças só visuais. O pipeline altera **apenas texturas** no cache local. Não toque em lógica de jogo, memória, rede ou nos executáveis. Faça backup sempre. O kit não apaga nada.

---

## 1. Resumo em uma tela

| Item | Valor |
|---|---|
| Onde estão as cartas | `C:\Users\<usuario>\AppData\LocalLow\Unity\pokemon_Pokemon TCG Live\<carta>\<hash>\__data` |
| Formato do arquivo | AssetBundle **UnityFS v8**, Unity **6000.3.5f2**, blocos LZ4 |
| Textura original | `Texture2D` com o mesmo nome da pasta (ex.: `sv1_ptbr_186`), **1024×1024, DXT5 (formato 12), sem mipmaps** |
| Particularidade | A carta (63×88 mm, proporção 0,716) fica **esticada na horizontal** para ocupar o quadrado |
| Saída | **2048×2048, BC7 (formato 25)**, 1 mip, pixels dentro do próprio bundle, bundle sem compressão |
| Upscale | Desfazer o esticamento → **Real-ESRGAN `realesr-general-x4v3` só nas bordas/texto + Lanczos no resto + anti-halo** → esticar de volta |
| Tempo | ~36 s por carta em 2 núcleos de CPU (sem GPU) |
| Tamanho | ~0,3–0,9 MB → ~5,5–6,5 MB por bundle |
| Configuração aprovada | `configs/v1_hibrido_bc7.json` |

---

## 2. Estrutura do kit

```
kit/
  GUIA.md                  este guia
  setup_env.sh             prepara o ambiente (UnityPy e dependências fixadas + 3 modelos com SHA-256)
  run_batch.py             processa em lote (retomável), grava bundles + manifest.jsonl + metrics.csv
  evaluate.py              aplica limiares e gera avaliacao.md / avaliacao.json (veredito OK/REVISAR/BLOQUEADO)
  compare_runs.py          compara candidata x referência na golden set (ACEITAR/REVISAR/REJEITAR)
  review_sheet.py          folha visual (original x resultado) das cartas sinalizadas
  install_cache.py         instala no cache real com backup, verificação SHA-256 e --restore
  configs/
    v1_hibrido_bc7.json    CONFIG APROVADA (padrão para o lote)
    v1_hibrido_dxt5.json   mesma coisa em DXT5 (formato original do jogo)
    ref_lanczos_bc7.json   referência: só Lanczos (sem IA)
    ref_esrgan_puro_bc7.json  referência: ESRGAN puro, sem máscara nem anti-halo
    cand_anime_bc7.json    exemplo de candidata (modelo anime), rejeitada na avaliação
    v2_hibrido_bc7_mip.json   REJEITADA no jogo: v1 + mipmaps, aniso 4x, viés −0,5 (seção 13)
    thresholds.json        limiares e tolerâncias de regressão (calibrados, seção 8)
  referencia_golden/        manifests, métricas, avaliações e folhas das 4 execuções de calibração (seção 8.2)
  tcgup/
    compat.py              carrega UnityPy com stubs (LZ4 em Python puro, tabela CommonString embutida)
    esrgan.py              Real-ESRGAN SRVGGNetCompact em NumPy (sem PyTorch)
    pth_load.py            lê .pth do PyTorch sem PyTorch
    bc3.py / bc7.py        codificadores/decodificadores DXT5 e BC7 (modo 6) em NumPy
    mipmaps.py             cadeia de mipmaps no layout do Unity (seção 13)
    pipeline.py            processamento de uma carta + métricas + validação
    sheets.py              montagem das folhas visuais
    selftest.py            autoteste rodado pelo setup
```

---

## 3. Preparar o ambiente

Requisitos: Python ≥ 3.10 com `numpy`, `Pillow`, `opencv-python` (cv2) e `attrs`, além de `git` e `curl` com acesso ao GitHub. **Não precisa de pip, PyTorch nem GPU.**

```bash
cd kit
./setup_env.sh ./env          # clona UnityPy/fsspec/tpk_ar em commits fixos, baixa 3 modelos, roda o autoteste
```

A saída precisa terminar em `SELFTEST OK`. O caminho do ambiente fica em `kit/.env_path`. Também dá para defini-lo com `TCGUP_ENV=/caminho`.

**Por que tantos contornos?** O ambiente original não tinha acesso ao pip. Por isso:
- **UnityPy** (`af1503d…`), **fsspec** e **tpk_ar** vêm direto do GitHub (são Python puro).
- As dependências compiladas viram stubs. O **LZ4** é decodificado em Python puro, o que basta para ler. Para gravar, o bundle é salvo sem compressão.
- O arquivo `.tpk` do UnityPy fica no Git LFS e não vem no clone. Os bundles do jogo já trazem a TypeTree, então só falta a **tabela CommonString** do Unity, embutida em `compat.py`.
- O **etcpak** (codificador BC) não está disponível. Por isso, DXT5 e BC7 foram escritos em NumPy. O BC7 foi conferido contra o decodificador DDS do Pillow e deu pixels idênticos.
- O **PyTorch** não está disponível. Por isso, a rede SRVGGNetCompact foi reescrita em NumPy, e os pesos `.pth` são lidos sem torch.

Se o seu ambiente tiver pip, `pip install UnityPy` também funciona: `compat.py` usa o UnityPy real quando ele está instalado. Mesmo assim, **mantenha os codificadores do kit** para os resultados serem reproduzíveis.

---

## 4. Modos de operação

**Modo A, local:** o kit roda na mesma máquina do jogo (Windows com Python, ou WSL apontando para `/mnt/c/...`).
1. Copie o cache inteiro para uma pasta de trabalho. O processamento **sempre** lê de uma cópia.
2. Rode `run_batch.py` na cópia.
3. Rode `evaluate.py` e `review_sheet.py`, e faça a revisão humana.
4. **Feche o jogo** e rode `install_cache.py --cache <cache real> --run <execução>`.

**Modo B, agent remoto:** o agent roda num container e acessa o PC por ferramentas de dispositivo, como `device_list_dir`, `device_stage_files`, `device_commit_files` e `device_bash`.
1. Liste as pastas de cartas com `device_list_dir` (padrão `^[a-z0-9-]+_[a-z]{2,4}_[0-9]+[a-z]?$`; ignore as que terminam em `_t`, que são miniaturas 256×256) e anote o `mtimeMs` de cada `__data`. Atenção: muitas pastas existem sem `__data`, porque o jogo só baixa a carta quando ela é exibida. Pule essas.
2. Traga os arquivos com `device_stage_files`, no máximo **50 por chamada**, mantendo a estrutura `<carta>/<hash>/__data` numa pasta local `cache/`.
3. Rode `run_batch.py`, `evaluate.py` e `review_sheet.py` no container.
4. **Backup antes de trocar:** com `device_bash`, copie as pastas das cartas para `<cache>/_backup_originais/<carta>/<hash>/` (`cp -rp`) **somente se o backup ainda não existir**, e confira com `sha256sum`.
5. Instale com `device_commit_files`, passando `expectedMtimeMs` (o `mtimeMs` do passo 1). Se o arquivo mudou desde o stage, a escrita é recusada, e é isso que queremos.
6. Confira o SHA-256 no dispositivo e compare com `dst_sha256` do `manifest.jsonl`.
7. Para reverter, copie o `_backup_originais` de volta (`cp -p`) ou rode `install_cache.py --restore` se houver Python no PC.

> No dispositivo testado, o `device_bash` roda numa VM Linux sem acesso à internet, então o pip não funciona lá. Faça o processamento pesado no container e use o `device_bash` só para copiar, fazer backup e conferir hashes.

---

## 5. Fluxo do lote (passo a passo)

```bash
# 1) processar (retomável; pode interromper e rodar de novo)
python3 run_batch.py --cache ./cache --out ./runs/v1_bc7 --config configs/v1_hibrido_bc7.json --previews

# 2) avaliar
python3 evaluate.py ./runs/v1_bc7            # gera runs/v1_bc7/avaliacao.md e avaliacao.json

# 3) revisar visualmente (cartas sinalizadas, ou uma amostra se nenhuma foi sinalizada)
python3 review_sheet.py ./runs/v1_bc7        # gera runs/v1_bc7/revisao.png

# 4) instalar (jogo fechado), primeiro em modo de teste
python3 install_cache.py --cache "<cache real>" --run ./runs/v1_bc7 --dry-run
python3 install_cache.py --cache "<cache real>" --run ./runs/v1_bc7

# desfazer tudo:
python3 install_cache.py --cache "<cache real>" --restore
```

Dicas:
- Use `--only a,b,c`, `--list arquivo.txt` ou `--limit N` para processar parte do lote.
- **Comece por 20–50 cartas** de coleções variadas, avalie, e só depois processe o restante.
- `--previews` grava PNGs (original e resultado) em `runs/<x>/previews/`. É obrigatório para as folhas visuais e para `compare_runs --sheet`. Custa ~3–4 MB por carta, então no lote completo pode ficar só numa amostra.
- Cada pasta de execução fica presa a uma config. Para mudar a config, use outra pasta (o script recusa misturar).
- O `manifest.jsonl` é a fonte da verdade, com uma linha por tentativa: `status` = `ok`/`skip`/`erro`, hashes de origem e destino, e as métricas.

---

## 6. O que o pipeline faz com cada carta (e por quê)

1. **Identificar.** O nome da carta é o nome da pasta. Dentro do bundle, a `Texture2D` com esse nome é a carta inteira. Também existem `<set>_wp_..._<n>` (512×512, fundo para foil), `<set>_etch_...` (1024×1024, máscara de relevo) e dois `MaterialManifest` (MonoBehaviour). **Só a textura da carta é alterada.** Os manifests referenciam as texturas **por nome** (`_c`, `_w`), e o material é montado na hora de exibir. Por isso, mudar o tamanho da textura não quebra nenhuma referência.
2. **Decodificar o DXT5** (`bc3.decode`) e **inverter na vertical**, porque o Unity guarda a imagem de baixo para cima.
3. **Desfazer o esticamento:** 1024×1024 → **733×1024** (Lanczos). Fazer o upscale na geometria real evita que o modelo trate letras esticadas como formas legítimas.
4. **Upscale híbrido** (`pipeline.upscale_card`):
   - `lan` = Lanczos 2× (1466×2048).
   - `esr` = Real-ESRGAN 4× (2932×4096) reduzido com INTER_AREA para 2×.
   - **Anti-halo:** limita `esr` ao intervalo local (vizinhança 3×3) de `lan`, com folga de ±4/255. Isso remove os halos coloridos (alaranjados) que o ESRGAN cria ao redor de bordas.
   - **Máscara de bordas:** gradiente Sobel da luminância na resolução original, `clip((g − 0,25) / 0,35)`, dilatação 3×3 e blur σ 1,2. Ela vale ~1 em texto e contornos e ~0 em áreas lisas e texturas sutis.
   - `saída = máscara·esr + (1 − máscara)·lan`. O ESRGAN puro apagava o padrão de metal escovado da caixa de texto e o granulado das cartas douradas. A máscara preserva esses detalhes.
5. **Esticar de volta** para 2048×2048 (Lanczos) e **inverter** de novo.
6. **Codificar.** BC7 modo 6 com 2 rodadas de ajuste de endpoints, ou DXT5 pela config.
7. **Gravar.** O pipeline atualiza `m_Width`, `m_Height`, `m_TextureFormat`, `m_CompleteImageSize` e `m_MipCount=1`, e **zera `m_StreamData`**, o que faz os pixels ficarem dentro do SerializedFile em vez do `.resS`. Os dados antigos continuam no `.resS`, sem uso. O bundle é salvo com `packer="none"`.
8. **Validar** (`pipeline.validate`). Se qualquer item falhar, a carta vira `erro` e nada é gravado:
   - mesmos `path_id`s, mesmos tipos e mesma versão do Unity;
   - todos os outros objetos com TypeTree idêntica, e as outras texturas com bytes idênticos;
   - textura da carta com o tamanho e formato certos, e bytes iguais aos codificados.
   A gravação é atômica (`.tmp` e depois `rename`).

### Formatos
- **DXT5 (BC3):** é o formato original do jogo. Na fonte 2048, o PSNR fica em ~37,5 dB e aparecem blocos visíveis em degradês quando se dá zoom.
- **BC7 (modo 6):** mesmo tamanho (8 bits por pixel, 4 MB em 2048) e PSNR de ~46 dB. Funciona em qualquer GPU DirectX 11+. Foi testado no jogo e funcionou.
- **RGBA32:** não perde qualidade, mas ocupa 16 MB de VRAM por carta. Não recomendado.
- **Mipmaps:** o original não tem, e a config aprovada (v1) também não gera. A config `v2_hibrido_bc7_mip` gera, mas foi testada no jogo e rejeitada (veja a seção 13).

---

## 7. Métricas (sem imagem de referência em alta resolução)

Não existe uma "carta 2048 verdadeira" para comparar. Por isso, cada métrica mede um **sintoma** e está ligada a uma **ação**. Todas são calculadas pelo `pipeline.py` na imagem 1466×2048, antes do esticamento final.

| Métrica | Como é calculada | Bom | Problema que indica |
|---|---|---|---|
| `fidelity_psnr` | resultado reduzido (INTER_AREA) para 733×1024, comparado com o original | alto (≥30,5) | o modelo inventou ou alterou conteúdo |
| `color_shift` | maior diferença da média por canal (escala 0–255) | ≤0,9 | o modelo deslocou a cor ou a saturação |
| `sharpness_gain` | gradiente médio na região de borda (máscara > 0,5), resultado ÷ Lanczos | ≥1,05 | o texto e as bordas não ganharam nitidez |
| `texture_retention` | desvio padrão do Laplaciano nas áreas lisas (máscara < 0,05), resultado ÷ Lanczos | 0,85–1,25 | <0,85: textura apagada; >1,25: textura inventada |
| `halo_rate` | fração de pixels de borda em que o ESRGAN **bruto** extrapola o intervalo local do Lanczos em mais de 8/255 | ≤0,35 | diagnóstico: o estilo de arte não combina com o modelo |
| `esrgan_coverage` | média da máscara | (informativo) | quanto da carta usa o ESRGAN |
| `comp_psnr` | textura decodificada comparada com a textura antes da compressão | BC7 ≥40, DXT5 ≥33 | problema no codificador |

---

## 8. Avaliação contínua: golden set, limiares e protocolo de mudança

### 8.1 Golden set
Um conjunto fixo de cartas, usado para comparar **qualquer** mudança. O inicial (aprovado):

| Carta | Por que está aqui |
|---|---|
| `sv1_ptbr_186` Pokégear 3.0 | Treinador comum, muito texto, metal escovado, degradês fortes |
| `sv6_ptbr_095` Munkidori | Pokémon comum, arte ilustrada e texto |
| `swsh9_ptbr_186` Ultra Bola dourada | Carta dourada: brilhos, granulado, texto sobre dourado |
| `me1_ptbr_186` Compaixão do Wally | Full art aquarelada, texto branco com contorno sobre a arte |
| `sm2_ptbr_169` Energia de Luta dourada | Quase só degradês e brilhos (teste de "não estragar") |

Os números de referência estão em `referencia_golden/v1_bc7/manifest.jsonl`. A saída é determinística: reprocessar a golden set com a config aprovada precisa reproduzir os mesmos `dst_sha256` (ex.: `sv1_ptbr_186` → `d2d8b5c99474…`). Se não reproduzir, o ambiente está diferente, e isso deve ser investigado antes do lote.

Amplie o conjunto quando surgir um tipo de carta novo, como cartas de Ilustração Especial, de outro idioma ou de outra geração. Quem amplia precisa reprocessar a **referência** com a mesma config.

### 8.2 Resultados de calibração (medianas na golden set)

| Execução | fidelidade | cor | nitidez | textura | comp | tempo/carta | avaliação |
|---|---|---|---|---|---|---|---|
| **v1-hibrido-bc7 (aprovada)** | 34,64 | 0,43 | 1,069 | 0,995 | 46,2 | 36 s | OK |
| ref-lanczos-bc7 | 40,69 | 0,08 | 1,000 | 1,000 | 47,8 | 8 s | NITIDEZ ×4 |
| ref-esrgan-puro-bc7 | 31,75 | 1,30 | 1,140 | 0,481 | 44,6 | 36 s | COR ×4, TEXTURA ×4 |
| cand-anime-bc7 | 35,60 | 0,92 | 1,002 | 0,995 | 45,8 | 23 s | COR ×3, NITIDEZ ×4 |

Os limiares em `configs/thresholds.json` foram escolhidos para que a versão aprovada passe em tudo e as variantes ruins sejam sinalizadas pelo motivo certo. **São limiares calibrados com 5 cartas.** Depois das primeiras 50 cartas do lote real, revise-os olhando a distribuição em `metrics.csv` e a folha visual.

### 8.3 Protocolo quando um agent quiser mudar algo
Vale para modelo, parâmetros da máscara, anti-halo, codificador ou formato.

1. Crie uma config nova em `configs/` com um `version` novo. **Nunca edite a config aprovada.**
2. Rode a candidata **na golden set**, com `--previews`, numa pasta nova.
3. `python3 evaluate.py runs/<candidata>`: o veredito precisa ser **OK**.
4. `python3 compare_runs.py runs/<referência> runs/<candidata> --sheet runs/<candidata>/comparacao.png`:
   - **ACEITAR:** nenhuma métrica piorou além da tolerância e alguma melhorou;
   - **REVISAR:** há melhora e piora na mesma quantidade (troca);
   - **REJEITAR:** mais pioras do que melhoras.
5. **Revisão humana obrigatória da folha visual** antes de promover. Métrica boa com imagem ruim é rejeição.
6. Ao promover: guarde a candidata como nova referência, registre a mudança no fim deste guia e só então rode o lote.
7. Para trocar cartas já instaladas por uma versão nova, use `install_cache.py` com a execução nova. O backup do **original verdadeiro** é preservado, porque nunca é sobrescrito.

### 8.4 Tabela de decisão (sinalização → o que tentar)

| Sinal | Primeira tentativa | Segunda tentativa |
|---|---|---|
| FIDELIDADE | `blend.esrgan_weight` 1,0 → 0,8 | modelo `realesr-general-wdn-x4v3` |
| COR | confirmar `anti_halo.enabled=true` | voltar para `realesr-general-x4v3` (o anime satura mais) |
| NITIDEZ (com cobertura ≥0,15) | `blend.grad_low` 0,25 → 0,18 | `anti_halo.margin` 4 → 8 |
| TEXTURA < 0,85 | `blend.grad_low` 0,25 → 0,32 | `blend.dilate_px` 3 → 1 |
| TEXTURA > 1,25 | ligar `anti_halo` | `blend.esrgan_weight` → 0,8 |
| HALO alto | manter o anti-halo (já trata isso) | testar `realesr-animevideov3` só nessas cartas |
| COMPRESSÃO | `bc7_refine` 2 → 4 | conferir com o decodificador DDS do Pillow |
| erro de validação | **não instale**; leia o `trace` no manifest | — |

**Misturar por tipo de carta** é permitido. Por exemplo: se as cartas douradas pedirem outra config, gere uma lista (`--list douradas.txt`), rode com uma config própria e instale essa execução separadamente. Documente qual config vale para qual lista.

---

## 9. Armadilhas conhecidas

- **Jogo aberto:** feche-o antes de instalar ou restaurar.
- **O jogo atualiza cartas:** se a carta mudar no servidor, o `__data` muda. O `install_cache.py` só troca se o hash atual for o processado (ou se o backup for exatamente a origem). Caso contrário, pule e reprocesse.
- **Pastas sem `__data`:** são cartas que ainda não foram baixadas. Abra a coleção no jogo para baixá-las e depois copie o cache de novo.
- **`_t`** são miniaturas 256×256. Não estão no escopo, porque o upscale não compensa.
- **`__info`** guarda só data, versão e nome do arquivo, sem checksum. Não precisa mexer, mas o backup o copia por segurança.
- **Comparações visuais:** **nunca reduza os recortes** para caber numa folha. Reduzir 2× leva a imagem de volta à resolução de 1024 e esconde todo o ganho do upscale (e também os blocos do DXT5). Isso já aconteceu duas vezes neste projeto. As folhas do kit (`tcgup/sheets.py`) mostram recortes 1:1 da imagem 2× e o original ampliado com bilinear, como o jogo faz.
- **Espaço:** ~550 cartas × ~6 MB ≈ 3,5 GB a mais no cache.
- **Tempo:** ~36 s por carta com 2 núcleos (~5,5 h para 550). Dá para paralelizar dividindo `--list` em partes e rodando várias execuções, cada uma com sua própria pasta, e depois instalar cada uma.
- **Outra versão do Unity:** se o jogo atualizar o motor (veja a versão nos bundles novos), rode a golden set e teste uma carta no jogo antes do lote.

---

## 10. Checklist do agent

- [ ] `setup_env.sh` terminou com `SELFTEST OK`
- [ ] Trabalhando numa **cópia** do cache
- [ ] Config = `configs/v1_hibrido_bc7.json` (ou candidata aprovada pelo protocolo 8.3)
- [ ] Piloto de 20–50 cartas → `evaluate.py` OK → folha visual revisada por um humano
- [ ] Lote completo → `evaluate.py` → cartas sinalizadas revisadas
- [ ] Jogo fechado → `install_cache.py --dry-run` → `install_cache.py`
- [ ] Hashes conferidos e o usuário informado de como reverter (`--restore`)

## 11. Histórico de mudanças da config aprovada

| Data | Versão | Mudança | Evidência |
|---|---|---|---|
| 2026-11-17 | v1-hibrido-bc7 | Primeira versão: híbrido general-x4v3 + anti-halo, BC7 | 5 cartas aprovadas visualmente e testadas no jogo; Pokégear em BC7 confirmado no jogo |
| 2026-11-17 | Piloto de 30 cartas (v1-hibrido-bc7) | 30 cartas de coleções variadas processadas e instaladas | 29 ok, 0 erros, 1 pulada (arte alt.). Medianas: fid 34,7 dB, textura 0,995, comp 44,7 dB. Sem erros de validação |
| 2026-11-17 | Correção: artes alternativas | pipeline agora acha a textura 1024×1024 DXT5 mesmo com nome ≠ pasta (ex.: svalt_ptbr_174 → sv9_ptbr_052_alt) | svalt passou a processar |
| 2026-11-17 | Limiares revisados | sharpness_gain_min 1,05→1,03; color_shift_max 0,9→1,3 | reduz falsos positivos em cartas de pouco texto; piloto passou a OK; ref-lanczos ainda é pego |
| 2026-11-17 | MSAA 8× (globalgamemanagers) | antiAliasing 0→8 nos 2 níveis de qualidade; edição de 2 bytes na pasta de instalação | **Funcionou no jogo**: resolveu o serrilhado da borda das cartas sem borrar texto (MSAA é AA de geometria). Backup em _backup_globalgamemanagers |
| 2026-11-17 | vSyncCount 0→1 (globalgamemanagers) | destrava o limite de 60 FPS do código; edição de 2 bytes | **Funcionou**: FPS nativo subiu para ~80. Diagnóstico: teto é banda de memória compartilhada + clocks da CPU, não GPU (71%) nem VRAM. **Decisão final do usuário: voltar a travar em 60** (preferência, jogo por turnos); MSAA 8× mantido. Atalhos .bat deixados para alternar 60/80 |
| 2026-11-17 | v2-hibrido-bc7-mip (**rejeitada**) | v1 + mipmaps (12 níveis, linear), trilinear, aniso 4, viés −0,5, ignorar limite de mip | Simulação favorável (13.4), mas sem diferença visível no jogo; o serrilhado observado é de geometria (13.8). Revertida para v1 |

---

## 12. Extensão planejada: tapete, capas de carta, moedas e logos de coleção

> **Status: pesquisado, ainda NÃO implementado nem testado no jogo.** Os fatos abaixo foram verificados em 17/11/2026, abrindo um pacote de cada tipo. O `pipeline.py` atual só processa cartas (ele exige `<set>_<idioma>_<número>` e textura 1024×1024 DXT5), então cada asset abaixo precisa de um **perfil próprio** e passa pelo protocolo da seção 8.3 antes de ir para o lote.
>
> Outros tipos de asset foram avaliados e **ficam fora do escopo**: efeitos de ataque e nocaute (`attack_*`, `cards_*`; partículas rápidas, ganho invisível), painéis e telão do tabuleiro (`campaigns_*`, `board_*`; já estão em 2048, alguns com mipmaps), avatares e roupas (texturas em outros pacotes, personagem pequeno na tela) e a interface na pasta de instalação (arquivos do programa, provavelmente verificados pelo instalador; risco maior).

### 12.1 Resumo dos quatro assets

| Asset | Pastas no cache | Textura atual | Como é guardada | Alvo sugerido | Prioridade |
|---|---|---|---|---|---|
| **Tapete do tabuleiro** | `tex_playmat_<id>` | 1024×1024, DXT5, sem mipmaps | **Não esticada.** A arte ocupa uma faixa horizontal, e ~42% da textura é transparente (alfa 0). O material (`mat_gameboard_playmat_<id>_landscape`) usa `_MainTex` com escala 1,25 e deslocamento, então só ~80% da textura aparece, ampliada para a tela inteira | **2048×2048 + mipmaps** (avaliar 4096) | **1** (maior ganho em 4K) |
| **Capa de carta (sleeve)** | `cs_<nome>` (ignore `cs_<nome>-t`, miniaturas) | 512×512, DXT5, sem mipmaps | **Não esticada.** O verso, em formato de carta, fica centralizado com margens claras e alfa sempre 255 | **2048×2048 + mipmaps** | **2** (aparece o tempo todo, hoje com ¼ da resolução da frente) |
| **Moeda** | `cn_<nome>` (ignore os terminados em `-t`) | 512×512, DXT5, sem mipmaps | Desenho circular. **O alfa não é recorte:** os valores vão de 114 a 241, provavelmente uma máscara de brilho do shader. Ele precisa ser preservado, não "limpo" | **1024×1024 + mipmaps** | 3 (aparece pequena) |
| **Logo de coleção** | `expansion_<set>_<idioma>` | 1024×328, DXT5, sem mipmaps | Textura **mais um objeto `Sprite`** (`m_Rect` 1024×328, `m_PixelsToUnits` 100, pivô central). ~57% transparente | **2048×656** (com o Sprite corrigido) | 4 (menus) |

Na amostra, o pacote de moeda `cn_back_goldtcgl-d` e a capa `cs_30thcelebration_me5-5_etb` têm **só** a Texture2D, o que é mais simples que a carta. O pacote do tapete `tex_playmat_cpn26-16` também. O padrão em losango (`TEX_Gameboard_ME_DiamondPattern`, 256×256, repetido 180×) e a máscara do tapete (2048×2048 DXT1, já com mipmaps) **não precisam** de tratamento.

### 12.2 Diferenças em relação ao pipeline das cartas

1. **Sem desfazer esticamento.** Nenhum dos quatro é esticado. Faça o upscale direto na textura, só invertendo na vertical (convenção do Unity).
2. **Transparência:**
   - O ESRGAN processa só RGB. Amplie o **alfa com Lanczos**, como já é feito nas cartas.
   - **Tapete e logo:** os pixels totalmente transparentes têm RGB arbitrário (lixo do compressor). Antes do ESRGAN, preencha o RGB das áreas com alfa 0 usando a cor das bordas vizinhas (dilatação e inpainting simples). Assim o modelo não cria halos coloridos no contorno do recorte. Depois, aplique o alfa ampliado.
   - **Moeda:** o alfa é um dado. Amplie com Lanczos e **não limiarize**.
3. **Fator de escala diferente:**
   - Capa de 512 para 2048 = **4×**. Use a saída 4× do ESRGAN direto, sem reduzir. Como a origem é pequena, o risco de inventar detalhes é maior, então fique atento à `fidelity_psnr`.
   - Moeda de 512 para 1024 = 2×.
   - Tapete de 1024 para 2048 = 2×, ou para 4096 = 4×.
4. **Máscara híbrida:** os mesmos parâmetros (`grad_low` 0,25) são o ponto de partida. O verso das capas costuma ter padrões finos (logos repetidos, granulado), então confira a `texture_retention` com atenção.
5. **Mipmaps** (recomendados para tapete, capas e moedas, que aparecem pequenos ou em perspectiva):
   - Gere a cadeia completa, reduzindo cada nível pela metade com Lanczos ou box até 4×4.
   - Codifique **cada nível** no mesmo formato (BC7 ou DXT5) e concatene os bytes do maior para o menor.
   - Atualize `m_MipCount` com o número de níveis (12 para 2048), `m_CompleteImageSize` com o total de bytes e `m_MipMap` com `true` se o campo existir.
   - O pacote cresce cerca de 33%.
   - Valide decodificando o nível 0 e um nível pequeno.
6. **Logo de coleção: corrigir o Sprite.** Ao dobrar a textura:
   - multiplique `m_Rect` e `m_RD.textureRect` por 2;
   - multiplique `m_PixelsToUnits` por 2 (100 → 200), para o logo continuar do mesmo tamanho na tela;
   - mantenha `m_Pivot` e `m_Border`. Os vértices de `m_RD` estão em unidades do mundo e não mudam se o PixelsToUnits acompanhar.

   Valide com `read_typetree()` antes e depois. **Este é o item de maior risco de quebra visual** (logo deslocado ou cortado), então teste no jogo com um único logo antes de fazer qualquer lote.
7. **Validação:** a mesma regra das cartas. Só a textura alvo (e o Sprite, no caso do logo) pode mudar. Todo o resto do pacote precisa ser idêntico.

### 12.3 Perfis de config sugeridos

Crie em `configs/` (e generalize o `pipeline.py` para ler um campo `profile`):

| Perfil | Escala | Desfazer esticamento | Alfa | Mipmaps | Formato |
|---|---|---|---|---|---|
| `card` (atual) | 2× | sim (733×1024) | Lanczos | não | BC7 |
| `playmat` | 2× (avaliar 4×) | não | Lanczos + preencher RGB sob alfa 0 | sim | BC7 |
| `sleeve` | 4× | não | Lanczos (sempre 255) | sim | BC7 |
| `coin` | 2× | não | Lanczos, **sem limiar** | sim | BC7 |
| `expansion_logo` | 2× | não | Lanczos + preencher RGB sob alfa 0 | não | BC7, **com ajuste do Sprite** |

### 12.4 Golden set e testes no jogo

- Acrescente à golden set **1 a 2 itens de cada tipo**: o tapete `tex_playmat_cpn26-16`, a capa `cs_30thcelebration_me5-5_etb`, a moeda `cn_back_goldtcgl-d` e o logo `expansion_sv10_ptbr`. Escolha mais um de estilo bem diferente (outra cor ou outro desenho) para cada tipo.
- Ordem de teste no jogo, **um item de cada vez e com backup** (o `install_cache.py` já serve, pois a estrutura `<pasta>/<hash>/__data` é a mesma):
  1. **Tapete:** abra uma partida com esse tapete equipado e compare as bordas da arte e o contorno do recorte.
  2. **Capa:** confira o verso na mão do oponente e no deck, em tamanho pequeno. Os mipmaps devem eliminar o serrilhado.
  3. **Moeda:** faça o cara ou coroa do início da partida e confira o brilho, que depende do alfa.
  4. **Logo:** veja na loja ou na tela da coleção se ele está **na mesma posição e tamanho**. Se estiver deslocado, a correção do Sprite está errada.
- As métricas da seção 7 valem para os quatro. Para o logo, olhe principalmente a nitidez das letras. Para a capa, a fidelidade, por causa do fator 4×.

---

## 13. Mipmaps (plano e caso de teste)

> **Status: testado no jogo em 17/11/2026, NÃO aprovado.** O código está no kit (`tcgup/mipmaps.py` e a config `configs/v2_hibrido_bc7_mip.json`), mas o teste no Pokégear (`sv1_ptbr_186`) **não mostrou diferença visível**, e a carta foi revertida para a v1. O serrilhado que motivou o teste está na **borda (silhueta) da carta**, e não na imagem dentro dela. Isso é aliasing de geometria, que mipmaps não resolvem (veja 13.8). A config aprovada continua sendo a `v1_hibrido_bc7`. Não promova a v2 sem um motivo novo.

### 13.1 Por que fazer
As cartas originais (1024) já vinham sem mipmaps (`m_MipCount = 1`). Quando a carta aparece pequena na mesa (~150 px de largura), a GPU amostra a textura grande pulando pixels. O resultado é texto quebrado, serrilhado e cintilação quando a carta se mexe. Ao passar para 2048, a GPU pula ainda mais pixels, e o efeito piora. Os mipmaps guardam cópias reduzidas da textura (1024, 512, …, 1×1), e a GPU usa a cópia do tamanho certo. **No zoom nada muda:** o nível 0 continua sendo o 2048.

### 13.2 Como é feito (`tcgup/mipmaps.py`)
- A cadeia completa tem **12 níveis** para 2048 (2048 → 1). Cada nível é gerado **direto do nível 0** por média de área (`INTER_AREA`) **em espaço linear**: a textura é sRGB (`m_ColorSpace = 1`), e fazer a média em sRGB escurece texto claro sobre fundo escuro.
- Cada nível é codificado no formato da textura (BC7/DXT5). Os bytes são concatenados do maior para o menor, que é o layout do Unity. Níveis menores que 4×4 (2×2 e 1×1) ocupam um bloco 4×4, com a borda replicada.
- O tamanho cresce **+33%**: textura de 4 194 304 → 5 592 432 bytes; bundle do Pokégear de 5,5 → 6,9 MB.

### 13.3 Campos da Texture2D alterados (além de largura, altura, formato e dados)

| Campo | Antes | Depois | Por quê |
|---|---|---|---|
| `m_MipCount` | 1 | 12 | número de níveis |
| `m_CompleteImageSize` | 4 194 304 | 5 592 432 | total de bytes de todos os níveis |
| `m_IgnoreMipmapLimit` | false | **true** | com mipmaps, uma configuração de qualidade "textura em meia resolução" faria o jogo carregar a carta em 1024; isso garante sempre o 2048 |
| `m_TextureSettings.m_FilterMode` | 1 (bilinear) | **2 (trilinear)** | mistura suave entre níveis, sem "saltos" quando a carta muda de tamanho nas animações |
| `m_TextureSettings.m_Aniso` | 1 | **4** | a textura é esticada (1024 → 733 de largura útil); sem anisotrópico, a GPU escolhe o nível pelo eixo mais comprimido e borra o outro |
| `m_TextureSettings.m_MipBias` | 0 | **−0,5** | puxa meio nível para o lado mais nítido |

### 13.4 Simulação que embasou os parâmetros
Carta renderizada com 150 px de largura, amostragem como a GPU faz. "Cintilação" é a diferença média entre dois quadros com a carta deslocada 0,35 px. "Distância do ideal" é a diferença para uma redução perfeita (média de área). Em ambos, menor é melhor. A imagem está em `referencia_golden/simulacao_mipmaps_pokegear.png`.

| Variante | Cintilação | Distância do ideal |
|---|---|---|
| sem mipmaps (hoje) | 7,96 | 7,44 |
| mip trilinear | 2,11 | 6,33 (borrado demais) |
| mip + viés −0,5 | 2,76 | 4,44 |
| mip + aniso 4× | 2,82 | 3,28 |
| **mip + aniso 4× + viés −0,5 (escolhida)** | **3,40** | **2,56** |

### 13.5 Ressalvas
- **O jogo ou o driver podem sobrescrever o filtro.** Se as `QualitySettings` do jogo desligarem o anisotrópico, o `m_Aniso` da textura é ignorado, e o resultado fica como o "mip + viés −0,5" da tabela (ainda bem melhor que hoje). No AMD Software dá para forçar o anisotrópico no perfil do jogo ("Filtragem anisotrópica").
- O nível 0 é **byte a byte idêntico** à versão sem mipmaps. Qualquer diferença no zoom indicaria problema no carregamento, não na imagem.
- Validação: só a Texture2D da carta muda (os campos acima). Todos os outros objetos ficam idênticos, e cada nível é decodificado e conferido.

### 13.6 Teste no jogo (Pokégear)
1. Feche e reabra o jogo. Monte ou use um deck com o Pokégear 3.0 e entre numa partida.
2. Compare o Pokégear **pequeno na mão e na mesa** com outra carta trocada sem mipmaps (Munkidori, Ultra Bola etc.). O texto deve estar mais limpo e quase sem cintilação ao mover.
3. Abra o Pokégear no **zoom**: precisa estar igual a antes (nítido, em 2048).
4. Reverter: `_backup_bc7_sem_mip/voltar_para_bc7_sem_mip.bat` (volta para o BC7 sem mipmaps). Os originais do jogo continuam em `_backup_originais`.

### 13.7 Plano depois da confirmação
1. Rodar `v2_hibrido_bc7_mip` na golden set, com `evaluate.py` e `compare_runs.py` contra a `v1`. As métricas são calculadas no nível 0, então devem dar **iguais**; o ganho dos mipmaps é visto no jogo e na simulação.
2. Se aprovada no jogo: promover a v2 a config padrão, registrar no histórico (seção 11) e usá-la no lote.
3. Para cartas **já instaladas** em v1, basta reprocessar com a v2 e rodar `install_cache.py` com a execução nova. O backup do original verdadeiro é preservado.
4. Aplicar o mesmo módulo aos assets da seção 12 (tapete, capas e moedas), que também ganham com mipmaps.
5. Ajuste fino, se necessário, pelo protocolo 8.3:
   - aparecer **borrado** no jogo: `mip_bias` −0,5 → −0,75 ou `aniso` 4 → 8;
   - ainda **cintilar**: `mip_bias` −0,5 → −0,25.

### 13.8 Resultado no jogo e lição
- **Sem diferença visível** no Pokégear pequeno em relação à v1. A simulação de 13.4 mede o conteúdo **dentro** da carta, e nesse caso o jogo não mostrou um problema relevante ali (provavelmente por causa do filtro do próprio jogo ou do driver).
- O serrilhado que o usuário via é na **ponta e na borda da carta**, ou seja, no contorno do objeto 3D (o "quad" ou a malha da carta) contra o tabuleiro. Isso é **aliasing de geometria**: depende de antialiasing na renderização (MSAA/FXAA/TAA do jogo, ou supersampling), não da textura. **Nenhuma mudança de textura ou de mipmap resolve.**
- Caminhos para esse problema ficam fora do escopo de assets: a opção de antialiasing ou qualidade do próprio jogo, se existir, ou recursos do driver de vídeo. Não altere código nem arquivos de configuração do programa.
- **Lição para agents:** antes de construir uma solução, confirme **onde** está o artefato (dentro da imagem ou no contorno do objeto). Um recorte de tela do usuário, com zoom no problema, resolve a dúvida.

### 13.9 ReShade (SMAA/FXAA) para o serrilhado da borda — testado e descartado
- Contexto: neste PC (Ryzen 7 5700U, Vega 8) o jogo roda em **DirectX 11**. O próprio jogo nega o DX12 em GPUs integradas ATI (veja `Player.log`: "D3D12 API denied by user filter"). As opções de antialiasing do driver AMD não tiveram efeito.
- Testado: ReShade 6.8.0 **versão normal**, nunca a "full add-on support" em jogo online, com SMAA e FXAA do pacote SweetFX e os presets: limiar 0,05, 0,08 + CAS, 0,12 e luma 0,15.
- Resultado: o SMAA suaviza a borda das cartas, mas **sempre borra um pouco as letras**, em qualquer limiar. O usuário preferiu sem. O ReShade foi **removido por completo** (`dxgi.dll`, `ReShade.ini`, `ReShade.log`, presets e `reshade-shaders`).
- Conclusão: o serrilhado da borda das cartas fica como limitação do jogo. Não proponha de novo ReShade, mods de código ou injeção no processo para isso.

### 13.10 Supersampling via AMD VSR — testado, sem efeito
- Testado: ligar a Super Resolução Virtual no AMD Software e escolher uma resolução acima do monitor (QHD) no próprio jogo. **Não funcionou** neste PC.
- Situação final do serrilhado na borda das cartas: textura, mipmaps, antialiasing do driver, ReShade (SMAA/FXAA) e VSR foram tentados. A única correção restante seria um **mod de código** que ligue o antialiasing do Unity (MSAA) na câmera, o que é invasivo, viola os termos de uso e quebra a cada atualização. **Decisão do usuário: aceitar como limitação do jogo.** Não proponha de novo.

---

## 14. Estado atual da máquina do usuário e o que fazer ao atualizar o jogo

> Registro para retomar o trabalho em outra conversa (a memória do Claude está desativada nesta conta). Máquina: Ryzen 7 5700U + Radeon Vega 8, monitor externo QHD 120 Hz. Jogo em Unity 6000.3.5f2, DirectX 11.

### 14.1 O que está aplicado agora (17/11/2026)
1. **Cartas em alta resolução (2048, BC7):** **34 cartas** no cache em BC7 2048 (config `v1-hibrido-bc7`): as 5 de teste + o piloto de 29. Restam **413 originais** baixadas a processar (+117 ainda não baixadas). Mapa: `mapdata/`.
2. **Antialiasing MSAA 8× + FPS nativo destravado** — duas edições no mesmo `Pokemon TCG Live_Data/globalgamemanagers`, cada uma de 2 bytes, tamanho do arquivo inalterado:
   - `antiAliasing` 0 → **8** nos 2 níveis ("Medium" e "Ultra"): **resolveu o serrilhado da borda das cartas** sem borrar texto (MSAA é AA de geometria). Funcionou.
   - `vSyncCount` 0 → **1** nos 2 níveis: fez o jogo ignorar o limite de 60 FPS do código e rodar **nativo**. A Vega 8 sustenta **~80 FPS** (teto da placa) neste jogo em QHD. Funcionou.
   - SHA do arquivo final instalado: `81241fce…`.
3. **FPS: decisão final do usuário = travado em 60** (com MSAA 8×), arquivo instalado `globalgamemanagers` = `antiAliasing` 8 + `vSyncCount` **0**, SHA `22b683f72596cd5a`. O teto nativo real é ~80 (destravável), mas o usuário preferiu 60 por ser um jogo por turnos. Diagnóstico de por que não passa de ~80: **não é a GPU nem a VRAM** — no Gestor de Tarefas a GPU ficava em 71% (com folga) e a VRAM em ~1,3 GB; o teto vem da **banda de memória compartilhada** da plataforma integrada (Vega 8) + clocks da CPU segurados (visto a 3,12 GHz). Levers para mais FPS, se um dia quiser: tomada + plano de energia "Melhor desempenho" e RAM em **canal duplo**. FreeSync do monitor cobre qualquer FPS abaixo de 120, então 60 ou 80 ficam ambos sem tearing. Lossless Scaling não é necessário.
4. **NÃO aplicados / descartados:** mipmaps nas cartas (sem efeito, seção 13), ReShade (borrava texto, removido, 13.9), VSR (sem efeito, 13.10). AFMF não existe nesta GPU.

### 14.2 Backups no disco do usuário (pasta do jogo e cache)
- Cache: `...\AppData\LocalLow\Unity\pokemon_Pokemon TCG Live\_backup_originais` (cartas originais do jogo) e `_backup_dxt5_hibrido` (versão DXT5 do Pokégear).
- Instalação: `...\The Pokémon Company International\Pokémon Trading Card Game Live\_backup_globalgamemanagers\`. **Instalado agora = 60 FPS, MSAA 8×, vSync 0** (SHA `22b683f7…`). Atalhos para alternar (fechar o jogo antes):
  - `restaurar_original.bat` → fábrica (MSAA 0, vSync 0), SHA `0dc12956…`;
  - `voltar_para_msaa_sem_vsync.bat` → MSAA 8×, vSync 0 = **60 FPS** (estado atual), SHA `22b683f7…`;
  - `ir_para_80fps.bat` → MSAA 8× + vSync 1 = **~80 FPS nativos**, SHA `81241fce…` (arquivo `globalgamemanagers_msaa_80fps`).

### 14.3 Ao ATUALIZAR o jogo — roteiro
Uma atualização pode substituir o `globalgamemanagers` (voltando o MSAA a 0) e pode rebaixar/rebaixar as texturas do cache. O Lossless Scaling e as configs da AMD **não** são afetados.

**Antes de atualizar (opcional, recomendado):** rode `_backup_globalgamemanagers\restaurar_original.bat` para deixar o jogo no estado de fábrica, evitando que o verificador do update encontre um arquivo modificado.

**Depois de atualizar:**
1. **Conferir a versão do Unity.** Se os bundles novos não forem mais `6000.3.5f2`, teste 1 carta e o MSAA antes de qualquer lote (layouts e offsets podem mudar).
2. **Reaplicar o MSAA e o FPS nativo** (dois campos no QualitySettings: `antiAliasing`→8 e `vSyncCount`→1). NÃO reutilizar os offsets desta build (antiAliasing em 220692/220896, vSyncCount em 220704/220908): uma build nova muda a posição. Relocalizar sempre os dois campos pelo nome (o script abaixo já acha pelo nome do nó) e aplicar o patch de 2 bytes em cada, com backup antes:
   ```python
   # com o ambiente do kit (TCGUP_ENV) e o globalgamemanagers novo em <p>
   from tcgup import compat; U=compat.load_unitypy()
   from UnityPy.helpers import TypeTreeHelper as TTH
   # baixar o tpk de tipos uma vez (o kit stuba por padrão):
   #   curl -sSL -o <env>/src/UnityPy/UnityPy/resources/lzma.tpk \
   #     https://media.githubusercontent.com/media/K0lb3/UnityPy/master/UnityPy/resources/lzma.tpk
   env=U.load(p); qo=[o for o in env.objects if o.type.name=="QualitySettings"][0]
   offs=[]; orig=TTH.read_value
   def patched(n,r,c):
       if n.m_Name=="antiAliasing": offs.append(r.Position)
       return orig(n,r,c)
   TTH.read_value=patched; qo.read_typetree(); TTH.read_value=orig
   # patch byte a byte 0->8 (ou 4/2) nos offsets, tamanho inalterado; backup antes
   ```
   Confirmar depois que `antiAliasing` lê [8,8] e que só esses bytes mudaram. Instalar com backup, como em 14.2.
3. **Reaplicar as texturas:** se o jogo rebaixou as cartas para 1024, reprocessar com o kit (seção 5) e reinstalar. O backup do original verdadeiro é preservado.
4. **Lossless Scaling / AMD:** nada a fazer; persistem.

### 14.4 Ajuste de desempenho do MSAA
Se os 120 FPS não se mantiverem (o número base do Lossless Scaling cai abaixo de 60), trocar o valor de `antiAliasing` de 8 para **4** ou **2** (mesma edição de 2 bytes). 8× é o mais pesado; 4× costuma ser o melhor equilíbrio na Vega 8.

---


### 14.5 Arquivo das cartas processadas (para NÃO reprocessar após atualizar o jogo)

Os bundles 2K já prontos são copiados para um **arquivo persistente** no disco do usuário:
`Documents\TCGLive_Upscale\processed\<card_id>\<hash>\__data`. Isso existe além da cópia viva no cache do jogo, que uma atualização pode sobrescrever.

**Depois de uma atualização do jogo** (que reverta cartas para 1024), em vez de reprocessar tudo:
1. `restore_processed.py --archive "Documents\TCGLive_Upscale\processed" --cache <cache>` (ou o equivalente via `device_bash`: copiar de volta cada `__data` salvo cujo `<card_id>/<hash>` ainda exista no cache). Isso faz backup do novo original e põe o 2K salvo por cima. **Instantâneo, sem ESRGAN.**
2. As cartas cujo **hash mudou** (a atualização baixou arte nova) são puladas pelo restore e entram no fluxo normal: `build_map` as marca como `original` e o `run_batch` reprocessa só essas.

Assim, o trabalho pesado (ESRGAN, ~50s/carta) só é refeito nas cartas que o próprio jogo realmente trocou. Tamanho do arquivo: ~5,5 MB por carta (as 442 ≈ 2,4 GB).

Regra de ouro ao atualizar: rode `restaurar_original.bat` (globalgamemanagers) antes de atualizar; depois do update, reaplique MSAA/vSync (14.3) e rode o `restore_processed.py` para as cartas.


## 15. Mapa mestre das cartas (índice para evitar retrabalho e reverter)

`build_map.py` gera um índice de TODAS as pastas de carta do cache. A chave é o **card_id** (ex.: `sv1_ptbr_186`), que é o identificador do próprio jogo: é o nome da pasta no cache, o nome da `Texture2D` dentro do bundle e a referência `_c` no MaterialManifest. Ou seja, **o card_id é o vínculo entre a imagem e o código do jogo** — não é preciso o nome comercial (o banco de cartas do jogo usa um formato binário proprietário; o card_id é mais preciso para um índice técnico).

**Arquivos gerados em `mapdata/`:**
- `card_map.csv` — uma linha por pasta (carta e miniatura) com: card_id, set, lang, number, **state**, has_data, hash, bytes, mtime, **sha256**, has_backup, caminho no cache e no backup.
- `card_map.json` — indexado por card_id (só cartas), com a miniatura associada.
- `MAPA_resumo.md` — contagens por coleção e no total.

**Estado (`state`) de cada carta:**
- `nao_baixada` — pasta existe mas sem `__data` (o jogo só baixa quando a carta é vista). Não dá para processar até ser baixada.
- `original` — baixada e ainda em 1024 (a processar).
- `processada_2k` — já em 2K (detectado por tamanho > 2 MB).

**Para que serve:**
- **Evitar retrabalho:** o `run_batch.py` já é retomável pelo manifest de cada execução; o mapa dá a visão global — quantas faltam, quais coleções, o que já está em 2K. Processe só as `original`.
- **Reverter com segurança:** cada carta tem o `sha256` atual e o `backup_rel` (`_backup_originais/<card_id>/<hash>/__data`). Para conferir/reverter uma carta específica, o mapa diz exatamente qual arquivo e qual hash.
- **Acompanhar cobertura:** rode o mapa de novo depois de baixar mais cartas no jogo (as 117 `nao_baixada`) ou após cada bloco processado, para ver o avanço.

**Como (re)gerar:**
- Com o cache copiado localmente: `python3 build_map.py --cache <cache_dir> --out mapdata`.
- Via agente remoto (cache não copiado): rode `mapdata/gerar_inventario_no_dispositivo.py` pelo `device_bash` passando a pasta do cache e um caminho de saída `.tsv`; depois `build_map.py --inventory <tsv> --out mapdata`.

**Instantâneo em 2026-11-17:** 564 cartas (447 baixadas), **442 originais a processar**, 5 já em 2K (as de teste), 117 ainda não baixadas.
