#!/usr/bin/env python3
"""Folha visual das cartas sinalizadas (ou de uma amostra) de uma execução.
Uso: python3 review_sheet.py RUN_DIR [--cards a,b,c] [--sample N] [--out arquivo.png]
Sem --cards, usa as cartas sinalizadas em avaliacao.json; se não houver, sorteia --sample (padrão 6)."""
import os, sys, json, argparse, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tcgup import sheets
ap = argparse.ArgumentParser(); ap.add_argument("run"); ap.add_argument("--cards"); ap.add_argument("--sample", type=int, default=6); ap.add_argument("--out")
a = ap.parse_args()
have = sorted(f.split("__")[0] for f in os.listdir(os.path.join(a.run, "previews")) if f.endswith("__orig.png"))
if a.cards: cards = a.cards.split(",")
else:
    ev = os.path.join(a.run, "avaliacao.json")
    cards = sorted(json.load(open(ev))["flags"]) if os.path.exists(ev) else []
    cards = [c for c in cards if c in have][:12] or random.Random(0).sample(have, min(a.sample, len(have)))
out = a.out or os.path.join(a.run, "revisao.png"); sheets.review_sheet(a.run, cards, out); print(out, cards)
