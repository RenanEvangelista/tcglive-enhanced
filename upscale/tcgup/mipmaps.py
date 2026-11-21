"""Geração de cadeia de mipmaps para texturas BC (DXT5/BC7), no layout do Unity.

Layout: nível 0 (maior) seguido dos menores, concatenados; cada nível tem
max(1,ceil(w/4)) * max(1,ceil(h/4)) blocos de 16 bytes. Níveis menores que 4x4
são codificados num bloco 4x4 (replicando a borda).
Redução em espaço LINEAR (a textura é sRGB, m_ColorSpace=1), com média de área a
partir do nível 0 — evita escurecer texto claro sobre fundo escuro.
"""
import numpy as np, cv2

def levels_count(w, h):
    n = 1
    while w > 1 or h > 1:
        w, h = max(1, w // 2), max(1, h // 2); n += 1
    return n

def _to_linear(u8):
    x = u8.astype(np.float32) / 255
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)

def _to_srgb(lin):
    x = np.clip(lin, 0, 1)
    return (np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1 / 2.4) - 0.055) * 255 + 0.5).astype(np.uint8)

def build_chain(rgba):
    """rgba: uint8 HxWx4 (nível 0, orientação de textura). Retorna lista de níveis uint8."""
    h, w = rgba.shape[:2]; lin = _to_linear(rgba[..., :3]); a = rgba[..., 3].astype(np.float32)
    out = [rgba]; lw, lh = w, h
    for _ in range(levels_count(w, h) - 1):
        lw, lh = max(1, lw // 2), max(1, lh // 2)
        c = cv2.resize(lin, (lw, lh), interpolation=cv2.INTER_AREA)
        al = cv2.resize(a, (lw, lh), interpolation=cv2.INTER_AREA)
        if c.ndim == 2: c = c[None, None, :] if c.size == 3 else c.reshape(lh, lw, 3)
        lvl = np.dstack([_to_srgb(c.reshape(lh, lw, 3)), np.clip(al.reshape(lh, lw) + 0.5, 0, 255).astype(np.uint8)])
        out.append(lvl)
    return out

def _pad4(img):
    h, w = img.shape[:2]; H, W = max(4, (h + 3) // 4 * 4), max(4, (w + 3) // 4 * 4)
    return np.pad(img, ((0, H - h), (0, W - w), (0, 0)), mode="edge") if (H, W) != (h, w) else img

def encode_chain(levels, codec, **kw):
    blobs = [codec.encode(_pad4(l), **kw) for l in levels]
    return b"".join(blobs), [len(b) for b in blobs]

def decode_level(data, sizes, idx, w0, h0, codec):
    off = sum(sizes[:idx]); w, h = max(1, w0 >> idx), max(1, h0 >> idx)
    W, H = max(4, (w + 3) // 4 * 4), max(4, (h + 3) // 4 * 4)
    return codec.decode(data[off:off + sizes[idx]], W, H)[:h, :w]
