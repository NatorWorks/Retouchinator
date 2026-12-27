#!/usr/bin/env python3
"""Teilt models/*.onnx in Stuecke von 20 MB (GitHub-Weboberflaeche erlaubt 25 MB je Datei) und schreibt Pruefsummen."""
import glob, hashlib, os
r = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models"); os.makedirs(r + "/parts", exist_ok=True); [os.remove(f) for f in glob.glob(r + "/parts/*")]
with open(r + "/SHA256SUMS", "w") as s:
    for p in sorted(glob.glob(r + "/*.onnx")):
        b = open(p, "rb").read(); n = os.path.basename(p); s.write(f"{hashlib.sha256(b).hexdigest()}  {n}\n"); k = 20 << 20
        for i in range(0, len(b), k): open(f"{r}/parts/{n}.{i // k + 1:03d}", "wb").write(b[i:i + k])
