"""Zusammenfuehren: HDR, Panorama, Fokus, Bildstapel, Astro-Stacking"""
import os, tempfile, math
from .base import *
from . import raw, io as rio
from .doc import tof, fromf, DT
_nop = lambda f, t="": None
def load_rgb(p, linear=False):
    """Bild als float-rgb; linear=True: lineare Werte (RAW ohne Tonkurve)"""
    if rio.ext(p) in raw.EXT:
        a = raw.decode(p, highlight=not linear); return a if linear else lin2srgb(a)
    d = rio.load(p); a = d.render()[..., :3]
    if d.linear: return a if linear else lin2srgb(a)
    return srgb2lin(a) if linear else a
def g8(a): return (clip01(lum(a)) * 255).astype(np.uint8)
def eq(a): l = lum(a); lo, hi = np.percentile(l[::4, ::4], (1, 99)); return (clip01((l - lo) / max(hi - lo, 1e-4)) ** .6 * 255).astype(np.uint8)
def align_to(ref, img, model="affine"):
    """Bild auf Referenz ausrichten: Merkmale (SIFT) + Feinabgleich (ECC). -> 3x3 (Referenz -> Bild)"""
    k = min(1, 1600 / max(ref.shape[:2])); S = lambda a: cv2.resize(eq(a), None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else eq(a); a, b = S(ref), S(img); H = np.eye(3); n = 0
    s = cv2.SIFT_create(4000, contrastThreshold=.02); ka, da = s.detectAndCompute(a, None); kb, db = s.detectAndCompute(b, None)
    if da is not None and db is not None and len(ka) > 12 and len(kb) > 12:
        m = [q[0] for q in cv2.BFMatcher().knnMatch(da, db, 2) if len(q) == 2 and q[0].distance < .75 * q[1].distance]
        if len(m) >= 10:
            pa, pb = np.float32([ka[q.queryIdx].pt for q in m]), np.float32([kb[q.trainIdx].pt for q in m]); 
            if model == "homography": Q, i = cv2.findHomography(pa, pb, cv2.USAC_MAGSAC, 2.)
            else: Q, i = cv2.estimateAffine2D(pa, pb, ransacReprojThreshold=2.); Q = np.vstack([Q, [0, 0, 1]]) if Q is not None else None
            if Q is not None and i.sum() >= 8 and abs(np.linalg.det(Q[:2, :2]) - 1) < .5: H = Q; n = int(i.sum())
    try: _, W = cv2.findTransformECC(a, b, H.astype(F) if model == "homography" else H[:2].astype(F), cv2.MOTION_HOMOGRAPHY if model == "homography" else cv2.MOTION_AFFINE, (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 60, 1e-6), None, 5); H = W.astype(float) if model == "homography" else np.vstack([W, [0, 0, 1]]).astype(float)
    except cv2.error: pass
    D = np.array([[k, 0, .5 * k - .5], [0, k, .5 * k - .5], [0, 0, 1]]); return np.linalg.inv(D) @ H @ D
def warp(a, H, shape, nan=False): return cv2.warpPerspective(a, H, (shape[1], shape[0]), flags=cv2.INTER_LANCZOS4 | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_CONSTANT if nan else cv2.BORDER_REPLICATE, borderValue=((np.nan if nan else 0.),) * 4)
def exposure_of(p):
    e = raw.exif(p)
    try: return float(e["ExposureTime"]) * float(e.get("ISOSpeedRatings", e.get("PhotographicSensitivity", 100)) or 100) / float(e.get("FNumber", 8) or 8) ** 2
    except (KeyError, ValueError, ZeroDivisionError, TypeError): return None
def hdr(files, align=True, deghost=.5, prog=_nop):
    """Belichtungsreihe -> lineares 32-Bit-Bild"""
    im = [load_rgb(f, True) for f in files]; im = [a if a.shape == im[0].shape else cv2.resize(a, im[0].shape[1::-1], interpolation=cv2.INTER_AREA) for a in im]; prog(.3); o = np.argsort([np.median(lum(a[::4, ::4])) for a in im]); im = [im[i] for i in o]; files = [files[i] for i in o]; mid = min(range(len(im)), key=lambda i: abs(np.median(lin2srgb(lum(im[i][::4, ::4])[..., None])) - .45)); ref = im[mid]; ev = [exposure_of(f) for f in files]
    if align: im = [a if i == mid else warp(a, align_to(ref, a, "homography"), ref.shape) for i, a in enumerate(im)]
    prog(.6); E = [1.] * len(im)
    if all(ev) and len(set(ev)) > 1: E = [e / ev[mid] for e in ev]
    else:   # Belichtungsverhaeltnis aus gemeinsam gut belichteten Pixeln
        def ratio(a, b): x, y = lum(a[::3, ::3]), lum(b[::3, ::3]); k = (x > .02) & (x < .7) & (y > .02) & (y < .7); return float(np.median(x[k] / y[k])) if k.sum() > 50 else 1.
        for i in range(mid + 1, len(im)): E[i] = E[i - 1] * ratio(im[i], im[i - 1])
        for i in range(mid - 1, -1, -1): E[i] = E[i + 1] * ratio(im[i], im[i + 1])
    num = np.zeros_like(ref); den = np.zeros((*ref.shape[:2], 1), F); r0 = ref / E[mid]; rl = lum3(r0)
    for i, a in enumerate(im):
        mx = a.max(2, keepdims=True); w = smooth(.002, .06, lum3(a)) * (1 - smooth(.72, .97, mx)) * F(E[i]) ** .7 + 1e-5
        if i == len(im) - 1: w = np.maximum(w, 1e-3 * (1 - smooth(.8, .99, mx)))
        if i == 0: w = np.maximum(w, 1e-3)
        if deghost and i != mid: ok = (ref.max(2, keepdims=True) < .9) & (lum3(ref) > .01); d = np.abs(np.log2(np.maximum(lum3(a) / E[i], 1e-5) / np.maximum(rl, 1e-5))); g = smooth(1.6 - 1.2 * deghost, .8 - .6 * deghost, gauss(np.where(ok & (mx < .95) & (lum3(a) > .01), d, 0).astype(F), 2)); w = w * np.maximum(g.reshape(w.shape), 1e-3)
        num += a / E[i] * w; den += w; prog(.6 + .4 * (i + 1) / len(im))
    r = num / den; return (r * (.18 / max(float(np.exp(np.mean(np.log(np.maximum(lum(r[::4, ::4]), 1e-5))))), 1e-5)) * .7).astype(F)
def panorama(files, mode="pano", crop=True, prog=_nop):
    im = [(clip01(load_rgb(f)) * 255 + .5).astype(np.uint8)[..., ::-1].copy() for f in files]; prog(.3); st = cv2.Stitcher_create(cv2.Stitcher_PANORAMA if mode == "pano" else cv2.Stitcher_SCANS); st.setPanoConfidenceThresh(.6); c, r = st.stitch(im)
    if c != cv2.Stitcher_OK: raise ValueError({1: T("Zu wenig Überlappung: Die Bilder konnten nicht verbunden werden.|Not enough overlap: images could not be joined."), 2: T("Bildgeometrie konnte nicht bestimmt werden.|Could not estimate image geometry."), 3: T("Kameraparameter konnten nicht bestimmt werden.|Could not estimate camera parameters.")}.get(c, str(c)))
    m = (r.max(2) > 0).astype(np.uint8); m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9))); prog(.9); a = np.dstack([tof(r[..., ::-1].copy()), m.astype(F)])
    if crop: x, y, w, h = inner_rect(m); a = a[y:y + h, x:x + w]
    return a
def inner_rect(m):
    """groesstes Rechteck ganz im gueltigen Bereich"""
    k = max(1, max(m.shape) // 500); s = (cv2.resize(m, (m.shape[1] // k, m.shape[0] // k), interpolation=cv2.INTER_AREA) > 0) if k > 1 else m > 0; s = cv2.erode(s.astype(np.uint8), np.ones((3, 3)), borderValue=0) if k > 1 else s; h = np.zeros(s.shape[1], int); best = (0, 0, 0, 0, 0)
    for y in range(s.shape[0]):
        h = np.where(s[y] > 0, h + 1, 0); st = []
        for x, v in enumerate(list(h) + [0]):
            b = x
            while st and st[-1][1] >= v:
                b, q = st.pop()
                if q * (x - b) > best[0]: best = (q * (x - b), b, y - q + 1, x - b, q)
            st.append((b, v))
    _, x, y, w, hh = best; return x * k, y * k, w * k, hh * k
def focus(files, align=True, prog=_nop):
    """Fokusreihe -> durchgehend scharfes Bild (Laplace-Pyramide mit geglaetteter Schaerfewahl)"""
    im = [load_rgb(f) for f in files]; ref = im[len(im) // 2]
    if align: im = [a if a is ref else warp(a, align_to(ref, a), ref.shape) for a in im]
    prog(.5); n = max(1, int(math.log2(min(ref.shape[:2]) / 16))); best = None; G = None
    for q, a in enumerate(im):
        L = []; c = a
        for _ in range(n): d = cv2.pyrDown(c); L.append(c - cv2.pyrUp(d, dstsize=c.shape[1::-1])); c = d
        L.append(c); s = []
        for i, l in enumerate(L[:-1]): e = cv2.GaussianBlur(np.abs(l).sum(2), (0, 0), 2); s.append(e)
        s.append(cv2.resize(s[-1], (c.shape[1], c.shape[0]), interpolation=cv2.INTER_AREA))
        if best is None: best, G = L, s
        else:
            for i in range(len(L)): k = s[i] > G[i]; best[i] = np.where(k[..., None], L[i], best[i]); G[i] = np.maximum(s[i], G[i])
        prog(.5 + .5 * (q + 1) / len(im))
    r = best[-1]
    for l in best[-2::-1]: r = cv2.pyrUp(r, dstsize=l.shape[1::-1]) + l
    return clip01(r).astype(F)
OPS = [("mean", "Mittelwert|Mean"), ("median", "Median (Personen entfernen)|Median (remove people)"), ("sigma", "Ausreißer verwerfen (Sigma)|Sigma clipping"), ("max", "Maximum (Sternspuren)|Maximum (star trails)"), ("min", "Minimum"), ("range", "Spannweite|Range"), ("std", "Standardabweichung|Standard deviation")]
def combine(mm, op, prog=_nop, kappa=2.5):
    """mm: (n,h,w,3) auf Platte; zeilenweise kombinieren, damit auch viele Bilder in den Speicher passen"""
    import warnings
    n, h, w, _ = mm.shape; out = np.empty((h, w, 3), F); st = max(1, int(2.5e8 // (n * w * 12)))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for y in range(0, h, st):
            b = np.array(mm[:, y:y + st]); 
            if op == "sigma":
                m = np.nanmedian(b, 0); s = np.nanmedian(np.abs(b - m), 0) * 1.4826 + 1e-6
                b = np.where(np.abs(b - m) > kappa * np.maximum(s, 1e-4), np.nan, b); r = np.nanmean(b, 0); r = np.where(np.isnan(r), m, r)
            else: r = {"mean": np.nanmean, "median": np.nanmedian, "max": np.nanmax, "min": np.nanmin, "std": np.nanstd, "range": lambda q, a: np.nanmax(q, a) - np.nanmin(q, a)}[op](b, 0)
            out[y:y + st] = np.nan_to_num(r); prog((y + st) / h)
    return out
def _mm(n, shape): f = tempfile.NamedTemporaryFile(prefix="retouchinator_", dir=None if WIN else os.environ.get("TMPDIR", "/var/tmp" if os.path.isdir("/var/tmp") else None)); return np.memmap(f, F, "w+", shape=(n, *shape)), f
def stack(files, op="mean", align=True, prog=_nop):
    ref = load_rgb(files[0]); mm, f = _mm(len(files), ref.shape)
    for i, p in enumerate(files):
        a = ref if i == 0 else load_rgb(p); a = a if not align or i == 0 else warp(a, align_to(ref, a, "homography"), ref.shape, True)
        if a.shape != ref.shape: a = cv2.resize(a, ref.shape[1::-1])
        mm[i] = a; prog(.7 * (i + 1) / len(files))
    r = combine(mm, op, lambda q: prog(.7 + .3 * q)); f.close(); return r
# ---------------------------------------------------------------- Astro
def stars(l, n=200):
    """Sternpositionen (Schwerpunkt) nach Helligkeit"""
    b = cv2.medianBlur((clip01(l / max(np.percentile(l, 99.9), 1e-6)) * 255).astype(np.uint8), 31).astype(F) / 255 * max(np.percentile(l, 99.9), 1e-6); d = cv2.GaussianBlur(l - b, (0, 0), 1.2); s = 1.4826 * np.median(np.abs(d[::3, ::3] - np.median(d[::3, ::3]))) + 1e-9
    for k in (12, 7, 4.5):
        m = (d > k * s).astype(np.uint8); c, lab, st, _ = cv2.connectedComponentsWithStats(m)
        if c > 25: break
    r = []; idx = [i for i in range(1, c) if 4 <= st[i][4] < 2500 and max(st[i][2], st[i][3]) < 3.2 * min(st[i][2], st[i][3])]; idx = sorted(idx, key=lambda i: -st[i][4])[:n * 3]
    for i in idx: x, y, w, h = st[i][:4]; q = d[y:y + h, x:x + w] * (lab[y:y + h, x:x + w] == i); t = q.sum(); r.append((t, (q.sum(0) * np.arange(w)).sum() / t + x, (q.sum(1) * np.arange(h)).sum() / t + y, st[i][4]))
    r.sort(reverse=True); return np.array(r[:n]).reshape(-1, 4)
def _tri(p, n=45, nb=6):
    p = p[:n]; o = {}
    for i in range(len(p)):
        for a in np.argsort(((p - p[i]) ** 2).sum(1))[1:nb + 1]:
            for b in np.argsort(((p - p[i]) ** 2).sum(1))[1:nb + 1]:
                if a < b: o[tuple(sorted((i, int(a), int(b))))] = 1
    K, V = [], []
    for t in o:
        q = p[list(t)]; d = [np.hypot(*(q[1] - q[2])), np.hypot(*(q[0] - q[2])), np.hypot(*(q[0] - q[1]))]; s = np.argsort(d); d = np.sort(d)
        if d[0] > 8: K.append((d[0] / d[2], d[1] / d[2])); V.append([t[j] for j in s])
    return np.array(K, F).reshape(-1, 2), V
def match(A, B):
    """Dreiecksabgleich zweier Sternlisten -> 2x3 (A -> B) oder None"""
    (ka, va), (kb, vb) = _tri(A), _tri(B)
    if len(ka) < 3 or len(kb) < 3: return None, 0
    vote = np.zeros((len(A), len(B)), int); d = np.abs(ka[:, None] - kb[None]).max(2)
    for i, j in zip(*np.nonzero(d < .006)):
        for x, y in zip(va[i], vb[j]): vote[x, y] += 1
    P_ = [(i, int(vote[i].argmax())) for i in range(len(A)) if vote[i].max() >= 2 and vote[:, vote[i].argmax()].argmax() == i]
    if len(P_) < 4: return None, 0
    a, b = np.float32([A[i] for i, _ in P_]), np.float32([B[j] for _, j in P_]); M, inl = cv2.estimateAffinePartial2D(a, b, ransacReprojThreshold=3, maxIters=5000)
    if M is None: return None, 0
    for tol in (4, 2, 1.2):  # mit allen Sternen verfeinern
        q = A @ M[:, :2].T + M[:, 2]; D = np.hypot(*(q[:, None] - B[None]).transpose(2, 0, 1)); j = D.argmin(1); k = D.min(1) < tol
        if k.sum() < 5: return None, 0
        N = cv2.estimateAffine2D(A[k].astype(F), B[j[k]].astype(F), ransacReprojThreshold=tol)[0] if k.sum() > 12 else cv2.estimateAffinePartial2D(A[k].astype(F), B[j[k]].astype(F), ransacReprojThreshold=tol)[0]; M = N if N is not None else M
    return M, int(k.sum())
def astro(lights, darks=(), flats=(), bias=(), op="sigma", kappa=2.5, prog=_nop):
    """Kalibrieren, an Sternen ausrichten, stapeln. -> (lineares Bild, Bericht)"""
    rep = []
    def master(fs, sub=None):
        if not fs: return None
        a0 = load_rgb(fs[0], True); mm, f = _mm(len(fs), a0.shape)
        for i, p in enumerate(fs): a = load_rgb(p, True) if i else a0; mm[i] = a - sub if sub is not None else a
        r = combine(mm, "median" if len(fs) < 6 else "sigma"); f.close(); return r
    B = master(bias); prog(.05); D = master(darks); prog(.12); Fl = master(flats, B)
    if Fl is not None: Fl = gauss(Fl, 1); Fl = np.clip(Fl / np.median(Fl.reshape(-1, 3), 0), .1, 10)
    prog(.18); off = D if D is not None else B; best = None; info = []; imgs, fh = None, None
    for i, p in enumerate(lights):
        a = load_rgb(p, True)
        if off is not None and off.shape == a.shape: a = a - off
        if Fl is not None and Fl.shape == a.shape: a = a / Fl
        if imgs is None: imgs, fh = _mm(len(lights), a.shape)
        if a.shape != imgs.shape[1:]: rep.append(f"{os.path.basename(p)}: " + T("andere Bildgröße, übersprungen|different size, skipped")); info.append(None); continue
        imgs[i] = a; s = stars(lum(a)); info.append(s); prog(.18 + .4 * (i + 1) / len(lights))
    ok = [i for i, s in enumerate(info) if s is not None]
    if not ok: raise ValueError(T("Keine verwendbaren Aufnahmen.|No usable frames."))
    ref = max(ok, key=lambda i: len(info[i]) / (1 + np.median(info[i][:, 3]) / 20 if len(info[i]) else 1)); out, f2 = _mm(len(ok), imgs.shape[1:]); n = 0; rb = np.nanmedian(imgs[ref][::8, ::8].reshape(-1, 3), 0); rep.append(T("Referenz: |Reference: ") + os.path.basename(lights[ref]))
    for q, i in enumerate(ok):
        a = np.array(imgs[i])
        if i != ref:
            M, k = match(info[ref][:, 1:3], info[i][:, 1:3]) if len(info[i]) > 5 else (None, 0)
            if M is None: rep.append(f"{os.path.basename(lights[i])}: " + T("nicht ausrichtbar, weggelassen|could not be aligned, left out")); continue
            a = warp(a, np.vstack([M, [0, 0, 1]]), a.shape, True); rep.append(f"{os.path.basename(lights[i])}: {k} " + T("Sterne|stars"))
        a += rb - np.nanmedian(a[::8, ::8].reshape(-1, 3), 0); out[n] = a; n += 1; prog(.58 + .2 * (q + 1) / len(ok))
    r = combine(out[:n], op if n > 2 or op not in ("sigma", "median") else "mean", lambda z: prog(.78 + .22 * z), kappa); fh.close(); f2.close(); rep.insert(0, T(f"{n} von {len(lights)} Aufnahmen gestapelt|{n} of {len(lights)} frames stacked")); return np.maximum(r, 0).astype(F), rep
