# Evaluation — ref-esrgan-puro-bc7

- Cards ok: 5 | errors: 0 | skipped: 0
- **Verdict: REVISAR**

## Medians

| metric | median |
|---|---|
| fidelity_psnr | 31.75 |
| color_shift | 1.298 |
| sharpness_gain | 1.14 |
| texture_retention | 0.481 |
| halo_rate | 0.225 |
| esrgan_coverage | 0.204 |
| comp_psnr | 44.6 |
| t_total_s | 36.2 |

## Flags

| rule | cards | problem | suggested action |
|---|---|---|---|
| FIDELITY | 1 | the result downscaled to 1024 does not match the original (invented/altered content) | lower blend.esrgan_weight or switch to realesr-general-wdn-x4v3 |
| COLOR | 4 | the average color changed | check anti_halo.enabled; try another model |
| SHARPNESS | 0 | text/edges gained almost no sharpness | lower blend.grad_low (more area via ESRGAN) or try realesr-animevideov3 |
| TEXTURE | 4 | texture areas lost detail (<min) or gained invented texture (>max) | raise blend.grad_low / lower blend.dilate_px / enable anti_halo |
| HALO | 0 | the model produces many halos before anti-halo (diagnostic; art style mismatch) | keep anti_halo enabled; try realesr-animevideov3 |
| COMPRESSION | 0 | high loss in compression | increase bc7_refine or check the encoder |

## Cartas sinalizadas

- me1_ptbr_186: FIDELITY, COR, TEXTURE
- sm2_ptbr_169: COR, TEXTURE
- sv1_ptbr_186: COR, TEXTURE
- sv6_ptbr_095: TEXTURE
- swsh9_ptbr_186: COR
