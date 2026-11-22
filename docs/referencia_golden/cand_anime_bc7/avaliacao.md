# Evaluation — cand-anime-bc7

- Cards ok: 5 | errors: 0 | skipped: 0
- **Verdict: REVISAR**

## Medians

| metric | median |
|---|---|
| fidelity_psnr | 35.6 |
| color_shift | 0.923 |
| sharpness_gain | 1.002 |
| texture_retention | 0.995 |
| halo_rate | 0.165 |
| esrgan_coverage | 0.204 |
| comp_psnr | 45.81 |
| t_total_s | 22.5 |

## Flags

| rule | cards | problem | suggested action |
|---|---|---|---|
| FIDELITY | 0 | the result downscaled to 1024 does not match the original (invented/altered content) | lower blend.esrgan_weight or switch to realesr-general-wdn-x4v3 |
| COLOR | 3 | the average color changed | check anti_halo.enabled; try another model |
| SHARPNESS | 4 | text/edges gained almost no sharpness | lower blend.grad_low (more area via ESRGAN) or try realesr-animevideov3 |
| TEXTURE | 0 | texture areas lost detail (<min) or gained invented texture (>max) | raise blend.grad_low / lower blend.dilate_px / enable anti_halo |
| HALO | 0 | the model produces many halos before anti-halo (diagnostic; art style mismatch) | keep anti_halo enabled; try realesr-animevideov3 |
| COMPRESSION | 0 | high loss in compression | increase bc7_refine or check the encoder |

## Cartas sinalizadas

- me1_ptbr_186: COR, SHARPNESS
- sv1_ptbr_186: COR, SHARPNESS
- sv6_ptbr_095: COR, SHARPNESS
- swsh9_ptbr_186: SHARPNESS
