"""Folhas visuais para revisão humana (exigem execuções com --previews).

IMPORTANTE: os recortes são mostrados em escala 1:1 da imagem 2x (1466x2048). Nunca reduza
os recortes para caber na folha: reduzir 2x leva a imagem de volta à resolução de 1024 e
esconde exatamente o ganho que se quer avaliar. O original é ampliado 2x com interpolação
bilinear, que é como o jogo exibe a textura de 1024 quando a carta é ampliada.
"""
import os, json
from PIL import Image, ImageDraw
# (nome, centro x, centro y) em fração da carta; janela fixa de BOX px na imagem 2x
CROPS = [("arte", 0.50, 0.30), ("texto", 0.30, 0.65), ("rodape", 0.25, 0.925)]
BOX = (440, 260)

def _version(run): return json.load(open(os.path.join(run, "config.json")))["version"]
def _prev(run, card, which): return Image.open(os.path.join(run, "previews", f"{card}__{which}.png")).convert("RGB")

def _crop(img, cx, cy, ref_size):
    if img.size != ref_size: img = img.resize(ref_size, Image.BILINEAR)   # original 1x -> 2x como no jogo
    W, H = ref_size; x0 = int(min(max(cx * W - BOX[0] / 2, 0), W - BOX[0])); y0 = int(min(max(cy * H - BOX[1] / 2, 0), H - BOX[1]))
    return img.crop((x0, y0, x0 + BOX[0], y0 + BOX[1]))                     # 1:1, sem redimensionar

def _grid(cards, columns, out):
    rows = []
    for card in cards:
        imgs = [(lab, f(card)) for lab, f in columns]; ref = max((im.size for _, im in imgs), key=lambda s: s[0])
        row_h = 30 + len(CROPS) * (BOX[1] + 8)
        r = Image.new("RGB", (220 + len(imgs) * (BOX[0] + 10), row_h), "white"); d = ImageDraw.Draw(r)
        r.paste(imgs[-1][1].resize((200, int(200 * ref[1] / ref[0]))), (0, 30)); d.text((4, 8), card, fill="black")
        for j, (lab, im) in enumerate(imgs):
            x = 220 + j * (BOX[0] + 10); y = 30; d.text((x, 8), lab, fill="black")
            for name, cx, cy in CROPS:
                r.paste(_crop(im, cx, cy, ref), (x, y)); d.text((x + 4, y + 4), name, fill="red"); y += BOX[1] + 8
        rows.append(r)
    W = max(r.width for r in rows); out_img = Image.new("RGB", (W, sum(r.height + 20 for r in rows)), "white"); y = 0
    for r in rows: out_img.paste(r, (0, y)); y += r.height + 20
    out_img.save(out)

def compare_sheet(ref_run, cand_run, cards, out):
    rv, cv = _version(ref_run), _version(cand_run)
    _grid(cards, [("original 1024 (bilinear, como no jogo)", lambda c: _prev(ref_run, c, "orig")),
                  (f"ref: {rv}", lambda c: _prev(ref_run, c, rv)),
                  (f"candidata: {cv}", lambda c: _prev(cand_run, c, cv))], out)

def review_sheet(run, cards, out):
    v = _version(run)
    _grid(cards, [("original 1024 (bilinear, como no jogo)", lambda c: _prev(run, c, "orig")), (v, lambda c: _prev(run, c, v))], out)

def contact_sheet(run, out, cols=6, thumb_w=150):
    """Contato geral: grade com original|processada (lado a lado) de TODAS as cartas da execução.
    Permite bater o olho em tudo numa imagem só. Exige execução com --previews."""
    import os, glob, json
    from PIL import Image, ImageDraw
    v=_version(run); pv=os.path.join(run,"previews")
    cards=sorted(os.path.basename(f)[:-10] for f in glob.glob(pv+"/*__orig.png"))
    # cartas sinalizadas (para marcar em vermelho)
    flags={}
    ev=os.path.join(run,"avaliacao.json")
    if os.path.exists(ev): flags=json.load(open(ev)).get("flags",{})
    cw=thumb_w*2+14; ch=int(thumb_w*1.4)+34
    rows=(len(cards)+cols-1)//cols
    img=Image.new("RGB",(cols*cw+10, rows*ch+40),"white"); d=ImageDraw.Draw(img)
    d.text((8,8),f"Contato geral — {v} — {len(cards)} cartas (esq=original 1024 · dir=processada 2K) · vermelho=revisar",fill="black")
    for i,c in enumerate(cards):
        r,cc=divmod(i,cols); x=5+cc*cw; y=30+r*ch
        for j,suf in enumerate(("orig",v)):
            im=Image.open(os.path.join(pv,f"{c}__{suf}.png")).convert("RGB")
            im=im.resize((thumb_w,int(thumb_w*im.size[1]/im.size[0])),Image.LANCZOS)
            img.paste(im,(x+j*(thumb_w+10),y+20))
        col=(200,0,0) if c in flags else "black"
        d.text((x,y+6),c+(" ⚠" if c in flags else ""),fill=col)
    img.save(out); return len(cards)
