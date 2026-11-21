"""Real-ESRGAN (arquitetura SRVGGNetCompact) em NumPy puro — sem PyTorch.

Funciona com os modelos compactos oficiais (todos x4):
  realesr-general-x4v3      (padrão; fotos/ilustração geral, 32 camadas)
  realesr-general-wdn-x4v3  (mesma rede, treino com redução de ruído)
  realesr-animevideov3      (ilustração/anime, 16 camadas, ~2x mais rápido)
Modelos RRDB (RealESRGAN_x4plus etc.) NÃO são suportados aqui: são ~20x mais pesados em CPU.
"""
import os, time, numpy as np
from numpy.lib.stride_tricks import sliding_window_view as swv
from . import pth_load

MODELS = {
    "realesr-general-x4v3":     "8dc7edb9ac80ccdc30c3a5dca6616509367f05fbc184ad95b731f05bece96292",
    "realesr-general-wdn-x4v3": "1641f8c4464b9f097c9fdda5589273713f67cf59f3d909e0bd688f0cee269dca",
    "realesr-animevideov3":     "b8a8376811077954d82ca3fcf476f1ac3da3e8a68a4f4d71363008000a18b75d",
}
URL = "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/{}.pth"

class Model:
    def __init__(self, env, name="realesr-general-x4v3"):
        path = os.path.join(env, "models", name + ".pth")
        sd = pth_load.load(path); P = sd.get("params", sd.get("params_ema", sd))
        self.name = name; self.layers = []; i = 0
        while f"body.{i}.weight" in P:
            w = P[f"body.{i}.weight"]
            if w.ndim == 4:
                self.layers.append(("conv", w.transpose(2, 3, 1, 0).reshape(-1, w.shape[0]).astype(np.float32),
                                    P[f"body.{i}.bias"].astype(np.float32)))
            else:
                self.layers.append(("prelu", w.astype(np.float32)))
            i += 1
        self.scale = 4

    @staticmethod
    def _conv(x, W, b):
        xp = np.pad(x, ((1, 1), (1, 1), (0, 0)))
        win = swv(xp, (3, 3), axis=(0, 1)).transpose(0, 1, 3, 4, 2)
        H, Wd = x.shape[:2]
        return (win.reshape(H * Wd, -1) @ W + b).reshape(H, Wd, -1)

    def _tile(self, x):
        h = x
        for t in self.layers:
            h = self._conv(h, t[1], t[2]) if t[0] == "conv" else np.where(h >= 0, h, h * t[1])
        H, Wd, _ = h.shape; r = self.scale
        h = h.reshape(H, Wd, 3, r, r).transpose(0, 3, 1, 4, 2).reshape(H * r, Wd * r, 3)  # pixel shuffle
        return h + np.repeat(np.repeat(x, r, 0), r, 1)

    def upscale(self, img, tile=96, pad=10, log=None):
        """img: float32 HxWx3 em [0,1] -> float32 (4H)x(4W)x3."""
        H, Wd, _ = img.shape; r = self.scale; out = np.zeros((H * r, Wd * r, 3), np.float32)
        for y in range(0, H, tile):
            for x in range(0, Wd, tile):
                y0, x0 = max(y - pad, 0), max(x - pad, 0); y1, x1 = min(y + tile + pad, H), min(x + tile + pad, Wd)
                o = self._tile(img[y0:y1, x0:x1]); ty, tx = min(y + tile, H), min(x + tile, Wd)
                out[y*r:ty*r, x*r:tx*r] = o[(y-y0)*r:(ty-y0)*r, (x-x0)*r:(tx-x0)*r]
        return np.clip(out, 0, 1)
