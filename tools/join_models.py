#!/usr/bin/env python3
"""Setzt die fuer GitHub geteilten KI-Modelle (models/parts/*.onnx.001 ...) wieder zusammen und prueft die Pruefsummen."""
import glob, hashlib, os, sys
r = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models"); bad = 0
for l in open(os.path.join(r, "SHA256SUMS")):
    h, n = l.split(); p = os.path.join(r, n)
    if not os.path.exists(p):
        with open(p, "wb") as f:
            for q in sorted(glob.glob(os.path.join(r, "parts", n + ".*"))): f.write(open(q, "rb").read())
    ok = hashlib.sha256(open(p, "rb").read()).hexdigest() == h; bad += not ok; print("OK    " if ok else "FEHLER", n)
sys.exit(bad)
