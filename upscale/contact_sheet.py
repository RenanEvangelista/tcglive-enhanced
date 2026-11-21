#!/usr/bin/env python3
"""Contato geral (grade original|processada de todas as cartas de uma execução).
Uso: python3 contact_sheet.py RUN_DIR [--out arquivo.png] [--cols 6]"""
import os,sys,argparse
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from tcgup import sheets
ap=argparse.ArgumentParser(); ap.add_argument("run"); ap.add_argument("--out"); ap.add_argument("--cols",type=int,default=6)
a=ap.parse_args(); out=a.out or os.path.join(a.run,"contato_geral.png")
n=sheets.contact_sheet(a.run,out,cols=a.cols); print(out,n,"cartas")
