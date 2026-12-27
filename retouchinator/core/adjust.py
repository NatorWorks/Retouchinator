"""Anpassungen. Jede Funktion: f(rgb float32, params, ctx) -> rgb. Alle sind als nicht-destruktive Anpassungsebene nutzbar."""
import os, math
from .base import *
CH = ["M", "R", "G", "B"]; IDC = lambda: {c: [[0, 0], [1, 1]] for c in CH}
MODEL = ["RGB", "LAB", "CMYK"]
C_TON, C_COL, C_FX, C_PRO = "Tonwerte|Tone", "Farbe|Colour", "Effekt|Effect", "Farbmanagement|Colour management"
def _cmyk(a):
    a = clip01(a); k = 1 - mx3(a); d = np.maximum(1 - k, 1e-6); return np.dstack([(1 - a[..., i] - k) / d for i in range(3)] + [k]).astype(F)
def _rgb(c): return ((1 - c[..., :3]) * (1 - c[..., 3:4])).astype(F)
@adj("levels", "Tonwertkorrektur|Levels", [P("ch", "Kanal|Channel", "M", kind="choice", opts=[("M", "Gesamt|Master"), ("R", "Rot|Red"), ("G", "Grün|Green"), ("B", "Blau|Blue")]), P("black", "Schwarzpunkt|Black level", 0., 0, 1), P("white", "Weißpunkt|White level", 1., 0, 1), P("gamma", "Gamma", 1., .1, 5), P("oblack", "Ausgabe Schwarz|Output black", 0., 0, 1), P("owhite", "Ausgabe Weiß|Output white", 1., 0, 1)], C_TON)
def levels(a, p, c):
    def f(x): x = np.maximum((x - p["black"]) / max(p["white"] - p["black"], 1e-4), 0); return (cv2.pow(x, 1 / p["gamma"]).reshape(x.shape) if p["gamma"] != 1 else x) * (p["owhite"] - p["oblack"]) + p["oblack"]
    if p["ch"] == "M": r = f(a)
    else: r = a.copy(); i = "RGB".index(p["ch"]); r[..., i] = f(np.ascontiguousarray(a[..., i]))
    return r if c.linear else clip01(r)
@adj("curves", "Gradationskurven|Curves", [P("model", "Farbmodell|Colour model", "RGB", kind="choice", opts=[(m, m) for m in MODEL]), P("curve", "Kurve|Curve", {"M": [[0, 0], [1, 1]], "R": [[0, 0], [1, 1]], "G": [[0, 0], [1, 1]], "B": [[0, 0], [1, 1]]}, kind="curve")], C_TON)
def curves(a, p, c):
    k = p["curve"]; t = {q: spline(k[q]) for q in CH if q in k and not is_id(k[q])}
    if not t: return a
    if p["model"] == "RGB":
        r = a.copy()
        for i, q in enumerate("RGB"):
            if q in t: r[..., i] = apply_lut(r[..., i], t[q])
        return apply_lut(r, t["M"]) if "M" in t else r
    if p["model"] == "LAB":
        l = rgb2lab(a); x = np.dstack([l[..., 0] / 100, l[..., 1] / 255 + .5, l[..., 2] / 255 + .5])
        for q, i in (("M", 0), ("R", 0), ("G", 1), ("B", 2)):
            if q in t: x[..., i] = apply_lut(x[..., i], t[q])
        return lab2rgb(np.dstack([x[..., 0] * 100, (x[..., 1] - .5) * 255, (x[..., 2] - .5) * 255]))
    x = _cmyk(a)
    for q, i in (("R", 0), ("G", 1), ("B", 2), ("M", 3)):
        if q in t: x[..., i] = apply_lut(x[..., i], t[q])
    return _rgb(x)
@adj("exposure", "Belichtung|Exposure", [P("ev", "Belichtung|Exposure", 0., -10, 10)], C_TON, space="lin")
def exposure(a, p, c): return a * F(2 ** p["ev"])
@adj("brightcon", "Helligkeit / Kontrast|Brightness / Contrast", [P("b", "Helligkeit|Brightness", 0., -1, 1), P("c", "Kontrast|Contrast", 0., -1, 1), P("lin", "Linear", False, kind="bool")], C_TON)
def brightcon(a, p, c):
    if p["lin"]: return clip01((a - .5) * (1 + p["c"]) + .5 + p["b"] * .5)
    x = clip01(a); r = cv2.pow(x, 2 ** (-p["b"] * 1.5)).reshape(a.shape) if p["b"] else x; k = p["c"]
    if k > 0: s = r * r * (3 - 2 * r); r = r + (s - r) * k * 1.4 if k < .72 else r + (s - r) + (s * s * (3 - 2 * s) - s) * (k - .7) * 2
    elif k < 0: r = r + (.5 - r) * -k * .7
    return r.astype(F)
@adj("shadhigh", "Schatten / Lichter|Shadows / Highlights", [P("sh", "Schatten|Shadows", 0., -1, 1), P("hi", "Lichter|Highlights", 0., -1, 1)], C_TON)
def shadhigh(a, p, c):
    l = np.clip(lum3(a), 1e-4, 1); s = (1 - l) ** 3 * l**.35; h = l**3 * (1 - l) ** .35; n = l + p["sh"] * s * .9 + p["hi"] * h * .9; return a * np.maximum(n, 0) / l
@adj("wb", "Weißabgleich|White balance", [P("temp", "Temperatur|Temperature", 0., -1, 1), P("tint", "Farbton|Tint", 0., -1, 1)], C_COL, space="lin")
def wb(a, p, c):
    g = np.array([2 ** (.6 * p["temp"] + .15 * p["tint"]), 2 ** (-.3 * p["tint"]), 2 ** (-.6 * p["temp"] + .15 * p["tint"])], F); return a * (g / (g @ LUM))
HR = [("all", "Alle|All"), ("0", "Rot|Red"), ("60", "Gelb|Yellow"), ("120", "Grün|Green"), ("180", "Cyan"), ("240", "Blau|Blue"), ("300", "Magenta")]
def hue_w(h, center, inner=30 / 360, outer=60 / 360):
    d = np.abs((h - center + .5) % 1 - .5); return 1 - smooth(inner * .5, outer, d)
@adj("hsl", "HSL-Verschiebung|HSL shift", [P("rng", "Bereich|Range", "all", kind="choice", opts=HR), P("h", "Farbton|Hue", 0., -180, 180), P("s", "Sättigung|Saturation", 0., -1, 1), P("l", "Luminosität|Luminosity", 0., -1, 1)], C_COL)
def hsl(a, p, c):
    h, s, l = rgb2hsl(a); w = 1 if p["rng"] == "all" else hue_w(h, int(p["rng"]) / 360) * np.minimum(s * 4, 1)
    k = p["s"]; s2 = s * (1 + k * w) if k < 0 else s + (np.minimum(s * (1 + 2 * k), 1) - s) * w; q = p["l"] * w; l2 = l + np.where(q > 0, (1 - l) * q, l * q); return hsl2rgb(h + p["h"] / 360 * w, s2, l2)
@adj("recolour", "Einfärben|Recolour", [P("h", "Farbton|Hue", 210., 0, 360), P("s", "Sättigung|Saturation", .5, 0, 1), P("l", "Helligkeit|Lightness", 0., -1, 1)], C_COL)
def recolour(a, p, c): l = clip01(lum(a) + p["l"] * .5); return hsl2rgb(np.full_like(l, p["h"] / 360), np.full_like(l, p["s"]), l)
@adj("vibrance", "Dynamik|Vibrance", [P("v", "Dynamik|Vibrance", 0., -1, 1), P("s", "Sättigung|Saturation", 0., -1, 1)], C_COL)
def vibrance(a, p, c):
    l = lum3(a); mx, mn = mx3(a, True), mn3(a, True); s = (mx - mn) / np.maximum(mx, 1e-4)
    skin = np.clip((a[..., :1] - a[..., 2:]) * 2, 0, .5); return np.maximum(l + (a - l) * (1 + p["v"] * (1 - s) * (1 - skin) * 1.3) * (1 + p["s"]), 0)
SEL = [("R", "Rot|Red"), ("Y", "Gelb|Yellow"), ("G", "Grün|Green"), ("C", "Cyan"), ("B", "Blau|Blue"), ("M", "Magenta"), ("W", "Weiß|Whites"), ("N", "Neutral|Neutrals"), ("K", "Schwarz|Blacks")]
@adj("selcol", "Selektive Farbkorrektur|Selective colour", [P("rng", "Farbe|Colour", "R", kind="choice", opts=SEL), P("c", "Cyan", 0., -1, 1), P("m", "Magenta", 0., -1, 1), P("y", "Gelb|Yellow", 0., -1, 1), P("k", "Schwarz|Black", 0., -1, 1), P("rel", "Relativ|Relative", True, kind="bool")], C_COL)
def selcol(a, p, c):
    a = clip01(a); mx, mn = mx3(a), mn3(a); md = a.sum(2) - mx - mn; q = p["rng"]; R, G, B = a[..., 0], a[..., 1], a[..., 2]
    if q in "RGB": w = np.where(np.argmax(a, 2) == "RGB".index(q), mx - md, 0)
    elif q in "CMY": w = np.where(np.argmin(a, 2) == "CMY".index(q), md - mn, 0)
    elif q == "W": w = np.clip(mn * 2 - 1, 0, 1)
    elif q == "K": w = np.clip(1 - mx * 2, 0, 1)
    else: w = 1 - np.abs(mx - .5) - np.abs(mn - .5)
    ink = 1 - a; d = np.array([p["c"], p["m"], p["y"]], F); t = (d + 1) * (p["k"] + 1) - 1 if p["rel"] else d + p["k"]; dv = t * (ink if p["rel"] else 1); return clip01(1 - clip01(ink + dv * w[..., None])).astype(F)
@adj("chmix", "Kanalmixer|Channel mixer", [P(o + i, f"{o} ← {i}", 1. if o == i else 0., -2, 2) for o in "RGB" for i in "RGBK"], C_COL)
def chmix(a, p, c):
    m = np.array([[p[o + i] for i in "RGB"] for o in "RGB"], F); return cv2.transform(a, m) + np.array([p[o + "K"] for o in "RGB"], F)
@adj("bw", "Schwarzweiß|Black & white", [P(k, l, d, -2, 3) for k, l, d in (("r", "Rot|Red", .4), ("y", "Gelb|Yellow", .6), ("g", "Grün|Green", .4), ("c", "Cyan", .6), ("b", "Blau|Blue", .2), ("m", "Magenta", .8))], C_COL)
def bw(a, p, c):
    mx, mn = mx3(a), mn3(a); md = a.sum(2) - mx - mn; ix, im = np.argmax(a, 2), np.argmin(a, 2)
    pr = np.array([p["r"], p["g"], p["b"]], F)[ix]; se = np.array([p["c"], p["m"], p["y"]], F)[im]; g = mn + (mx - md) * pr + (md - mn) * se; return np.repeat(np.maximum(g, 0)[..., None], 3, 2).astype(F)
@adj("splittone", "Teiltonung|Split toning", [P("hh", "Lichter Farbton|Highlights hue", 40., 0, 360), P("hs", "Lichter Sättigung|Highlights saturation", .3, 0, 1), P("sh", "Schatten Farbton|Shadows hue", 220., 0, 360), P("ss", "Schatten Sättigung|Shadows saturation", .3, 0, 1), P("bal", "Balance", 0., -1, 1)], C_COL)
def splittone(a, p, c):
    l = clip01(lum3(a)); t = smooth(.5 - .5 + p["bal"] * -.4, 1 + p["bal"] * -.4, l); f = lambda h: hsl2rgb(np.full((1, 1), h / 360, F), np.ones((1, 1), F), np.full((1, 1), .5, F))[0, 0]
    th, ts = f(p["hh"]), f(p["sh"]); w = 4 * l * (1 - l); return a + ((th - th @ LUM) * p["hs"] * t + (ts - ts @ LUM) * p["ss"] * (1 - t)) * w * .5
@adj("lensfilter", "Fotofilter|Lens filter", [P("col", "Farbe|Colour", [1., .6, .1], kind="color"), P("d", "Dichte|Optical density", .35, 0, 1), P("keep", "Luminosität erhalten|Preserve luminosity", True, kind="bool")], C_COL)
def lensfilter(a, p, c):
    k = np.array(p["col"][:3], F); r = a * (1 - p["d"] + p["d"] * k); return r * np.clip(lum3(a) / np.maximum(lum3(r), 1e-4), 0, 8) if p["keep"] else r
@adj("colbal", "Farbbalance|Colour balance", [P(r + k, f"{ln}: {kn}", 0., -1, 1) for r, ln in (("s", "Schatten|Shadows"), ("m", "Mitteltöne|Midtones"), ("h", "Lichter|Highlights")) for k, kn in (("r", "Cyan–Rot"), ("g", "Magenta–Grün"), ("b", "Gelb–Blau"))] + [P("keep", "Luminosität erhalten|Preserve luminosity", True, kind="bool")], C_COL)
def colbal(a, p, c):
    l = clip01(lum3(a)); w = {"s": (1 - l) ** 2, "h": l * l, "m": 4 * l * (1 - l)}; r = a.copy()
    for k in "smh":
        v = np.array([p[k + "r"], p[k + "g"], p[k + "b"]], F)
        if v.any(): r = r + w[k] * v * .3
    r = np.maximum(r, 0); return r * np.clip(lum3(a) / np.maximum(lum3(r), 1e-4), 0, 8) if p["keep"] else r
@adj("gradmap", "Verlaufsumsetzung|Gradient map", [P("g", "Verlauf|Gradient", [[0, [.02, .02, .15]], [.5, [.7, .2, .3]], [1, [1, .9, .6]]], kind="gradient")], C_COL)
def gradmap(a, p, c): return pick(lum(a), grad_table(p["g"]))[..., :3]
@adj("posterize", "Posterisieren|Posterise", [P("n", "Stufen|Levels", 4, 2, 64, "int")], C_FX)
def posterize(a, p, c): n = p["n"]; return np.minimum(np.floor(clip01(a) * n), n - 1) / F(n - 1)
@adj("threshold", "Schwellenwert|Threshold", [P("t", "Schwelle|Threshold", .5, 0, 1)], C_FX)
def threshold(a, p, c): return np.repeat((lum3(a) >= p["t"]).astype(F), 3, 2)
@adj("invert", "Umkehren|Invert", [], C_FX)
def invert(a, p, c): return 1 - a
@adj("normals", "Normalen|Normals", [P("fx", "X spiegeln|Flip X", False, kind="bool"), P("fy", "Y spiegeln|Flip Y", False, kind="bool"), P("s", "Stärke|Strength", 1., 0, 4)], C_FX)
def normals(a, p, c):
    n = a * 2 - 1; n = n * np.array([(-1 if p["fx"] else 1) * p["s"], (-1 if p["fy"] else 1) * p["s"], 1], F); return n / np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-4) * .5 + .5
_cube = {}
def load_cube(path):
    k = (path, os.path.getmtime(path))
    if k in _cube: return _cube[k]
    n3 = n1 = 0; lo, hi = [0, 0, 0], [1, 1, 1]; v = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for ln in f:
            q = ln.split()
            if not q or q[0].startswith("#"): continue
            if q[0] == "LUT_3D_SIZE": n3 = int(q[1])
            elif q[0] == "LUT_1D_SIZE": n1 = int(q[1])
            elif q[0] == "DOMAIN_MIN": lo = list(map(float, q[1:4]))
            elif q[0] == "DOMAIN_MAX": hi = list(map(float, q[1:4]))
            elif q[0][0] in "-.0123456789" and len(q) >= 3: v.append([float(z) for z in q[:3]])
    v = np.array(v, F)
    if n3 and 2 <= n3 <= 129 and len(v) == n3**3: r = ("3", v.reshape(n3, n3, n3, 3), lo, hi)
    elif n1 and len(v) == n1: r = ("1", v, lo, hi)
    else: raise ValueError(T("Keine gültige .cube-Datei|Not a valid .cube file"))
    _cube.clear(); _cube[k] = r; return r
def lut3d(a, t):
    """tetraedrische Interpolation; t[b,g,r]"""
    n = t.shape[0]; x = clip01(a) * (n - 1); i = np.minimum(x.astype(np.int32), n - 2); f = x - i; sh = a.shape[:2]; T1 = t.reshape(-1, 3)
    ix = lambda d: T1[(i[..., 2] + d[2]) * n * n + (i[..., 1] + d[1]) * n + i[..., 0] + d[0]]
    o = np.argsort(-f, 2, kind="stable"); fs = np.take_along_axis(f, o, 2); e = np.eye(3, dtype=np.int32); d1 = e[o[..., 0]]; d2 = d1 + e[o[..., 1]]; g = lambda d: ix(np.moveaxis(d, -1, 0))
    return (ix((0, 0, 0)) * (1 - fs[..., :1]) + g(d1) * (fs[..., :1] - fs[..., 1:2]) + g(d2) * (fs[..., 1:2] - fs[..., 2:]) + ix((1, 1, 1)) * fs[..., 2:]).astype(F)
@adj("lut", "LUT (.cube)", [P("file", "Datei|File", "", kind="file", opts=["*.cube"]), P("amt", "Stärke|Strength", 1., 0, 1)], C_PRO)
def lut(a, p, c):
    if not p["file"] or not os.path.exists(p["file"]): return a
    k, t, lo, hi = load_cube(p["file"]); x = (a - np.array(lo, F)) / np.maximum(np.array(hi, F) - np.array(lo, F), 1e-6)
    r = lut3d(x, t) if k == "3" else np.dstack([np.interp(x[..., i], np.linspace(0, 1, len(t)), t[:, i]) for i in range(3)]).astype(F); return a + (r - a) * p["amt"]
@adj("softproof", "Druckvorschau|Soft proof", [P("file", "Profil (leer = FOGRA39)|Profile (empty = FOGRA39)", "", kind="file", opts=["*.icc *.icm"]), P("bpc", "Tiefenkompensierung|Black point compensation", True, kind="bool"), P("gamut", "Farbumfangwarnung|Gamut check", False, kind="bool")], C_PRO)
def softproof(a, p, c):
    from .color import proof; return proof(a, p["file"], p["bpc"], p["gamut"])
@adj("ocio", "OpenColorIO", [P("cfg", "Konfiguration (leer = ACES eingebaut)|Config (empty = built-in ACES)", "", kind="file", opts=["*.ocio *.ocioz"]), P("src", "Quelle|Source", "", kind="text"), P("dst", "Ziel|Destination", "", kind="text")], C_PRO, space="raw")
def ocio(a, p, c):
    if not p["src"] or not p["dst"]: return a
    import PyOpenColorIO as O
    cf = O.Config.CreateFromFile(p["cfg"] or "ocio://default"); r = np.ascontiguousarray(a, F).copy(); cf.getProcessor(p["src"], p["dst"]).getDefaultCPUProcessor().applyRGB(r); return r
# ---------------------------------------------------------------- Astro-Tonung
def mtf(m, x): x = clip01(x); return ((m - 1) * x) / ((2 * m - 1) * x - m)
def mtf_for(med, target): med = min(max(med, 1e-6), .999); return (med * (target - 1)) / (2 * med * target - target - med) if abs(2 * med * target - target - med) > 1e-9 else .5
STR = [("basic", "Einfach|Basic"), ("asinh", "Arcsinh"), ("struct", "Strukturbetont|Structural"), ("log", "Logarithmisch|Logarithmic"), ("colour", "Farberhaltend|Colour preserving"), ("mtf", "Mitteltonfunktion|Midtone transfer")]
def _base(img): 
    """Himmelshintergrund und Streuung je Kanal aus dem kleinen Gesamtbild"""
    x = img.reshape(-1, 3); m = np.median(x, 0); s = 1.4826 * np.median(np.abs(x - m), 0) + 1e-6; return m, s
@adj("stretch", "Astro-Streckung|Astro tone stretch", [P("kind", "Art|Type", "asinh", kind="choice", opts=STR), P("amt", "Stärke|Amount", .5, 0, 1), P("bp", "Schwarzpunkt|Black point", 0., 0, .5), P("auto", "Automatik|Automatic", "off", kind="choice", opts=[("off", "Aus|Off"), ("linked", "Normalisiert|Normalised"), ("neutral", "Neutraler Hintergrund|Neutral background")]), P("bg", "Zielhelligkeit Himmel|Sky target", .18, .02, .5), P("hp", "Lichterschutz|Highlight protection", 0., 0, 1)], "Astro", space="raw")
def stretch(a, p, c):
    x = a
    if p["auto"] != "off":
        m, s = _base(c.stats() if c.stats else a); lo = np.maximum(m - 2.8 * s, 0)
        if p["auto"] == "linked": lo[:] = lo.min()
        x = np.maximum(x - lo, 0) / np.maximum(1 - lo, 1e-4); m2 = np.maximum((m - lo) / np.maximum(1 - lo, 1e-4), 1e-6)
        if p["auto"] == "neutral": x = np.maximum(x + (m2.mean() - m2), 0).astype(F)     # verschieben statt verstaerken: der Himmel wird neutral, Sternfarben bleiben
        md = float(m2.mean())
    else: x = np.maximum(x - p["bp"] * .2, 0) / (1 - p["bp"] * .2); md = None
    k = 10 ** (p["amt"] * 4); kind = p["kind"]; tg = p["bg"]
    def solve(f):   # Staerke so waehlen, dass der Himmel die Zielhelligkeit trifft
        lo, hi = 0., 6.
        for _ in range(40):
            q = (lo + hi) / 2
            if f(md, 10**q) < tg: lo = q
            else: hi = q
        return 10**q
    fa = lambda v, k: np.arcsinh(k * v) / np.arcsinh(k); fl = lambda v, k: np.log1p(k * v) / np.log1p(k); fb = lambda v, k: np.clip(v, 0, None) ** (1 / (1 + np.log10(k) * 1.2))
    f = fl if kind == "log" else fb if kind == "basic" else fa
    if kind == "mtf": mm = mtf_for(md, tg) if md is not None else 10 ** (-p["amt"] * 3 - .302); r = mtf(mm, x)
    else:
        if md is not None: k = solve(f)
        if kind == "colour": l = np.maximum(mx3(x, True) * .5 + lum3(x) * .5, 1e-7); r = x * (f(l, k) / l); mx = mx3(r, True); r = np.where(mx > 1, r / np.maximum(mx, 1), r)
        elif kind == "struct":
            l = np.maximum(lum(x), 0); b = gauss(l, max(12 * c.s, .5)); r = f(x, k); r = r + (f(l, k) - f(b, k))[..., None] * .6 * (1 - clip01(f(b, k)))[..., None]
        else: r = f(x, k)
    if p["hp"]: h = smooth(.6, 1.2, r); r = r - h * p["hp"] * .25 * np.maximum(r - .6, 0)
    r = np.clip(r, 0, 1).astype(F); return srgb2lin(r) if c.linear else r
@adj("nbmix", "Schmalband-Mischer|Narrowband mixer", [P("pal", "Palette", "SHO", kind="choice", opts=[(k, k) for k in ("SHO", "HOS", "HOO", "HSO", "OHS", "HaOIII", "Foraxx")]), P("oiii", "OIII verstärken|Boost OIII", 1., .2, 5), P("sii", "SII verstärken|Boost SII", 1., .2, 5), P("ha", "Ha verstärken|Boost Ha", 1., .2, 5), P("dual", "Dualband-Farbkamera|Dual band colour camera", True, kind="bool"), P("mag", "Grün dämpfen (SCNR)|Reduce green (SCNR)", 0., 0, 1)], "Astro", space="raw")
def nbmix(a, p, c):
    if p["dual"]: H = a[..., 0]; O = np.maximum(a[..., 1], a[..., 2]) * .5 + (a[..., 1] + a[..., 2]) * .25; S = H * .75 + O * .1
    else: S, H, O = a[..., 0], a[..., 1], a[..., 2]
    H, O, S = H * p["ha"], O * p["oiii"], S * p["sii"]; q = p["pal"]
    if q == "Foraxx": k = np.clip(O, 0, 1) ** (1 - np.clip(O, 0, 1)); r = [k * S + (1 - k) * H, (np.clip(O * H, 0, 1) ** (1 - np.clip(O * H, 0, 1))) * H + (1 - np.clip(O * H, 0, 1) ** (1 - np.clip(O * H, 0, 1))) * O, O]
    elif q == "HaOIII": r = [H, .25 * H + .75 * O, O]
    else: r = [{"S": S, "H": H, "O": O}[z] for z in q]
    r = np.dstack(r).astype(F)
    if p["mag"]: g = np.minimum(r[..., 1], (r[..., 0] + r[..., 2]) / 2); r[..., 1] += (g - r[..., 1]) * p["mag"]
    return r
@adj("scnr", "Grünstich entfernen (SCNR)|Remove green cast (SCNR)", [P("amt", "Stärke|Strength", 1., 0, 1)], "Astro", space="raw")
def scnr(a, p, c): r = a.copy(); g = np.minimum(a[..., 1], (a[..., 0] + a[..., 2]) / 2); r[..., 1] += (g - a[..., 1]) * p["amt"]; return r
@adj("tonecomp", "Tonwertkompression|Tone compression", [P("con", "Kontrast|Contrast", .3, -1, 1), P("gam", "Gamma", 1., .3, 3), P("hi", "Lichter stauchen|Compress highlights", 0., 0, 1), P("lift", "Geschützte Aufhellung|Protected lift", 0., 0, 1), P("poly", "Polynomkontrast|Polynomial contrast", 0., 0, 1)], "Astro")
def tonecomp(a, p, c):
    l = np.maximum(lum3(a), 1e-5); n = np.clip(l, 0, 1) ** (1 / p["gam"])
    n = n + p["con"] * (n * n * (3 - 2 * n) - n) if p["con"] > 0 else n + p["con"] * .7 * (n - .5); q = p["poly"]; n = n + q * (((n * (n * 6 - 15) + 10) * n**3) - n) * .8
    n = n + p["lift"] * .6 * n * (1 - n) ** 2; t = .5; h = p["hi"]; n = np.where(n > t, t + (n - t) / (1 + h * 1.6 * (n - t) * 2), n); return a * np.clip(n / l, 0, 50)
@adj("tint", "Farbaufnahme zuordnen|Map mono to colour", [P("col", "Farbe|Colour", [1., .15, .1], kind="color"), P("g", "Gewicht|Weight", 1., 0, 4)], "Astro", space="raw")
def tint(a, p, c): return lum3(a) * np.array(p["col"][:3], F) * p["g"]
@adj("solar", "Sonne einfärben|Solar false colour", [P("g", "Verlauf|Gradient", [[0, [0, 0, 0]], [.35, [.55, .08, 0]], [.7, [1, .5, .05]], [1, [1, 1, .8]]], kind="gradient"), P("inv", "Oberfläche umkehren|Invert surface", False, kind="bool")], "Astro")
def solar(a, p, c): l = clip01(lum(a)); return pick(1 - l if p["inv"] else l, grad_table(p["g"]))[..., :3]
# ------------------------------------------------ Farbe gezielt
HC0 = lambda: {k: [[0, .5], [1, .5]] for k in "HSL"}
def hue_curve(pts, n=1440):
    """glatte, am Farbkreis geschlossene Kurve durch Punkte (0..1, neutral = 0,5) -> Tabelle -1..1"""
    q = sorted({round(float(x) % 1, 4): float(y) for x, y in pts if 0 <= x < 1}.items()) or [(0., .5)]; q = [(x + k, y) for k in (-1, 0, 1) for x, y in q]; x = np.array([a for a, _ in q]); y = np.array([b for _, b in q]); t = np.linspace(0, 1, n)
    i = np.clip(np.searchsorted(x, t, "right") - 1, 0, len(x) - 2); u = (t - x[i]) / (x[i + 1] - x[i]); u = u * u * (3 - 2 * u); return ((y[i] + (y[i + 1] - y[i]) * u) * 2 - 1).astype(F)
@adj("huecurves", "Farbtonkurven|Hue curves", [P("hc", "Kurven|Curves", HC0(), kind="huecurve")], C_COL)
def huecurves(a, p, c):
    t = {k: hue_curve(v) for k, v in p["hc"].items() if any(abs(y - .5) > 1e-4 for _, y in v)}
    if not t: return a
    h, s, l = rgb2hsl(a); i = (h * 1439 + .5).astype(np.int32) % 1440; w = smooth(.02, .15, s) * smooth(.0, .06, l) * (1 - smooth(.97, 1., l)); H = h; S = s; L = l
    if "H" in t: H = h + t["H"][i] * w / 6
    if "S" in t: q = t["S"][i]; S = s * (1 + q * np.where(q > 0, 1.5 * w, 1))
    if "L" in t: q = t["L"][i] * w * np.minimum(s * 1.5, 1) * .7; L = l + np.where(q > 0, (1 - l) * q, l * q)
    return hsl2rgb(H, S, L)
def dominant(a, n=6):
    """auffaellige Farben eines Bildes: [[r,g,b], …], haeufigste zuerst"""
    k = max(1, int(math.sqrt(a.shape[0] * a.shape[1] / 20000))); x = cv2.resize(clip01(a[..., :3]).astype(F), None, fx=1 / k, fy=1 / k, interpolation=cv2.INTER_AREA); l = rgb2lab(x).reshape(-1, 3); ch = np.hypot(l[:, 1], l[:, 2]); q = l.copy(); q[:, 0] *= .45
    cv2.setRNGSeed(7); m = min(len(q), n * 3); _, lb, ce = cv2.kmeans(q, m, None, (3, 30, .2), 3, cv2.KMEANS_PP_CENTERS); lb = lb[:, 0]; z = [(np.sum(lb == i) / len(lb), ce[i] / [.45, 1, 1]) for i in range(m)]; z.sort(key=lambda t: -t[0] * (12 + np.hypot(*t[1][1:]))); o = []
    for w, v in z:
        if w > .002 and all(np.linalg.norm((v - u) * [.45, 1, 1]) > 17 for u in o): o.append(v)
        if len(o) == n: break
    return [[round(float(t), 4) for t in clip01(lab2rgb(np.array(v, F).reshape(1, 1, 3)))[0, 0]] for v in o]
@adj("swatches", "Bildfarben anpassen|Adjust image colours", [P("sw", "Farben des Bildes|Colours in the image", [], kind="swatches"), P("tol", "Reichweite|Range", .5, .1, 1)], C_COL)
def swatches(a, p, c):
    """sw: [[r,g,b, Farbton, Saettigung, Helligkeit], …] – jede Farbe wird weich um sich herum veraendert"""
    z = [q for q in p["sw"] if any(q[3:6])]
    if not z: return a
    l = rgb2lab(a); W = 0; dh = ds = dl = 0; al = [rgb2lab(np.array(q[:3], F).reshape(1, 1, 3))[0, 0] for q in p["sw"]]; g = 1 / (2 * (10 + 34 * p["tol"]) ** 2)
    for q, v in zip(p["sw"], al):
        w = np.exp(-(((l[..., 0] - v[0]) * .4) ** 2 + (l[..., 1] - v[1]) ** 2 + (l[..., 2] - v[2]) ** 2) * g); W = W + w
        if any(q[3:6]): dh, ds, dl = dh + w * q[3], ds + w * q[4], dl + w * q[5]
    W = np.maximum(W, 1); t = np.deg2rad(dh / W); k = 1 + ds / W; co, si = np.cos(t) * k, np.sin(t) * k; dl = dl / W; L = l[..., 0]; return clip01(lab2rgb(np.dstack([L + np.where(dl > 0, (100 - L) * dl, L * dl) * .6, l[..., 1] * co - l[..., 2] * si, l[..., 1] * si + l[..., 2] * co])))
def labstat(a, w=None):
    """Mittelwert und Streuung in Lab (w = Gewicht)"""
    l = rgb2lab(a[..., :3]).reshape(-1, 3).astype(float); w = np.ones(len(l)) if w is None else np.asarray(w, float).reshape(-1); s = max(w.sum(), 1e-6); m = (l * w[:, None]).sum(0) / s; return [round(float(v), 3) for v in [*m, *np.sqrt((((l - m) ** 2) * w[:, None]).sum(0) / s)]]
@adj("match", "Farbstimmung angleichen|Match colours", [P("amt", "Stärke|Strength", .8, 0, 1), P("lig", "Helligkeit|Lightness", .7, 0, 1), P("con", "Kontrast|Contrast", .5, 0, 1), P("col", "Farbe|Colour", 1., 0, 1), P("src", "", [50, 0, 0, 20, 10, 10], kind="data"), P("ref", "", [50, 0, 0, 20, 10, 10], kind="data")], C_COL)
def match(a, p, c):
    s, r = p["src"], p["ref"]
    if list(s) == list(r) or not p["amt"]: return a
    l = rgb2lab(a); o = []
    for i in range(3):
        k = np.clip((r[i + 3] + 2) / (s[i + 3] + 2), .5, 2.); k = 1 + (k - 1) * (p["con"] if i == 0 else p["col"] * .6); o.append((l[..., i] - s[i]) * k + s[i] + (r[i] - s[i]) * (p["lig"] if i == 0 else p["col"]))
    o[0] = np.clip(o[0], 0, 100); b = clip01(lab2rgb(np.dstack(o))); return a + (b - a) * F(p["amt"])
@adj("negative", "Filmnegativ umwandeln|Convert film negative", [P("kind", "Film", "col", kind="choice", opts=[("col", "Farbnegativ|Colour negative"), ("bw", "Schwarzweiß|Black & white")]), P("exp", "Helligkeit|Brightness", 0., -1, 1), P("con", "Kontrast|Contrast", .5, 0, 1), P("warm", "Kalt – warm|Cool – warm", 0., -1, 1), P("clip", "Tonwerte beschneiden|Clip ends", .3, 0, 2)], C_TON, space="lin")
def negative(a, p, c):
    """Dichte statt einfacher Umkehrung: die orange Maske faellt je Kanal heraus"""
    s = np.maximum(c.stats() if c.stats else a, 1e-4).reshape(-1, 3); lo, hi = np.percentile(s, [p["clip"], 100 - p["clip"]], axis=0); a = np.maximum(a, 1e-5)
    if p["kind"] == "bw": a = lum3(a).repeat(3, 2); lo[:] = lo.mean(); hi[:] = hi.mean()
    x = (np.log(hi) - np.log(a)) / np.maximum(np.log(hi) - np.log(lo), .05); x = np.clip(x, 0, 1.2).astype(F); g = 2. ** (-p["exp"]) * 1.15; k = np.array([1 / (1 + .25 * p["warm"]), 1, 1 + .25 * p["warm"]], F); x = np.power(x, g * k); q = clip01(x); x = x + (q * q * (3 - 2 * q) - q) * p["con"]; return srgb2lin(np.maximum(x, 0).astype(F))
