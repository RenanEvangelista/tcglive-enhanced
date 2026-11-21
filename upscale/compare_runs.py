#!/usr/bin/env python3
"""Compara uma execução candidata com a de referência nas MESMAS cartas (golden set).

Uso: python3 compare_runs.py RUN_REFERENCIA RUN_CANDIDATA [--thresholds ...] [--sheet saida.png]
Veredito: ACEITAR (nenhuma métrica piora além da tolerância), REJEITAR, ou REVISAR (melhora num lado, piora noutro).
A decisão final sobre ACEITAR exige olhar a folha visual (--sheet).
"""
import os, sys, json, argparse, statistics as st
ap = argparse.ArgumentParser(); ap.add_argument("ref"); ap.add_argument("cand")
ap.add_argument("--thresholds", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "configs", "thresholds.json"))
ap.add_argument("--sheet")
a = ap.parse_args(); T = json.load(open(a.thresholds))["regression_tolerance"]
def load(run):
    d = {}
    for l in open(os.path.join(run, "manifest.jsonl")):
        r = json.loads(l)
        if r["status"] == "ok": d[r["card"]] = r
    return d, json.load(open(os.path.join(run, "config.json")))
R, rc = load(a.ref); C, cc = load(a.cand); cards = sorted(set(R) & set(C))
if not cards: sys.exit("Sem cartas em comum entre as execuções.")
HIGHER = {"fidelity_psnr": True, "color_shift": False, "sharpness_gain": True, "texture_retention": True, "comp_psnr": True}
res = {}; worse = []; better = []
for k, up in HIGHER.items():
    if k == "texture_retention":   # ideal é 1.0: compara a distância até 1
        d = st.median(abs(R[c][k] - 1) - abs(C[c][k] - 1) for c in cards); up = True
    else:
        d = st.median(C[c][k] - R[c][k] for c in cards)
    signed = d if up else -d            # positivo = melhorou
    tol = T[k] if up else -T[k]         # tolerância negativa permitida
    status = "piorou" if signed < tol else ("melhorou" if signed > abs(tol) else "igual")
    res[k] = dict(delta_mediana=round(d, 4), status=status)
    (worse if status == "piorou" else better if status == "melhorou" else []).append(k)
# Regra: nada piorou e algo melhorou -> ACEITAR; pioras > melhoras -> REJEITAR; empate com piora -> REVISAR
if not worse: verdict = "ACEITAR" if better else "SEM GANHO"
elif len(worse) > len(better): verdict = "REJEITAR"
else: verdict = "REVISAR"
print(f"Referência: {rc['version']}  →  Candidata: {cc['version']}  ({len(cards)} cartas)")
for k, v in res.items(): print(f"  {k:18} Δmediana {v['delta_mediana']:+.4f}  {v['status']}")
print(f"VEREDITO: {verdict}  (confirme olhando a folha visual)")
out = dict(ref=rc["version"], cand=cc["version"], cards=cards, metrics=res, verdict=verdict)
json.dump(out, open(os.path.join(a.cand, f"comparacao_vs_{rc['version']}.json"), "w"), indent=2, ensure_ascii=False)
if a.sheet:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from tcgup import sheets
    sheets.compare_sheet(a.ref, a.cand, cards, a.sheet); print("folha:", a.sheet)
