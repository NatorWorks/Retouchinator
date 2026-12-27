"""Dokument, Ebenen, Renderer, Verlauf und Dateiformat .rtn"""
import copy, itertools, json, threading, zipfile, io, math, collections, zstandard, time
from .base import *
from . import blend, adjust, filters
_cnt = itertools.count(1); _id = itertools.count(1)
DT = {8: np.uint8, 16: np.uint16, 32: np.float32}; MX = {np.dtype(np.uint8): 255., np.dtype(np.uint16): 65535., np.dtype(np.float32): 1.}
class Cancel(Exception): pass
def tof(a): m = MX[a.dtype]; return a.astype(F) if m == 1 else a.astype(F) * F(1 / m)
def fromf(a, dt): dt = np.dtype(dt); m = MX[dt]; return a.astype(F) if m == 1 else (np.clip(a, 0, 1) * m + .5).astype(dt)
def eye(): return np.array([[1, 0, 0], [0, 1, 0]], np.float64)
def mul(a, b): return (np.vstack([a, [0, 0, 1]]) @ np.vstack([b, [0, 0, 1]]))[:2]
def inv(m): return np.linalg.inv(np.vstack([m, [0, 0, 1]]))[:2]
def half(a):
    h, w = a.shape[:2]
    if h % 2 or w % 2: a = cv2.copyMakeBorder(a, 0, h % 2, 0, w % 2, cv2.BORDER_REPLICATE)
    d = (a.shape[1] // 2, a.shape[0] // 2)
    if a.ndim == 3 and a.shape[2] == 4 and a[..., 3].min() < MX[a.dtype]:
        f = tof(a); al = f[..., 3:]; f = np.dstack([f[..., :3] * al, al]); f = cv2.resize(f, d, interpolation=cv2.INTER_AREA); f[..., :3] /= np.maximum(f[..., 3:], 1e-6); return fromf(f, a.dtype)
    return cv2.resize(a, d, interpolation=cv2.INTER_AREA)
_mk = threading.RLock()
class Buf:
    """Pixelfeld mit Verkleinerungsstufen; Teilbereiche werden gezielt aktualisiert"""
    def __init__(s, a): s.a = a; s.mips = [a]; s.ver = next(_cnt)
    def mip(s, l):
        l = min(l, max(0, int(math.log2(max(1, min(s.a.shape[:2])))) - 1))
        if len(s.mips) <= l:
            with _mk:
                while len(s.mips) <= l: s.mips.append(half(s.mips[-1]))
        return s.mips[l], l
    def set(s, a): s.a = a; s.mips = [a]; s.ver = next(_cnt)
    def dirty(s, x0, y0, x1, y1):
        s.ver = next(_cnt)
        for l in range(1, len(s.mips)):
            x0, y0, x1, y1 = x0 // 2, y0 // 2, (x1 + 1) // 2, (y1 + 1) // 2; p = s.mips[l - 1]; m = s.mips[l]; x1, y1 = min(x1, m.shape[1]), min(y1, m.shape[0])
            if x1 <= x0 or y1 <= y0: return
            q = half(p[y0 * 2:y1 * 2, x0 * 2:x1 * 2]); m[y0:y0 + q.shape[0], x0:x0 + q.shape[1]] = q
    @property
    def nbytes(s): return s.a.nbytes
def sample(buf, M, reg, lvl, fill=0.):
    """Ausschnitt reg (Stufe lvl) aus Puffer mit Abbildung M (Puffer -> Dokument) -> float32. 4-Kanal: unmultipliziert"""
    x0, y0, x1, y1 = reg; W, H = x1 - x0, y1 - y0; S = 2 ** lvl; a = buf.a; ch = a.shape[2] if a.ndim == 3 else 1; out_shape = (H, W, ch) if a.ndim == 3 else (H, W)
    if abs(M[0, 0] - 1) + abs(M[1, 1] - 1) + abs(M[0, 1]) + abs(M[1, 0]) < 1e-9:
        tx, ty = M[0, 2] / S, M[1, 2] / S
        if abs(tx - round(tx)) < 1e-6 and abs(ty - round(ty)) < 1e-6:
            m, l = buf.mip(lvl)
            if l == lvl:
                tx, ty = int(round(tx)), int(round(ty)); mh, mw = m.shape[:2]; a0, b0, a1, b1 = max(x0 - tx, 0), max(y0 - ty, 0), min(x1 - tx, mw), min(y1 - ty, mh)
                if a0 == x0 - tx and b0 == y0 - ty and a1 == x1 - tx and b1 == y1 - ty: return tof(m[b0:b1, a0:a1])
                r = np.full(out_shape, fill, F)
                if a1 > a0 and b1 > b0: r[b0 + ty - y0:b1 + ty - y0, a0 + tx - x0:a1 + tx - x0] = tof(m[b0:b1, a0:a1])
                return r
    sc = math.sqrt(abs(np.linalg.det(M[:, :2]))) or 1e-6; m, l = buf.mip(max(0, int(math.floor(math.log2(max(S / sc, 1)) + .3)))); K = 2 ** l
    # Zielpixelmitte -> Dokument -> Puffer -> Stufe
    A = mul(np.array([[1 / K, 0, .5 / K - .5], [0, 1 / K, .5 / K - .5]]), mul(np.array([[1, 0, -.5], [0, 1, -.5]]), mul(inv(M), np.array([[S, 0, (x0 + .5) * S], [0, S, (y0 + .5) * S]]))))
    c = A @ np.array([[0, W, 0, W], [0, 0, H, H], [1, 1, 1, 1]], float); mh, mw = m.shape[:2]; a0, b0 = int(max(0, math.floor(c[0].min()) - 3)), int(max(0, math.floor(c[1].min()) - 3)); a1, b1 = int(min(mw, math.ceil(c[0].max()) + 4)), int(min(mh, math.ceil(c[1].max()) + 4))
    if a1 <= a0 or b1 <= b0: return np.full(out_shape, fill, F)
    q = tof(m[b0:b1, a0:a1]); A = A.copy(); A[0, 2] -= a0; A[1, 2] -= b0
    if ch == 4: q[..., :3] *= q[..., 3:]
    r = cv2.warpAffine(q, A, (W, H), flags=(cv2.INTER_CUBIC if lvl == 0 else cv2.INTER_LINEAR) | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_CONSTANT, borderValue=(fill,) * 4)
    if ch == 4: al = np.clip(r[..., 3:], 0, 1); r[..., :3] /= np.maximum(al, 1e-4); r[..., 3:] = al; r[..., :3][al[..., 0] < 1e-4] = 0
    return r.reshape(out_shape)
MASKT = {"pixel": "Pixelmaske|Pixel mask", "lum": "Luminanzbereich|Luminosity range", "hue": "Farbtonbereich|Hue range", "band": "Bandpass (Frequenz)|Band-pass (frequency)", "stars": "Sterne|Stars", "depth": "Tiefe (KI)|Depth (AI)"}
MASKP = {"pixel": [], "lum": [P("a", "Beginn|Start", .3), P("b", "Voll ab|Full from", .5), P("c", "Voll bis|Full to", 1.), P("d", "Ende|End", 1.)], "hue": [P("h", "Farbton|Hue", 210., 0, 360), P("t", "Breite|Width", 40., 1, 180), P("s", "Mindestsättigung|Min saturation", .1)], "band": [P("lo", "Fein|Fine", 2., .3, 60), P("hi", "Grob|Coarse", 20., 1, 300), P("g", "Verstärkung|Gain", 8., .5, 50)], "stars": [P("size", "Max. Sterngröße|Max star size", 8., 2, 40), P("thr", "Schwelle|Threshold", .04, .005, .4), P("grow", "Ausweiten|Grow", 1., 0, 6)], "depth": [P("a", "Von|From", .5), P("b", "Bis|To", 1.), P("s", "Weichheit|Softness", .15, .01, .5)]}
class Mask:
    def __init__(s, type="pixel", px=None, params=None, name=None): s.id = next(_id); s.type = type; s.px = px; s.M = eye(); s.params = params or {p.id: p.default for p in MASKP[type]}; s.invert = False; s.on = True; s.mode = "mul"; s.fill = 0.; s.name = name or MASKT[type]; s.ver = next(_cnt)
    def clone(s): c = copy.copy(s); c.M = s.M.copy(); c.params = copy.deepcopy(s.params); return c
    def sig(s): return (s.ver, s.px.ver if s.px else 0)
FXD = {"shadow": ("Schlagschatten|Outer shadow", [P("r", "Radius", 12., 0, 200), P("off", "Abstand|Offset", 10., 0, 300), P("ang", "Winkel|Angle", 315., 0, 360), P("int", "Intensität|Intensity", 0., 0, 1), P("col", "Farbe|Colour", [0, 0, 0], kind="color"), P("op", "Deckkraft|Opacity", .6)]),
 "ishadow": ("Schatten innen|Inner shadow", [P("r", "Radius", 12., 0, 200), P("off", "Abstand|Offset", 8., 0, 300), P("ang", "Winkel|Angle", 315., 0, 360), P("int", "Intensität|Intensity", 0., 0, 1), P("col", "Farbe|Colour", [0, 0, 0], kind="color"), P("op", "Deckkraft|Opacity", .6)]),
 "glow": ("Schein außen|Outer glow", [P("r", "Radius", 20., 0, 200), P("int", "Intensität|Intensity", .2, 0, 1), P("col", "Farbe|Colour", [1, .9, .5], kind="color"), P("op", "Deckkraft|Opacity", .8)]),
 "iglow": ("Schein innen|Inner glow", [P("r", "Radius", 20., 0, 200), P("int", "Intensität|Intensity", .2, 0, 1), P("col", "Farbe|Colour", [1, .9, .5], kind="color"), P("op", "Deckkraft|Opacity", .8)]),
 "outline": ("Umrandung|Outline", [P("r", "Breite|Width", 6., 0, 100), P("pos", "Lage|Position", "out", kind="choice", opts=[("out", "Außen|Outside"), ("in", "Innen|Inside"), ("mid", "Mitte|Centre")]), P("col", "Farbe|Colour", [1, 1, 1], kind="color"), P("op", "Deckkraft|Opacity", 1.)]),
 "bevel": ("Relief / 3D|Bevel / 3D", [P("r", "Tiefe|Depth", 8., 0, 100), P("ang", "Lichtwinkel|Light angle", 135., 0, 360), P("op", "Stärke|Strength", .7)]),
 "coverlay": ("Farbüberlagerung|Colour overlay", [P("col", "Farbe|Colour", [.8, .1, .1], kind="color"), P("op", "Deckkraft|Opacity", 1.)]),
 "goverlay": ("Verlaufsüberlagerung|Gradient overlay", [P("g", "Verlauf|Gradient", [[0, [.1, .1, .4]], [1, [.9, .6, .2]]], kind="gradient"), P("ang", "Winkel|Angle", 90., 0, 360), P("op", "Deckkraft|Opacity", 1.)]),
 "blur": ("Gaußsche Unschärfe|Gaussian blur", [P("r", "Radius", 5., 0, 200)])}
class Layer:
    def __init__(s, kind, name="", **k):
        s.id = next(_id); s.kind = kind; s.name = name; s.visible = True; s.opacity = 1.; s.blend = "normal"; s.clip = False; s.locked = False; s.masks = []; s.fx = []; s.range = None; s.M = eye(); s.px = None; s.op = None; s.params = {}; s.aux = {}; s.children = []; s.open = True; s.vec = {}; s.link = 0; s.ver = next(_cnt)
        for a, b in k.items(): setattr(s, a, b)
    def touch(s): s.ver = next(_cnt)
    def clone(s, new=False):
        c = copy.copy(s); c.masks = [m.clone() for m in s.masks]; c.fx = copy.deepcopy(s.fx); c.M = s.M.copy(); c.params = copy.deepcopy(s.params); c.vec = copy.deepcopy(s.vec); c.aux = dict(s.aux); c.children = [q.clone(new) for q in s.children]; c.range = copy.copy(s.range)
        if new:
            c.id = next(_id); c.px = Buf(s.px.a.copy()) if s.px else None; c.aux = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in s.aux.items()}
            for m in c.masks: m.id = next(_id); m.px = Buf(m.px.a.copy()) if m.px else None
        return c
    def sig(s): return (s.ver, s.px.ver if s.px else 0, tuple(m.sig() for m in s.masks), tuple(c.sig() for c in s.children))
    def reg(s): return (adjust.ADJ if s.kind == "adj" else FLT).get(s.op)
    def walk(s):
        yield s
        for c in s.children: yield from c.walk()
    def aux_region(s, k, c, shape):
        a = s.aux.get(k)
        if a is None: return None
        kx, ky = a.shape[1] / c.w, a.shape[0] / c.h; A = np.array([[kx, 0, (c.x0 + .5) * kx - .5], [0, ky, (c.y0 + .5) * ky - .5]]); return cv2.warpAffine(tof(a) if a.dtype != np.float16 else a.astype(F), A, (shape[1], shape[0]), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
class LRU:
    def __init__(s, mx): s.k = threading.RLock(); s.d = collections.OrderedDict(); s.n = 0; s.mx = mx
    def get(s, k):
        with s.k:
            if k in s.d: s.d.move_to_end(k); return s.d[k]
    def put(s, k, v):
        with s.k:
            if k in s.d or v.nbytes > s.mx: return
            s.d[k] = v; s.n += v.nbytes
            while s.n > s.mx: s.n -= s.d.popitem(False)[1].nbytes
    def clear(s):
        with s.k: s.d.clear(); s.n = 0
CORES = max(1, __import__("os").cpu_count() or 1); _pool = None
def pool():
    global _pool
    if _pool is None: import concurrent.futures as cf; _pool = cf.ThreadPoolExecutor(min(CORES, 12), "rechnen")
    return _pool
class Document:
    def __init__(s, w, h, bits=8, name="Unbenannt|Untitled", icc=None, dpi=300.):
        s.w, s.h, s.bits, s.name, s.icc, s.dpi = int(w), int(h), bits, T(name), icc, dpi; s.layers = []; s.sel = None; s.channels = []; s.slices = []; s.guides = []; s.path = None; s.note = ""; s.exif = None; s.meta = {}; s.snapshots = []; s.undo = []; s.redo = []; s.saved_at = 0; s.active = None; s.lock = threading.RLock(); s.slock = threading.RLock(); s.cache = LRU(700 << 20); s.hot = None; s.cancel = None; s._open = None; s.rec = None; s.orig = None
    dt = property(lambda s: DT[s.bits]); linear = property(lambda s: s.bits == 32)
    # ---------- Ebenenbaum
    def walk(s):
        for l in s.layers: yield from l.walk()
    def find(s, i): return next((l for l in s.walk() if l.id == i), None)
    def parent(s, l):
        if any(q is l for q in s.layers): return s.layers
        return next((g.children for g in s.walk() if any(q is l for q in g.children)), s.layers)
    def add(s, l, above=None, into=None):
        a = above or s.find(s.active)
        if into is not None: into.children.append(l)
        elif a is not None:
            p = s.parent(a); i = next(k for k, q in enumerate(p) if q is a) + 1
            while i < len(p) and p[i].clip and not l.clip: i += 1
            p.insert(i, l)
        else: s.layers.append(l)
        s.active = l.id; return l
    def remove(s, l): p = s.parent(l); i = next((k for k, q in enumerate(p) if q is l), None); (p.pop(i) if i is not None else None); s.active = p[min(i or 0, len(p) - 1)].id if p else (s.layers[-1].id if s.layers else None)
    def pixel_layer(s, rgba, name="Ebene|Layer", x=0, y=0): a = rgba if rgba.dtype == s.dt else fromf(tof(rgba), s.dt); return Layer("pixel", T(name), px=Buf(np.ascontiguousarray(a)), M=np.array([[1, 0, x], [0, 1, y]], float))
    def empty(s, name="Pixelebene|Pixel layer"): return Layer("pixel", T(name), px=Buf(np.zeros((s.h, s.w, 4), s.dt)))
    # ---------- Verlauf
    def state(s): return dict(w=s.w, h=s.h, bits=s.bits, icc=s.icc, dpi=s.dpi, layers=[l.clone() for l in s.layers], sel=s.sel, channels=list(s.channels), slices=copy.deepcopy(s.slices), guides=list(s.guides), active=s.active)
    def restore(s, st):
        for k, v in st.items(): setattr(s, k, [l.clone() for l in v] if k == "layers" else copy.copy(v) if isinstance(v, list) else v)
        s.cache.clear()
    class _Edit:
        def __init__(e, d, name, rec): e.d, e.name, e.rec = d, name, rec
        def __enter__(e):
            e.d.lock.acquire(); e.top = e.d._open is None
            if e.top: e.d._open = e; e.pre = e.d.state(); e.patches = []
            return e
        def __exit__(e, t, v, tb):
            try:
                if e.top:
                    e.d._open = None
                    if t is not None:
                        for b, r, old in reversed(e.patches): b.a[r[1]:r[3], r[0]:r[2]] = old; b.dirty(*r)
                        e.d.restore(e.pre)
                    else: e.d._push(e.name, e.pre, e.patches)
            finally: e.d.lock.release()
    def edit(s, name, rec=None): return Document._Edit(s, T(name), rec)
    def keep(s, buf):
        """Stand beim Oeffnen fuer "Vorher" bewahren: erst beim ersten Aendern der Pixel kopieren"""
        for l in (s.orig["layers"] if s.orig else []):
            for q in l.walk():
                if q.px is buf: q.px = Buf(buf.a.copy())
    def patch(s, buf, r):
        """vor dem Aendern von buf im Bereich r aufrufen (innerhalb von edit)"""
        s.keep(buf)
        if s._open: s._open.patches.append((buf, r, buf.a[r[1]:r[3], r[0]:r[2]].copy()))
    def _push(s, name, pre, patches):
        s.undo.append(dict(name=name, pre=pre, post=s.state(), patches=patches, t=time.time())); s.redo.clear(); n = 0; seen = set()
        for i in range(len(s.undo) - 1, -1, -1):
            n += sum(p[2].nbytes for p in s.undo[i]["patches"]) + s._size(s.undo[i]["pre"], seen)
            if (n > 3 << 30 and i < len(s.undo) - 2) or len(s.undo) - i > 200: del s.undo[:i + 1]; s.saved_at -= i + 1; break
    @staticmethod
    def _size(st, seen):
        n = 0
        for l in st["layers"]:
            for q in l.walk():
                for b in [q.px] + [m.px for m in q.masks]:
                    if b is not None and id(b) not in seen: seen.add(id(b)); n += b.nbytes
        return n
    def do_undo(s):
        if not s.undo: return False
        with s.lock:
            e = s.undo.pop(); cur = []
            for b, r, old in reversed(e["patches"]): cur.append((b, r, b.a[r[1]:r[3], r[0]:r[2]].copy())); b.a[r[1]:r[3], r[0]:r[2]] = old; b.dirty(*r)
            e["fwd"] = cur[::-1]; s.restore(e["pre"]); s.redo.append(e); return True
    def do_redo(s):
        if not s.redo: return False
        with s.lock:
            e = s.redo.pop()
            for b, r, new in e["fwd"]: b.a[r[1]:r[3], r[0]:r[2]] = new; b.dirty(*r)
            s.restore(e["post"]); s.undo.append(e); return True
    def snapshot(s, name):
        with s.lock: st = s.state(); st["layers"] = [l.clone(True) for l in s.layers]; st["active"] = None; s.snapshots.append((name, st))
    def load_snapshot(s, i):
        with s.edit("Schnappschuss laden|Restore snapshot"): st = dict(s.snapshots[i][1]); st["layers"] = [l.clone(True) for l in st["layers"]]; s.restore(st)
    @property
    def modified(s): return len(s.undo) != s.saved_at
    # ---------- Rendern
    def lsize(s, l): return math.ceil(s.w / 2**l), math.ceil(s.h / 2**l)
    def ctx(s, reg, lvl, layer=None, stats=None): w, h = s.lsize(lvl); return Ctx(2.**-lvl, reg[0], reg[1], w, h, s.linear, s, layer, stats)
    def _chk(s):
        if s.cancel and s.cancel(): raise Cancel()
    def render(s, reg=None, lvl=0, layers=None):
        """fertiges Bild (rgba float32, Dokumentfarbraum) fuer Ausschnitt reg in Stufe lvl"""
        with s.lock:
            reg = tuple(reg or (0, 0, *s.lsize(lvl))); L = s.layers if layers is None else layers; w, h = reg[2] - reg[0], reg[3] - reg[1]; n = min(CORES, 12, h // 96, w * h // 120000)
            if n < 2 or any(q.visible and ((q.kind == "flt" and q.reg() and q.reg().glob)) for l in L for q in l.walk()): return s.comp(L, reg, lvl)
            # waagerechte Streifen gleichzeitig auf mehreren Kernen; Verkleinerungsstufen und Messwerte vorher einmal bereitstellen
            for l in L:
                for q in l.walk():
                    for b in [q.px] + [m.px for m in q.masks]: (b.mip(lvl) if b is not None else None)
            e = [reg[1] + h * i // n for i in range(n + 1)]; f = [pool().submit(s.comp, L, (reg[0], a, reg[2], b), lvl) for a, b in zip(e, e[1:])]; r = []; x = None
            for q in f:
                try: r.append(q.result())
                except BaseException as z: x = x or z
            if x: raise x
            return np.vstack(r)
    def before(s):
        """Ebenen fuer die Vorher-Ansicht: Stand beim Oeffnen, sonst die unterste Bildebene"""
        o = s.orig
        if o and (o["w"], o["h"]) == (s.w, s.h) and (o["bits"] == 32) == s.linear: return o["layers"]
        return [q for q in s.layers if q.kind not in ("adj", "flt")][:1]
    def flat(s, strip=2048):
        """volle Aufloesung streifenweise (speicherschonend)"""
        if any(l.kind == "flt" and l.reg() and l.reg().glob for l in s.walk()): return s.render()
        return np.vstack([s.render((0, y, s.w, min(y + strip, s.h))) for y in range(0, s.h, strip)])
    def grow(s, reg, p, lvl): w, h = s.lsize(lvl); return (max(0, reg[0] - p), max(0, reg[1] - p), min(w, reg[2] + p), min(h, reg[3] + p))
    @staticmethod
    def groups(layers):
        out = []
        for l in layers:
            if l.clip and out: out[-1][1].append(l)
            else: out.append((l, []))
        return out
    def comp(s, layers, reg, lvl, base=None):
        L = [g for g in s.groups(layers) if g[0].visible and g[0].opacity > 0 and not (g[0].kind in ("adj", "flt") and g[0].reg() is None)]; sg = [(g[0].sig(), tuple(c.sig() for c in g[1])) for g in L]
        return s._comp(L, sg, reg, lvl, base, 0)
    def _comp(s, L, sg, reg, lvl, base, lo):
        s._chk(); bk = id(base) if base else 0; acc = None; start = 0
        if not base:
            for n in range(len(L), 0, -1):
                r = s.cache.get((tuple(sg[:n]), reg, lvl, s.w, s.h, s.bits))
                if r is not None: acc = r; start = n; break
        if start == 0: acc = base(reg) if base else np.zeros((reg[3] - reg[1], reg[2] - reg[0], 4), F)
        hot = next((i for i, g in enumerate(L) if g[0].id == s.hot or any(c.id == s.hot for c in g[1]) or any(q.id == s.hot for q in g[0].walk())), None) if not base else None
        # oberster Filter mit Rand: alles darunter mit vergroessertem Ausschnitt rechnen
        k = next((i for i in range(len(L) - 1, start - 1, -1) if (L[i][0].kind == "flt" and (L[i][0].reg().glob or L[i][0].reg().pad)) or s.mpad(L[i][0])), None)
        if k is not None:
            l = L[k][0]; o = l.reg() if l.kind == "flt" else None; sub = (0, 0, *s.lsize(lvl)) if o and o.glob else s.grow(reg, int(math.ceil(max(o.pad(l.params) if o and o.pad else 0, s.mpad(l)) * 2.**-lvl)) + 1, lvl); below = s._comp(L[:k], sg[:k], sub, lvl, base, 0)
            if not base: s.cache.put((tuple(sg[:k]), sub, lvl, s.w, s.h, s.bits), below)
            if o and o.rm:        # Verzerrungen: Quelle ist das ganze Bild, berechnet wird nur der sichtbare Teil, streifenweise auf allen Kernen
                hh = reg[3] - reg[1]; n = min(CORES, 12, max(1, hh // 64)) if hh * (reg[2] - reg[0]) > 200000 and not threading.current_thread().name.startswith("rechnen") else 1; e = [reg[1] + hh * i // n for i in range(n + 1)]; W = s.weight(l, below, None, sub, lvl); job = lambda y0, y1: s.apply(L[k], np.ascontiguousarray(below[y0:y1, reg[0]:reg[2]]), (reg[0], y0, reg[2], y1), lvl, L[:k], base, full=below, w=W[y0:y1, reg[0]:reg[2]] if isinstance(W, np.ndarray) else W)
                acc = job(e[0], e[1]) if n == 1 else np.vstack([q.result() for q in [pool().submit(job, a, b) for a, b in zip(e, e[1:])]])
            else: acc = s.apply(L[k], below, sub, lvl, L[:k], base)[reg[1] - sub[1]:reg[3] - sub[1], reg[0] - sub[0]:reg[2] - sub[0]]
            start = k + 1; acc = np.ascontiguousarray(acc)
            if not base: s.cache.put((tuple(sg[:k + 1]), reg, lvl, s.w, s.h, s.bits), acc)
        for i in range(start, len(L)):
            s._chk()
            if i == hot and i > 0: s.cache.put((tuple(sg[:i]), reg, lvl, s.w, s.h, s.bits), acc)
            acc = s.apply(L[i], acc, reg, lvl, L[:i], base)
        return acc
    @staticmethod
    def mpad(l):
        """Rand, den Sternen- und Frequenzmasken ausserhalb des Ausschnitts brauchen"""
        return max([m.params["size"] * 2 + m.params["grow"] * 7 + 6 if m.type == "stars" else m.params["hi"] * 3 + 4 for m in l.masks if m.on and m.type in ("stars", "band")] or [0])
    def stats_fn(s, below, base):
        lv = 0
        while max(s.lsize(lv)) > 320: lv += 1
        def f():
          k = ("stats", tuple(g[0].sig() + tuple(c.sig() for c in g[1]) for g in below), id(base) if base else 0, s.w, s.h, s.bits)
          with s.slock:
            r = s.cache.get(k) if not base else None
            if r is None:
              r = s._comp(below, [(g[0].sig(), tuple(c.sig() for c in g[1])) for g in below], (0, 0, *s.lsize(lv)), lv, base, 0) if below or base else np.zeros((*s.lsize(lv)[::-1], 4), F)
              (s.cache.put(k, r) if not base else None)
            return np.ascontiguousarray(r[..., :3])
        return f
    def run(s, o, l, rgba, reg, lvl, stats, out=None):
        """Anpassung/Filter im passenden Zahlenraum ausfuehren"""
        lin = s.linear; conv = {("disp", True): (lin2srgb, srgb2lin), ("lin", False): (srgb2lin, lin2srgb)}.get((o.space, lin)); st = stats
        if conv and stats: st = lambda: conv[0](stats())
        c = s.ctx(reg, lvl, l, st); c.out = out; x = rgba
        if conv: x = np.dstack([conv[0](rgba[..., :3]), rgba[..., 3]])
        r = o.fn(np.ascontiguousarray(x[..., :3]), l.params, c) if l.kind == "adj" else o.fn(x, l.params, c)
        if conv: r = conv[1](r) if l.kind == "adj" else np.dstack([conv[1](r[..., :3]), r[..., 3]])
        return np.nan_to_num(r, copy=False, nan=0, posinf=1, neginf=0) if not np.isfinite(r[::7, ::7]).all() else r
    def apply(s, g, bg, reg, lvl, below, base, full=None, w=None):
        l, clips = g
        if l.kind in ("adj", "flt"):
            w = s.weight(l, bg, None, reg, lvl) if w is None else w; st = s.stats_fn(below, base)
            r = s.run(l.reg(), l, bg, reg, lvl, st) if full is None else s.run(l.reg(), l, full, (0, 0, *s.lsize(lvl)), lvl, st, out=reg)
            if l.kind == "adj": r = np.dstack([r, bg[..., 3]])
            if l.blend not in ("normal", "pass", "erase"): r = np.dstack([blend.mixfn(blend.MODES[l.blend][1], bg[..., :3], r[..., :3], s.linear), r[..., 3]])
            if isinstance(w, np.ndarray): return (bg + (r - bg) * w[..., None]).astype(F)
            return r.astype(F) if w == 1 else (bg + (r - bg) * F(w)).astype(F)
        if l.kind == "group" and l.blend == "pass" and not l.fx and not clips:
            r = s.comp(l.children, reg, lvl, base=(lambda q: s._comp(below, [(x[0].sig(), tuple(c.sig() for c in x[1])) for x in below], q, lvl, base, 0) if q != reg else bg)); w = s.weight(l, bg, None, reg, lvl); return r if isinstance(w, float) and w == 1 else (bg + (r - bg) * (w[..., None] if isinstance(w, np.ndarray) else F(w))).astype(F)
        src = s.source(l, reg, lvl)
        if clips:
            al = src[..., 3:].copy(); full = np.dstack([src[..., :3], np.ones_like(al)]); q = s.comp([c for c in [x for x in map(s._unclip, clips)]], reg, lvl, base=lambda r: (full if r == reg else (lambda z: np.dstack([z[..., :3], np.ones(z.shape[:2], F)]))(s.source(l, r, lvl)))); src = np.dstack([q[..., :3], al * q[..., 3:]]).astype(F)
        if l.kind != "fill" and not src[..., 3].any(): return bg
        return blend.over(bg, src, s.weight(l, bg, src, reg, lvl), "normal" if l.blend == "pass" else l.blend, s.linear)
    @staticmethod
    def _unclip(l): c = copy.copy(l); c.clip = False; return c
    def weight(s, l, bg, src, reg, lvl):
        w = float(l.opacity); m = s.mask(l, bg, reg, lvl)
        if m is not None: w = m * F(w)
        if l.range:
            d = (lambda x: lin2srgb(x) if s.linear else x)
            for x, r in ((bg, l.range[1]), (src if src is not None else bg, l.range[0])):
                if r != [0, 0, 1, 1]: v = clip01(d(lum(x[..., :3]))); w = w * ((v >= r[0]) if r[1] <= r[0] else np.clip((v - r[0]) / (r[1] - r[0]), 0, 1)) * ((v <= r[3]) if r[3] <= r[2] else np.clip((r[3] - v) / (r[3] - r[2]), 0, 1))
            w = w.astype(F) if isinstance(w, np.ndarray) else w
        return w
    def mask(s, l, bg, reg, lvl):
        out = None
        for m in l.masks:
            if not m.on: continue
            v = s.mask1(m, bg, reg, lvl)
            if v is None: continue
            if m.invert: v = 1 - v
            if out is None: out = 1 - v if m.mode == "sub" else v
            else: out = {"mul": lambda: out * v, "add": lambda: np.maximum(out, v), "sub": lambda: out * (1 - v), "xor": lambda: np.abs(out - v)}[m.mode]()
        return out
    def mask1(s, m, bg, reg, lvl):
        c = s.ctx(reg, lvl); p = m.params
        if m.type == "pixel": return sample(m.px, m.M, reg, lvl, m.fill)
        if m.type == "depth": return None if m.px is None else (lambda d: smooth(p["a"] - p["s"], p["a"] + 1e-3, d) * (1 - smooth(p["b"] - 1e-3, p["b"] + p["s"], d)) if p["b"] < 1 else smooth(p["a"] - p["s"], p["a"] + 1e-3, d))(sample(m.px, m.M, reg, lvl, 0)).astype(F)
        x = lin2srgb(bg[..., :3]) if s.linear else bg[..., :3]
        if m.type == "lum": v = clip01(lum(x)); return ((smooth(p["a"], p["b"], v) if p["b"] > p["a"] else (v >= p["a"]).astype(F)) * (1 - smooth(p["c"], p["d"], v) if p["d"] > p["c"] else (v <= p["c"]).astype(F))).astype(F)
        if m.type == "hue": h, sa, _ = rgb2hsl(x); return (filters.hue_(h, p["h"] / 360, p["t"] / 360) * smooth(p["s"] * .5, p["s"] + 1e-3, sa)).astype(F)
        if m.type == "band": y = lum(x); return clip01(np.abs(gauss(y, p["lo"] * c.s) - gauss(y, p["hi"] * c.s)) * p["g"]).astype(F)
        if m.type == "stars": return filters.star_mask(x, c, p["size"], p["thr"], p["grow"]).astype(F)
    def source(s, l, reg, lvl):
        if not l.fx: return s.raw(l, reg, lvl)
        sc = 2.**-lvl; pad = int(max([(f["p"].get("r", 0) * 3 + f["p"].get("off", 0)) for f in l.fx if f["on"]] or [0]) * sc) + 3; w, h = s.lsize(lvl); q = (reg[0] - pad, reg[1] - pad, reg[2] + pad, reg[3] + pad); r = fx(s.raw(l, q, lvl), l.fx, sc, s.ctx(q, lvl)); return np.ascontiguousarray(r[pad:-pad, pad:-pad])
    def raw(s, l, reg, lvl):
        if l.kind == "pixel": return sample(l.px, l.M, reg, lvl)
        if l.kind == "group":
            w, h = s.lsize(lvl); q = (max(0, reg[0]), max(0, reg[1]), min(w, reg[2]), min(h, reg[3])); r = s.comp(l.children, q, lvl) if q[2] > q[0] and q[3] > q[1] else None
            if q == reg: return r
            o = np.zeros((reg[3] - reg[1], reg[2] - reg[0], 4), F)
            if r is not None: o[q[1] - reg[1]:q[3] - reg[1], q[0] - reg[0]:q[2] - reg[0]] = r
            return o
        if l.kind in ("adj", "flt"): return np.zeros((reg[3] - reg[1], reg[2] - reg[0], 4), F)
        if l.kind == "fill":
            v = l.vec; H, W = reg[3] - reg[1], reg[2] - reg[0]
            if v["type"] == "solid": r = np.empty((H, W, 4), F); r[:] = (list(v["col"]) + [1.])[:4]
            else: S = 2.**lvl; A = inv(l.M); x, y = np.meshgrid((np.arange(reg[0], reg[2], dtype=F) + .5) * S, (np.arange(reg[1], reg[3], dtype=F) + .5) * S); r = gradient(v, A[0, 0] * x + A[0, 1] * y + A[0, 2], A[1, 0] * x + A[1, 1] * y + A[1, 2])
            r = r.astype(F)
        else:
            from . import vector; r = vector.render(l, reg, lvl)
        if s.linear: r = np.dstack([srgb2lin(r[..., :3]), r[..., 3]])
        return r
    # ---------- Geometrie
    def transform_all(s, A, w, h):
        """alle Ebenen, Masken, Auswahl mit A (altes -> neues Dokument) abbilden"""
        old = (s.w, s.h); s.w, s.h = int(w), int(h)
        for l in s.walk():
            l.M = mul(A, l.M); l.touch()
            for m in l.masks: m.M = mul(A, m.M); m.ver = next(_cnt)
            if "depth" in l.aux: l.aux["depth"] = warp_aux(l.aux["depth"], A, old, (s.w, s.h))
            if "field" in l.aux: l.aux["field"] = warp_aux(l.aux["field"], A, old, (s.w, s.h), True)
        if s.sel is not None: s.sel = cv2.warpAffine(s.sel, _half(A), (s.w, s.h), flags=cv2.INTER_LINEAR)
        s.channels = [(n, cv2.warpAffine(c, _half(A), (s.w, s.h), flags=cv2.INTER_LINEAR)) for n, c in s.channels]; s.cache.clear()
    def bounds(s, l):
        """Umriss der Ebene in Dokumentkoordinaten (x0,y0,x1,y1)"""
        if l.kind == "group": b = [s.bounds(c) for c in l.children if c.kind not in ("adj", "flt", "fill")]; return (min(x[0] for x in b), min(x[1] for x in b), max(x[2] for x in b), max(x[3] for x in b)) if b else (0, 0, s.w, s.h)
        if l.kind == "pixel": w, h = l.px.a.shape[1::-1]; r = (0, 0, w, h)
        elif l.kind in ("shape", "text"): from . import vector; r = vector.local_bounds(l)
        else: return (0, 0, s.w, s.h)
        p = l.M @ np.array([[r[0], r[2], r[0], r[2]], [r[1], r[1], r[3], r[3]], [1, 1, 1, 1]], float); return (p[0].min(), p[1].min(), p[0].max(), p[1].max())
    def rasterize(s, l, trim=False):
        """Ebene in dokumentgrosse Pixelebene umwandeln"""
        a = np.vstack([s.source(l, (0, y, s.w, min(y + 2048, s.h)), 0) for y in range(0, s.h, 2048)]); l.kind = "pixel"; l.px = Buf(fromf(a, s.dt)); l.M = eye(); l.fx = []; l.children = []; l.vec = {}; l.touch(); return l
    def convert_bits(s, bits):
        a, b = s.linear, bits == 32
        for l in s.walk():
            if l.px is not None:
                out = np.empty(l.px.a.shape, DT[bits])
                for y in range(0, out.shape[0], 1024):
                    f = tof(l.px.a[y:y + 1024])
                    if a != b: f = np.dstack([(srgb2lin if b else lin2srgb)(f[..., :3]), f[..., 3]])
                    out[y:y + 1024] = fromf(f, DT[bits])
                l.px = Buf(out); l.touch()
        s.bits = bits; s.cache.clear()
def _half(A): return mul(np.array([[1, 0, -.5], [0, 1, -.5]]), mul(A, np.array([[1, 0, .5], [0, 1, .5]])))
def warp_aux(a, A, old, new, vec=False):
    k = a.shape[1] / old[0]; h, w = max(4, round(new[1] * k)), max(4, round(new[0] * k)); r = cv2.warpAffine(a.astype(F) if a.dtype == np.float16 else a, mul(np.diag([k, k, 1])[:2].astype(float), mul(A, np.diag([1 / k, 1 / k, 1])[:2])), (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT if vec else cv2.BORDER_REPLICATE)
    if vec: d = r * np.array(old, F); r = (cv2.transform(d, A[:, :2].astype(F)) / np.array(new, F))
    return r.astype(a.dtype)
def gradient(v, x, y):
    (ax, ay), (bx, by) = v["a"], v["b"]; dx, dy = bx - ax, by - ay; L2 = max(dx * dx + dy * dy, 1e-6); u, w = x - ax, y - ay; k = v["type"]
    t = (u * dx + w * dy) / L2 if k == "linear" else np.sqrt((u * u + w * w) / L2) if k in ("radial", "elliptical") else ((np.arctan2(w, u) - np.arctan2(dy, dx)) / (2 * np.pi)) % 1 if k == "conical" else 1 - np.minimum(1, (np.abs(u * dx + w * dy) + np.abs(-u * dy + w * dx)) / L2)
    return pick(t, grad_table(v["g"]))
def fx(a, fxs, s, c):
    al = a[..., 3]; col = lambda p: np.array(p["col"][:3], F) if not c.linear else srgb2lin(np.array(p["col"][:3], F).reshape(1, 1, 3))[0, 0]; under = []; r = a.copy()
    def put(rgb, w): r[..., :3] = r[..., :3] + (rgb - r[..., :3]) * w[..., None]
    shift = lambda m, p, k=1: cv2.warpAffine(m, np.array([[1, 0, k * np.cos(np.deg2rad(p["ang"])) * p["off"] * s], [0, 1, -k * np.sin(np.deg2rad(p["ang"])) * p["off"] * s]], F), m.shape[::-1], borderValue=float(m[0, 0] > .5))
    for f in fxs:
        if not f["on"]: continue
        p, t = f["p"], f["t"]; R = p.get("r", 0) * s; inten = 1 / max(1 - p.get("int", 0) * .95, .05)
        if t == "blur": q = r.copy(); q[..., :3] *= q[..., 3:]; q = gauss(q, R); q[..., :3] /= np.maximum(q[..., 3:], 1e-4); r = q; al = r[..., 3]
        elif t in ("shadow", "glow"): m = shift(al, p) if t == "shadow" else al; under.append((col(p), clip01(gauss(m, R / 2) * inten) * p["op"]))
        elif t in ("ishadow", "iglow"): m = 1 - al; m = shift(m, p) if t == "ishadow" else m; put(col(p), clip01(gauss(m, R / 2) * inten) * p["op"])
        elif t == "coverlay": put(col(p), np.full(al.shape, p["op"], F))
        elif t == "goverlay":
            ys, xs = np.nonzero(al > .02)
            if len(xs): th = np.deg2rad(p["ang"]); y, x = np.mgrid[:al.shape[0], :al.shape[1]].astype(F); q = x * np.cos(th) - y * np.sin(th); e = xs * np.cos(th) - ys * np.sin(th); g = pick((q - e.min()) / max(np.ptp(e), 1), grad_table(p["g"])); put(srgb2lin(g[..., :3]) if c.linear else g[..., :3], g[..., 3] * p["op"])
        elif t == "bevel": h = gauss(al, max(R / 2, .4)); th = np.deg2rad(p["ang"]); d = -(cv2.Sobel(h, -1, 1, 0) * np.cos(th) - cv2.Sobel(h, -1, 0, 1) * np.sin(th)) * R * .35; put(np.ones(3, F), np.clip(d, 0, 1) * p["op"]); put(np.zeros(3, F), np.clip(-d, 0, 1) * p["op"])
        elif t == "outline" and R > .05:
            ins = (al > .5).astype(np.uint8); do = cv2.distanceTransform(1 - ins, cv2.DIST_L2, 5); di = cv2.distanceTransform(ins, cv2.DIST_L2, 5); sd = np.where(ins > 0, .5 - di, do - .5) + (.5 - al) * ((al > 0) & (al < 1)); w0, w1 = {"out": (0, R), "in": (-R, 0), "mid": (-R / 2, R / 2)}[p["pos"]]; o = np.clip(w1 - sd + .5, 0, 1)
            if p["pos"] == "out": under.append((col(p), o * p["op"]))
            else: put(col(p), np.clip(sd - w0 + .5, 0, 1) * p["op"]); (under.append((col(p), o * p["op"])) if p["pos"] == "mid" else None)
    for cl, w in reversed(under[::-1]):
        a0 = r[..., 3]; ao = a0 + w * (1 - a0); r[..., :3] = (r[..., :3] * a0[..., None] + cl * (w * (1 - a0))[..., None]) / np.maximum(ao, 1e-5)[..., None]; r[..., 3] = ao
    return r.astype(F)
# ---------------------------------------------------------------- Dateiformat
def _pack(a): return zstandard.ZstdCompressor(3, threads=-1).compress(np.ascontiguousarray(a).tobytes())
def _enc(l, put): 
    d = {k: getattr(l, k) for k in ("kind", "name", "visible", "opacity", "blend", "clip", "locked", "fx", "range", "op", "params", "open", "vec", "link")}; d["M"] = l.M.tolist(); d["px"] = put(l.px.a) if l.px else None; d["aux"] = {k: put(v) for k, v in l.aux.items() if isinstance(v, np.ndarray)}; d["auxj"] = {k: v for k, v in l.aux.items() if isinstance(v, (str, int, float, dict, list))}
    d["masks"] = [dict(type=m.type, name=m.name, params=m.params, invert=m.invert, on=m.on, mode=m.mode, fill=m.fill, M=m.M.tolist(), px=put(m.px.a) if m.px else None) for m in l.masks]; d["children"] = [_enc(c, put) for c in l.children]; return d
def _dec(d, get):
    l = Layer(d["kind"], d["name"]); [setattr(l, k, d[k]) for k in ("visible", "opacity", "blend", "clip", "locked", "fx", "range", "op", "params", "open", "vec", "link") if k in d]; l.M = np.array(d["M"], float); l.px = Buf(get(d["px"])) if d["px"] else None; l.aux = {k: get(v) for k, v in d["aux"].items()}; l.aux.update(d.get("auxj", {}))
    for m in d["masks"]: q = Mask(m["type"], Buf(get(m["px"])) if m["px"] else None, m["params"], m["name"]); q.invert, q.on, q.mode, q.fill, q.M = m["invert"], m["on"], m["mode"], m["fill"], np.array(m["M"], float); l.masks.append(q)
    l.children = [_dec(c, get) for c in d["children"]]; return l
def frozen(doc):
    """schnelle Kopie fuer die automatische Sicherung; sperrt das Dokument nur Sekundenbruchteile"""
    with doc.lock: st = doc.state(); st["layers"] = [l.clone(True) for l in doc.layers]; d = Document(doc.w, doc.h, doc.bits, doc.name); d.restore(st); d.active = None; d.exif, d.meta, d.snapshots = doc.exif, dict(doc.meta), list(doc.snapshots); return d
def save_native(doc, path):
    import base64, os, tempfile
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)), prefix=".rtn"); os.close(fd)
    try:
        with doc.lock, zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED, allowZip64=True) as z:
            tab = []; ids = {}
            def put(a):
                if id(a) in ids: return ids[id(a)]
                n = f"d{len(tab) + 1}"; tab.append(dict(n=n, dtype=str(a.dtype), shape=list(a.shape))); z.writestr(n, _pack(a)); ids[id(a)] = n; keep.append(a); return n
            keep = []
            def st(s): return dict(w=s["w"], h=s["h"], bits=s["bits"], dpi=s["dpi"], icc=base64.b64encode(s["icc"]).decode() if s["icc"] else None, layers=[_enc(l, put) for l in s["layers"]], sel=put(s["sel"]) if s["sel"] is not None else None, channels=[(n, put(c)) for n, c in s["channels"]], slices=s["slices"], guides=s["guides"])
            j = dict(format="Retouchinator", v=1, name=doc.name, exif=base64.b64encode(doc.exif).decode() if doc.exif else None, meta=doc.meta, main=st(doc.state()), snapshots=[(n, st(q)) for n, q in doc.snapshots]); j["tab"] = tab; z.writestr("doc.json", json.dumps(j)); th = doc.render(lvl=max(0, math.ceil(math.log2(max(doc.w, doc.h) / 512)))); u = fromf(lin2srgb(th[..., :3]) if doc.linear else th[..., :3], np.uint8); z.writestr("thumb.jpg", cv2.imencode(".jpg", u[:, :, ::-1])[1].tobytes())
        os.replace(tmp, path); (None if WIN else os.chmod(path, 0o644)); doc.path = path; doc.saved_at = len(doc.undo)
    except BaseException:
        os.path.exists(tmp) and os.remove(tmp); raise
def load_native(path):
    import base64, os
    with zipfile.ZipFile(path) as z:
        j = json.loads(z.read("doc.json"))
        if j.get("format") != "Retouchinator": raise ValueError(T("Kein Retouchinator-Dokument|Not a Retouchinator document"))
        t = {q["n"]: q for q in j["tab"]}; mem = {}
        def get(n):
            if n not in mem: q = t[n]; dt = np.dtype(q["dtype"]); assert dt.kind in "uf"; nb = int(np.prod(q["shape"])) * dt.itemsize; mem[n] = np.frombuffer(bytearray(zstandard.ZstdDecompressor().decompress(z.read(n), max_output_size=nb)), dt).reshape(q["shape"])
            return mem[n]
        def st(s): return dict(w=s["w"], h=s["h"], bits=s["bits"], dpi=s["dpi"], icc=base64.b64decode(s["icc"]) if s["icc"] else None, layers=[_dec(l, get) for l in s["layers"]], sel=get(s["sel"]) if s["sel"] else None, channels=[(n, get(c)) for n, c in s["channels"]], slices=s["slices"], guides=s["guides"], active=None)
        d = Document(1, 1, 8, j["name"]); d.restore(st(j["main"])); d.exif = base64.b64decode(j["exif"]) if j["exif"] else None; d.meta = j["meta"]; d.snapshots = [(n, st(q)) for n, q in j["snapshots"]]; d.path = path; d.name = os.path.basename(path); d.active = d.layers[-1].id if d.layers else None; return d
