"""Filter. f(rgba float32 (Farbe unmultipliziert, Alpha), params, ctx) -> rgba. Alle auch als Live-Filterebene nutzbar.
Radien sind in Pixeln bei 100 % angegeben und werden mit ctx.s skaliert; pad = benoetigter Rand; glob = braucht das ganze Bild."""
from .base import *
from . import adjust
C_BL, C_SH, C_NO, C_DI, C_CO, C_AS, C_EF = "Weichzeichnen|Blur", "Schärfen|Sharpen", "Rauschen|Noise", "Verzerren|Distort", "Farbe & Licht|Colour & light", "Astro", "Effekte|Effects"
R_ = lambda d, hi=250, l="Radius": P("r", l, d, 0, hi)
AMT = lambda d=1., hi=1., l="Stärke|Strength": P("amt", l, d, 0, hi)
def px(k="r", m=3): return lambda p: int(np.ceil(p.get(k, 0) * m)) + 3
def pm(f):
    """Filter auf vormultiplizierter Farbe rechnen, damit an Kanten nichts ausblutet"""
    def g(a, p, c):
        if c.out is None and a[..., 3].min() > .9999 or c.out is not None and a[::16, ::16, 3].min() > .9999 and a[..., 3].min() > .9999: r = f(a, p, c); r[..., 3] = np.clip(r[..., 3], 0, 1); return r
        q = a.copy(); q[..., :3] *= a[..., 3:]; r = f(q, p, c).copy(); r[..., 3] = np.clip(r[..., 3], 0, 1); r[..., :3] /= np.maximum(r[..., 3:], 1e-4); return r
    return g
def rgbonly(f):
    def g(a, p, c): return np.dstack([f(np.ascontiguousarray(a[..., :3]), p, c), a[..., 3]]).astype(F)
    return g
# --- Weichzeichnen
@flt("gauss", "Gaußscher Weichzeichner|Gaussian blur", [R_(5., 500)], C_BL, px())
@pm
def f_gauss(a, p, c): return gauss(a, p["r"] * c.s)
@flt("box", "Feld-Weichzeichner|Box blur", [R_(5.)], C_BL, px())
@pm
def f_box(a, p, c): k = 2 * int(round(p["r"] * c.s)) + 1; return cv2.blur(a, (k, k), borderType=cv2.BORDER_REPLICATE)
@flt("median", "Median", [R_(2., 50)], C_BL, px())
@pm
def f_median(a, p, c): return med(a, p["r"] * c.s)
def med(a, r):
    r = int(round(r))
    if r < 1: return a.copy()
    if r <= 2: return np.dstack([cv2.medianBlur(np.ascontiguousarray(a[..., i]), 2 * r + 1) for i in range(a.shape[2])])
    sc = min(1., 7 / r); q = (np.clip(a, 0, 1) * 255 + .5).astype(np.uint8); base = cv2.medianBlur(q, 2 * min(r, 60) + 1) if q.shape[2] in (1, 3, 4) else q
    return cv2.GaussianBlur(base.astype(F) / 255, (0, 0), .7).reshape(a.shape)
@flt("bilateral", "Bilateral", [R_(5., 60), P("tol", "Toleranz|Tolerance", .15, .01, 1)], C_BL, px())
@rgbonly
def f_bilateral(a, p, c): 
    r = max(p["r"] * c.s, .6); return surface(a, r, p["tol"])
def surface(a, r, tol):
    if r <= 6: return cv2.bilateralFilter(a, 0 if r < 3 else int(r * 2) | 1, tol, r, borderType=cv2.BORDER_REPLICATE)
    return guided(lum(a), a, r, (tol * .6) ** 2)
@flt("motion", "Bewegungsunschärfe|Motion blur", [R_(20., 400), P("ang", "Winkel|Angle", 0., -180, 180)], C_BL, px(m=1.5))
@pm
def f_motion(a, p, c):
    n = max(1, int(round(p["r"] * c.s * 2)) | 1); k = np.zeros((n, n), F); t = np.deg2rad(p["ang"]); m = n // 2; cv2.line(k, (int(round(m - np.cos(t) * m)), int(round(m + np.sin(t) * m))), (int(round(m + np.cos(t) * m)), int(round(m - np.sin(t) * m))), 1, 1, cv2.LINE_AA); return cv2.filter2D(a, -1, k / k.sum(), borderType=cv2.BORDER_REPLICATE)
CEN = [P("cx", "Mitte X|Centre X", .5, 0, 1), P("cy", "Mitte Y|Centre Y", .5, 0, 1)]
def grid(a, c):
    if c.out: x0, y0, x1, y1 = c.out; return np.meshgrid(np.arange(x0, x1, dtype=F), np.arange(y0, y1, dtype=F))
    h, w = a.shape[:2]; return np.meshgrid(np.arange(w, dtype=F) + c.x0, np.arange(h, dtype=F) + c.y0)
def upfield(d, c):
    """grobes Verschiebungsfeld (ganzes Bild) auf den gebrauchten Ausschnitt bringen"""
    x0, y0, x1, y1 = c.out or (c.x0, c.y0, c.x0 + c.w, c.y0 + c.h); kx, ky = d.shape[1] / c.w, d.shape[0] / c.h; A = np.array([[kx, 0, (x0 + .5) * kx - .5], [0, ky, (y0 + .5) * ky - .5]]); return cv2.warpAffine(d.astype(F), A, (x1 - x0, y1 - y0), flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
def remap(a, x, y, c, border=cv2.BORDER_REPLICATE):
    return cv2.remap(a, (x - c.x0).astype(F), (y - c.y0).astype(F), cv2.INTER_CUBIC, borderMode=border)
@flt("radial", "Radiale Unschärfe|Radial blur", [P("ang", "Drehung|Angle", 10., 0, 180), P("zoom", "Zoom", 0., 0, 1)] + CEN, C_BL, glob=True, rm=True)
@pm
def f_radial(a, p, c):
    x, y = grid(a, c); cx, cy = p["cx"] * c.w, p["cy"] * c.h; out = np.zeros((*x.shape, 4), F); n = 24
    for i in range(n):
        t = (i / (n - 1) - .5); th = np.deg2rad(p["ang"]) * t; z = 1 + p["zoom"] * t * .5; co, si = np.cos(th) * z, np.sin(th) * z; out += cv2.remap(a, (cx + (x - cx) * co - (y - cy) * si - c.x0).astype(F), (cy + (x - cx) * si + (y - cy) * co - c.y0).astype(F), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return out / n
def disk(r):
    n = int(np.ceil(r)); y, x = np.mgrid[-n:n + 1, -n:n + 1]; k = np.clip(r + .5 - np.sqrt(x * x + y * y), 0, 1).astype(F); return k / k.sum()
def bokeh(a, r, blades=0, curve=1., rot=0, high=0):
    if r < .5: return a
    f = max(1, int(r // 24)); h, w = a.shape[:2]; q = cv2.resize(a, (max(8, w // f), max(8, h // f)), interpolation=cv2.INTER_AREA) if f > 1 else a; k = disk(r / f)
    if blades >= 3:
        n = k.shape[0] // 2; yy, xx = np.mgrid[-n:n + 1, -n:n + 1]; t = np.arctan2(yy, xx) + np.deg2rad(rot); m = np.pi / blades; e = np.cos(m) / np.cos((t % (2 * m)) - m); k = np.where(np.sqrt(xx**2 + yy**2) <= (r / f) * (e * curve + (1 - curve)) + .5, 1, 0).astype(F); k /= k.sum()
    if high: b = 1 + high * 12 * smooth(.75, 1, lum3(q[..., :3])); r1 = cv2.filter2D(q * b, -1, k, borderType=cv2.BORDER_REPLICATE) / cv2.filter2D(b.astype(F), -1, k, borderType=cv2.BORDER_REPLICATE)[..., None]
    else: r1 = cv2.filter2D(q, -1, k, borderType=cv2.BORDER_REPLICATE)
    return cv2.resize(r1, (w, h), interpolation=cv2.INTER_CUBIC) if f > 1 else r1
BLD = [P("blades", "Blendenlamellen (0 = rund)|Blades (0 = round)", 0, 0, 9, "int"), P("rot", "Drehung|Rotation", 0., 0, 180), P("bloom", "Lichter-Bokeh|Highlight bloom", .3, 0, 1)]
@flt("lens", "Objektivunschärfe|Lens blur", [R_(12., 100)] + BLD, C_BL, px(m=1.2))
@pm
def f_lens(a, p, c): return bokeh(a, p["r"] * c.s, p["blades"], 1, p["rot"], p["bloom"])
def layered(a, amount, rmax, p, n=6):
    """ortsabhaengige Unschaerfe: Stufen vorberechnen und ueberblenden"""
    rs = [rmax * (i / (n - 1)) ** 1.3 for i in range(n)]; lv = [a] + [bokeh(a, r, p.get("blades", 0), 1, p.get("rot", 0), p.get("bloom", 0)) for r in rs[1:]]
    t = np.clip(amount, 0, 1) ** (1 / 1.3) * (n - 1); i = np.minimum(t.astype(int), n - 2); f = (t - i)[..., None]; out = np.zeros_like(a)
    for j in range(n - 1):
        m = i == j
        if m.any(): out += np.where(m[..., None], lv[j] * (1 - f) + lv[j + 1] * f, 0)
    return out.astype(F)
@flt("dof", "Schärfentiefe|Depth of field", [R_(20., 100), P("mode", "Form|Mode", "ell", kind="choice", opts=[("ell", "Elliptisch|Elliptical"), ("tilt", "Tilt-Shift")]), P("size", "Schärfezone|Focus area", .2, 0, 1), P("fall", "Übergang|Falloff", .3, .01, 1), P("ang", "Winkel|Angle", 0., -90, 90)] + CEN + BLD, C_BL, px(m=1.3))
@pm
def f_dof(a, p, c):
    x, y = grid(a, c); m = max(c.w, c.h); dx, dy = (x - p["cx"] * c.w) / m, (y - p["cy"] * c.h) / m; t = np.deg2rad(p["ang"]); d = np.hypot(dx, dy) if p["mode"] == "ell" else np.abs(-dx * np.sin(t) + dy * np.cos(t)); return layered(a, smooth(p["size"] / 2, p["size"] / 2 + p["fall"], d), p["r"] * c.s, p)
@flt("depthblur", "Tiefenunschärfe (KI-Tiefe)|Depth blur (AI depth)", [R_(18., 100), P("focus", "Fokustiefe|Focus depth", .8, 0, 1), P("range", "Schärfebereich|Focus range", .15, 0, 1)] + BLD, C_BL, px(m=1.3))
@pm
def f_depthblur(a, p, c):
    d = c.layer.aux_region("depth", c, a.shape[:2]) if c.layer is not None else None
    if d is None: return a if c.out is None else a[c.out[1] - c.y0:c.out[3] - c.y0, c.out[0] - c.x0:c.out[2] - c.x0]
    e = np.abs(d - p["focus"]) - p["range"] / 2; return layered(a, np.clip(e / .5, 0, 1), p["r"] * c.s, p)
@flt("maxblur", "Maximum|Maximum blur", [R_(3., 60), P("circ", "Kreisförmig|Circular", True, kind="bool")], C_BL, px(m=1))
@pm
def f_max(a, p, c): return cv2.dilate(a, morph(p["r"] * c.s, p["circ"]))
@flt("minblur", "Minimum|Minimum blur", [R_(3., 60), P("circ", "Kreisförmig|Circular", True, kind="bool")], C_BL, px(m=1))
@pm
def f_min(a, p, c): return cv2.erode(a, morph(p["r"] * c.s, p["circ"]))
def morph(r, circ=True): n = 2 * int(round(r)) + 1; return cv2.getStructuringElement(cv2.MORPH_ELLIPSE if circ else cv2.MORPH_RECT, (n, n))
@flt("glow", "Diffuses Leuchten|Diffuse glow", [R_(20.), P("thr", "Schwelle|Threshold", .5, 0, 1), AMT(.5)], C_BL, px())
@rgbonly
def f_glow(a, p, c): b = gauss(clip01(a) * smooth(p["thr"] - .2, p["thr"] + .3, lum3(a)), p["r"] * c.s); return 1 - (1 - clip01(a)) * (1 - clip01(b * p["amt"] * 1.5))
@flt("custom", "Eigener Faltungskern|Custom blur", [P("m", "Matrix 5×5", [0, 0, 0, 0, 0, 0, 0, -1, 0, 0, 0, -1, 5, -1, 0, 0, 0, -1, 0, 0, 0, 0, 0, 0, 0], kind="matrix")], C_BL, lambda p: 6)
@rgbonly
def f_custom(a, p, c): k = np.array(p["m"], F).reshape(5, 5); s = k.sum(); return cv2.filter2D(a, -1, k / (s if abs(s) > 1e-6 else 1), borderType=cv2.BORDER_REPLICATE)
# --- Schaerfen
@flt("usm", "Unscharf maskieren|Unsharp mask", [R_(2., 100), P("amt", "Stärke|Factor", .8, 0, 4), P("thr", "Schwelle|Threshold", 0., 0, .3)], C_SH, px())
@rgbonly
def f_usm(a, p, c):
    l = lum3(a); d = l - gauss(l, p["r"] * c.s); t = p["thr"]
    if t: d = d * smooth(t * .5, t * 1.5 + 1e-4, np.abs(d))
    return a + d * p["amt"]
@flt("clarity", "Klarheit|Clarity", [AMT(.4), P("r", "Radius", 40., 5, 200)], C_SH, px(m=2))
@rgbonly
def f_clarity(a, p, c):
    l = lum(a); r = max(p["r"] * c.s, 1); b = guided(l, l, r, .012); d = l - b; m = 4 * clip01(l) * (1 - clip01(l)); n = l + d * p["amt"] * 1.4 * (.4 + .6 * m); return a * (np.maximum(n, 0) / np.maximum(l, 1e-4))[..., None]
@flt("hipass", "Hochpass|High pass", [R_(3., 100), P("mono", "Monochrom|Monochrome", True, kind="bool")], C_SH, px())
@rgbonly
def f_hipass(a, p, c): b = lum3(a) if p["mono"] else a; d = b - gauss(b, p["r"] * c.s); return np.broadcast_to(clip01(d + .5), a.shape).astype(F)
@flt("deconv", "Entfaltung (Richardson-Lucy)|Deconvolution (Richardson-Lucy)", [P("r", "Unschärferadius|PSF radius", 1.4, .3, 8), P("n", "Durchläufe|Iterations", 8, 1, 40, "int"), P("ring", "Ringe vermeiden|Deringing", .5, 0, 1)], C_SH, lambda p: int(p["r"] * 12) + 8)
@rgbonly
def f_deconv(a, p, c):
    r = p["r"] * c.s
    if r < .3: return a
    l = np.maximum(lum(a), 1e-5); e = l.copy(); k = (2 * int(r * 3) + 3,) * 2; g = lambda x: cv2.GaussianBlur(x, k, r, borderType=cv2.BORDER_REPLICATE)
    for _ in range(p["n"]): e = e * np.clip(g(l / np.maximum(g(e), 1e-5)), .5, 2)
    if p["ring"]:
        n = morph(max(1, r)); lo, hi = cv2.erode(l, n), cv2.dilate(l, n); e2 = np.clip(e, lo, hi); e = e + (e2 - e) * p["ring"]
    return a * (e / l)[..., None]
# --- Rauschen
@flt("denoise", "Rauschen entfernen (klassisch)|Denoise (classic)", [P("l", "Luminanz|Luminance", .3, 0, 1), P("c", "Farbe|Colour", .5, 0, 1), P("d", "Details", .5, 0, 1)], C_NO, lambda p: 24)
@rgbonly
def f_denoise(a, p, c):
    y = cv2.cvtColor(a, cv2.COLOR_RGB2YCrCb); l = y[..., 0]
    if p["c"]: y[..., 1:] = guided(gauss(l, 1), np.ascontiguousarray(y[..., 1:]), max(8 * c.s, 1), (.02 + .15 * p["c"]) ** 2 * .3)
    if p["l"]:
        s = .02 + .12 * p["l"]; b = cv2.bilateralFilter(np.ascontiguousarray(l), 7, s, 3 * max(c.s, .4)); y[..., 0] = b + (l - b) * p["d"] * .5
    return cv2.cvtColor(y, cv2.COLOR_YCrCb2RGB)
@flt("addnoise", "Rauschen hinzufügen|Add noise", [AMT(.1), P("mono", "Monochrom|Monochrome", True, kind="bool"), P("size", "Korngröße|Grain size", 1., 1, 10)], C_NO)
@rgbonly
def f_addnoise(a, p, c):
    h, w = a.shape[:2]; n = [value_noise(Ctx(s=1, x0=c.x0, y0=c.y0), (h, w), max(p["size"] * c.s, 1) * .9, 90 + i, 1) - .5 for i in range(1 if p["mono"] else 3)]; n = np.dstack(n * (3 if p["mono"] else 1)); l = clip01(lum3(a)); return a + n * p["amt"] * (.35 + 2.6 * l * (1 - l))
@flt("diffuse", "Streuung|Diffuse", [R_(5., 60)], C_NO, px(m=1.2))
def f_diffuse(a, p, c):
    x, y = grid(a, c); h, w = a.shape[:2]; k = Ctx(s=1, x0=c.x0, y0=c.y0); return remap(a, x + (value_noise(k, (h, w), 1, 5, 1) - .5) * 2 * p["r"] * c.s, y + (value_noise(k, (h, w), 1, 6, 1) - .5) * 2 * p["r"] * c.s, c)
@flt("dust", "Staub & Kratzer|Dust & scratches", [R_(3., 30), P("tol", "Toleranz|Tolerance", .08, 0, .5)], C_NO, px(m=1.5))
@rgbonly
def f_dust(a, p, c): m = med(a, max(1, p["r"] * c.s)); d = np.abs(a - m).max(2, keepdims=True); return a + (m - a) * smooth(p["tol"] * .7, p["tol"] * 1.3 + 1e-4, d)
@flt("fft", "Muster entfernen (FFT)|Remove pattern (FFT denoise)", [P("thr", "Empfindlichkeit|Sensitivity", .5, 0, 1), P("keep", "Grobes Bild schützen|Protect low frequencies", .08, .01, .4)], C_NO, glob=True)
@rgbonly
def f_fft(a, p, c):
    out = np.empty_like(a); h, w = a.shape[:2]; fy = np.fft.fftfreq(h)[:, None]; fx = np.fft.rfftfreq(w)[None]; r = np.sqrt(fx * fx + fy * fy)
    def one(i):
        f = np.fft.rfft2(a[..., i]); m = np.log1p(np.abs(f)).astype(F); b = cv2.medianBlur(m, 5); d = m - gauss(b, 6); t = 4.5 - 3.6 * p["thr"]; k = (d > t) & (r > p["keep"] * .5) & (fx * w > 1.5); k = cv2.GaussianBlur(cv2.dilate(k.astype(F), np.ones((3, 3))), (0, 0), 1); out[..., i] = np.fft.irfft2(f * (1 - np.clip(k * 1.5, 0, 1)), s=(h, w))
    import concurrent.futures as cf
    with cf.ThreadPoolExecutor(3) as e: list(e.map(one, range(3)))
    return out
# --- Verzerren
def _rad(a, p, c): x, y = grid(a, c); cx, cy = p["cx"] * c.w, p["cy"] * c.h; dx, dy = x - cx, y - cy; return x, y, cx, cy, dx, dy, np.hypot(dx, dy)
@flt("twirl", "Wirbel|Twirl", [P("ang", "Winkel|Angle", 90., -720, 720), P("rad", "Radius", .5, .01, 1)] + CEN, C_DI, glob=True, rm=True)
def f_twirl(a, p, c): x, y, cx, cy, dx, dy, r = _rad(a, p, c); R = p["rad"] * min(c.w, c.h); t = np.deg2rad(p["ang"]) * np.clip(1 - r / R, 0, 1) ** 2; return remap(a, cx + dx * np.cos(t) - dy * np.sin(t), cy + dx * np.sin(t) + dy * np.cos(t), c)
@flt("sphere", "Sphärisch|Spherical", [P("k", "Intensität|Intensity", .5, -1, 1), P("rad", "Radius", .5, .01, 1)] + CEN, C_DI, glob=True, rm=True)
def f_sphere(a, p, c): x, y, cx, cy, dx, dy, r = _rad(a, p, c); R = p["rad"] * min(c.w, c.h); q = np.clip(r / R, 0, 1); e = np.where(r < R, q ** abs(p["k"]) if p["k"] >= 0 else 1 / np.maximum(q, .02) ** (abs(p["k"]) * (1 - q)), 1); return remap(a, cx + dx * e, cy + dy * e, c)
@flt("pinch", "Einschnüren / Aufblasen|Pinch / punch", [P("k", "Intensität|Intensity", .5, -1, 1), P("rad", "Radius", .5, .01, 1)] + CEN, C_DI, glob=True, rm=True)
def f_pinch(a, p, c): x, y, cx, cy, dx, dy, r = _rad(a, p, c); R = p["rad"] * min(c.w, c.h); q = np.clip(1 - r / R, 0, 1); e = 1 + p["k"] * q * q * (1 if p["k"] > 0 else .8); return remap(a, cx + dx * e, cy + dy * e, c)
@flt("ripple", "Kräuselung|Ripple", [P("amp", "Stärke|Intensity", 8., 0, 100), P("wave", "Wellenlänge|Wavelength", 40., 4, 400), P("mode", "Art|Type", "circ", kind="choice", opts=[("circ", "Kreisförmig|Circular"), ("lin", "Wellen|Waves")])] + CEN, C_DI, lambda p: int(p["amp"]) + 4)
def f_ripple(a, p, c):
    x, y, cx, cy, dx, dy, r = _rad(a, p, c); A, W = p["amp"] * c.s, p["wave"] * c.s
    if p["mode"] == "lin": return remap(a, x + A * np.sin(2 * np.pi * y / W), y + A * np.sin(2 * np.pi * x / W), c)
    t = A * np.sin(2 * np.pi * r / W) / np.maximum(r, 1); return remap(a, x + dx * t, y + dy * t, c)
@flt("displace", "Versetzen (Ebene als Karte)|Displace (layer as map)", [P("amt", "Stärke|Strength", 30., -300, 300), P("soft", "Karte glätten|Smooth map", 4., 0, 50)], C_DI, lambda p: int(abs(p["amt"])) + 12)
def f_displace(a, p, c): l = gauss(lum(a[..., :3]), p["soft"] * c.s); gx, gy = cv2.Sobel(l, -1, 1, 0) , cv2.Sobel(l, -1, 0, 1); k = p["amt"] * c.s; x, y = grid(a, c); return remap(a, x + np.clip(gx * 4, -1, 1) * k, y + np.clip(gy * 4, -1, 1) * k, c)
@flt("lensdist", "Objektivverzerrung|Lens distortion", [P("k", "Verzeichnung|Distortion", 0., -1, 1), P("k2", "Randkorrektur|Edge correction", 0., -1, 1), P("scale", "Skalierung|Scale", 1., .5, 1.5)], C_DI, glob=True, rm=True)
def f_lensdist(a, p, c): x, y = grid(a, c); cx, cy = c.w / 2, c.h / 2; R = np.hypot(cx, cy); dx, dy = (x - cx) / R / p["scale"], (y - cy) / R / p["scale"]; r2 = dx * dx + dy * dy; e = 1 + .5 * p["k"] * r2 + .5 * p["k2"] * r2 * r2; return remap(a, cx + dx * e * R, cy + dy * e * R, c, cv2.BORDER_CONSTANT)
@flt("persp", "Perspektive|Perspective", [P("pts", "Eckpunkte|Corners", [[0, 0], [1, 0], [1, 1], [0, 1]], kind="points")], C_DI, glob=True, rm=True)
def f_persp(a, p, c):
    S = np.array([c.w, c.h], F); M = cv2.getPerspectiveTransform(np.array([[0, 0], [1, 0], [1, 1], [0, 1]], F) * S, np.array(p["pts"], F) * S); o = c.out or (0, 0, a.shape[1], a.shape[0]); M = np.array([[1, 0, -o[0]], [0, 1, -o[1]], [0, 0, 1]], float) @ M; q = a.copy(); q[..., :3] *= a[..., 3:]; r = cv2.warpPerspective(q, M, (o[2] - o[0], o[3] - o[1]), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT); r[..., 3] = clip01(r[..., 3]); r[..., :3] /= np.maximum(r[..., 3:], 1e-4); return r
MESH0 = lambda n=4: [[i / (n - 1), j / (n - 1)] for j in range(n) for i in range(n)]
def field(pts, w, h):
    """Gitter aus n x n Punkten -> glatte Rueckwaerts-Abbildung (iterative Umkehrung)"""
    n = int(round(len(pts) ** .5)); g = np.array(pts, F).reshape(n, n, 2); b = np.array(MESH0(n), F).reshape(n, n, 2); d = g - b; W, H = max(16, w // 8), max(16, h // 8)
    u, v = np.meshgrid(np.linspace(0, 1, W, dtype=F), np.linspace(0, 1, H, dtype=F)); dp = np.pad(d, ((2, 2), (2, 2), (0, 0)), mode="reflect", reflect_type="odd").astype(F); f = lambda x, y: cv2.remap(dp, x * (n - 1) + 2, y * (n - 1) + 2, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    x, y = u.copy(), v.copy()
    for _ in range(14): e = f(x, y); x, y = x + ((u - e[..., 0]) - x) * .8, y + ((v - e[..., 1]) - y) * .8
    return np.dstack([x - u, y - v]).astype(F)
@flt("mesh", "Gitterverzerrung|Mesh warp", [P("pts", "Gitterpunkte|Mesh nodes", MESH0(4), kind="points")], C_DI, glob=True, rm=True)
def f_mesh(a, p, c): d = upfield(field(p["pts"], c.w, c.h), c); x, y = grid(a, c); return remap(a, x + d[..., 0] * c.w, y + d[..., 1] * c.h, c, cv2.BORDER_CONSTANT)
@flt("liquify", "Verflüssigen|Liquify", [AMT(1., 2.)], C_DI, glob=True, rm=True)
def f_liquify(a, p, c):
    d = c.layer.aux.get("field") if c.layer is not None else None
    if d is None: return a if c.out is None else a[c.out[1] - c.y0:c.out[3] - c.y0, c.out[0] - c.x0:c.out[2] - c.x0]
    d = upfield(d, c) * p["amt"]; x, y = grid(a, c); return remap(a, x + d[..., 0] * c.w, y + d[..., 1] * c.h, c)
@flt("eq", "Formel|Equations", [P("fx", "x =", "x + 10*sin(y/20)", kind="text"), P("fy", "y =", "y", kind="text")], C_DI, glob=True, rm=True)
def f_eq(a, p, c): x, y = grid(a, c); s = c.s; v = dict(x=x / s, y=y / s, w=c.w / s, h=c.h / s); v["rx"], v["ry"] = v["x"] - v["w"] / 2, v["y"] - v["h"] / 2; v["r"], v["a"] = np.hypot(v["rx"], v["ry"]), np.arctan2(v["ry"], v["rx"]); return remap(a, np.broadcast_to(expr(p["fx"], v) * s, x.shape), np.broadcast_to(expr(p["fy"], v) * s, x.shape), c)
def expr(t, v):
    """sicherer Formelrechner (kein eval)"""
    import ast, operator as o
    B = {ast.Add: o.add, ast.Sub: o.sub, ast.Mult: o.mul, ast.Mod: np.mod, ast.Div: lambda a, b: a / np.where(np.abs(b) < 1e-9, 1e-9, b), ast.Pow: lambda a, b: np.sign(a) * np.abs(a) ** np.clip(b, -8, 8)}
    f1 = dict(sin=np.sin, cos=np.cos, tan=np.tan, abs=np.abs, sqrt=lambda x: np.sqrt(np.abs(x)), exp=lambda x: np.exp(np.clip(x, -50, 50)), log=lambda x: np.log(np.maximum(np.abs(x), 1e-9)), floor=np.floor, min=np.minimum, max=np.maximum, atan2=np.arctan2, clamp=lambda x: np.clip(x, 0, 1))
    def e(n):
        if isinstance(n, ast.Expression): return e(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)): return float(n.value)
        if isinstance(n, ast.Name) and (n.id in v or n.id in ("pi", "e")): return v.get(n.id, {"pi": np.pi, "e": np.e}.get(n.id))
        if isinstance(n, ast.BinOp) and type(n.op) in B: return B[type(n.op)](e(n.left), e(n.right))
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)): x = e(n.operand); return -x if isinstance(n.op, ast.USub) else x
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in f1 and not n.keywords: return f1[n.func.id](*[e(q) for q in n.args])
        raise ValueError(T("Formel nicht verstanden: |Cannot parse expression: ") + t)
    try: return e(ast.parse(t, mode="eval"))
    except SyntaxError: raise ValueError(T("Formel nicht verstanden: |Cannot parse expression: ") + t)
# --- Marionette und Licht
def _pc(q, i): return np.array([a[i] + 1j * a[i + 1] for a in q], np.complex128)
def puppet_map(v, src, dst, stiff=1.):
    """Ziel -> Quelle: Moving Least Squares (Schaefer u. a. 2006), Drehung mit oder ohne Groessenaenderung; v, src, dst komplex"""
    if len(src) == 0: return v
    if len(src) == 1: return v + (src[0] - dst[0])
    W = [1 / (np.abs(v - d) ** 2 + 1e-9) ** 1.25 for d in dst]; S = sum(W); p = sum(w * d for w, d in zip(W, dst)) / S; q = sum(w * s for w, s in zip(W, src)) / S
    M = sum(w * np.conj(d - p) * (s - q) for w, d, s in zip(W, dst, src)); N = sum(w * np.abs(d - p) ** 2 for w, d in zip(W, dst)) + 1e-12; M = M / N; R = M / np.maximum(np.abs(M), 1e-6); return q + (R * stiff + M * (1 - stiff)) * (v - p)
def pins_c(p, asp):
    """Stecknadeln [[Quelle x,y, Ziel x,y], …] (0..1) -> komplexe Punkte im Seitenverhaeltnis, auf Wunsch mit festem Rand"""
    q = [[a[0], a[1] / asp, a[2], a[3] / asp] for a in p["pins"]]
    if p.get("edge", True) and q: q += [[x, y / asp, x, y / asp] for x, y in ((0, 0), (.5, 0), (1, 0), (1, .5), (1, 1), (.5, 1), (0, 1), (0, .5))]
    return _pc(q, 0), _pc(q, 2)
@flt("puppet", "Marionettenverformung|Puppet warp", [P("pins", "Stecknadeln|Pins", [], kind="points"), P("stiff", "Steifigkeit|Stiffness", 1., 0, 1), P("edge", "Bildrand festhalten|Keep edges fixed", True, kind="bool")], C_DI, glob=True, rm=True)
def f_puppet(a, p, c):
    if all(abs(q[0] - q[2]) + abs(q[1] - q[3]) < 1e-7 for q in p["pins"]): return a if c.out is None else a[c.out[1] - c.y0:c.out[3] - c.y0, c.out[0] - c.x0:c.out[2] - c.x0]
    asp = c.w / c.h; s, t = pins_c(p, asp); k = 200 / max(c.w, c.h); W, H = max(16, int(c.w * k)), max(16, int(c.h * k)); X, Y = np.meshgrid((np.arange(W) + .5) / W, (np.arange(H) + .5) / H / asp); v = X + 1j * Y; e = puppet_map(v, s, t, p["stiff"]) - v
    d = upfield(np.dstack([e.real, e.imag]).astype(F), c); x, y = grid(a, c); return remap(a, x + d[..., 0] * c.w, y + d[..., 1] * c.w, c, cv2.BORDER_REPLICATE if p["edge"] else cv2.BORDER_CONSTANT)
@flt("relight", "Neu beleuchten (KI-Tiefe)|Relight (AI depth)", [P("amt", "Lichtstärke|Light intensity", 1., 0, 3), P("amb", "Umgebungslicht|Ambient", .75, 0, 1.5), P("z", "Abstand des Lichts|Light distance", .35, .02, 1.5), P("rad", "Reichweite|Reach", .6, .05, 2), P("rel", "Plastizität|Relief", .5, 0, 1), P("shine", "Glanz|Shine", .1, 0, 1), P("col", "Lichtfarbe|Light colour", [1., .86, .68], kind="color")] + CEN, C_CO, space="lin")
@rgbonly
def f_relight(a, p, c):
    D = c.layer.aux.get("depth") if c.layer is not None else None
    x, y = grid(a, c); m = max(c.w, c.h); lx, ly = (p["cx"] * c.w - x) / m, (p["cy"] * c.h - y) / m
    if D is None: nx = ny = np.zeros_like(x); d = np.zeros_like(x)
    else:
        from .doc import tof; z = tof(D).astype(F); z = gauss(z, max(z.shape) / 500); k = p["rel"] * max(z.shape) * .16; gx, gy = -cv2.Sobel(z, cv2.CV_32F, 1, 0, scale=.125), -cv2.Sobel(z, cv2.CV_32F, 0, 1, scale=.125)
        # Tiefenspruenge sind Kanten, keine Flaechen: Neigung aus der Umgebung nehmen
        e = np.exp(-np.square(np.hypot(gx, gy) * max(z.shape) / 7)); r_ = max(z.shape) / 160; q = gauss(e, r_) + .02; gx, gy = gauss(gx * e, r_) / q * k, gauss(gy * e, r_) / q * k; g = np.dstack([gx, gy, z]); g = upfield(g, Ctx(w=c.w, h=c.h, out=(c.x0, c.y0, c.x0 + a.shape[1], c.y0 + a.shape[0]))); nx, ny, d = g[..., 0], g[..., 1], g[..., 2]
    n = np.sqrt(nx * nx + ny * ny + 1); lz = p["z"] + (1 - d) * .35 * p["rel"]; r = np.sqrt(lx * lx + ly * ly + lz * lz) + 1e-6; f = np.maximum((nx * lx + ny * ly + lz) / (n * r), 0); q = np.exp(-(lx * lx + ly * ly) / (2 * (p["rad"] * .5) ** 2)); e = f * q * p["amt"] * 1.6
    h = np.power(np.clip((nx * lx + ny * ly + lz + r) / (n * np.sqrt(np.maximum(lx * lx + ly * ly + (lz + r) ** 2, 1e-9))), 0, 1), 60) * q * p["shine"] * p["amt"] * .35; C = srgb2lin(np.array(p["col"][:3], F)); C = C / max(float(lum(C.reshape(1, 1, 3))[0, 0]), .05); C = 1 + (C - 1) * .8; r = a * (p["amb"] + e[..., None] * C) + h[..., None] * C
    if c.linear: return r
    k = np.maximum(a, .55); return np.where(r > k, k + (1 - k) * (1 - np.exp(-(r - k) / np.maximum(1 - k, 1e-3))), r).astype(F)      # Lichter weich auslaufen lassen
# --- Farbe & Licht
@flt("vignette", "Vignette", [P("amt", "Belichtung|Exposure", -1., -4, 4), P("hard", "Härte|Hardness", .3, 0, 1), P("scale", "Größe|Scale", 1., .2, 2), P("shape", "Rundheit|Shape", .5, 0, 1)] + CEN, C_CO, space="lin")
@rgbonly
def f_vignette(a, p, c): x, y = grid(a, c); m = max(c.w, c.h) / 2; k = p["shape"]; r = np.hypot((x - p["cx"] * c.w) / (c.w / 2 * (1 - k) + m * k), (y - p["cy"] * c.h) / (c.h / 2 * (1 - k) + m * k)) / p["scale"]; e = p["hard"] * .8; return a * F(2) ** (p["amt"] * smooth(e, 1.35 - .3 * e, r))[..., None].astype(F)
@flt("defringe", "Farbsäume entfernen|Defringe", [P("h", "Farbton|Hue", 285., 0, 360), P("tol", "Toleranz|Tolerance", .15, 0, .5), R_(4., 30), P("thr", "Kantenschwelle|Edge threshold", .15, 0, 1), P("comp", "Komplementärfarbe auch|Also complementary", True, kind="bool")], C_CO, px())
@rgbonly
def f_defringe(a, p, c):
    h, s, l = rgb2hsl(a); w = hue_(h, p["h"] / 360, p["tol"]); w = np.maximum(w, hue_(h, p["h"] / 360 + .5, p["tol"])) if p["comp"] else w; y = lum(a); r = max(p["r"] * c.s, .7); e = cv2.dilate(y, morph(r)) - cv2.erode(y, morph(r)); m = (w * smooth(p["thr"] * .6, p["thr"] * 1.4 + 1e-3, e))[..., None]; return a + (y[..., None] - a) * m
def hue_(h, k, t): d = np.abs((h - k + .5) % 1 - .5); return 1 - smooth(t * .5, t * 1.2 + 1e-4, d)
@flt("ca", "Chromatische Aberration|Chromatic aberration", [P("r", "Rot/Cyan|Red/cyan", 0., -10, 10), P("b", "Blau/Gelb|Blue/yellow", 0., -10, 10)], C_CO, lambda p: int(max(abs(p["r"]), abs(p["b"]))) + 3)
def f_ca(a, p, c):
    x, y = grid(a, c); cx, cy = c.w / 2, c.h / 2; R = np.hypot(cx, cy); o = a.copy()
    for i, k in ((0, p["r"]), (2, p["b"])):
        if k: e = 1 + k * c.s / R; o[..., i] = remap(np.ascontiguousarray(a[..., i]), cx + (x - cx) * e, cy + (y - cy) * e, c)
    return o
@flt("haze", "Dunst entfernen|Haze removal", [P("d", "Abstand|Distance", 40., 5, 200), AMT(.6), P("exp", "Belichtungsausgleich|Exposure correction", 0., -1, 1)], C_CO, px("d", 2))
@rgbonly
def f_haze(a, p, c):
    a = clip01(a); st = clip01(c.stats()) if c.stats else a; dk = st.min(2); q = dk >= np.quantile(dk, .995); A = np.clip(st[q].mean(0), .5, 1) if q.any() else np.ones(3, F); r = max(1, p["d"] * c.s * .25); d = cv2.erode((a / A).min(2), morph(r)); t = 1 - p["amt"] * .95 * guided(lum(a), d, r * 4, 1e-3); return np.maximum((a - A) / np.clip(t, .12, 1)[..., None] + A, 0) * F(2 ** p["exp"])
@flt("lighting", "Beleuchtung|Lighting", [P("kind", "Lichtart|Light type", "point", kind="choice", opts=[("point", "Punkt|Point"), ("spot", "Strahler|Spot"), ("dir", "Gerichtet|Directional")]), P("amb", "Umgebungslicht|Ambient", .35, 0, 2), P("dif", "Stärke|Diffuse", 1., 0, 4), P("dist", "Entfernung|Distance", .4, .02, 1.5), P("ang", "Richtung|Direction", 45., 0, 360), P("cone", "Kegel|Cone", 40., 5, 85), P("col", "Lichtfarbe|Colour", [1., .95, .85], kind="color"), P("bump", "Relief|Texture", 0., 0, 1)] + CEN, C_CO, lambda p: 8, space="lin")
@rgbonly
def f_lighting(a, p, c):
    x, y = grid(a, c); m = max(c.w, c.h); dx, dy = (p["cx"] * c.w - x) / m, (p["cy"] * c.h - y) / m; dz = np.full_like(dx, p["dist"]); an = np.deg2rad(p["ang"])
    if p["kind"] == "dir": dx[:], dy[:], dz[:] = np.cos(an) * .7, -np.sin(an) * .7, .7; at = 1.
    else: at = p["dist"] ** 2 / (dx * dx + dy * dy + dz * dz)
    n = np.sqrt(dx * dx + dy * dy + dz * dz); L = [dx / n, dy / n, dz / n]
    if p["kind"] == "spot": k = L[2] ; at = at * smooth(np.cos(np.deg2rad(p["cone"] * 1.3)), np.cos(np.deg2rad(p["cone"] * .7)), k)
    if p["bump"]: g = gauss(lin2srgb(lum(a)), 1.2); nx, ny = -cv2.Sobel(g, -1, 1, 0) * p["bump"] * 2, -cv2.Sobel(g, -1, 0, 1) * p["bump"] * 2; q = np.sqrt(nx * nx + ny * ny + 1); d = (nx * L[0] + ny * L[1] + L[2]) / q
    else: d = L[2]
    return a * (p["amb"] + p["dif"] * (np.clip(d, 0, 1) * at)[..., None] * np.array(p["col"][:3], F))
@flt("tonemap", "HDR-Dynamik|Tone Mapping", [P("comp", "Tonwertkompression|Tone compression", .6, 0, 1), P("loc", "Lokaler Kontrast|Local contrast", .4, 0, 1), P("ev", "Belichtung|Exposure", 0., -5, 5), P("sat", "Sättigung|Saturation", .1, -1, 1), P("det", "Details", .2, 0, 1), P("r", "Radius", 60., 10, 250)], C_CO, px("r", 2), space="lin")
@rgbonly
def f_tonemap(a, p, c):
    a = np.maximum(a, 0) * F(2 ** p["ev"]); l = np.maximum(lum(a), 1e-6); g = np.log2(l); st = np.maximum(c.stats(), 0) * 2 ** p["ev"] if c.stats else a; sg = np.log2(np.maximum(lum(st.astype(F)), 1e-6)); hi, lo = np.percentile(sg, 99.7), np.percentile(sg, .5); mid = np.log2(.18)
    b = guided(g, g, max(p["r"] * c.s, 1), .6); rng = max(hi - lo, 1e-3); tgt = min(rng, 7.5); k = 1 + (tgt / rng - 1) * p["comp"]; off = (0 - hi * k) if hi * k > 0 or p["comp"] > .5 else 0; off = off * min(1, p["comp"] * 1.6); d = g - b; f2 = g - gauss(g, max(3 * c.s, .4)); o = b * k + off + d * (1 + p["loc"] * .8) + f2 * p["det"] * .8; n = 2.**o; n = np.where(n > .7, .7 + .3 * np.tanh((n - .7) / .3), n).astype(F); r = a * (n / l)[..., None]; q = lum3(r); r = np.maximum(q + (r - q) * (1 + p["sat"]) , 0); mx = mx3(r, True); return np.where(mx > 1, q + (r - q) * np.clip((1 - q) / np.maximum(mx - q, 1e-5), 0, 1), r).astype(F)
@flt("whitepaper", "Weißes Papier entfernen|Erase white paper", [], C_CO)
def f_wp(a, p, c): x = clip01(a[..., :3]); al = 1 - mn3(x, True); return np.dstack([(x - (1 - al)) / np.maximum(al, 1e-4), al * a[..., 3:]]).astype(F)
# --- Effekte
@flt("pixelate", "Pixeln|Pixelate", [P("n", "Größe|Size", 16, 2, 200, "int")], C_EF, lambda p: p["n"] * 2)
@pm
def f_pixelate(a, p, c): n = max(1, p["n"] * c.s); x, y = grid(a, c); b = cv2.blur(a, (max(1, int(n)),) * 2, borderType=cv2.BORDER_REPLICATE); return cv2.remap(b, ((np.floor(x / n) + .5) * n - c.x0).astype(F), ((np.floor(y / n) + .5) * n - c.y0).astype(F), cv2.INTER_NEAREST, borderMode=cv2.BORDER_REPLICATE)
@flt("voronoi", "Voronoi / Mosaik|Voronoi", [P("cell", "Zellgröße|Cell size", 24., 4, 300), P("line", "Linien|Lines", 0., 0, 1)], C_EF, lambda p: int(p["cell"] * 2.5) + 2)
def f_voronoi(a, p, c):
    x, y = grid(a, c); s = max(p["cell"] * c.s, 1.5); gx, gy = np.floor(x / s), np.floor(y / s); best = np.full(x.shape, 1e9, F); sec = best.copy(); bx, by = x.copy(), y.copy()
    rnd = lambda i, j, k: np.modf(np.abs(np.sin(i * 12.9898 + j * 78.233 + k) * 43758.547))[0]
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            u, v = gx + i, gy + j; qx, qy = (u + rnd(u, v, 0)) * s, (v + rnd(u, v, 3.7)) * s; d = np.hypot(qx - x, qy - y); m = d < best; sec = np.where(m, best, np.minimum(sec, d)); best = np.where(m, d, best); bx, by = np.where(m, qx, bx), np.where(m, qy, by)
    r = cv2.remap(cv2.blur(a, (max(1, int(s * .6)),) * 2), (bx - c.x0).astype(F), (by - c.y0).astype(F), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    if p["line"]: r[..., :3] *= smooth(0, p["line"] * s * .25 + .01, sec - best)[..., None]
    return r
@flt("halftone", "Halbtonraster|Halftone", [P("cell", "Rasterweite|Cell size", 8., 3, 80), P("con", "Kontrast|Contrast", .7, 0, 1), P("mode", "Modus|Mode", "mono", kind="choice", opts=[("mono", "Schwarzweiß|Mono"), ("cmyk", "CMYK"), ("line", "Linien|Lines")]), P("ang", "Winkel|Angle", 45., 0, 90)], C_EF, px("cell", 1))
@rgbonly
def f_halftone(a, p, c):
    x, y = grid(a, c); s = max(p["cell"] * c.s, 2); a = clip01(cv2.blur(a, (max(1, int(s / 2)),) * 2, borderType=cv2.BORDER_REPLICATE)); e = .5 * (1 - p["con"]) + .02
    def scr(v, ang, line=False): t = np.deg2rad(ang); u, w = (x * np.cos(t) + y * np.sin(t)) * np.pi / s, (-x * np.sin(t) + y * np.cos(t)) * np.pi / s; q = .5 + .5 * np.sin(u * 2) if line else .5 + .25 * (np.cos(2 * u) + np.cos(2 * w)); return smooth(-e, e, v - (.02 + .96 * q))
    if p["mode"] == "cmyk": k = adjust._cmyk(a); return adjust._rgb(np.dstack([scr(k[..., i], g) for i, g in enumerate((15, 75, 0, 45))]).astype(F))
    return np.repeat((1 - scr(1 - lum(a), p["ang"], p["mode"] == "line"))[..., None], 3, 2).astype(F)
@flt("edges", "Kanten finden|Detect edges", [R_(1., 10), P("inv", "Umkehren|Invert", False, kind="bool")], C_EF, px(m=4))
@rgbonly
def f_edges(a, p, c): b = gauss(a, p["r"] * c.s); e = clip01(np.hypot(cv2.Sobel(b, -1, 1, 0), cv2.Sobel(b, -1, 0, 1))); return 1 - e if p["inv"] else e
@flt("emboss", "Relief|Emboss", [R_(2., 20), P("ang", "Winkel|Angle", 45., 0, 360), AMT(1., 5.)], C_EF, px(m=4))
@rgbonly
def f_emboss(a, p, c): b = gauss(lum(a), max(p["r"] * c.s * .5, .3)); t = np.deg2rad(p["ang"]); g = cv2.Sobel(b, -1, 1, 0) * np.cos(t) - cv2.Sobel(b, -1, 0, 1) * np.sin(t); return np.repeat(clip01(.5 - g * p["amt"])[..., None], 3, 2).astype(F)
@flt("glitch", "Bildstörung|Glitch", [AMT(.5), P("band", "Streifenhöhe|Band height", 24., 2, 300), P("rgb", "RGB-Versatz|RGB shift", 8., 0, 100), P("scan", "Zeilen|Scan lines", .2, 0, 1), P("seed", "Variante|Seed", 1, 0, 999, "int")], C_EF, lambda p: int(120 * p["amt"] + p["rgb"]) + 3)
def f_glitch(a, p, c):
    x, y = grid(a, c); r = np.random.default_rng(p["seed"]).random(4096); b = np.floor(y / max(p["band"] * c.s, 1)).astype(int) % 4096; o = np.where(r[b] > .6, (r[(b * 7) % 4096] - .5) * 2, 0) * 120 * p["amt"] * c.s; k = p["rgb"] * c.s; out = np.dstack([remap(np.ascontiguousarray(a[..., i]), x + o + q, y, c) for i, q in enumerate((k, 0, -k, 0))]); out[..., :3] *= (1 - p["scan"] * (np.floor(y / max(2 * c.s, 1)) % 2))[..., None]; return out.astype(F)
@flt("oil", "Ölgemälde|Oil paint", [R_(6., 30)], C_EF, px(m=2))
@rgbonly
def f_oil(a, p, c): 
    r = max(1, int(p["r"] * c.s)); k = (r + 1, r + 1); best = np.full(a.shape[:2], 1e9, F); out = a.copy(); h, w = a.shape[:2]   # Kuwahara
    for ax in (0, r):
        for ay in (0, r):
            m = cv2.blur(a, k, anchor=(ax, ay), borderType=cv2.BORDER_REPLICATE); l = lum(a); v = cv2.blur(l * l, k, anchor=(ax, ay), borderType=cv2.BORDER_REPLICATE) - cv2.blur(l, k, anchor=(ax, ay), borderType=cv2.BORDER_REPLICATE) ** 2; q = v < best; best = np.where(q, v, best); out = np.where(q[..., None], m, out)
    return out
@flt("procedural", "Prozedurale Textur|Procedural texture", [P("r", "R", "r + 0.2*(n - 0.5)", kind="text"), P("g", "G", "g + 0.2*(n - 0.5)", kind="text"), P("b", "B", "b + 0.2*(n - 0.5)", kind="text"), P("cell", "Rauschgröße (n)|Noise size (n)", 60., 2, 1000)], C_EF)
@rgbonly
def f_proc(a, p, c): x, y = grid(a, c); n = value_noise(c, a.shape[:2], p["cell"], 3); v = dict(x=x / c.w, y=y / c.h, n=n, r=a[..., 0], g=a[..., 1], b=a[..., 2]); return np.dstack([np.broadcast_to(np.asarray(expr(p[k], v), F), n.shape) for k in "rgb"]).astype(F)
# --- Astro
def star_mask(a, c, size=6., thr=.03, grow=1.):
    """Sternmaske: helle, kleine, rundliche Strukturen (Top-Hat gegen robustes Rauschen)"""
    l = lum(a); r = max(1, size * c.s); th = l - cv2.morphologyEx(l, cv2.MORPH_OPEN, morph(r)); th = np.maximum(th, 0); m = smooth(thr * .6, thr * 1.6, th); return cv2.GaussianBlur(cv2.dilate(m, morph(max(1, grow * c.s * 2))), (0, 0), max(.6, grow * c.s * 1.5))
@flt("starsize", "Sterne verkleinern|Star size reducer", [AMT(.6), P("size", "Max. Sterngröße|Max star size", 8., 2, 40), P("thr", "Erkennung|Detection", .04, .005, .4)], C_AS, px("size", 7))
@rgbonly
def f_starsize(a, p, c):
    m = star_mask(a, c, p["size"], p["thr"], 1.)[..., None]; r = max(.8, p["size"] * c.s * .28); e = cv2.erode(a, morph(max(1, r))); e = np.minimum(gauss(e, max(.5, r * .6)), a); k = max(2, p["size"] * c.s); bg = gauss(cv2.dilate(cv2.erode(gauss(a, 1.2 * c.s), morph(k)), morph(k)), max(.6, k * .4)); e = np.maximum(e, np.minimum(bg, a)); return a + (e - a) * m * p["amt"]
@flt("starint", "Sterne abdunkeln|Reduce star intensity", [AMT(.6), P("size", "Max. Sterngröße|Max star size", 8., 2, 40), P("thr", "Erkennung|Detection", .04, .005, .4)], C_AS, px("size", 4))
@rgbonly
def f_starint(a, p, c): l = max(1, p["size"] * c.s); o = np.dstack([cv2.morphologyEx(np.ascontiguousarray(a[..., i]), cv2.MORPH_OPEN, morph(l)) for i in range(3)]); m = star_mask(a, c, p["size"], p["thr"])[..., None]; return a + (gauss(o, 1.5 * c.s) - a) * m * p["amt"] * .85
@flt("starcore", "Sternkerne aufhellen|Brighten star centres", [AMT(.5), P("size", "Max. Sterngröße|Max star size", 8., 2, 40)], C_AS, px("size", 4))
@rgbonly
def f_starcore(a, p, c): m = star_mask(a, c, p["size"], .08, .3)[..., None]; d = np.maximum(a - gauss(a, max(1., p["size"] * .35 * c.s)), 0); return a + d * m * p["amt"] * 2.5
@flt("multiband", "Mehrband-Schärfung|Multi-bandpass sharpening", [P("b1", "Fein (1 px)|Fine (1 px)", .4, -1, 3), P("b2", "2 px", .4, -1, 3), P("b3", "4 px", .3, -1, 3), P("b4", "8 px", .2, -1, 3), P("b5", "16 px", .1, -1, 3), P("b6", "Grob (32 px)|Coarse (32 px)", 0., -1, 3), P("halo", "Halo-Schutz (nichtlinear)|Halo protection (non-linear)", .7, 0, 1), P("noise", "Rauschschwelle|Noise threshold", .004, 0, .05)], C_AS, lambda p: 110)
@rgbonly
def f_multiband(a, p, c):
    l = lum(a); prev = l; add = np.zeros_like(l)
    for i in range(6):
        k = p["b%d" % (i + 1)]; r = 2.**i * c.s
        if r < .25: continue
        b = gauss(prev, r); d = prev - b; prev = b
        if not k: continue
        if k > 0: d = d * smooth(p["noise"] * .3, p["noise"] * 1.5 + 1e-6, np.abs(d)); s = .06; d = d / (1 + p["halo"] * np.abs(d) / s * 2.)
        add += d * k
    e = l + add; return a * (np.maximum(e, 0) / np.maximum(l, 1e-4))[..., None].clip(0, 6)
@flt("structure", "Nebelstruktur|Nebula structure", [AMT(.5, 2.), P("r", "Größe|Scale", 24., 2, 150), P("mode", "Verfahren|Method", "dog", kind="choice", opts=[("dog", "Gauß-Differenz|Gaussian difference"), ("lap", "Laplace|Laplacian"), ("contour", "Konturen|Contouring")]), P("stars", "Sterne schützen|Protect stars", .8, 0, 1)], C_AS, lambda p: int(p["r"] * 5) + 60)
@rgbonly
def f_structure(a, p, c):
    l = lum(a); r = p["r"] * c.s; k = max(2, 9 * c.s); sm = star_mask(a, c, 9, .035, 1.5); b = gauss(cv2.morphologyEx(l, cv2.MORPH_OPEN, morph(k)), max(.6, 2.5 * c.s)); b = l + (b - l) * sm * p["stars"]     # Sterne vor der Messung herausnehmen, sonst entstehen dunkle Hoefe
    if p["mode"] == "lap": d = -cv2.Laplacian(gauss(b, r * .6), -1, ksize=3) * (r * .6) ** 2 * .7
    elif p["mode"] == "contour": g = gauss(b, r * .3); d = (g - guided(g, g, max(1, r), .002)) * 2.2
    else: d = gauss(b, r * .35) - gauss(b, r * 1.6)
    if p["stars"]: d = d * (1 - p["stars"] * sm)
    e = l + d * p["amt"] * 1.6 * (1 - clip01(l) ** 2); return a * (np.maximum(e, 0) / np.maximum(l, 1e-3))[..., None].clip(0, 5)
@flt("gradient", "Gradient / Lichtverschmutzung entfernen|Remove gradient", [P("amt", "Stärke|Strength", 1., 0, 1), P("deg", "Grad|Degree", 2, 1, 4, "int"), P("tol", "Objektschutz|Object protection", 1.5, .5, 4)], C_AS, space="raw")
@rgbonly
def f_gradient(a, p, c):
    s = c.stats() if c.stats else a; s = cv2.resize(s, (64, max(4, int(64 * s.shape[0] / s.shape[1]))), interpolation=cv2.INTER_AREA); h, w = s.shape[:2]; n = p["deg"]; V = lambda x, y: np.stack([x**i * y**j for i in range(n + 1) for j in range(n + 1 - i)], -1)
    v, u = np.mgrid[:h, :w]; A = V((u + .5) / w * 2 - 1, (v + .5) / h * 2 - 1).reshape(h * w, -1); x, y = grid(a, c); xs, ys = x[0] / c.w * 2 - 1, y[:, 0] / c.h * 2 - 1; out = a.copy()
    for i in range(3):
        z = s[..., i].ravel(); k = np.ones(len(z), bool)
        for _ in range(8): co = np.linalg.lstsq(A[k], z[k], rcond=None)[0]; e = z - A @ co; sg = 1.4826 * np.median(np.abs(e[k] - np.median(e[k]))) + 1e-7; k = (e < p["tol"] * sg) & (e > -4 * sg); k = k if k.sum() > A.shape[1] * 4 else np.ones(len(z), bool)
        m = np.zeros(a.shape[:2], F); q = 0
        for ii in range(n + 1):
            for jj in range(n + 1 - ii): m += co[q] * np.outer(ys**jj, xs**ii).astype(F); q += 1
        out[..., i] -= (m - np.median(A @ co)) * p["amt"]
    return np.maximum(out, 0)
@flt("blackglow", "Super-Leuchten|Strong bloom", [R_(40., 300), AMT(.4)], C_AS, px())
@rgbonly
def f_bloom(a, p, c): a = clip01(a); b = sum(gauss(a, p["r"] * c.s * k) for k in (.15, .4, 1)) / 3; return 1 - (1 - a) * (1 - clip01(b * b * 2 * p["amt"]))
# --- Frequenztrennung (tiefer Teil)
@flt("freqlow", "Frequenztrennung: tiefe Frequenzen|Frequency separation: low", [R_(10., 100), P("tol", "Kanten erhalten|Preserve edges", 0., 0, 1)], C_BL, px(), hidden=True)
@rgbonly
def f_freqlow(a, p, c): return guided(lum(a), a, max(1, p["r"] * c.s), (.3 * (1.01 - p["tol"])) ** 2) if p["tol"] else gauss(a, p["r"] * c.s)
