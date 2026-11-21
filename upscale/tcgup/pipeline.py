"""Pipeline de uma carta: bundle original (cache) -> bundle com textura 2048 (BC7/DXT5) + métricas."""
import os, re, io, json, time, hashlib, numpy as np, cv2
from PIL import Image
from . import compat, bc3, bc7, esrgan, mipmaps

UnityPy = compat.load_unitypy()
CARD_RE = re.compile(r"^(?P<set>[a-z0-9-]+)_(?P<lang>[a-z]{2,4})_(?P<num>[0-9]+[a-z]?)$")
FORMATS = {"DXT5": (12, bc3), "BC7": (25, bc7)}
_models = {}

class Skip(Exception):
    """Bundle que não é uma carta processável (motivo em str(e))."""

def card_name_from_path(bundle_path):
    # <cache>/<nome_da_carta>/<hash>/__data
    return os.path.basename(os.path.dirname(os.path.dirname(os.path.abspath(bundle_path))))

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()

def get_model(cfg):
    k = cfg["model"]
    if k not in _models: _models[k] = esrgan.Model(compat.env_path(), k)
    return _models[k]

def edge_mask(rgb, b):
    lum = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    g = np.hypot(cv2.Sobel(lum, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(lum, cv2.CV_32F, 0, 1, ksize=3))
    m = np.clip((g - b["grad_low"]) / b["grad_range"], 0, 1)
    if b["dilate_px"] > 1: m = cv2.dilate(m, np.ones((b["dilate_px"], b["dilate_px"]), np.uint8))
    if b["blur_sigma"] > 0: m = cv2.GaussianBlur(m, (0, 0), b["blur_sigma"])
    return m

def upscale_card(fixed, cfg):
    """fixed: PIL RGBA na proporção real (card_width x card_height), orientação visual.
    Retorna (PIL RGBA 2x, dict de métricas de upscale)."""
    b = cfg["blend"]; rgb = np.asarray(fixed.convert("RGB"), np.float32) / 255
    H, W = rgb.shape[:2]; H2, W2 = H * 2, W * 2
    lan = np.asarray(fixed.convert("RGB").resize((W2, H2), Image.LANCZOS), np.float32) / 255
    mask_lo = edge_mask(rgb, b)
    mask = cv2.resize(mask_lo, (W2, H2), interpolation=cv2.INTER_LINEAR)
    t0 = time.time()
    if b["mode"] == "lanczos":
        esr_raw = lan.copy(); out = lan; halo = 0.0
    else:
        x4 = get_model(cfg).upscale(rgb, tile=cfg.get("esrgan_tile", 96))
        esr_raw = cv2.resize(x4, (W2, H2), interpolation=cv2.INTER_AREA)
        k = np.ones((3, 3), np.uint8)
        lo, hi = cv2.erode(lan, k), cv2.dilate(lan, k)
        over = np.maximum(esr_raw - (hi + 8/255), (lo - 8/255) - esr_raw).max(-1) > 0
        edge = mask > 0.5
        halo = float(over[edge].mean()) if edge.any() else 0.0
        esr = esr_raw
        if cfg["anti_halo"]["enabled"]:
            m = cfg["anti_halo"]["margin"] / 255
            esr = np.clip(esr_raw, lo - m, hi + m)
        w = mask[..., None] * b["esrgan_weight"] if b["mode"] == "hybrid" else np.full((H2, W2, 1), b["esrgan_weight"], np.float32)
        out = w * esr + (1 - w) * lan
    out = np.clip(out, 0, 1)
    t_up = time.time() - t0
    # ---- métricas (sem referência de alta resolução) ----
    down = cv2.resize(out, (W, H), interpolation=cv2.INTER_AREA)
    mse = float(np.mean((down - rgb) ** 2)); fid = 10 * np.log10(1 / max(mse, 1e-12))
    cshift = float(np.abs(down.mean((0, 1)) - rgb.mean((0, 1))).max() * 255)
    def grad(a):
        l = cv2.cvtColor(a, cv2.COLOR_RGB2GRAY)
        return np.hypot(cv2.Sobel(l, cv2.CV_32F, 1, 0), cv2.Sobel(l, cv2.CV_32F, 0, 1))
    edge = mask > 0.5; flat = mask < 0.05
    sg = float(grad(out)[edge].mean() / max(grad(lan)[edge].mean(), 1e-9)) if edge.any() else 1.0
    def lapstd(a, sel):
        l = cv2.Laplacian(cv2.cvtColor(a, cv2.COLOR_RGB2GRAY), cv2.CV_32F); return float(l[sel].std())
    tr = lapstd(out, flat) / max(lapstd(lan, flat), 1e-9) if flat.any() else 1.0
    img = Image.fromarray((out * 255 + 0.5).astype(np.uint8)); img.putalpha(fixed.getchannel("A").resize((W2, H2), Image.LANCZOS))
    metrics = dict(fidelity_psnr=round(fid, 2), color_shift=round(cshift, 3), sharpness_gain=round(sg, 4),
                   texture_retention=round(tr, 4), halo_rate=round(halo, 4),
                   esrgan_coverage=round(float(mask.mean()), 4), t_upscale_s=round(t_up, 1))
    return img, metrics

def process_bundle(src, dst, cfg, preview_dir=None):
    """Processa um __data. Levanta Skip para bundles que não são cartas. Retorna dict de registro."""
    name = card_name_from_path(src)
    if not CARD_RE.match(name): raise Skip(f"nome não é de carta inteira: {name}")
    fmt_id, codec = FORMATS[cfg["texture_format"]]
    t0 = time.time(); env = UnityPy.load(src); target = None; cand1024 = []
    for o in env.objects:
        if o.type.name == "Texture2D":
            d = o.read()
            if d.m_Name == name: target = (o, d)
            if d.m_Width == 1024 and d.m_Height == 1024 and d.m_TextureFormat == 12: cand1024.append((o, d))
    # Artes alternativas/especiais nomeiam a textura diferente da pasta (ex.: pasta svalt_ptbr_174,
    # textura sv9_ptbr_052_alt). Se o nome não bate, cai para a ÚNICA textura 1024x1024 DXT5.
    if target is None:
        if len(cand1024) == 1: target = cand1024[0]
        elif len(cand1024) == 0: raise Skip("bundle sem textura 1024x1024 DXT5 (já processada ou formato diferente?)")
        else: raise Skip(f"ambíguo: {len(cand1024)} texturas 1024x1024 DXT5 e nenhuma com o nome da carta")
    o, d = target
    target_name = d.m_Name
    if d.m_Width != 1024 or d.m_Height != 1024 or d.m_TextureFormat != 12:
        raise Skip(f"textura inesperada {d.m_Width}x{d.m_Height} fmt {d.m_TextureFormat} (já processada?)")
    px = bc3.decode(bytes(d.get_image_data()), 1024, 1024)
    tex_in = Image.fromarray(px, "RGBA").transpose(Image.FLIP_TOP_BOTTOM)          # Unity guarda de baixo p/ cima
    fixed = tex_in.resize((cfg["card_width"], cfg["card_height"]), Image.LANCZOS)  # desfaz o esticamento
    up, metrics = upscale_card(fixed, cfg)
    S = cfg["out_size"]
    tex_out = np.asarray(up.resize((S, S), Image.LANCZOS).transpose(Image.FLIP_TOP_BOTTOM))  # re-estica p/ o jogo
    kw = {"refine": cfg.get("bc7_refine", 2)} if codec is bc7 else {}
    mip = cfg.get("mipmaps", {}); n_mips = 1
    if mip.get("enabled"):
        chain = mipmaps.build_chain(tex_out); data, sizes = mipmaps.encode_chain(chain, codec, **kw); n_mips = len(chain)
        dec = mipmaps.decode_level(data, sizes, 0, S, S, codec)
    else:
        data = codec.encode(tex_out, **kw); dec = codec.decode(data, S, S)
    metrics["comp_psnr"] = round(float(10 * np.log10(255**2 / max(np.mean((dec[..., :3].astype(float) - tex_out[..., :3]) ** 2), 1e-9))), 2)
    d.image_data = data; d.m_Width = S; d.m_Height = S; d.m_CompleteImageSize = len(data); d.m_TextureFormat = fmt_id
    if getattr(d, "m_MipCount", None) is not None: d.m_MipCount = n_mips
    if mip.get("enabled"):
        if hasattr(d, "m_IgnoreMipmapLimit") and mip.get("ignore_mipmap_limit", True): d.m_IgnoreMipmapLimit = True
        ts = d.m_TextureSettings
        ts.m_FilterMode = mip.get("filter_mode", 2); ts.m_Aniso = mip.get("aniso", 4); ts.m_MipBias = mip.get("mip_bias", -0.5)
    d.m_StreamData.path = ""; d.m_StreamData.offset = 0; d.m_StreamData.size = 0
    d.save()
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    blob = env.file.save(packer="none")
    with open(dst + ".tmp", "wb") as f: f.write(blob)
    validate(src, dst + ".tmp", target_name, data, S, fmt_id)
    os.replace(dst + ".tmp", dst)
    if preview_dir:
        os.makedirs(preview_dir, exist_ok=True)
        fixed.convert("RGB").save(os.path.join(preview_dir, f"{name}__orig.png"))
        up.convert("RGB").save(os.path.join(preview_dir, f"{name}__{cfg['version']}.png"))
    return dict(card=name, src=src, dst=dst, mip_levels=n_mips, src_sha256=sha256(src), dst_sha256=sha256(dst),
                dst_bytes=os.path.getsize(dst), format=cfg["texture_format"], config=cfg["version"],
                model=cfg["model"], t_total_s=round(time.time() - t0, 1), **metrics)

def validate(src, dst, name, data, S, fmt_id):
    """Garante que só a textura da carta mudou e que os bytes gravados são os esperados."""
    a, b = UnityPy.load(src), UnityPy.load(dst)
    oa = {o.path_id: o for o in a.objects}; ob = {o.path_id: o for o in b.objects}
    if set(oa) != set(ob): raise RuntimeError("path_ids diferentes após reserializar")
    if a.file.version_engine != b.file.version_engine: raise RuntimeError("versão do Unity mudou")
    for pid, x in oa.items():
        y = ob[pid]
        if x.type.name != y.type.name: raise RuntimeError(f"tipo mudou em {pid}")
        if x.type.name == "Texture2D":
            dx, dy = x.read(), y.read()
            if dx.m_Name == name:
                if (dy.m_Width, dy.m_Height, dy.m_TextureFormat) != (S, S, fmt_id): raise RuntimeError("cabeçalho da textura errado")
                if bytes(dy.get_image_data()) != data: raise RuntimeError("bytes da textura diferentes do codificado")
                continue
            if bytes(dx.get_image_data()) != bytes(dy.get_image_data()): raise RuntimeError(f"textura {dx.m_Name} alterada sem querer")
        if x.read_typetree() != y.read_typetree(): raise RuntimeError(f"objeto {x.type.name} {pid} alterado sem querer")
