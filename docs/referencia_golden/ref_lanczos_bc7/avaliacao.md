# Avaliação — ref-lanczos-bc7

- Cartas ok: 5 | erros: 0 | pulados: 0
- **Veredito: REVISAR**

## Medianas

| métrica | mediana |
|---|---|
| fidelity_psnr | 40.69 |
| color_shift | 0.075 |
| sharpness_gain | 1.0 |
| texture_retention | 1.0 |
| halo_rate | 0.0 |
| esrgan_coverage | 0.204 |
| comp_psnr | 47.76 |
| t_total_s | 7.7 |

## Sinalizações

| regra | cartas | problema | ação sugerida |
|---|---|---|---|
| FIDELIDADE | 0 | o resultado reduzido a 1024 não bate com o original (conteúdo inventado/alterado) | reduzir blend.esrgan_weight ou trocar para realesr-general-wdn-x4v3 |
| COR | 0 | a cor média mudou | conferir anti_halo.enabled; testar outro modelo |
| NITIDEZ | 4 | texto/bordas quase não ganharam nitidez | baixar blend.grad_low (mais área com ESRGAN) ou testar realesr-animevideov3 |
| TEXTURA | 0 | áreas de textura perderam detalhe (<min) ou ganharam textura inventada (>max) | subir blend.grad_low / reduzir blend.dilate_px / ligar anti_halo |
| HALO | 0 | o modelo gera muitos halos antes do anti-halo (diagnóstico; estilo de arte não combina) | manter anti_halo ligado; testar realesr-animevideov3 |
| COMPRESSAO | 0 | perda alta na compressão | aumentar bc7_refine ou verificar o codificador |

## Cartas sinalizadas

- me1_ptbr_186: NITIDEZ
- sv1_ptbr_186: NITIDEZ
- sv6_ptbr_095: NITIDEZ
- swsh9_ptbr_186: NITIDEZ
