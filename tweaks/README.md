# tweaks — ajustes no globalgamemanagers

Ajustes de qualidade/desempenho que vivem no `QualitySettings` do jogo, dentro
de `...\Pokemon TCG Live_Data\globalgamemanagers`.

## patch_quality.py

Liga/ajusta **MSAA (anti-aliasing)** e **vSync** com patch cirúrgico de bytes.

```bash
# ver valores atuais e os offsets detectados (nao altera nada)
python patch_quality.py --file "<globalgamemanagers>" --show

# MSAA 8x nos dois niveis de qualidade, vSync desligado
python patch_quality.py --file "<globalgamemanagers>" --aa 8 --vsync 0

# so vSync no nivel Ultra
python patch_quality.py --file "<globalgamemanagers>" --vsync 1 --level ultra

# reverter (usa o .bak criado no primeiro patch)
python patch_quality.py --file "<globalgamemanagers>" --restore
```

- `--aa` aceita `0, 2, 4, 8` (MSAA). `--vsync` aceita `0` ou `1`.
- Faz backup `.bak` automático na primeira vez.
- Antes de gravar, confere que **só** os bytes previstos mudariam; se algo mais
  mudasse, aborta sem escrever.

### Por que patch cirúrgico (e não reescrever o arquivo)

Reserializar o `globalgamemanagers` inteiro com UnityPy **muda o tamanho** do
arquivo e pode corromper outros objetos (o `PlayerSettings` desta build, por
exemplo, tem uma peculiaridade de typetree). Então aqui a gente só sobrescreve
os 4 bytes do inteiro de cada campo, no lugar — nada mais é tocado.

### Offsets não são cravados (importante)

Os offsets dos campos mudam **a cada build do jogo**. O script **descobre
sozinho** onde `vSyncCount` e `antiAliasing` ficam, para qualquer build, assim:
muda o campo para um valor-sentinela, pede ao UnityPy para re-serializar só o
objeto `QualitySettings`, e compara os bytes para achar o offset exato. Depois
aplica o patch nesse offset. Ou seja: sobrevive a atualizações do jogo.

## O que cada ajuste faz

- **antiAliasing (MSAA):** suaviza as serrilhadas das bordas. `8` = 8x.
  Numa iGPU (ex.: Radeon Vega) o custo é baixo porque a cena é leve.
- **vSyncCount:** `0` destrava o limite de ~60fps (vai ao nativo da sua tela,
  bom com FreeSync/G-Sync); `1` liga o vSync. É o ajuste de "sentir o jogo mais
  fluido" se o monitor for de alta taxa de atualização.

## Notas de investigação (para referência)

Coisas que apuramos olhando o `globalgamemanagers` desta build e que ajudam a
decidir o que dá ou não para mexer:

- **Resolução** NÃO está aqui — fica no registro do Windows (PlayerPrefs):
  `HKEY_CURRENT_USER\Software\The Pokémon Company International\Pokémon Trading Card Game Live`,
  chaves `Screenmanager Resolution Width/Height_h<hash>`.
- **Color space:** a build renderiza em **Linear** (`m_ActiveColorSpace = 1`) —
  base correta para cor.
- **HDR de saída:** `useHDRDisplay = False` **e** `allowHDRDisplaySupport = False`,
  com `m_ColorGamuts = [0]` (só sRGB). Ou seja, o suporte a HDR **não foi
  compilado** nesta build; ligar o flag por patch não adiciona os shaders que
  faltam — HDR real exigiria um rebuild do jogo. (Ver histórico no GUIA.)
- Os campos `QualitySettings` desta build: 2 níveis (`Medium`, `Ultra`).

> Como sempre: faça backup, teste, e use `--restore` se não gostar.
