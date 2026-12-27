"""Auswahlwerkzeuge; Auswahl = uint8-Feld in Dokumentgroesse"""
from .base import *
from .doc import tof
def comb(old, new, mode):
    if old is None: return new if mode != "int" else new if mode == "new" else (new if mode != "sub" else None)
    return {"new": lambda: new, "add": lambda: np.maximum(old, new), "sub": lambda: np.minimum(old, 255 - new), "int": lambda: np.minimum(old, new)}[mode]()
def rect(d, x0, y0, x1, y1): m = np.zeros((d.h, d.w), np.uint8); x0, x1 = sorted((x0, x1)); y0, y1 = sorted((y0, y1)); m[max(0, round(y0)):max(0, round(y1)), max(0, round(x0)):max(0, round(x1))] = 255; return m
def poly(d, pts, aa=True): m = np.zeros((d.h, d.w), np.uint8); cv2.fillPoly(m, [np.round(np.array(pts) * 16 - 8).astype(np.int32)], 255, cv2.LINE_AA if aa else cv2.LINE_8, 4); return m
def ellipse(d, x0, y0, x1, y1): t = np.linspace(0, 2 * np.pi, 361)[:-1]; return poly(d, np.stack([(x0 + x1) / 2 + np.cos(t) * (x1 - x0) / 2, (y0 + y1) / 2 + np.sin(t) * (y1 - y0) / 2], 1))
def flood(img, x, y, tol, contiguous=True, soft=True):
    """img: rgb float; tol 0..1"""
    d = np.abs(img - img[y, x]).max(2); m = smooth(tol + .03, tol, d) if soft and tol > 0 else (d <= tol + 1e-6).astype(F); m = (m * 255).astype(np.uint8)
    if contiguous: _, lab = cv2.connectedComponents((m > 0).astype(np.uint8), connectivity=4); m[lab != lab[y, x]] = 0
    return m
def colour_range(img, col, tol): return (smooth(tol * 1.3 + .02, tol * .7, np.linalg.norm(rgb2lab(img) - rgb2lab(np.array(col, F).reshape(1, 1, 3)), axis=2) / 100) * 255).astype(np.uint8)
def tonal(img, lo, hi, soft=.08): l = lum(img); return (smooth(lo - soft, lo + 1e-3, l) * (1 - smooth(hi - 1e-3, hi + soft, l)) * 255).astype(np.uint8)
def grow(m, r): k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * abs(int(r)) + 1,) * 2); return m if not int(r) else cv2.dilate(m, k) if r > 0 else cv2.erode(m, k, borderValue=0)
def feather(m, r): return (gauss(tof(m), r / 2) * 255 + .5).clip(0, 255).astype(np.uint8)
def border(m, r): return cv2.subtract(grow(m, max(1, r / 2)), grow(m, -max(1, r / 2)))
def smoothen(m, r): return (smooth(.4, .6, gauss(tof(m), r)) * 255).astype(np.uint8)
def magnetic(img, a, b, pad=40):
    """kuerzester Weg entlang der staerksten Kante von a nach b (Dijkstra ueber OpenCV-freies Heap)"""
    import heapq
    x0, y0 = max(0, min(a[0], b[0]) - pad), max(0, min(a[1], b[1]) - pad); x1, y1 = min(img.shape[1], max(a[0], b[0]) + pad), min(img.shape[0], max(a[1], b[1]) + pad); g = gauss(lum(np.ascontiguousarray(img[y0:y1, x0:x1])), 1); e = np.hypot(cv2.Sobel(g, -1, 1, 0), cv2.Sobel(g, -1, 0, 1)); c = (1 - e / max(e.max(), 1e-4)) ** 2 + .02; h, w = c.shape; c = c.tolist(); s, t = (a[1] - y0) * w + a[0] - x0, (b[1] - y0) * w + b[0] - x0; D = {s: 0.}; pr = {}; q = [(0., s)]; done = set()
    while q:
        d, u = heapq.heappop(q)
        if u in done: continue
        done.add(u)
        if u == t: break
        y, x = divmod(u, w)
        for dy, dx, l in ((0, 1, 1), (0, -1, 1), (1, 0, 1), (-1, 0, 1), (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414)):
            yy, xx = y + dy, x + dx
            if 0 <= yy < h and 0 <= xx < w:
                v = yy * w + xx; nd = d + c[yy][xx] * l
                if nd < D.get(v, 1e18): D[v] = nd; pr[v] = u; heapq.heappush(q, (nd, v))
    out = [t]
    while out[-1] != s and out[-1] in pr: out.append(pr[out[-1]])
    return [(u % w + x0, u // w + y0) for u in out[::-1]]
def outline(m, scale=1.):
    """Umrisse fuer die Anzeige"""
    s = m if scale == 1 else cv2.resize(m, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA); s = cv2.copyMakeBorder((s > 127).astype(np.uint8), 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0); return [c[:, 0] - 1 for c in cv2.findContours(s, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0]]
