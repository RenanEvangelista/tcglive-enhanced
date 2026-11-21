# Modelo Real-ESRGAN

O pipeline usa o modelo **realesr-general-x4v3** (projeto Real-ESRGAN,
licença BSD-3-Clause). Ele não é versionado aqui (binário ~17 MB); baixe:

```bash
# dentro de models/
curl -L -o realesr-general-x4v3.pth \
  https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-general-x4v3.pth
```

Opcional (anime): `realesr-animevideov3.pth` do mesmo projeto.

Aponte o caminho do modelo pelo ambiente/config do pipeline (ver
`upscale/setup_env.sh` e `upscale/tcgup/esrgan.py`).
