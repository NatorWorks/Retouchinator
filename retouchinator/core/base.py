"""Grundlagen: Parameterbeschreibung, Register, Sprache, Farbmathematik."""
import numpy as np, cv2
from dataclasses import dataclass, field
from typing import Any, Callable
LANG = "de"
def set_lang(l):
    global LANG; LANG = l
def T(s):
    """'Deutsch|English' -> Text der eingestellten Sprache"""
    if not isinstance(s, str) or "|" not in s: return s
    a, b = s.split("|", 1); return a if LANG == "de" else b
@dataclass
class P:
    """Ein Regler: kind = float,int,bool,choice,color,curve,gradient,file,points,matrix"""
    id: str; label: str; default: Any = 0.0; lo: float = 0.0; hi: float = 1.0; kind: str = "float"; opts: list = field(default_factory=list)
@dataclass
class Op:
    id: str; label: str; params: list; fn: Callable; cat: str = ""; pad: Callable = None; glob: bool = False; space: str = "disp"; hidden: bool = False; rm: bool = False
    def defaults(s):
        import copy; return {p.id: copy.deepcopy(p.default) for p in s.params}
ADJ: dict = {}; FLT: dict = {}
def adj(id, label, params, cat="", space="disp", hidden=False):
    def d(f): ADJ[id] = Op(id, label, params, f, cat, space=space, hidden=hidden); return f
    return d
def flt(id, label, params, cat="", pad=None, glob=False, space="disp", hidden=False, rm=False):
    def d(f): FLT[id] = Op(id, label, params, f, cat, pad, glob, space, hidden, rm); return f
    return d
@dataclass
class Ctx:
    """Rahmen einer Berechnung: s = Massstab, (x0,y0) = Ursprung des Ausschnitts, w,h = Dokumentgroesse, alles in Ausschnittspixeln"""
    s: float = 1.0; x0: int = 0; y0: int = 0; w: int = 0; h: int = 0; linear: bool = False; doc: Any = None; layer: Any = None
    stats: Any = None      # Funktion -> kleines Gesamtbild (fuer globale Messwerte), unabhaengig vom Ausschnitt
    out: Any = None        # (x0,y0,x1,y1): nur diesen Teil ausgeben; die Quelle bleibt das ganze Bild (Verzerrungen)
F = np.float32
WIN = __import__("sys").platform == "win32"
def imread(path, flags=cv2.IMREAD_UNCHANGED):
    """wie cv2.imread, aber auch unter Windows mit Umlauten im Pfad"""
    try: b = np.fromfile(path, np.uint8)
    except OSError: return None
    return cv2.imdecode(b, flags) if b.size else None
def alive(pid):
    """laeuft der Prozess noch?"""
    import os
    if not WIN: return os.path.exists(f"/proc/{pid}")
    import ctypes; k = ctypes.windll.kernel32; k.OpenProcess.restype = ctypes.c_void_p; h = k.OpenProcess(0x1000, False, int(pid))
    if not h: return False
    c = ctypes.c_ulong(); k.GetExitCodeProcess(ctypes.c_void_p(h), ctypes.byref(c)); k.CloseHandle(ctypes.c_void_p(h)); return c.value == 259
LUM = np.array([0.2126, 0.7152, 0.0722], F)
def lum(a): return cv2.transform(a, LUM[None])
def lum3(a): return lum(a)[..., None]
def mx3(a, k=False): r = cv2.max(cv2.max(a[..., 0].copy(), a[..., 1].copy()), a[..., 2].copy()); return r[..., None] if k else r
def mn3(a, k=False): r = cv2.min(cv2.min(a[..., 0].copy(), a[..., 1].copy()), a[..., 2].copy()); return r[..., None] if k else r
def clip01(a): return np.clip(a, 0, 1)
def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0 if e1 != e0 else 1e-6), 0, 1); return t * t * (3 - 2 * t)
def lin2srgb(a):
    a = np.asarray(a, F); m = np.maximum(a, 0); return np.where(a <= 0.0031308, a * 12.92, 1.055 * cv2.pow(m, 1 / 2.4).reshape(a.shape) - 0.055 if a.ndim > 1 else 1.055 * m ** (1 / 2.4) - 0.055).astype(F)
def srgb2lin(a):
    a = np.asarray(a, F); m = np.maximum((a + 0.055) / 1.055, 0); return np.where(a <= 0.04045, a / 12.92, cv2.pow(m, 2.4).reshape(a.shape) if a.ndim > 1 else m ** 2.4).astype(F)
def rgb2hsl(a):
    h = cv2.cvtColor(clip01(a).astype(F), cv2.COLOR_RGB2HLS); return h[..., 0] / 360, h[..., 2], h[..., 1]
def hsl2rgb(h, s, l): return cv2.cvtColor(np.dstack([(h % 1) * 360, clip01(l), clip01(s)]).astype(F), cv2.COLOR_HLS2RGB)
def rgb2lab(a): return cv2.cvtColor(clip01(a).astype(F), cv2.COLOR_RGB2LAB)
def lab2rgb(a): return cv2.cvtColor(a.astype(F), cv2.COLOR_LAB2RGB)
def gauss(a, r):
    """Gauss mit Radius r in Pixeln; grosse Radien ueber verkleinertes Bild (genau genug, sehr schnell)"""
    if r < 0.15: return a.copy()
    if r > 12 and min(a.shape[:2]) > 32:
        f = min(8, 2 ** int(np.log2(r / 6))); h, w = a.shape[:2]
        if f > 1 and min(h, w) // f > 8:
            sm = cv2.resize(a, (max(1, w // f), max(1, h // f)), interpolation=cv2.INTER_AREA)
            sm = cv2.GaussianBlur(sm, (0, 0), r / f, borderType=cv2.BORDER_REPLICATE); return cv2.resize(sm, (w, h), interpolation=cv2.INTER_CUBIC).reshape(a.shape)
    return cv2.GaussianBlur(a, (0, 0), float(r), borderType=cv2.BORDER_REPLICATE).reshape(a.shape)
def guided(I, p, r, eps):
    """Kantenerhaltender Filter (Guided Filter), I einkanalig"""
    k = (2 * int(max(1, round(r))) + 1,) * 2; b = lambda x: cv2.blur(x, k, borderType=cv2.BORDER_REPLICATE)
    if p.ndim == 3: return np.dstack([guided(I, p[..., i], r, eps) for i in range(p.shape[2])])
    mI, mp = b(I), b(p); v = b(I * I) - mI * mI; a = (b(I * p) - mI * mp) / (v + eps); return (b(a) * I + b(mp - a * mI)).astype(F)
def spline(pts, n=16385):
    """monotone kubische Kurve durch Punkte -> Tabelle"""
    pts = sorted({round(float(x), 5): float(y) for x, y in pts}.items()); x = np.array([p[0] for p in pts]); y = np.array([p[1] for p in pts]); t = np.linspace(0, 1, n)
    if len(x) < 2: return np.full(n, y[0] if len(y) else 0, F)
    h = np.diff(x); d = np.diff(y) / h; m = np.empty(len(x)); m[0], m[-1] = d[0], d[-1]
    for i in range(1, len(x) - 1):
        m[i] = 0 if d[i - 1] * d[i] <= 0 else 3 * (h[i - 1] + h[i]) / ((2 * h[i] + h[i - 1]) / d[i - 1] + (h[i] + 2 * h[i - 1]) / d[i])
    if len(x) > 2:
        for e, a, b in ((0, 0, 1), (-1, -1, -2)):
            q = ((2 * h[a] + h[b]) * d[a] - h[a] * d[b]) / (h[a] + h[b]); q = 0 if q * d[a] <= 0 else (3 * d[a] if d[a] * d[b] <= 0 and abs(q) > 3 * abs(d[a]) else q); m[e] = q
    i = np.clip(np.searchsorted(x, t, "right") - 1, 0, len(x) - 2); u = np.clip((t - x[i]) / h[i], 0, 1)
    r = (2 * u**3 - 3 * u**2 + 1) * y[i] + (u**3 - 2 * u**2 + u) * h[i] * m[i] + (-2 * u**3 + 3 * u**2) * y[i + 1] + (u**3 - u**2) * h[i] * m[i + 1]
    return np.clip(r, 0, 1).astype(F)
def apply_lut(a, t):
    n = len(t) - 1; r = np.take(t, (np.clip(a, 0, 1) * n + .5).astype(np.int32)); hi = a > 1
    if hi.any(): r = np.where(hi, t[-1] + (a - 1) * (t[-1] - t[-2]) * n, r).astype(F)
    return r
def is_id(pts): return all(abs(x - y) < 1e-6 for x, y in pts)
def grad_table(stops, n=1024):
    """stops: [[pos,[r,g,b,(a)]],...]"""
    s = sorted(stops, key=lambda q: q[0]); x = [q[0] for q in s]; c = np.array([(list(q[1]) + [1.0])[:4] for q in s], F); t = np.linspace(0, 1, n); return np.stack([np.interp(t, x, c[:, i]) for i in range(4)], 1).astype(F)
def pick(a, t): return t[(np.clip(a, 0, 1) * (len(t) - 1) + .5).astype(np.int32)]
_noise = {}
def value_noise(ctx, shape, cell, seed=0, octaves=4):
    """ortsfestes Rauschen: gleich, egal welcher Ausschnitt berechnet wird"""
    h, w = shape; out = np.zeros((h, w), F); amp = 1.0; tot = 0; g = _noise.setdefault(seed, np.random.default_rng(seed).random((256, 256)).astype(F))
    for o in range(octaves):
        c = max(cell * ctx.s / 2**o, .5); xs = ((np.arange(w) + ctx.x0) / c + 31 * o) % 256; ys = ((np.arange(h) + ctx.y0) / c + 17 * o) % 256
        gg = np.pad(g, (0, 3), mode="wrap"); mx, my = np.meshgrid(xs.astype(F), ys.astype(F)); out += amp * cv2.remap(gg, mx, my, cv2.INTER_CUBIC); tot += amp; amp *= .5
    return out / tot
