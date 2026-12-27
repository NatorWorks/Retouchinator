"""Pinsel- und Retuschewerkzeuge. Ein Strich sammelt Deckung; das Ergebnis wird immer aus den Originalpixeln neu berechnet."""
import math
from dataclasses import dataclass
from .base import *
from .doc import *
from . import blend, ai, filters
@dataclass
class Brush:
    size: float = 60.; hard: float = .6; flow: float = 1.; opacity: float = 1.; spacing: float = .12; angle: float = 0.; round: float = 1.; tip: str = "round"; jsize: float = 0.; scatter: float = 0.; jangle: float = 0.; jcol: float = 0.; psize: bool = True; pflow: bool = False; follow: bool = False; mode: str = "normal"; stab: float = 0.; sym: str = "none"
_tips = {}
def tip(name):
    """Pinselspitzen: rechnerisch erzeugt oder aus einer PNG-Datei"""
    if name in _tips: return _tips[name]
    n = 128; y, x = np.mgrid[:n, :n].astype(F) / (n - 1) * 2 - 1; r = np.hypot(x, y); R = np.random.default_rng(sum(map(ord, name))); c = Ctx(w=n, h=n); d = 1 - smooth(.8, 1, r)
    if name == "chalk": t = d * smooth(.38, .6, value_noise(c, (n, n), 9, 1))
    elif name == "grunge": t = d * smooth(.45, .55, value_noise(c, (n, n), 26, 2)) * (.4 + .6 * value_noise(c, (n, n), 4, 3))
    elif name == "spray": t = np.zeros((n, n), F); q = R.normal(0, .34, (420, 2)); [cv2.circle(t, (int((a + 1) * n / 2), int((b + 1) * n / 2)), int(R.integers(0, 3)), float(R.uniform(.4, 1)), -1, cv2.LINE_AA) for a, b in q]; t = t * d
    elif name == "bristle": t = d * np.clip(.2 + value_noise(Ctx(w=n, h=n), (1, n), 5, 4).repeat(n, 0) * 1.6 - .5, 0, 1)
    elif name == "watercolour": t = d * (.35 + .65 * smooth(.55, .85, r)) * (.6 + .4 * value_noise(c, (n, n), 30, 5))
    elif name == "square": t = ((abs(x) < .88) & (abs(y) < .88)).astype(F)
    elif name == "leaf": t = smooth(0, .06, .42 * (1 - x * x) - abs(y)) * (.75 + .25 * smooth(0, .05, abs(y)))
    elif name == "starb": t = np.exp(-(r * 7) ** 2) + .8 * np.exp(-abs(y) * 40 - abs(x) * 3.5) + .8 * np.exp(-abs(x) * 40 - abs(y) * 3.5)
    elif name == "smoke": t = np.clip(1 - r, 0, 1) ** 1.2 * smooth(.2, .8, value_noise(c, (n, n), 44, 6, 5))
    else:
        im = imread(name)
        if im is None: t = d
        else: im = tof(im) if im.dtype in (np.uint8, np.uint16) else im; t = im[..., 3] if im.ndim == 3 and im.shape[2] == 4 and im[..., 3].min() < .99 else 1 - (lum(im[..., :3]) if im.ndim == 3 else im); m = max(t.shape); q = np.zeros((m, m), F); q[(m - t.shape[0]) // 2:(m - t.shape[0]) // 2 + t.shape[0], (m - t.shape[1]) // 2:(m - t.shape[1]) // 2 + t.shape[1]] = t; t = cv2.resize(q, (256, 256), interpolation=cv2.INTER_AREA)
    _tips[name] = np.clip(t, 0, 1).astype(F); return _tips[name]
TIPS = [("round", "Rund|Round"), ("square", "Quadrat|Square"), ("chalk", "Kreide|Chalk"), ("grunge", "Rau|Grunge"), ("spray", "Sprühdose|Spray"), ("bristle", "Borsten|Bristle"), ("watercolour", "Aquarell|Watercolour"), ("smoke", "Rauch|Smoke"), ("leaf", "Blatt|Leaf"), ("starb", "Funkelstern|Sparkle")]
def dab(b, size, fx, fy, ang, hard=None):
    """Pinselabdruck mit Subpixel-Versatz -> (Feld, Rand)"""
    r = max(size / 2, .5); n = int(math.ceil(r)) + 2; hard = b.hard if hard is None else hard
    if b.tip == "round":
        y, x = np.ogrid[-n:n + 1, -n:n + 1]; x, y = x - fx, y - fy; t = math.radians(ang); u, v = x * math.cos(t) - y * math.sin(t), (x * math.sin(t) + y * math.cos(t)) / max(b.round, .05); d = np.sqrt(u * u + v * v)
        h = min(hard, .999) * r; w = max(r - h, 1.); q = np.clip((r + .5 - d) / w, 0, 1) if w <= 1.01 else np.clip(1 - (d - h) / w, 0, 1); return (q if w <= 1.01 else q * q * (3 - 2 * q)).astype(F), n
    t = tip(b.tip); m = t.shape[0]; k = 2 * r / m; A = cv2.getRotationMatrix2D((m / 2 - .5, m / 2 - .5), ang, k); A[:, 2] += [n + fx - m / 2 + .5, n + fy - m / 2 + .5]
    if k < .5: f = int(1 / k); q = cv2.resize(t, (max(2, m // f),) * 2, interpolation=cv2.INTER_AREA); z = q.shape[0]; A = cv2.getRotationMatrix2D((z / 2 - .5, z / 2 - .5), ang, 2 * r / z); A[:, 2] += [n + fx - z / 2 + .5, n + fy - z / 2 + .5]; t = q
    return cv2.warpAffine(t, A, (2 * n + 1, 2 * n + 1), flags=cv2.INTER_LINEAR), n
def prepare(d, l, whole=True):
    """Ebene so vorbereiten, dass ihre Pixel deckungsgleich mit dem Dokumentraster liegen und das ganze Dokument abdecken"""
    M = l.M; h, w = l.px.a.shape[:2]; pure = abs(M[0, 0] - 1) + abs(M[1, 1] - 1) + abs(M[0, 1]) + abs(M[1, 0]) < 1e-9 and np.allclose(M[:, 2], np.round(M[:, 2]))
    if pure and (not whole or (M[0, 2] <= 0 and M[1, 2] <= 0 and M[0, 2] + w >= d.w and M[1, 2] + h >= d.h)): return
    b = d.bounds(l); x0, y0, x1, y1 = min(0, math.floor(b[0])), min(0, math.floor(b[1])), max(d.w, math.ceil(b[2])), max(d.h, math.ceil(b[3])); x0, y0, x1, y1 = max(x0, -d.w), max(y0, -d.h), min(x1, 2 * d.w), min(y1, 2 * d.h)
    if pure: a = np.zeros((y1 - y0, x1 - x0, 4), l.px.a.dtype); ox, oy = int(M[0, 2]) - x0, int(M[1, 2]) - y0; q = l.px.a[max(0, -oy):, max(0, -ox):][:a.shape[0] - max(0, oy), :a.shape[1] - max(0, ox)]; a[max(0, oy):max(0, oy) + q.shape[0], max(0, ox):max(0, ox) + q.shape[1]] = q
    else: a = fromf(sample(l.px, M, (x0, y0, x1, y1), 0), l.px.a.dtype)
    l.px = Buf(a); l.M = np.array([[1, 0, x0], [0, 1, y0]], float); l.touch()
def prepare_mask(d, m):
    if m.px is None or not np.allclose(m.M, eye()) or m.px.a.shape != (d.h, d.w): m.px = Buf(fromf(sample(m.px, m.M, (0, 0, d.w, d.h), 0, m.fill), np.uint8) if m.px else np.full((d.h, d.w), 255, np.uint8)); m.M = eye(); m.ver = next(_ver)
from .doc import _cnt as _ver
class Lazy:
    """Kopie des Originals, kachelweise erst bei Bedarf"""
    T = 256
    def __init__(s, a): s.a = a; s.c = np.empty_like(a); s.h = set()
    def __getitem__(s, r):
        x0, y0, x1, y1 = r; T = s.T
        for j in range(y0 // T, (y1 - 1) // T + 1):
            for i in range(x0 // T, (x1 - 1) // T + 1):
                if (i, j) not in s.h: k = np.s_[j * T:(j + 1) * T, i * T:(i + 1) * T]; s.c[k] = s.a[k]; s.h.add((i, j))
        return s.c[y0:y1, x0:x1]
RET = ("clone", "heal")
class Stroke:
    """Ein Pinselstrich auf Pixelebene oder Maske. op: paint erase pixel clone heal dodge burn sponge desat blur sharpen median smudge undo recolour bgerase mark"""
    def __init__(s, d, target, op, b, col=(0, 0, 0), mask=None, src=None, off=(0, 0), rng="mid", tol=.2, src_img=None, seed=0):
        s.d, s.l, s.op, s.b, s.col, s.m, s.src, s.off, s.rng, s.tol = d, target, op, b, np.array(col[:3], F), mask, src, off, rng, tol; s.edit = d.edit(op); s.e = s.edit.__enter__()
        if d.linear and mask is None: s.col = srgb2lin(s.col.reshape(1, 1, 3))[0, 0]
        try:
            if mask is not None: prepare_mask(d, mask); s.buf = mask.px; s.ox = s.oy = 0
            else:
                if target.kind != "pixel": raise ValueError(T("Bitte eine Pixelebene wählen (oder Ebene rastern).|Please select a pixel layer (or rasterise the layer)."))
                if target.locked: raise ValueError(T("Die Ebene ist gesperrt.|The layer is locked."))
                prepare(d, target); s.buf = target.px; d.keep(s.buf); s.ox, s.oy = int(target.M[0, 2]), int(target.M[1, 2])
        except BaseException as x: s.edit.__exit__(type(x), x, None); raise
        s.H, s.W = s.buf.a.shape[:2]; s.orig = Lazy(s.buf.a); s.cov = np.zeros((s.H, s.W), F); s.box = None; s.last = None; s.left = 0.; s.R = np.random.default_rng(seed or None); s.src_img = src_img; s.pend = None; s.smooth = None; s.carry = None; s.pts = []
    def _sym(s, x, y):
        w, h = s.d.w, s.d.h; o = [(x, y)]
        if s.b.sym in ("v", "both"): o += [(w - 1 - a, b) for a, b in o]
        if s.b.sym in ("h", "both"): o += [(a, h - 1 - b) for a, b in o]
        return o
    def point(s, x, y, p=1.):
        """naechster Punkt des Strichs in Dokumentkoordinaten -> geaenderter Bereich oder None"""
        if s.b.stab and s.smooth: k = 1 - s.b.stab * .92; x, y = s.smooth[0] + (x - s.smooth[0]) * k, s.smooth[1] + (y - s.smooth[1]) * k
        s.smooth = (x, y); s.pts.append((x, y)); s.pend = None; sz = lambda q: max(s.b.size * (q if s.b.psize else 1), 1)
        if s.last is None: s._dab(x, y, p, sz(p), s.b.angle)
        else:
            lx, ly, lp = s.last; dist = math.hypot(x - lx, y - ly); step = max(sz((p + lp) / 2) * s.b.spacing, .5); t = step - s.left; an = math.degrees(math.atan2(ly - y, x - lx)) if s.b.follow else 0
            while t <= dist: q = t / dist; pp = lp + (p - lp) * q; s._dab(lx + (x - lx) * q, ly + (y - ly) * q, pp, sz(pp), s.b.angle + an); t += step
            s.left = dist - (t - step)
        s.last = (x, y, p); r = s.pend
        if r and s.op != "smudge": s._apply(r)
        return (r[0] + s.ox, r[1] + s.oy, r[2] + s.ox, r[3] + s.oy) if r else None
    def _dab(s, x, y, p, size, ang):
        b = s.b
        if b.jsize: size *= 1 - b.jsize * s.R.random()
        if b.scatter: x += s.R.normal() * b.scatter * size; y += s.R.normal() * b.scatter * size
        if b.jangle: ang += (s.R.random() - .5) * 360 * b.jangle
        for X, Y in s._sym(x, y):
            X -= s.ox; Y -= s.oy; ix, iy = math.floor(X), math.floor(Y); q, n = dab(b, size, X - ix, Y - iy, ang, 1. if s.op == "pixel" else None); q = (q > .5).astype(F) if s.op == "pixel" else q; x0, y0, x1, y1 = max(0, ix - n), max(0, iy - n), min(s.W, ix + n + 1), min(s.H, iy + n + 1)
            if x1 <= x0 or y1 <= y0: continue
            q = q[y0 - iy + n:y1 - iy + n, x0 - ix + n:x1 - ix + n] * (b.flow * (p if b.pflow else 1)); r = (x0, y0, x1, y1)
            if s.op == "smudge": s._smudge(r, q, ix - n, iy - n)
            elif s.op == "bgerase":
                if s.box is None: s.key = tof(s.orig[(max(0, min(ix, s.W - 1)), max(0, min(iy, s.H - 1)), max(0, min(ix, s.W - 1)) + 1, max(0, min(iy, s.H - 1)) + 1)])[0, 0, :3]
                e = np.abs(tof(s.orig[r])[..., :3] - s.key).max(2); q = q * smooth(s.tol + .06, s.tol, e); c = s.cov[y0:y1, x0:x1]; c += q * (1 - c)
            else: c = s.cov[y0:y1, x0:x1]; c += q * (1 - c)
            u = lambda a, z: z if a is None else (min(a[0], z[0]), min(a[1], z[1]), max(a[2], z[2]), max(a[3], z[3])); s.pend = u(s.pend, r); s.box = u(s.box, r)
    def _c(s, r):
        c = s.cov[r[1]:r[3], r[0]:r[2]] * F(s.b.opacity); sel = s.d.sel
        if sel is not None:
            q = np.zeros(c.shape, F); X0, Y0, X1, Y1 = r[0] + s.ox, r[1] + s.oy, r[2] + s.ox, r[3] + s.oy; a, b, e, f = max(0, X0), max(0, Y0), min(s.d.w, X1), min(s.d.h, Y1)
            if e > a and f > b: q[b - Y0:f - Y0, a - X0:e - X0] = tof(sel[b:f, a:e])
            c = c * q
        return c
    def _source(s, r):
        """Klonquelle, verschoben; aus Original dieser Ebene oder aus uebergebenem Gesamtbild"""
        dx, dy = int(round(s.off[0])), int(round(s.off[1])); h, w = r[3] - r[1], r[2] - r[0]; o = np.zeros((h, w, 4), F); img, kx, ky = (s.src_img, s.ox, s.oy) if s.src_img is not None else (None, 0, 0); X0, Y0 = r[0] + dx + kx, r[1] + dy + ky; H, W = img.shape[:2] if img is not None else (s.H, s.W); a, b, c, d = max(0, X0), max(0, Y0), min(W, X0 + w), min(H, Y0 + h)
        if c > a and d > b: o[b - Y0:d - Y0, a - X0:c - X0] = img[b:d, a:c] if img is not None else tof(s.orig[(a, b, c, d)])
        return o
    def _pad(s, r, n): q = (max(0, r[0] - n), max(0, r[1] - n), min(s.W, r[2] + n), min(s.H, r[3] + n)); return tof(s.orig[q]), (r[0] - q[0], r[1] - q[1])
    def _apply(s, r):
        if s.op == "mark": return
        c = s._c(r); o = tof(s.orig[r]); x = None; C = c[..., None]
        if s.m is not None: v = float(lum(s.col.reshape(1, 1, 3))[0, 0]) if s.op != "erase" else 0.; out = o + (v - o) * c; s._put(r, out); return
        if s.op in ("paint", "pixel", "clone", "heal", "undo"):
            if s.op in ("clone", "heal"): z = s._source(r)
            elif s.op == "undo": z = tof(s.src[r[1]:r[3], r[0]:r[2]]) if s.src.shape == s.buf.a.shape else o; out = o + (z - o) * C; s._put(r, out); return
            else: z = np.empty_like(o); z[..., :3] = s.col; z[..., 3] = 1
            out = blend.over(o, z, c, s.b.mode if s.op in ("paint", "clone") else "normal", s.d.linear)
        elif s.op in ("erase", "bgerase"): out = o.copy(); out[..., 3] *= 1 - c
        else:
            n = 0; rgb = o[..., :3]; disp = (lin2srgb, srgb2lin) if s.d.linear else (lambda q: q, lambda q: q)
            if s.op in ("dodge", "burn"):
                q = disp[0](rgb); l = clip01(lum3(q)); w = {"sh": (1 - l) ** 2, "mid": 4 * l * (1 - l), "hi": l * l, "all": 1.}[s.rng]; q = clip01(q); z = 1 - (1 - q) ** 1.6 if s.op == "dodge" else q**1.6; z = disp[1]((q + (z - q) * w).astype(F))
            elif s.op in ("sponge", "desat"): l = lum3(rgb); z = np.maximum(l + (rgb - l) * (1.6 if s.op == "sponge" else 0), 0)
            elif s.op == "recolour": z = blend.mixfn(blend.MODES["colour"][1], rgb, np.broadcast_to(s.col, rgb.shape).astype(F), s.d.linear)
            else:
                k = max(1.2, s.b.size * .04); q, (a, b) = s._pad(r, int(k * 3) + 2); f = {"blur": lambda: gauss(q[..., :3], k), "sharpen": lambda: q[..., :3] + (q[..., :3] - gauss(q[..., :3], 1.2)) * 1.2, "median": lambda: filters.med(np.ascontiguousarray(q[..., :3]), k)}[s.op](); z = f[b:b + r[3] - r[1], a:a + r[2] - r[0]]; z = z if s.d.linear else clip01(z)
            out = np.dstack([rgb + (z - rgb) * C, o[..., 3]])
        s._put(r, out)
    def _put(s, r, out): s.buf.a[r[1]:r[3], r[0]:r[2]] = fromf(out, s.buf.a.dtype); s.buf.dirty(*r)
    def _smudge(s, r, q, bx, by):
        s.orig[r]; a = tof(s.buf.a[r[1]:r[3], r[0]:r[2]]); a = a if a.ndim == 3 else a[..., None]; k = q.shape; P_ = np.array(a[..., :3] * a[..., 3:]) if a.shape[2] == 4 else a; cur = np.dstack([P_, a[..., 3:]]) if a.shape[2] == 4 else a; w = (q * .5)[..., None]; w = w * (s._sel(r)[..., None] if s.d.sel is not None else 1)
        if s.carry is None or s.carry.shape != cur.shape: s.carry = cur.copy(); return
        out = cur + (s.carry - cur) * np.minimum(w * 2 * s.b.opacity, .97); s.carry = s.carry + (cur - s.carry) * .12
        if a.shape[2] == 4: al = out[..., 3:]; out = np.dstack([out[..., :3] / np.maximum(al, 1e-4), al])
        else: out = out[..., 0]
        s._put(r, out)
    def _sel(s, r): t = s.cov; o = s.b.opacity; s.cov = np.ones((s.H, s.W), F) if False else t; q = np.zeros((r[3] - r[1], r[2] - r[0]), F); X0, Y0 = r[0] + s.ox, r[1] + s.oy; a, b, e, f = max(0, X0), max(0, Y0), min(s.d.w, r[2] + s.ox), min(s.d.h, r[3] + s.oy); (q.__setitem__(np.s_[b - Y0:f - Y0, a - X0:e - X0], tof(s.d.sel[b:f, a:e])) if e > a and f > b else None); return q
    def end(s, name="Pinsel|Brush", ok=True):
        """Strich abschliessen; bei Reparatur Farben am Rand angleichen"""
        try:
            if not ok or s.box is None: raise Cancel()
            if s.op == "heal":
                n = 6; r = (max(0, s.box[0] - n), max(0, s.box[1] - n), min(s.W, s.box[2] + n), min(s.H, s.box[3] + n)); o = tof(s.orig[r]); z = s._source(r); c = s._c(r); hole = cv2.dilate((c > .02).astype(F), np.ones((3, 3))); diff = gauss(o[..., :3] - z[..., :3], 1.5); known = z[..., 3] > .5; m = np.where(known, hole, 1.); cor = membrane3(diff, m); f = z[..., :3] + cor; f = f if s.d.linear else clip01(f); w = (c * (z[..., 3] > .5))[..., None]; s._put(r, np.dstack([o[..., :3] + (f - o[..., :3]) * w, np.maximum(o[..., 3], c * z[..., 3])]))
            if s.op != "mark":
                T_ = Lazy.T
                for i, j in sorted(s.orig.h):
                    r = (max(i * T_, s.box[0] - 8), max(j * T_, s.box[1] - 8), min((i + 1) * T_, s.box[2] + 8, s.W), min((j + 1) * T_, s.box[3] + 8, s.H))
                    if r[2] > r[0] and r[3] > r[1] and r[0] >= 0 and r[1] >= 0 or (r := (max(0, r[0]), max(0, r[1]), r[2], r[3])) and r[2] > r[0] and r[3] > r[1]: s.e.patches.append((s.buf, r, s.orig[r].copy()))
            s.e.name = T(name); s.edit.__exit__(None, None, None); return s.box
        except Cancel as x:
            if s.op != "mark":
                for i, j in s.orig.h: k = np.s_[j * 256:(j + 1) * 256, i * 256:(i + 1) * 256]; s.buf.a[k] = s.orig.c[k]
                s.buf.set(s.buf.a)
            s.edit.__exit__(Cancel, x, None); return None
        except BaseException as x: s.edit.__exit__(type(x), x, None); raise
def membrane3(d, m): return ai.membrane(d, m)
def layer_at(d, idx, lid):
    """Inhalt der Ebene lid zu einem frueheren Verlaufspunkt (fuer den Protokollpinsel)"""
    st = d.undo[idx]["pre"]; l = next((q for r in st["layers"] for q in r.walk() if q.id == lid), None)
    if l is None or l.px is None: return None
    a = l.px.a.copy()
    for e in reversed(d.undo[idx:]):
        for b, r, old in reversed(e["patches"]):
            if b is l.px: a[r[1]:r[3], r[0]:r[2]] = old
    return a
def redeye(d, l, x, y, r):
    prepare(d, l); ox, oy = int(l.M[0, 2]), int(l.M[1, 2]); x, y = int(x - ox), int(y - oy); r = int(max(3, r)); q = (max(0, x - r), max(0, y - r), min(l.px.a.shape[1], x + r), min(l.px.a.shape[0], y + r)); d.patch(l.px, q); a = tof(l.px.a[q[1]:q[3], q[0]:q[2]]); yy, xx = np.ogrid[q[1]:q[3], q[0]:q[2]]; k = smooth(r, r * .8, np.hypot(xx - x, yy - y)); rd = a[..., 0] - np.maximum(a[..., 1], a[..., 2]); w = gauss((smooth(.08, .2, rd / np.maximum(a[..., 0], .05)) * k).astype(F), 1)[..., None]; g = np.minimum(a[..., 1:2], a[..., 2:3]) * .8; a[..., :3] = a[..., :3] + (g - a[..., :3]) * w; l.px.a[q[1]:q[3], q[0]:q[2]] = fromf(a, l.px.a.dtype); l.px.dirty(*q); return q
LQ = ["push", "left", "twirl", "pinch", "punch", "turb", "reconstruct", "freeze", "thaw"]
def liquify(l, d, mode, x, y, dx, dy, size, strength):
    """Verschiebungsfeld (Rueckwaertsabbildung, Anteile der Bildgroesse) unter dem Pinsel aendern"""
    f = l.aux.get("field")
    if f is None: k = min(1, 1024 / max(d.w, d.h)); f = np.zeros((max(8, round(d.h * k)), max(8, round(d.w * k)), 2), F); l.aux["field"] = f
    H, W = f.shape[:2]; k = W / d.w; fr = l.aux.get("freeze"); r = max(size / 2 * k, 2); cx, cy = x * k, y * k; x0, y0, x1, y1 = max(0, int(cx - r)), max(0, int(cy - r)), min(W, int(cx + r) + 2), min(H, int(cy + r) + 2)
    if x1 <= x0 or y1 <= y0: return None
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(F); q = np.clip(1 - ((xx - cx) ** 2 + (yy - cy) ** 2) / (r * r), 0, 1) ** 2 * strength
    if mode in ("freeze", "thaw"):
        if fr is None: fr = l.aux["freeze"] = np.zeros((H, W), F)
        fr[y0:y1, x0:x1] = clip01(fr[y0:y1, x0:x1] + (q if mode == "freeze" else -q)); return x0 / k, y0 / k, x1 / k, y1 / k
    if fr is not None: q = q * (1 - fr[y0:y1, x0:x1])
    if mode == "reconstruct": f[y0:y1, x0:x1] *= (1 - q * .3)[..., None]; return x0 / k, y0 / k, x1 / k, y1 / k
    vx, vy = xx - cx, yy - cy
    if mode == "push": mx, my = -dx * k * q, -dy * k * q
    elif mode == "left": mx, my = -dy * k * q, dx * k * q
    elif mode == "twirl": a = .12 * q; mx, my = vx * (np.cos(a) - 1) - vy * np.sin(a), vx * np.sin(a) + vy * (np.cos(a) - 1)
    elif mode == "punch": mx, my = -vx * q * .08, -vy * q * .08
    elif mode == "pinch": mx, my = vx * q * .08, vy * q * .08
    else: R = np.random.default_rng(); n = lambda: cv2.resize(R.standard_normal((5, 5)).astype(F), (x1 - x0, y1 - y0), interpolation=cv2.INTER_CUBIC); mx, my = n() * q * r * .04, n() * q * r * .04
    # Verkettung: neues Feld(p) = m(p) + altes Feld(p + m(p))
    old = cv2.remap(f, (xx + mx).astype(F), (yy + my).astype(F), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE); f[y0:y1, x0:x1] = old + np.dstack([mx / W, my / H]); return x0 / k, y0 / k, x1 / k, y1 / k
