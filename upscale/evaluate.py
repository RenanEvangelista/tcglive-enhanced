#!/usr/bin/env python3
"""Avalia uma execução: aplica limiares, sinaliza cartas e sugere ações. Gera RUN_DIR/avaliacao.md e .json.

Uso: python3 evaluate.py RUN_DIR [--thresholds configs/thresholds.json]
"""
import os, sys, json, argparse, statistics as st
ap = argparse.ArgumentParser(); ap.add_argument("run"); ap.add_argument("--thresholds", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "configs", "thresholds.json"))
a = ap.parse_args(); T = json.load(open(a.thresholds))
rows = {}
for l in open(os.path.join(a.run, "manifest.jsonl")):
    r = json.loads(l); rows[r["card"]] = r
ok = [r for r in rows.values() if r["status"] == "ok"]
errs = [r for r in rows.values() if r["status"] == "erro"]
cfg = json.load(open(os.path.join(a.run, "config.json")))

RULES = [  # (código, teste, problema, ação sugerida)
 ("FIDELIDADE", lambda r: r["fidelity_psnr"] < T["fidelity_psnr_min"],
  "o resultado reduzido a 1024 não bate com o original (conteúdo inventado/alterado)",
  "reduzir blend.esrgan_weight ou trocar para realesr-general-wdn-x4v3"),
 ("COR", lambda r: r["color_shift"] > T["color_shift_max"],
  "a cor média mudou", "conferir anti_halo.enabled; testar outro modelo"),
 ("NITIDEZ", lambda r: r["esrgan_coverage"] >= T["sharpness_min_coverage"] and r["sharpness_gain"] < T["sharpness_gain_min"],
  "texto/bordas quase não ganharam nitidez", "baixar blend.grad_low (mais área com ESRGAN); o modelo mais nítido testado é realesr-general-x4v3"),
 ("TEXTURA", lambda r: not (T["texture_retention_min"] <= r["texture_retention"] <= T["texture_retention_max"]),
  "áreas de textura perderam detalhe (<min) ou ganharam textura inventada (>max)", "subir blend.grad_low / reduzir blend.dilate_px / ligar anti_halo"),
 ("HALO", lambda r: r["halo_rate"] > T["halo_rate_max"],
  "o modelo gera muitos halos antes do anti-halo (diagnóstico; estilo de arte não combina)", "manter anti_halo ligado; testar realesr-animevideov3"),
 ("COMPRESSAO", lambda r: r["comp_psnr"] < T["comp_psnr_min"][r["format"]],
  "perda alta na compressão", "aumentar bc7_refine ou verificar o codificador"),
]
flags = {}
for r in ok:
    f = [code for code, test, *_ in RULES if test(r)]
    if f: flags[r["card"]] = f
def med(k): return round(st.median(r[k] for r in ok), 3) if ok else None
summary = {k: med(k) for k in ["fidelity_psnr","color_shift","sharpness_gain","texture_retention","halo_rate","esrgan_coverage","comp_psnr","t_total_s"]}
counts = {code: sum(code in v for v in flags.values()) for code, *_ in RULES}
verdict = "BLOQUEADO" if errs else ("REVISAR" if flags else "OK")
json.dump(dict(config=cfg["version"], cards_ok=len(ok), errors=len(errs), verdict=verdict, medians=summary, flag_counts=counts, flags=flags),
          open(os.path.join(a.run, "avaliacao.json"), "w"), indent=2, ensure_ascii=False)
L = [f"# Avaliação — {cfg['version']}", "", f"- Cartas ok: {len(ok)} | erros: {len(errs)} | pulados: {sum(r['status']=='skip' for r in rows.values())}",
     f"- **Veredito: {verdict}**", "", "## Medianas", "", "| métrica | mediana |", "|---|---|"]
L += [f"| {k} | {v} |" for k, v in summary.items()]
L += ["", "## Sinalizações", "", "| regra | cartas | problema | ação sugerida |", "|---|---|---|---|"]
L += [f"| {c} | {counts[c]} | {p} | {s} |" for c, _, p, s in RULES]
if flags:
    L += ["", "## Cartas sinalizadas", ""] + [f"- {k}: {', '.join(v)}" for k, v in sorted(flags.items())]
if errs:
    L += ["", "## Erros", ""] + [f"- {r['card']}: {r['reason']}" for r in errs]
open(os.path.join(a.run, "avaliacao.md"), "w").write("\n".join(L) + "\n")
print("\n".join(L))
