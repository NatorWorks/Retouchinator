"""Lokale KI. Rechnet in einem eigenen Hilfsprozess: stuerzt ein Grafiktreiber ab oder reicht der Grafikspeicher nicht, laeuft das
Programm weiter und die Aufgabe wird auf dem Prozessor wiederholt. Es gibt keinerlei Netzwerkzugriff."""
import os, sys, json, struct, subprocess, threading, math, time
from .base import *
MODELS = os.environ.get("RETOUCHINATOR_MODELS") or os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), "models")
INFO = {"denoise": ("Entrauschen|Denoise", "eigenes Training|own training"), "stars": ("Sterne entfernen|Star removal", "eigenes Training|own training"), "isnet": ("Motiv erkennen|Subject detection", "IS-Net, Apache-2.0"), "sam_encoder": ("Objekt erkennen|Object detection", "MobileSAM, Apache-2.0"), "inpaint": ("Objekte entfernen|Object removal", "LaMa, Apache-2.0"), "depth": ("Tiefe schätzen|Depth estimation", "Depth Anything V2 Small, Apache-2.0"), "colorize": ("Kolorieren|Colourise", "DDColor, Apache-2.0"), "upscale": ("Hochskalieren|Upscaling", "Real-ESRGAN general, BSD-3")}
class AIError(Exception): pass
class Stop(Exception): pass
# ---------------------------------------------------------------- Hilfsprozess
def _wr(f, head, arrs):
    h = json.dumps(dict(head, a=[(k, str(v.dtype), v.shape) for k, v in arrs.items()])).encode(); f.write(struct.pack("<I", len(h)) + h)
    for v in arrs.values():
        m = memoryview(np.ascontiguousarray(v)).cast("B") if v.size else memoryview(b""); i = 0
        while i < len(m): i += f.write(m[i:i + (1 << 20)]) or 0
    f.flush()
def _rn(f, n):
    b = bytearray(n); m = memoryview(b); i = 0
    while i < n:
        k = f.readinto(m[i:])
        if not k: raise EOFError
        i += k
    return b
def _rd(f): h = json.loads(bytes(_rn(f, struct.unpack("<I", _rn(f, 4))[0]))); return h, {k: np.frombuffer(_rn(f, int(np.prod(s)) * np.dtype(d).itemsize), d).reshape(s) for k, d, s in h.pop("a")}
def worker_main(device, threads=0):
    if WIN: import msvcrt; msvcrt.setmode(0, os.O_BINARY); msvcrt.setmode(1, os.O_BINARY)
    out = os.fdopen(os.dup(1), "wb"); os.dup2(2, 1); inp = sys.stdin.buffer; import onnxruntime as ort
    ort.set_default_logger_severity(3); sess = {}
    def get(n):
        if n not in sess:
            if not n.startswith("sam"): sess.clear()      # immer nur ein grosses Modell im Grafikspeicher
            o = ort.SessionOptions(); o.intra_op_num_threads = threads; o.enable_mem_pattern = False; o.add_session_config_entry("session.disable_quant_qdq", "1")
            pr = (["WebGpuExecutionProvider"] if device == "gpu" else []) + ["CPUExecutionProvider"]; s = ort.InferenceSession(os.path.join(MODELS, n + ".onnx"), o, providers=pr)
            if device == "gpu" and "WebGpuExecutionProvider" not in s.get_providers(): raise RuntimeError("keine passende Grafikkarte / no suitable GPU")
            sess[n] = s
        return sess[n]
    while True:
        try: h, a = _rd(inp)
        except EOFError: return
        try:
            if h["m"] == "?": _wr(out, dict(ok=True, p=ort.get_available_providers()), {}); continue
            s = get(h["m"]); names = [i.name for i in s.get_inputs()]; r = s.run(None, {names[int(k)] if k.isdigit() else k: v for k, v in a.items()})
            if any(not np.isfinite(x).all() for x in r if x.dtype.kind == "f"): raise RuntimeError("NaN")
            _wr(out, dict(ok=True), {str(i): np.asarray(x) for i, x in enumerate(r)})
        except Exception as e: _wr(out, dict(ok=False, e=repr(e)[:500]), {})
class Engine:
    """device: auto | gpu | cpu"""
    def __init__(s): s.p = None; s.dev = None; s.want = "auto"; s.bad = {"colorize"}; s.checked = None; s.lock = threading.RLock(); s.note = ""; s.threads = 0
    def _start(s, dev):
        s.stop(); cmd = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, "-m", "retouchinator"]; env = dict(os.environ); env.setdefault("PYTHONPATH", os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))); s.p = subprocess.Popen(cmd + ["--ai-worker", dev, str(s.threads)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL if not os.environ.get("RT_DEBUG") else None, env=env, bufsize=0, creationflags=0x08000000 if WIN else 0); s.dev = dev
    def stop(s):
        if s.p:
            try: s.p.kill(); s.p.wait(5); s.p.stdin.close(); s.p.stdout.close()
            except Exception: pass
            s.p = None
    def _call(s, m, a): _wr(s.p.stdin, dict(m=m), a); h, r = _rd(_Raw(s.p.stdout)); return h, r
    def gpu_ok(s):
        """einmalige Probe: rechnet die Grafikkarte dasselbe wie der Prozessor?"""
        if s.checked is None:
            s.checked = False
            try:
                x = np.random.default_rng(0).random((1, 3, 64, 64)).astype(F); r = {}
                for d in ("cpu", "gpu"):
                    s._start(d); h, o = s._call("upscale", {"0": x})
                    if not h["ok"]: s.note = h["e"]; return False
                    r[d] = o["0"]
                s.checked = bool(np.abs(r["cpu"] - r["gpu"]).max() < .03); s.note = "" if s.checked else T("Grafikkarte rechnet abweichend, daher Prozessor|GPU/CPU mismatch")
            except (EOFError, OSError, struct.error) as e: s.note = T("Grafikkarte nicht nutzbar|GPU not usable")
        return s.checked
    def bench(s, prog=lambda f: None):
        """Grafikkarte pruefen und mit dem Prozessor vergleichen -> dict(gpu=Sekunden|None, cpu=Sekunden, same=bool)"""
        with s.lock:
            s.checked = None; s.bad = {"colorize"}; s.note = ""; ok = s.gpu_ok(); prog(.35); r = dict(gpu=None, cpu=None, same=None); x = np.random.default_rng(0).random((1, 4, 512, 512)).astype(F); o = {}
            for i, d in enumerate(("gpu", "cpu") if ok else ("cpu",)):
                try:
                    s._start(d); h, _ = s._call("denoise", {"0": x}); t = time.time()       # erster Lauf laedt nur
                    for _ in range(3): h, q = s._call("denoise", {"0": x})
                    if h["ok"]: r[d] = (time.time() - t) / 3; o[d] = q["0"]
                    else: s.note = h["e"]
                except (EOFError, OSError, struct.error) as e: s.note = repr(e)
                prog(.6 + .35 * i)
            if len(o) == 2: r["same"] = bool(np.abs(o["gpu"] - o["cpu"]).max() < .03)
            if ok and (r["gpu"] is None or r["same"] is False): s.checked = False
            s.stop(); prog(1.); return r
    def run(s, m, *arrs, **named):
        a = {str(i): np.ascontiguousarray(x) for i, x in enumerate(arrs)}; a.update({k: np.ascontiguousarray(v) for k, v in named.items()})
        if not os.path.exists(os.path.join(MODELS, m + ".onnx")): raise AIError(T("KI-Modell fehlt: |AI model missing: ") + m)
        with s.lock:
            dev = "cpu" if s.want == "cpu" or m in s.bad else ("gpu" if s.gpu_ok() else "cpu")
            for t in range(3):
                try:
                    if s.p is None or s.p.poll() is not None or s.dev != dev: s._start(dev)
                    h, r = s._call(m, a)
                    if h["ok"]: v = [r[str(i)] for i in range(len(r))]; return v[0] if len(v) == 1 else v
                    err = h["e"]
                except (EOFError, OSError, struct.error) as e: err = repr(e); s.stop()
                if dev == "gpu": s.bad.add(m); s.note = f"{m}: {err}"; dev = "cpu"
                elif t: break
            raise AIError(T("KI-Berechnung fehlgeschlagen: |AI computation failed: ") + err)
class _Raw:
    def __init__(s, f): s.f = f
    def readinto(s, m): return s.f.readinto(m)
engine = Engine()
_nop = lambda f: None
def tiled(img, fn, tile, ov, scale=1, prog=_nop, out_ch=3):
    """Kachelweise rechnen mit weicher Ueberblendung; Speicherbedarf haengt nur von der Kachelgroesse ab"""
    h, w = img.shape[:2]; st = tile - 2 * ov; H, W = max(h, 1), max(w, 1); acc = np.zeros((H * scale, W * scale, out_ch), F); wt = np.zeros((H * scale, W * scale, 1), F); pos = lambda n: sorted({min(max(0, i), max(0, n - tile)) for i in range(0, max(n - 2 * ov, 1), st)}); ys, xs = pos(h), pos(w); n = 0
    r = np.minimum(np.arange(tile * scale) + .5, np.arange(tile * scale)[::-1] + .5); r = np.clip(r / (ov * scale), 1e-3, 1).astype(F); win = np.outer(r, r)[..., None]
    for y in ys:
        for x in xs:
            t = img[y:y + tile, x:x + tile]; ph, pw = tile - t.shape[0], tile - t.shape[1]; q = np.pad(t, ((0, ph), (0, pw), (0, 0)), mode="reflect" if ph < t.shape[0] and pw < t.shape[1] else "symmetric") if ph or pw else t
            o = fn(q); hh, ww = t.shape[0] * scale, t.shape[1] * scale; wi = win[:hh, :ww]; acc[y * scale:y * scale + hh, x * scale:x * scale + ww] += o[:hh, :ww] * wi; wt[y * scale:y * scale + hh, x * scale:x * scale + ww] += wi; n += 1; prog(n / (len(ys) * len(xs)))
    return acc / wt
nchw = lambda a: a.transpose(2, 0, 1)[None].astype(F)
hwc = lambda a: a[0].transpose(1, 2, 0)
def noise_level(a):
    """Rauschen je Kanal aus der feinsten Diagonalen, robust gegen Bildinhalt: glatteste Bereiche zaehlen"""
    k = np.outer([1, -2, 1], [1, -2, 1]).astype(F) / 6; r = []
    for i in range(3):
        d = cv2.filter2D(np.ascontiguousarray(a[..., i]), -1, k); e = np.sqrt(np.maximum(cv2.blur(d * d, (17, 17)), 0)[8:-8:8, 8:-8:8]); r.append(float(np.percentile(e, 20)) if e.size else .01)
    # raeumlich zusammenhaengendes Rauschen (Kameras, JPEG) wird vom feinsten Band unterschaetzt
    s = cv2.resize(a, (max(8, a.shape[1] // 2), max(8, a.shape[0] // 2)), interpolation=cv2.INTER_AREA); d = cv2.filter2D(lum(s), -1, k); e = np.sqrt(np.maximum(cv2.blur(d * d, (17, 17)), 0)[8:-8:8, 8:-8:8]); c = float(np.percentile(e, 20)) * 1.6 if e.size else 0
    return max(float(np.mean(r)), c)
def noise_map(a, n=8):
    """ortsabhaengige Rauschkarte: Streuung glatter 8x8-Bloecke je Helligkeitsstufe. Erfasst auch grobes und helligkeitsabhaengiges Kamerarauschen"""
    h, w = a.shape[0] // n * n, a.shape[1] // n * n; fine = noise_level(a)
    if h < 64 or w < 64: return np.full(a.shape[:2], fine, F)
    b = a[:h, :w].reshape(h // n, n, w // n, n, 3).transpose(0, 2, 4, 1, 3).reshape(-1, 3, n, n); t = (np.arange(n, dtype=F) - (n - 1) / 2); t /= np.sqrt((t * t).sum() * n); mu = b.mean((2, 3), keepdims=True); d = b - mu; gx, gy = (d * t).sum((2, 3)), (d * t[:, None]).sum((2, 3)); v = ((d * d).sum((2, 3)) - gx * gx - gy * gy) / (n * n - 3); sd = np.sqrt(np.maximum(v.mean(1), 0)); l = mu[:, :, 0, 0] @ LUM
    q = np.unique(np.quantile(l, np.linspace(0, 1, 9))); xs, ys = [], []
    for lo, hi in zip(q[:-1], q[1:]):
        k = (l >= lo) & (l <= hi)
        if k.sum() >= 30: xs.append(float(l[k].mean())); ys.append(float(np.percentile(sd[k], 6)) * 1.1)
    if not xs: return np.full(a.shape[:2], fine, F)
    ys = np.minimum(np.array(ys), max(fine, .0015) * 2.6); ys = np.array([np.median(ys[max(0, i - 1):i + 2]) for i in range(len(ys))]); o = np.argsort(xs); return np.interp(gauss(lum(a), 6), np.array(xs)[o], ys[o]).astype(F)
def denoise(rgb, strength=1., colour=1., keep=.0, prog=_nop):
    """strength: 0..2 relativ zum gemessenen Rauschen; colour: Anteil Farbrauschen; keep: Restkorn"""
    a = clip01(rgb).astype(F); m = np.clip(np.maximum(noise_map(a), .002) * strength, 0, .3); r = tiled(np.dstack([a, m]), lambda t: hwc(engine.run("denoise", nchw(t))), 512, 32, 1, prog); d = r - a
    dl = lum3(d); d = dl * (1 - keep) + (d - dl) * colour; return clip01(a + d * min(1, strength * 1.5)).astype(F)
def remove_stars(rgb, prog=_nop, passes=1):
    """-> (sternloses Bild, Sternebild). Kombination per Negativ multiplizieren ergibt wieder das Original."""
    a = clip01(rgb).astype(F); r = a
    for i in range(passes): r = clip01(tiled(r, lambda t: hwc(engine.run("stars", nchw(t))), 512, 48, 1, lambda f: prog((i + f) / passes)))
    r = np.minimum(r, a + .004); m = cv2.dilate((mx3(a - r) > .03).astype(F), np.ones((5, 5)))     # Farbreste an Sternorten durch die Farbe der Umgebung ersetzen
    if m.any(): y = lum3(r); r = np.where(m[..., None] > 0, np.maximum(y + membrane(gauss(r - y, .7), m), 0), r); r = np.minimum(r, a + .004)
    st = clip01(1 - (1 - a) / np.maximum(1 - r, 1e-4)); return r.astype(F), st.astype(F)
def upscale(rgba, factor=2, prog=_nop, tile=192):
    r = tiled(clip01(rgba[..., :3]).astype(F), lambda t: hwc(engine.run("upscale", nchw(t))), tile, 12, 4, prog); H, W = rgba.shape[0] * factor, rgba.shape[1] * factor
    if factor != 4: r = cv2.resize(r, (W, H), interpolation=cv2.INTER_AREA)
    return np.dstack([clip01(r), clip01(cv2.resize(rgba[..., 3], (W, H), interpolation=cv2.INTER_CUBIC))]).astype(F)
def _fit(a, n): return cv2.resize(a, (n, n), interpolation=cv2.INTER_AREA if max(a.shape[:2]) > n else cv2.INTER_CUBIC)
def refine(rgb, m, r=None):
    """Maskenkante an Bildkanten anschmiegen (Haare, Fell)"""
    h, w = m.shape; r = r or max(2, max(h, w) / 300); g = guided(lum(rgb), m, r, 1e-4); band = cv2.dilate(((m > .03) & (m < .97)).astype(F), np.ones((3, 3)), iterations=max(1, int(r))); q = m + (clip01(g) - m) * gauss(band, r / 2); return clip01((q - .03) / .94).astype(F)
def subject(rgb):
    a = clip01(rgb).astype(F); o = engine.run("isnet", nchw(_fit(a, 1024) - .5)); m = (o[0] if isinstance(o, list) else o)[0, 0]; m = (m - m.min()) / max(np.ptp(m), 1e-6); return refine(a, cv2.resize(m.astype(F), (a.shape[1], a.shape[0]), interpolation=cv2.INTER_CUBIC))
class Sam:
    """Objekte per Klick oder Rahmen: das Bild wird einmal erfasst, jeder Klick antwortet sofort"""
    def __init__(s, rgb):
        a = clip01(rgb).astype(F); h, w = a.shape[:2]; k = 1024 / max(h, w); s.k, s.h, s.w = k, h, w; q = cv2.resize(a, (max(1, round(w * k)), max(1, round(h * k))), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR) * 255; q = (q - np.array([123.675, 116.28, 103.53], F)) / np.array([58.395, 57.12, 57.375], F); p = np.zeros((1024, 1024, 3), F); p[:q.shape[0], :q.shape[1]] = q; s.nh, s.nw = q.shape[:2]; s.emb = engine.run("sam_encoder", nchw(p)); s.rgb = a
    def mask(s, pts=(), box=None):
        """pts: [(x,y,1|0)]"""
        c = [[x * s.k, y * s.k] for x, y, _ in pts]; l = [float(q) for *_, q in pts]
        if box: c += [[box[0] * s.k, box[1] * s.k], [box[2] * s.k, box[3] * s.k]]; l += [2., 3.]
        else: c.append([0, 0]); l.append(-1.)
        low = np.zeros((1, 1, 256, 256), F); _, iou, lr = engine.run("sam_decoder", image_embeddings=s.emb, point_coords=np.array([c], F), point_labels=np.array([l], F), mask_input=low, has_mask_input=np.zeros(1, F), orig_im_size=np.array([s.nh, s.nw], F)); n = len(pts) + (2 if box else 0); i = int(np.argmax(iou[0, 1:])) + 1 if n < 3 and iou.shape[1] > 1 else 0; i = int(np.argmax(iou[0])) if n >= 3 else i
        m = cv2.resize(lr[0, i], (1024, 1024), interpolation=cv2.INTER_CUBIC)[:s.nh, :s.nw]; m = 1 / (1 + np.exp(-np.clip(m * 1.5, -30, 30))); return refine(s.rgb, cv2.resize(m.astype(F), (s.w, s.h), interpolation=cv2.INTER_CUBIC))
def depth(rgb, size=1024):
    a = clip01(rgb).astype(F); h, w = a.shape[:2]; q = (_fit(a, 518) - np.array([.485, .456, .406], F)) / np.array([.229, .224, .225], F); d = np.squeeze(engine.run("depth", nchw(q))).astype(F); lo, hi = np.percentile(d, .5), np.percentile(d, 99.5); d = clip01((d - lo) / max(hi - lo, 1e-6)).astype(F); k = min(1, size / max(h, w)); W, H = max(8, round(w * k)), max(8, round(h * k)); s = cv2.resize(a, (W, H), interpolation=cv2.INTER_AREA); return clip01(guided(lum(s), cv2.resize(d, (W, H), interpolation=cv2.INTER_CUBIC), 6, 2e-4)).astype(F)
def colorize(rgb, sat=1.):
    a = clip01(rgb).astype(F); l = rgb2lab(np.repeat(lum3(a), 3, 2))[..., 0]; g = np.zeros((*l.shape, 3), F); g[..., 0] = l; q = lab2rgb(g); ab = hwc(engine.run("colorize", nchw(_fit(q, 512)))); ab = cv2.resize(ab.astype(F), (a.shape[1], a.shape[0]), interpolation=cv2.INTER_CUBIC); k = max(2, max(a.shape[:2]) / 512); ab = guided(l / 100, ab, k * 2, 1e-3) * sat; return clip01(lab2rgb(np.dstack([l, ab]))).astype(F)
def membrane(d, m, it=None):
    """d (HxWxC) ist ausserhalb der Maske m bekannt; Inneres glatt fortsetzen (Pull-Push-Pyramide mit Nachglaettung)"""
    if min(m.shape) <= 4: k = (m < .5)[..., None]; v = (d * k).sum((0, 1)) / max(k.sum(), 1); return np.where(k, d, v).astype(F)
    k = (m < .5).astype(F)[..., None]; h, w = m.shape; H, W = (h + 1) // 2, (w + 1) // 2; pd = np.pad(d * k, ((0, h % 2), (0, w % 2), (0, 0))); pk = np.pad(k, ((0, h % 2), (0, w % 2), (0, 0))); A = lambda x: cv2.resize(x, (W, H), interpolation=cv2.INTER_AREA).reshape(H, W, -1); sk = A(pk); sd = A(pd) / np.maximum(sk, 1e-6); r = membrane(sd, (sk[..., 0] <= 1e-6).astype(F)); u = cv2.resize(r, (W * 2, H * 2), interpolation=cv2.INTER_LINEAR).reshape(H * 2, W * 2, -1)[:h, :w]; o = np.where(k > 0, d, u).astype(F)
    for _ in range(8): o = np.where(k > 0, d, cv2.blur(o, (3, 3), borderType=cv2.BORDER_REPLICATE).reshape(o.shape))
    return o.astype(F)
def _lama(img, m): o = engine.run("inpaint", nchw(img), m[None, None].astype(F)); o = hwc(o); return clip01(o / 255 if o.max() > 2 else o).astype(F)
def inpaint(rgb, mask, prog=_nop):
    """Maskierten Bereich (0..1) passend zur Umgebung auffuellen. Beliebige Bildgroesse; gerechnet wird in 512er-Ausschnitten."""
    a = clip01(rgb).astype(F); m = (mask > .02).astype(np.uint8); out = a.copy()
    if not m.any(): return out
    H, W = m.shape; j = max(3, max(H, W) // 200); n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(m, np.ones((j, j)))); order = sorted(range(1, n), key=lambda i: -st[i][4])
    for q, i in enumerate(order):
        x, y, w, h = st[i][:4]; mi = (lab == i) & (m > 0) if n > 2 else m > 0
        if not mi.any(): continue
        ys, xs = np.nonzero(mi); x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1; side = int(min(max(256, max(x1 - x0, y1 - y0) * 2.2), max(H, W))); cx, cy = (x0 + x1) // 2, (y0 + y1) // 2; bx, by = int(np.clip(cx - side // 2, 0, max(0, W - side))), int(np.clip(cy - side // 2, 0, max(0, H - side))); ex, ey = min(W, bx + side), min(H, by + side); c = out[by:ey, bx:ex]; cm = mi[by:ey, bx:ex].astype(np.uint8); allm = m[by:ey, bx:ex] if q < len(order) - 1 else cm; ch, cw = c.shape[:2]; k = 512 / max(ch, cw); s1 = (max(1, round(cw * k)), max(1, round(ch * k)))
        t = cv2.resize(c, s1, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC); tm = (cv2.resize(np.maximum(cm, allm).astype(F), s1, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR) > .01).astype(np.uint8); tm = cv2.dilate(tm, np.ones((3, 3))); P = lambda z, mo: np.pad(z, ((0, 512 - z.shape[0]), (0, 512 - z.shape[1])) + ((0, 0),) * (z.ndim - 2), mode=mo); ref = "reflect" if min(t.shape[:2]) > 256 else "symmetric"; tt, mm = P(t, ref), P(tm, ref); r = _lama(clip01(tt), mm)[:t.shape[0], :t.shape[1]]
        f = cv2.resize(r, (cw, ch), interpolation=cv2.INTER_CUBIC)
        if k < .9: # feine Koernung der Umgebung nachbilden, damit die Stelle nicht glatt wirkt
            ring = (cv2.dilate(cm, np.ones((31, 31))) > 0) & (cm == 0); hf = c - gauss(c, .6 / k)
            if ring.sum() > 200: sd = np.median(np.abs(hf[ring]), 0) * 1.48; g = np.random.default_rng(1).standard_normal((ch, cw, 1)).astype(F); f = f + gauss(g, .6) * 1.9 * sd * .8
        f = np.where(cm[..., None] > 0, f, c); soft = cv2.GaussianBlur(cv2.dilate(cm.astype(F), np.ones((3, 3))), (0, 0), 1.2)[..., None]; full = f; d = c - cv2.resize(r, (cw, ch), interpolation=cv2.INTER_CUBIC); cor = membrane(gauss(d, 1.5), (cv2.dilate(cm, np.ones((5, 5))) > 0).astype(F)); full = np.where(cm[..., None] > 0, f + np.clip(cor, -.12, .12), c); out[by:ey, bx:ex] = clip01(c + (full - c) * np.maximum(soft, cm[..., None])); prog((q + 1) / len(order))
    return out.astype(F)
def outpaint(rgba, l, t, r, b, prog=_nop):
    """Bild nach aussen erweitern, in Schritten von hoechstens einem Viertel der Bildgroesse"""
    a = rgba[..., :3]; al = rgba[..., 3]; todo = [l, t, r, b]; tot = max(sum(todo), 1); done = 0; a = np.where(al[..., None] > .5, a, a)
    while sum(todo):
        st = [min(x, max(16, int(.22 * a.shape[1 - i % 2]))) for i, x in enumerate(todo)]; h, w = a.shape[:2]; p = cv2.copyMakeBorder(a, st[1], st[3], st[0], st[2], cv2.BORDER_REPLICATE); m = np.ones(p.shape[:2], F); m[st[1]:st[1] + h, st[0]:st[0] + w] = 0; S = max(p.shape[:2]); k = min(1, 512 / S); s1 = (max(1, round(p.shape[1] * k)), max(1, round(p.shape[0] * k))); pt = np.zeros((512, 512, 3), F); pm = np.ones((512, 512), F); q = cv2.resize(p, s1, interpolation=cv2.INTER_AREA); qm = (cv2.resize(m, s1, interpolation=cv2.INTER_AREA) > 0).astype(F); pt[:] = np.pad(q, ((0, 512 - s1[1]), (0, 512 - s1[0]), (0, 0)), mode="edge"); pm[:s1[1], :s1[0]] = qm; o = cv2.resize(_lama(clip01(pt), pm)[:s1[1], :s1[0]], (p.shape[1], p.shape[0]), interpolation=cv2.INTER_CUBIC); d = gauss(p - o, 2); f = o + np.clip(membrane(d, cv2.dilate(m, np.ones((5, 5)))), -.15, .15); w2 = cv2.GaussianBlur(m, (0, 0), 1.2)[..., None]; w2 = np.maximum(w2, m[..., None]); a = clip01(p + (f - p) * w2); todo = [x - y for x, y in zip(todo, st)]; done += sum(st); prog(done / tot)
    return np.dstack([a, np.ones(a.shape[:2], F)]).astype(F)
