"""Pipeline de assets extras (tapete, sleeve, moeda, logo de coleção).
Reaproveita esrgan/bc7/bc3/compat das cartas. Sem desfazer esticamento, sem mipmaps.
Cada perfil define escala, tamanho de saída, tratamento de alfa e (logo) correção do Sprite."""
import os, time, hashlib, json, numpy as np, cv2
from PIL import Image
from . import compat, bc3, bc7, esrgan, pipeline

UnityPy = compat.load_unitypy()
FORMATS = {"DXT5": (12, bc3), "BC7": (25, bc7)}


def folder_name(bundle_path):
    return os.path.basename(os.path.dirname(os.path.dirname(os.path.abspath(bundle_path))))


def _inpaint_alpha0(rgb_u8, alpha_u8):
    """Preenche o RGB onde alfa==0 com a cor das bordas vizinhas (evita halo colorido no recorte)."""
    mask = (alpha_u8 == 0).astype(np.uint8)
    if mask.sum() == 0 or mask.sum() == mask.size:
        return rgb_u8
    return cv2.inpaint(rgb_u8, mask, 3, cv2.INPAINT_TELEA)


def _upscale_rgb(rgb, out_w, out_h, cfg):
    """rgb: float32 [0,1] HxWx3 na orientação visual. Retorna (out float32 [0,1] out_h x out_w, metrics parciais)."""
    b = cfg["blend"]
    H, W = rgb.shape[:2]
    lan = cv2.resize(rgb, (out_w, out_h), interpolation=cv2.INTER_LANCZOS4)
    mask_lo = pipeline.edge_mask(rgb, b)
    mask = cv2.resize(mask_lo, (out_w, out_h), interpolation=cv2.INTER_LINEAR)
    t0 = time.time()
    if b["mode"] == "lanczos":
        out = lan; halo = 0.0
    else:
        x4 = pipeline.get_model(cfg).upscale(rgb, tile=cfg.get("esrgan_tile", 96))
        esr_raw = cv2.resize(x4, (out_w, out_h), interpolation=cv2.INTER_AREA)
        k = np.ones((3, 3), np.uint8)
        lo, hi = cv2.erode(lan, k), cv2.dilate(lan, k)
        over = np.maximum(esr_raw - (hi + 8 / 255), (lo - 8 / 255) - esr_raw).max(-1) > 0
        edge = mask > 0.5
        halo = float(over[edge].mean()) if edge.any() else 0.0
        esr = esr_raw
        if cfg["anti_halo"]["enabled"]:
            m = cfg["anti_halo"]["margin"] / 255
            esr = np.clip(esr_raw, lo - m, hi + m)
        w = mask[..., None] * b["esrgan_weight"] if b["mode"] == "hybrid" else np.full((out_h, out_w, 1), b["esrgan_weight"], np.float32)
        out = w * esr + (1 - w) * lan
    out = np.clip(out, 0, 1)
    t_up = time.time() - t0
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
    metrics = dict(fidelity_psnr=round(fid, 2), color_shift=round(cshift, 3), sharpness_gain=round(sg, 4),
                   texture_retention=round(tr, 4), halo_rate=round(halo, 4),
                   esrgan_coverage=round(float(mask.mean()), 4), t_upscale_s=round(t_up, 1))
    return out, metrics


def _find_target(env, folder, p):
    """Acha a Texture2D alvo pelo NOME (== nome da pasta, ignora caixa); cai para a única DXT5 se não achar.
    Exige DXT5 (fmt 12) — assets já em BC7 ou de outro formato são pulados."""
    want = folder.lower()
    byname = None; dxt = []
    for o in env.objects:
        if o.type.name == "Texture2D":
            d = o.read()
            if d.m_Name.lower() == want:
                byname = (o, d)
            if int(d.m_TextureFormat) == 12:
                dxt.append((o, d))
    tgt = byname if byname is not None else (dxt[0] if len(dxt) == 1 else None)
    if tgt is None:
        if not dxt:
            raise pipeline.Skip(f"sem textura DXT5 (já processada ou formato diferente?)")
        raise pipeline.Skip(f"ambíguo: {len(dxt)} texturas DXT5 e nenhuma com o nome da pasta")
    o, d = tgt
    if int(d.m_TextureFormat) != 12:
        raise pipeline.Skip(f"textura '{d.m_Name}' {d.m_Width}x{d.m_Height} fmt {int(d.m_TextureFormat)} não é DXT5")
    return o, d


def process_asset(src, dst, cfg, profile_name, preview_dir=None):
    name = folder_name(src)
    p = cfg["profiles"][profile_name]
    fmt_id, codec = FORMATS[p.get("format", "BC7")]
    t0 = time.time(); env = UnityPy.load(src)
    o, d = _find_target(env, name, p)
    target_name = d.m_Name
    iw, ih = int(d.m_Width), int(d.m_Height)
    scale = p["scale"]
    ow, oh = iw * scale, ih * scale
    if p.get("max_dim") and max(ow, oh) > p["max_dim"]:
        raise pipeline.Skip(f"saída {ow}x{oh} excede max_dim {p['max_dim']}")
    px = bc3.decode(bytes(d.get_image_data()), iw, ih)
    img_in = Image.fromarray(px, "RGBA").transpose(Image.FLIP_TOP_BOTTOM)  # Unity guarda de baixo p/ cima
    arr = np.asarray(img_in)
    rgb_u8, alpha_u8 = arr[..., :3].copy(), arr[..., 3].copy()
    if p.get("inpaint_alpha0"):
        rgb_u8 = _inpaint_alpha0(rgb_u8, alpha_u8)
    rgb = rgb_u8.astype(np.float32) / 255
    out, metrics = _upscale_rgb(rgb, ow, oh, cfg)
    # alfa sempre por Lanczos, sem limiar (preserva máscara de brilho da moeda)
    alpha_out = np.asarray(Image.fromarray(alpha_u8).resize((ow, oh), Image.LANCZOS))
    rgba = np.dstack([(out * 255 + 0.5).astype(np.uint8), alpha_out])
    tex_out = np.asarray(Image.fromarray(rgba, "RGBA").transpose(Image.FLIP_TOP_BOTTOM))
    kw = {"refine": cfg.get("bc7_refine", 2)} if codec is bc7 else {}
    data = codec.encode(tex_out, **kw); dec = codec.decode(data, ow, oh)
    metrics["comp_psnr"] = round(float(10 * np.log10(255 ** 2 / max(np.mean((dec[..., :3].astype(float) - tex_out[..., :3]) ** 2), 1e-9))), 2)
    d.image_data = data; d.m_Width = ow; d.m_Height = oh; d.m_CompleteImageSize = len(data); d.m_TextureFormat = fmt_id
    if getattr(d, "m_MipCount", None) is not None: d.m_MipCount = 1
    d.m_StreamData.path = ""; d.m_StreamData.offset = 0; d.m_StreamData.size = 0
    d.save()
    sprite_changed = None
    if p.get("fix_sprite"):
        sx = sy = scale  # mesmo fator nas duas dimensões
        for so in env.objects:
            if so.type.name == "Sprite":
                tt = so.read_typetree()
                tt["m_Rect"]["width"] *= sx; tt["m_Rect"]["height"] *= sy
                tt["m_Rect"]["x"] *= sx; tt["m_Rect"]["y"] *= sy
                tt["m_PixelsToUnits"] *= sx  # dobra p/ o logo manter o tamanho na tela
                rd = tt.get("m_RD", {})
                if "textureRect" in rd:
                    rd["textureRect"]["width"] *= sx; rd["textureRect"]["height"] *= sy
                    rd["textureRect"]["x"] *= sx; rd["textureRect"]["y"] *= sy
                if "textureRectOffset" in rd:
                    rd["textureRectOffset"]["x"] *= sx; rd["textureRectOffset"]["y"] *= sy
                so.save_typetree(tt)
                sprite_changed = so.path_id
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    blob = env.file.save(packer="none")
    with open(dst + ".tmp", "wb") as f: f.write(blob)
    validate_asset(src, dst + ".tmp", target_name, data, ow, oh, fmt_id, sprite_changed)
    os.replace(dst + ".tmp", dst)
    if preview_dir:
        os.makedirs(preview_dir, exist_ok=True)
        Image.fromarray(np.dstack([rgb_u8, alpha_u8]), "RGBA").convert("RGB").save(os.path.join(preview_dir, f"{name}__orig.png"))
        Image.fromarray(rgba, "RGBA").convert("RGB").save(os.path.join(preview_dir, f"{name}__{cfg['version']}.png"))
    return dict(asset=name, profile=profile_name, src=src, dst=dst, src_sha256=pipeline.sha256(src),
                dst_sha256=pipeline.sha256(dst), dst_bytes=os.path.getsize(dst), out=f"{ow}x{oh}",
                format=p.get("format", "BC7"), config=cfg["version"], model=cfg["model"],
                sprite_fixed=bool(sprite_changed), t_total_s=round(time.time() - t0, 1), **metrics)


def validate_asset(src, dst, name, data, ow, oh, fmt_id, sprite_pid):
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
                if (dy.m_Width, dy.m_Height, int(dy.m_TextureFormat)) != (ow, oh, fmt_id): raise RuntimeError("cabeçalho errado")
                if bytes(dy.get_image_data()) != data: raise RuntimeError("bytes da textura diferentes")
                continue
            if bytes(dx.get_image_data()) != bytes(dy.get_image_data()): raise RuntimeError(f"textura {dx.m_Name} alterada sem querer")
            continue
        if pid == sprite_pid:   # o Sprite do logo pode mudar (rect/pixelsToUnits)
            continue
        if x.read_typetree() != y.read_typetree(): raise RuntimeError(f"objeto {x.type.name} {pid} alterado sem querer")
