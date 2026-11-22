# Evaluation — v1-hibrido-bc7

- Cards ok: 5 | errors: 0 | skipped: 0
- **Verdict: OK**

## Medians

| metric | median |
|---|---|
| fidelity_psnr | 34.64 |
| color_shift | 0.428 |
| sharpness_gain | 1.069 |
| texture_retention | 0.995 |
| halo_rate | 0.225 |
| esrgan_coverage | 0.204 |
| comp_psnr | 46.15 |
| t_total_s | 35.7 |

## Flags

| rule | cards | problem | suggested action |
|---|---|---|---|
| FIDELITY | 0 | the result downscaled to 1024 does not match the original (invented/altered content) | lower blend.esrgan_weight or switch to realesr-general-wdn-x4v3 |
| COLOR | 0 | the average color changed | check anti_halo.enabled; try another model |
| SHARPNESS | 0 | text/edges gained almost no sharpness | lower blend.grad_low (more area via ESRGAN) or try realesr-animevideov3 |
| TEXTURE | 0 | texture areas lost detail (<min) or gained invented texture (>max) | raise blend.grad_low / lower blend.dilate_px / enable anti_halo |
| HALO | 0 | the model produces many halos before anti-halo (diagnostic; art style mismatch) | keep anti_halo enabled; try realesr-animevideov3 |
| COMPRESSION | 0 | high loss in compression | increase bc7_refine or check the encoder |
