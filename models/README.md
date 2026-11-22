# Real-ESRGAN model

The pipeline uses the **realesr-general-x4v3** model (Real-ESRGAN project,
BSD-3-Clause license). It is not versioned here (binary, ~17 MB); download it:

```bash
# inside models/
curl -L -o realesr-general-x4v3.pth \
  https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-general-x4v3.pth
```

Optional (anime): `realesr-animevideov3.pth` from the same project.

Point the pipeline at the model path via the environment/config (see
`upscale/setup_env.sh` and `upscale/tcgup/esrgan.py`).
