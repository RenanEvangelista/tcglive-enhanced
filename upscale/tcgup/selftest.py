"""Autoteste: UnityPy carrega, BC3/BC7 fazem ida e volta, ESRGAN roda num bloco."""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from tcgup import compat, bc3, bc7, esrgan
U = compat.load_unitypy(); print("UnityPy", U.__version__)
rng = np.random.default_rng(0)
img = np.zeros((64, 64, 4), np.uint8); img[..., :3] = np.linspace(0, 255, 64)[None, :, None]; img[..., 3] = 255
yy, xx = np.mgrid[:64, :64]; circ = (yy-32)**2 + (xx-32)**2 < 15**2
img[circ, 0] = 220; img[circ, 1] = 40; img[circ, 2] = 60   # disco vermelho com borda nítida
for name, m in (("BC3", bc3), ("BC7", bc7)):
    d = m.decode(m.encode(img), 64, 64)
    psnr = 10 * np.log10(255**2 / np.mean((d[..., :3].astype(float) - img[..., :3])**2))
    print(f"{name} ida-e-volta PSNR {psnr:.1f} dB"); assert psnr > 30
out = esrgan.Model(compat.env_path()).upscale(img[..., :3].astype(np.float32) / 255)
assert out.shape == (256, 256, 3); print("ESRGAN ok", out.shape)
print("SELFTEST OK")
