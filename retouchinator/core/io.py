"""Oeffnen und Speichern aller Formate."""
import os, io as _io, struct, math, copy
os.environ.setdefault("OPENCV_IO_ENABLE_OPENEXR", "1")
from .base import *
from .doc import *
from . import color, raw
from PIL import Image, ImageOps
Image.MAX_IMAGE_PIXELS = None
try: import pillow_heif; pillow_heif.register_heif_opener()
except Exception: pass
try: import pillow_jxl
except Exception: pass
RASTER = "png jpg jpeg jpe jfif tif tiff bmp gif webp ico tga ppm pgm pbm jp2 j2k jxl avif heic heif exr hdr psd psb ora kra pdf svg svgz eps ai fits fit fts rtn".split()
OPENABLE = RASTER + raw.EXT
SAVE = {"rtn": "Retouchinator (*.rtn)", "psd": "Photoshop (*.psd)", "psb": "Photoshop groß|Photoshop large (*.psb)", "ora": "OpenRaster – GIMP, Krita (*.ora)", "tif": "TIFF (*.tif)", "png": "PNG (*.png)", "jpg": "JPEG (*.jpg)", "webp": "WebP (*.webp)", "avif": "AVIF (*.avif)", "jxl": "JPEG XL (*.jxl)", "heic": "HEIC (*.heic)", "exr": "OpenEXR 32 Bit (*.exr)", "hdr": "Radiance HDR (*.hdr)", "gif": "GIF (*.gif)", "bmp": "BMP (*.bmp)", "tga": "Targa (*.tga)", "jp2": "JPEG 2000 (*.jp2)", "pdf": "PDF (*.pdf)", "svg": "SVG (*.svg)", "eps": "EPS (*.eps)", "fits": "FITS (*.fits)"}
def ext(p): return os.path.splitext(p)[1][1:].lower()
def orient(a, o): return {2: lambda: a[:, ::-1], 3: lambda: a[::-1, ::-1], 4: lambda: a[::-1], 5: lambda: a.swapaxes(0, 1), 6: lambda: np.rot90(a, 3), 7: lambda: a[::-1, ::-1].swapaxes(0, 1), 8: lambda: np.rot90(a)}.get(o, lambda: a)()
def rgba(a):
    """beliebiges Feld -> HxWx4 im gleichen Typ"""
    m = MX[a.dtype]
    if a.ndim == 2: a = a[..., None]
    if a.shape[2] == 1: a = np.repeat(a, 3, 2)
    elif a.shape[2] == 2: a = np.dstack([a[..., 0]] * 3 + [a[..., 1]])
    if a.shape[2] == 3: a = np.dstack([a, np.full(a.shape[:2], m, a.dtype)])
    return np.ascontiguousarray(a[..., :4])
def norm(a):
    if a.dtype == bool: return a.astype(np.uint8) * 255
    if a.dtype in (np.uint8, np.uint16, np.float32): return a if a.dtype.isnative else a.astype(a.dtype.newbyteorder("="))
    if a.dtype.kind == "f": return a.astype(F)
    if a.dtype.kind == "u": return (a / np.iinfo(a.dtype).max * 65535 + .5).astype(np.uint16)
    lo = a.min(); return np.clip((a.astype(np.float64) - min(lo, 0)) / (np.iinfo(a.dtype).max if a.dtype.itemsize < 4 else max(a.max() - min(lo, 0), 1)) * 65535, 0, 65535).astype(np.uint16)
def _tmpname(x): import tempfile; h, q = tempfile.mkstemp(x); os.close(h); return q
def _ascii(path, fn):
    """Bibliotheken ohne Unicode-Pfade (Windows) bekommen eine Kopie mit einfachem Namen"""
    if not WIN or path.isascii(): return fn(path)
    import shutil; q = _tmpname(os.path.splitext(path)[1]); shutil.copyfile(path, q)
    try: return fn(q)
    finally: os.remove(q)
def from_array(a, name, icc=None, linear=False, **k):
    a = rgba(norm(a)); bits = {1: 8, 2: 16, 4: 32}[a.dtype.itemsize]
    if bits == 32:
        a = np.nan_to_num(a, nan=0, posinf=1, neginf=0).astype(F)
        if not linear: a = np.dstack([srgb2lin(a[..., :3]), a[..., 3]])
    d = Document(a.shape[1], a.shape[0], bits, name, icc if icc and color.matrix_profile(icc) is not None or icc else None); d.layers = [d.pixel_layer(a, "Hintergrund|Background")]; d.active = d.layers[0].id
    for q, v in k.items(): setattr(d, q, v)
    return d
def load(path, raw_params=None):
    """Datei -> Document"""
    e = ext(path); name = os.path.basename(path)
    if not os.path.exists(path): raise FileNotFoundError(path)
    if e == "rtn": return load_native(path)
    if e in ("psd", "psb"): return load_psd(path)
    if e in ("ora", "kra"): return load_ora(path)
    if e in raw.EXT:
        info = raw.exif(path); a = raw.decode(path); a, lens = raw.lens_correct(a, info); v = raw_params or raw.defaults(); d = from_array(fromf(raw.develop(a, v), np.uint16), name); d.meta = {k: str(x) for k, x in info.items()}; d.meta["Lensfun"] = lens or "–"; d.layers[0].name = "RAW: " + name; d.layers[0].aux = {"raw": path, "rawv": v}; return d
    if e in ("tif", "tiff"):
        import tifffile
        try:
            with tifffile.TiffFile(path) as t:
                p = t.pages[0]; a = p.asarray(); icc = p.tags.get(34675); icc = icc.value if icc else None; ph = p.photometric.name if p.photometric else ""; o = p.tags.get(274); more = [q for q in t.pages[1:20] if q.shape[:2] == p.shape[:2]]
                if p.planarconfig == 2 and a.ndim == 3: a = np.moveaxis(a, 0, -1)
                if p.tags.get(339) and a.dtype.kind == "f" and a.size and np.nanmax(a) > 4: a = a / np.nanmax(a)
                if ph in ("MINISWHITE", "MINISBLACK", "RGB", "YCBCR", "LINEAR_RAW") or ph == "" :
                    if ph == "MINISWHITE": a = np.iinfo(a.dtype).max - a if a.dtype.kind == "u" else ~a
                    if o: a = orient(a, o.value)
                    d = from_array(a, name, icc if icc and icc[16:20] == b"RGB " else None, linear=a.dtype.kind == "f")
                    for i, q in enumerate(more):
                        try: b = rgba(norm(orient(q.asarray(), o.value if o else 1))); d.layers.append(d.pixel_layer(b, f"Seite|Page"))
                        except Exception: break
                    return d
        except (ValueError, KeyError, tifffile.TiffFileError): pass
    if e in ("exr", "hdr"):
        if e == "exr":
            import OpenEXR
            ch = _ascii(path, lambda p: OpenEXR.File(p).channels()); g = lambda n: ch[n].pixels.astype(F) if n in ch else None; a = g("RGBA") if "RGBA" in ch else g("RGB") if "RGB" in ch else None
            if a is None: b = [g(n) for n in "RGBA"]; y = g("Y") if "Y" in ch else next(iter(ch.values())).pixels.astype(F); a = np.dstack([x if x is not None else (y if y.ndim == 2 else y[..., 0]) for x in b[:3]] + ([b[3]] if b[3] is not None else []))
        else: a = imread(path, cv2.IMREAD_UNCHANGED)[..., ::-1]
        return from_array(a.astype(F), name, linear=True)
    if e in ("fits", "fit", "fts"): return from_array(load_fits(path), name, linear=True)
    if e == "pdf" or e == "ai":
        import pypdfium2 as pp
        pdf = pp.PdfDocument(path); d = None
        for i in range(min(len(pdf), 50)):
            a = np.asarray(pdf[i].render(scale=300 / 72, fill_color=(255, 255, 255, 0), may_draw_forms=True, rev_byteorder=True).to_numpy()); a = rgba(a.copy())
            if d is None: d = from_array(a, name)
            else: l = d.pixel_layer(a, "Seite|Page"); l.name += f" {i + 1}"; l.visible = False; d.layers.append(l)
        return d
    if e in ("svg", "svgz"):
        from PySide6.QtSvg import QSvgRenderer; from PySide6.QtGui import QImage, QPainter
        r = QSvgRenderer(path); z = r.defaultSize(); 
        if not r.isValid(): raise ValueError(T("SVG nicht lesbar|Cannot read SVG"))
        k = max(1., 2000 / max(z.width(), z.height(), 1)); im = QImage(max(1, int(z.width() * k)), max(1, int(z.height() * k)), QImage.Format_RGBA8888); im.fill(0); q = QPainter(im); r.render(q); q.end(); return from_array(np.frombuffer(im.constBits(), np.uint8).reshape(im.height(), im.bytesPerLine() // 4, 4)[:, :im.width()].copy(), name)
    if e == "eps":
        import shutil
        if not any(shutil.which(g) for g in ("gs", "gswin64c", "gswin32c")): raise ValueError(T("Zum Öffnen von EPS wird Ghostscript benötigt (Paket „ghostscript“).|Opening EPS needs Ghostscript (package 'ghostscript')."))
    if e in ("png", "jp2", "j2k"):
        a = imread(path, cv2.IMREAD_UNCHANGED | cv2.IMREAD_IGNORE_ORIENTATION)
        if a is not None and a.dtype == np.uint16:
            if a.ndim == 3: a = np.ascontiguousarray(a[..., [2, 1, 0] + ([3] if a.shape[2] == 4 else [])])
            with Image.open(path) as im: icc = im.info.get("icc_profile"); return from_array(a, name, icc if icc and icc[16:20] == b"RGB " else None)
    with Image.open(path) as im:
        icc, ex, dpi = im.info.get("icc_profile"), im.getexif(), im.info.get("dpi"); meta = raw.exif(path); fr = getattr(im, "n_frames", 1)
        if e == "gif" and fr > 1:
            d = None
            for i in range(min(fr, 200)):
                im.seek(i); a = np.asarray(im.convert("RGBA")).copy()
                if d is None: d = from_array(a, name); d.layers[0].name = "Bild 1"
                else: l = d.pixel_layer(a, f"Bild {i + 1}|Frame {i + 1}"); d.layers.append(l)
            d.active = d.layers[-1].id; return d
        if e == "eps": im.load(scale=4)
        im = ImageOps.exif_transpose(im)
        if im.mode == "CMYK":
            try: im = ImageCms_to_rgb(im, icc)
            except Exception: im = im.convert("RGB")
            icc = None
        elif im.mode == "LAB": im = im.convert("RGB"); icc = None
        elif im.mode in ("P", "PA", "1", "LA", "La", "RGBa", "YCbCr", "HSV"): im = im.convert("RGBA" if "transparency" in im.info or "A" in im.mode or "a" in im.mode else "RGB")
        elif im.mode.startswith("I;16") or im.mode == "I": a = np.asarray(im); a = a.astype(np.uint16) if im.mode == "I" and a.max() < 65536 else a; return from_array(np.asarray(a, np.uint16), name)
        elif im.mode == "F": return from_array(np.asarray(im), name, linear=True)
        a = np.asarray(im).copy(); d = from_array(a, name, icc if icc and icc[16:20] == b"RGB " else None)
        ex[274] = 1 if 274 in ex else ex.get(274, 1); d.exif = ex.tobytes() if len(ex) > 1 else None; d.meta = {k: str(v) for k, v in meta.items()}
        try: d.dpi = float(dpi[0]) if dpi and dpi[0] > 1 else 300.
        except Exception: pass
        return d
def ImageCms_to_rgb(im, icc):
    from PIL import ImageCms
    return ImageCms.profileToProfile(im, color.prof(icc) if icc else ImageCms.ImageCmsProfile(color.FOGRA), color.prof(color.make_profile("sRGB")), outputMode="RGB")
def fits_read(path):
    """erstes Bild einer FITS-Datei -> (float64-Feld, Kopfdaten)"""
    with open(path, "rb") as f:
        if f.read(6) != b"SIMPLE": raise ValueError(T("Keine FITS-Datei|Not a FITS file"))
        f.seek(0)
        while True:
            h = {}; end = False
            while not end:
                b = f.read(2880)
                if len(b) < 2880: return None, {}
                for i in range(0, 2880, 80):
                    c = b[i:i + 80].decode("ascii", "replace"); k = c[:8].strip()
                    if k == "END": end = True; break
                    if c[8:10] == "= ":
                        v = c[10:].strip(); h[k] = v[1:].split("'")[0].strip() if v.startswith("'") else v.split("/")[0].strip()
            n = int(h.get("NAXIS", 0)); sh = [int(h[f"NAXIS{i}"]) for i in range(n, 0, -1)]; bp = int(h.get("BITPIX", 8)); cnt = int(np.prod(sh)) if n else 0; gc, pc = int(h.get("GCOUNT", 1) or 1), int(h.get("PCOUNT", 0) or 0); size = (cnt + pc) * gc * abs(bp) // 8
            if n >= 2 and cnt and h.get("XTENSION", "IMAGE").startswith("IMAGE"):
                d = np.dtype({8: "u1", 16: ">i2", 32: ">i4", 64: ">i8", -32: ">f4", -64: ">f8"}[bp]); r = f.read(cnt * d.itemsize)
                if len(r) < cnt * d.itemsize: raise ValueError(T("FITS-Datei ist unvollständig|FITS file is truncated"))
                return np.frombuffer(r, d).reshape(sh).astype(np.float64) * float(h.get("BSCALE", 1)) + float(h.get("BZERO", 0)), h
            f.seek(size + (-size % 2880), 1)
def fits_write(path, a):
    """a: Ebenen x Hoehe x Breite, float32"""
    c = [("SIMPLE", "T"), ("BITPIX", "-32"), ("NAXIS", "3")] + [(f"NAXIS{i + 1}", str(v)) for i, v in enumerate(a.shape[::-1])] + [("SOFTWARE", "'Retouchinator'")]; h = "".join(f"{k:<8}= {v:>20}".ljust(80) if v[0] != "'" else f"{k:<8}= {v:<20}".ljust(80) for k, v in c) + "END".ljust(80); d = a.astype(">f4").tobytes(); open(path, "wb").write(h.ljust(-(-len(h) // 2880) * 2880).encode() + d + bytes(-len(d) % 2880))
def load_fits(path):
    a, hd = fits_read(path)
    if a is None: raise ValueError(T("FITS ohne Bilddaten|FITS contains no image"))
    while a.ndim > 3: a = a[0]
    if a.ndim == 3 and a.shape[0] in (1, 3, 4): a = np.moveaxis(a, 0, -1)[..., :3]
    elif a.ndim == 3 and a.shape[2] not in (1, 3, 4): a = a[0]
    bz = str(hd.get("BAYERPAT", "")).strip().upper(); a = np.nan_to_num(a); mx = a.max(); a = a / (65535 if 1.5 < mx <= 65535 else mx if mx > 65535 else 1)
    if a.ndim == 2 and bz in ("RGGB", "BGGR", "GRBG", "GBRG"): u = (np.clip(a, 0, 1) * 65535).astype(np.uint16); a = cv2.cvtColor(u, {"RGGB": cv2.COLOR_BayerBG2RGB, "BGGR": cv2.COLOR_BayerRG2RGB, "GRBG": cv2.COLOR_BayerGB2RGB, "GBRG": cv2.COLOR_BayerGR2RGB}[bz]).astype(F) / 65535
    return np.ascontiguousarray(a[::-1]).astype(F)
# ------------------------------------------------------------------ Speichern
def flatten(doc, region=None, scale=None, layers=None, matte=None):
    a = doc.render(region, 0, layers) if region or layers else doc.flat()
    if scale and scale != 1: a = resize(a, max(1, round(a.shape[1] * scale)), max(1, round(a.shape[0] * scale)))
    if matte is not None: m = np.array(matte, F); a = np.dstack([a[..., :3] * a[..., 3:] + m * (1 - a[..., 3:]), np.ones(a.shape[:2], F)])
    return a
def resize(a, w, h):
    q = a.copy(); q[..., :3] *= q[..., 3:]; down = w < a.shape[1]; q = cv2.resize(q, (w, h), interpolation=cv2.INTER_AREA if down else cv2.INTER_LANCZOS4); q[..., 3] = clip01(q[..., 3]); q[..., :3] /= np.maximum(q[..., 3:], 1e-5); return np.maximum(q, 0)
def save(doc, path, quality=92, bits=None, icc="doc", cmyk=False, meta=True, region=None, scale=None, lossless=False, layers=None, progressive=True, dpi=None):
    """Dokument speichern. bits: 8/16/32, icc: 'doc' | Profilname | None"""
    e = ext(path); e = {"jpeg": "jpg", "tiff": "tif", "heif": "heic", "fit": "fits"}.get(e, e)
    if e == "rtn": return save_native(doc, path)
    if e == "ora": return save_ora(doc, path)
    if e in ("psd", "psb"): return save_psd(doc, path, big=e == "psb", bits=bits)
    a = flatten(doc, region, scale, layers); prof = doc.icc
    if e in ("exr", "hdr", "fits"):
        l = a if doc.linear else np.dstack([srgb2lin(a[..., :3]), a[..., 3]]); return atomic(path, lambda t: _hdr(t, e, l))
    if e == "tif" and bits == 32: a = a if doc.linear else np.dstack([srgb2lin(a[..., :3]), a[..., 3]]); icc = "sRGB linear"
    elif doc.linear: a = np.dstack([lin2srgb(a[..., :3]), a[..., 3]])
    if not (e == "tif" and bits == 32): a = clip01(a)
    if icc not in ("doc", None) and not (e == "tif" and bits == 32): tgt = color.make_profile(icc); a = np.dstack([color.convert(a[..., :3], prof, tgt), a[..., 3]]); prof = tgt
    ib = color.make_profile("sRGB linear") if e == "tif" and bits == 32 else (prof or color.make_profile("sRGB")) if icc is not None else None; bits = bits or (16 if doc.bits > 8 and e in ("png", "tif", "jp2", "jxl") else 8); alpha = a[..., 3].min() < .9995; dp = float(dpi or doc.dpi); ex = doc.exif if meta else None
    if e in ("jpg", "bmp", "eps", "pdf") or cmyk: a = np.dstack([a[..., :3] * a[..., 3:] + (1 - a[..., 3:]), np.ones(a.shape[:2], F)]); alpha = False
    x = a if alpha else a[..., :3]
    if e == "tif":
        import tifffile
        if cmyk: y = np.asarray(color.to_cmyk(fromf(color.convert(a[..., :3], prof, None), np.uint8))); return atomic(path, lambda t: tifffile.imwrite(t, y, photometric="separated", compression="zlib", resolution=(dp, dp), resolutionunit=2, iccprofile=open(color.FOGRA, "rb").read(), software="Retouchinator"))
        y = x.astype(F) if bits == 32 else fromf(x, DT[bits]); return atomic(path, lambda t: tifffile.imwrite(t, y, photometric="rgb", compression="zlib", predictor=bits != 32, resolution=(dp, dp), resolutionunit=2, iccprofile=ib, extrasamples=["unassalpha"] if alpha else None, software="Retouchinator"))
    if e in ("png", "jp2") and bits == 16:
        y = fromf(x, np.uint16)[..., [2, 1, 0] + ([3] if alpha else [])]
        def w16(t):
            ok, b = cv2.imencode("." + e, np.ascontiguousarray(y)); b = b.tobytes()
            if not ok: raise IOError(e)
            if e == "png" and ib: import zlib; c = b"iCCP" + b"ICC\0\0" + zlib.compress(ib); b = b[:33] + struct.pack(">I", len(c) - 4) + c + struct.pack(">I", zlib.crc32(c)) + b[33:]
            open(t, "wb").write(b)
        return atomic(path, w16)
    if e == "jxl" and bits == 16: bits = 8
    y = fromf(x, np.uint8); im = Image.fromarray(np.ascontiguousarray(y)); kw = {}
    if ib and e in ("png", "jpg", "webp", "avif", "jxl", "heic"): kw["icc_profile"] = ib
    if ex and e in ("jpg", "webp", "png", "avif", "heic"): kw["exif"] = ex
    if cmyk and e in ("jpg", "pdf"): im = color.to_cmyk(fromf(color.convert(a[..., :3], prof, None), np.uint8)); kw["icc_profile"] = open(color.FOGRA, "rb").read()
    if e == "svg":
        import base64; b = _io.BytesIO(); im.save(b, "PNG"); s = f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{im.width}" height="{im.height}" viewBox="0 0 {im.width} {im.height}"><image width="{im.width}" height="{im.height}" xlink:href="data:image/png;base64,{base64.b64encode(b.getvalue()).decode()}"/></svg>'; return atomic(path, lambda t: open(t, "w").write(s))
    f = {"jpg": "JPEG", "tga": "TGA", "jp2": "JPEG2000", "heic": "HEIF", "jxl": "JXL"}.get(e, e.upper())
    if e == "jpg": kw.update(quality=quality, subsampling=0 if quality >= 90 else 2, optimize=True, progressive=progressive, dpi=(dp, dp))
    elif e in ("webp", "avif", "heic"): kw["quality"] = quality; (kw.update(lossless=True) if e == "webp" and lossless else None)
    elif e == "jxl": kw.update(quality=quality, lossless=lossless)
    elif e == "png": kw["dpi"] = (dp, dp)
    elif e == "pdf": kw["resolution"] = dp; kw["quality"] = quality
    elif e == "gif": im = im.convert("RGBA").quantize(256, Image.Quantize.FASTOCTREE) if alpha else im.quantize(256)
    if f not in Image.registered_extensions().values() and f not in Image.SAVE: raise ValueError(T("Dieses Format wird nicht unterstützt: |Unsupported format: ") + e)
    return atomic(path, lambda t: im.save(t, f, **kw))
def atomic(path, fn):
    """erst in Nebendatei schreiben, dann ersetzen: ein Fehler zerstoert nie das Original"""
    d, n = os.path.split(os.path.abspath(path)); t = os.path.join(d, f".{os.getpid()}_{n}")
    try: fn(t); os.replace(t, path)
    finally: os.path.exists(t) and os.remove(t)
def _hdr(t, e, a):
    if e == "exr":
        import OpenEXR, shutil; OpenEXR.File({"compression": OpenEXR.ZIP_COMPRESSION, "type": OpenEXR.scanlineimage}, {"RGBA": np.ascontiguousarray(a, F)}).write(q := _tmpname(".exr")); shutil.copyfile(q, t); os.remove(q)
    elif e == "hdr": cv2.imencode(".hdr", np.maximum(a[..., 2::-1], 0).astype(F))[1].tofile(t)
    else:
        fits_write(t, np.moveaxis(a[::-1, :, :3], -1, 0))
# ------------------------------------------------------------------ PSD
PB = {"normal": b"norm", "darken": b"dark", "multiply": b"mul ", "burn": b"idiv", "lburn": b"lbrn", "darker": b"dkCl", "lighten": b"lite", "screen": b"scrn", "dodge": b"div ", "add": b"lddg", "lighter": b"lgCl", "overlay": b"over", "soft": b"sLit", "hard": b"hLit", "vivid": b"vLit", "linear": b"lLit", "pin": b"pLit", "hardmix": b"hMix", "diff": b"diff", "excl": b"smud", "sub": b"fsub", "div": b"fdiv", "hue": b"hue ", "sat": b"sat ", "colour": b"colr", "lum": b"lum ", "pass": b"pass"}
def load_psd(path):
    from psd_tools import PSDImage
    p = PSDImage.open(path); name = os.path.basename(path); bits = {8: 8, 16: 16, 32: 32}.get(p.depth, 8); icc = None
    try: icc = bytes(p.image_resources.get_data("icc_profile") or b"") or None
    except Exception: pass
    mode = p.color_mode.name; d = Document(p.width, p.height, bits, name, icc if icc and icc[16:20] == b"RGB " else None); inv_ = {v: k for k, v in PB.items()}; missing = set()
    def px(l):
        a = l.numpy()
        if a is None or a.size == 0: return None
        a = np.asarray(a, F)
        if mode == "CMYK" and a.shape[2] >= 4: im = Image.fromarray(((1 - a[..., :4]) * 255 + .5).astype(np.uint8), "CMYK"); c = np.asarray(ImageCms_to_rgb(im, icc)).astype(F) / 255; a = np.dstack([c, a[..., 4] if a.shape[2] > 4 else np.ones(a.shape[:2], F)])
        elif mode == "LAB" and a.shape[2] >= 3: c = lab2rgb(np.dstack([a[..., 0] * 100, a[..., 1] * 255 - 128, a[..., 2] * 255 - 128])); a = np.dstack([c, a[..., 3] if a.shape[2] > 3 else np.ones(a.shape[:2], F)])
        return fromf(rgba(a), DT[bits])
    def conv(l):
        o = None
        if l.is_group(): o = Layer("group", l.name); o.children = [q for q in (conv(c) for c in l) if q]
        else:
            o = psd_adj(l)
            if o is None and l.kind in ("solidcolorfill", "gradientfill", "patternfill", "shape", "type", "smartobject", "pixel"):
                a = px(l) if l.has_pixels() else None
                if a is None:
                    try: im = l.composite(); a = rgba(np.asarray(im.convert("RGBA"))) if im else None; a = fromf(tof(a), DT[bits]) if a is not None else None
                    except Exception: a = None
                if a is None: missing.add(l.name); return None
                o = Layer("pixel", l.name, px=Buf(a), M=np.array([[1, 0, l.left], [0, 1, l.top]], float))
            if o is None: missing.add(f"{l.name} ({l.kind})"); return None
        o.name = l.name; o.visible = bool(l.visible); o.opacity = l.opacity / 255; bm = l.blend_mode.value; o.blend = inv_.get(bm if isinstance(bm, bytes) else str(bm).encode(), "normal"); o.clip = bool(getattr(l, "clipping", getattr(l, "clipping_layer", False)))
        try:
            m = l.mask if l.has_mask() else None
            if m and not m.disabled:
                im = m.topil(); o.masks = []; k = Mask("pixel"); k.fill = m.background_color / 255; a = np.asarray(im.convert("L")).copy() if im is not None else None
                if a is not None and a.size: k.px = Buf(a); k.M = np.array([[1, 0, m.left], [0, 1, m.top]], float); o.masks.append(k)
        except Exception: missing.add(l.name + " (Maske)")
        return o
    d.layers = [q for q in (conv(l) for l in p) if q]
    if not d.layers:
        a = p.numpy(); a = np.asarray(a, F)
        if mode in ("CMYK", "LAB"): a = np.asarray(p.composite().convert("RGB")).astype(F) / 255
        d.layers = [d.pixel_layer(fromf(rgba(a), d.dt), "Hintergrund|Background")]
    d.active = d.layers[-1].id
    if missing: d.meta["PSD"] = T("Nicht übernommen: |Not imported: ") + ", ".join(sorted(missing))
    return d
def psd_adj(l):
    """wichtige Photoshop-Einstellungsebenen in eigene Anpassungen uebersetzen"""
    k = l.kind; mk = lambda op, **p: Layer("adj", l.name, op=op, params={**ADJ[op].defaults(), **p})
    try:
        if k == "invert": return mk("invert")
        if k == "threshold": return mk("threshold", t=l.threshold / 255)
        if k == "posterize": return mk("posterize", n=max(2, l.posterize))
        if k == "exposure": return mk("exposure", ev=float(l.exposure))
        if k == "vibrance": return mk("vibrance", v=l.vibrance / 100, s=l.saturation / 100)
        if k == "brightnesscontrast": return mk("brightcon", b=l.brightness / 150, c=l.contrast / 100)
        if k == "huesaturation": h, s, v = l.master; return mk("hsl", h=float(h), s=s / 100, l=v / 100)
        if k == "levels": r = l.master; return mk("levels", black=r.input_floor / 255, white=r.input_ceiling / 255, gamma=r.gamma / 100, oblack=r.output_floor / 255, owhite=r.output_ceiling / 255)
        if k == "curves":
            c = {q: [[0, 0], [1, 1]] for q in "MRGB"}
            for e in l.data: 
                ch = getattr(e, "channel_id", 0)
                if ch < 4: c["MRGB"[ch]] = [[x / 255, y / 255] for y, x in e.points]
            return mk("curves", curve=c)
    except Exception: return None
def _rle(ch):
    out = []; ln = []
    for row in ch: b = _pb(row.tobytes()); out.append(b); ln.append(len(b))
    return ln, b"".join(out)
def _pb(b):
    a = np.frombuffer(b, np.uint8); n = len(a); out = bytearray()
    if n == 0: return b""
    ch = np.flatnonzero(np.diff(a)) + 1; st = np.concatenate([[0], ch]); en = np.concatenate([ch, [n]]); lit = 0
    def flush(e):
        nonlocal lit
        while lit < e: k = min(128, e - lit); out.append(k - 1); out.extend(b[lit:lit + k]); lit += k
    for i in np.flatnonzero(en - st >= 3):
        s, e = int(st[i]), int(en[i]); flush(s)
        while e - s >= 2: k = min(128, e - s); out.append(257 - k); out.append(b[s]); s += k
        lit = s
    flush(n); return bytes(out)
def save_psd(doc, path, big=False, bits=None):
    """Photoshop-Datei mit Ebenen, Gruppen, Masken, Mischmodi. Was PSD nicht kennt (Filter, Anpassungen), wird in die jeweils darunterliegende Darstellung eingerechnet."""
    bits = bits if bits in (8, 16) else (8 if doc.bits == 8 else 16); dt = {8: np.uint8, 16: np.dtype(">u2")}[bits]; W, H = doc.w, doc.h; big = big or max(W, H) > 30000; L = (lambda n: struct.pack(">Q", n)) if big else (lambda n: struct.pack(">I", n)); recs = []; import tempfile, shutil; tmp = tempfile.TemporaryFile(dir=os.path.dirname(os.path.abspath(path)))
    if max(W, H) > 300000: raise ValueError("PSD: max. 300000 px")
    def q(a): return (np.clip(a, 0, 1) * (255 if bits == 8 else 65535) + .5).astype(dt)
    def chan(c):
        if bits == 8 and c.shape[1]: ln, b = _rle(c); return struct.pack(">H", 1) + struct.pack(f">{len(ln)}{'I' if big else 'H'}", *ln) + b
        return struct.pack(">H", 0) + np.asarray(c, dt).tobytes()
    def bake(f, hh=H):
        """streifenweise rechnen und sofort in den Zieltyp wandeln (spart Speicher)"""
        gl = any(l.kind == "flt" and l.reg() and l.reg().glob for l in doc.walk()); return np.vstack([q(disp(f(y, min(y + 1024, hh)))) for y in range(0, hh, 1024)]) if not gl else q(disp(f(0, hh)))
    def rec(name, a, x, y, op, bm, clip, vis, mask=None, sect=None):
        h, w = a.shape[:2] if a is not None else (0, 0); ch = [(-1, a[..., 3]), (0, a[..., 0]), (1, a[..., 1]), (2, a[..., 2])] if a is not None else [(i, np.zeros((0, 0), dt)) for i in (-1, 0, 1, 2)]; md = b""
        if mask is not None: ch.append((-2, q(mask))); md = struct.pack(">4iBB2x", 0, 0, H, W, 0, 0)
        ds = [chan(c) for _, c in ch]; r = struct.pack(">4iH", y, x, y + h, x + w, len(ch)) + b"".join(struct.pack(">h", i) + L(len(z)) for (i, _), z in zip(ch, ds)); nm = name.encode("latin-1", "replace")[:255]; pn = bytes([len(nm)]) + nm; pn += bytes(-len(pn) % 4); u = name.encode("utf-16-be"); ex = b"8BIMluni" + (lambda z: struct.pack(">I", len(z)) + z)((lambda z: z + bytes(-len(z) % 4))(struct.pack(">I", len(u) // 2) + u))
        if sect is not None: z = struct.pack(">I", sect) + ((b"8BIM" + bm) if sect in (1, 2) else b""); ex += b"8BIMlsct" + struct.pack(">I", len(z)) + z
        body = struct.pack(">I", len(md)) + md + struct.pack(">I", 0) + pn + ex; r += b"8BIM" + (b"norm" if bm == b"pass" else bm) + struct.pack(">BBBB", int(round(op * 255)), 1 if clip else 0, (0 if vis else 2) | 8 | (16 if sect is not None else 0), 0) + struct.pack(">I", len(body)) + body; recs.append(r); [tmp.write(z) for z in ds]
    disp = (lambda a: np.dstack([lin2srgb(a[..., :3]), a[..., 3]])) if doc.linear else (lambda a: a)
    def walk(ls):
        for i, l in enumerate(ls):
            m = None
            if any(k.on and k.type in ("pixel", "depth") for k in l.masks): c = copy.copy(l); c.masks = [k for k in l.masks if k.type in ("pixel", "depth")]; m = doc.mask(c, None, (0, 0, W, H), 0)
            if l.kind == "group" and not l.fx: rec("</Layer group>", None, 0, 0, 1, b"norm", False, True, sect=3); walk(l.children); rec(l.name, None, 0, 0, l.opacity, PB.get(l.blend, b"norm"), l.clip, l.visible, m, sect=1 if l.open else 2)
            elif l.kind in ("adj", "flt"):
                if not l.visible: continue
                a = bake(lambda y0, y1: doc.render((0, y0, W, y1), 0, ls[:i + 1])); rec(l.name + T(" (eingerechnet)| (baked)"), a, 0, 0, 1, b"norm", False, True)
            else:
                b = doc.bounds(l) if not l.fx else (0, 0, W, H); x0, y0, x1, y1 = max(-W, int(math.floor(b[0]))), max(-H, int(math.floor(b[1]))), min(2 * W, int(math.ceil(b[2]))), min(2 * H, int(math.ceil(b[3])))
                if x1 <= x0 or y1 <= y0: continue
                rec(l.name, bake(lambda a0, a1: doc.source(l, (x0, y0 + a0, x1, y0 + a1), 0), y1 - y0), x0, y0, l.opacity, PB.get(l.blend, b"norm"), l.clip, l.visible, m)
    with doc.lock: walk(doc.layers); full = bake(lambda y0, y1: doc.render((0, y0, W, y1)))
    doc.cache.clear(); head = struct.pack(">h", len(recs)) + b"".join(recs); n0 = len(head) + tmp.tell(); pad = -n0 % 4; n1 = n0 + pad
    def res(i, d): return b"8BIM" + struct.pack(">H", i) + b"\0\0" + struct.pack(">I", len(d)) + d + bytes(len(d) % 2)
    rs = res(1005, struct.pack(">IHHIHH", int(doc.dpi * 65536), 1, 1, int(doc.dpi * 65536), 1, 1)) + res(1039, doc.icc or color.make_profile("sRGB")); mxv = 255 if bits == 8 else 65535; al = full[..., 3].min() < mxv; nch = 4 if al else 3
    if al:
        for y in range(0, H, 1024): z = full[y:y + 1024].astype(F) / mxv; z[..., :3] = z[..., :3] * z[..., 3:] + (1 - z[..., 3:]); full[y:y + 1024] = q(z)
    pre = L(n1) if bits == 8 else L(0) + struct.pack(">I", 0) + b"8BIMLr16" + L(n1); post = struct.pack(">I", 0) if bits == 8 else b""; tot = len(pre) + n1 + len(post); post += bytes(-tot % 4); tot += -tot % 4
    def w(t):
        with open(t, "wb") as f:
            f.write(b"8BPS" + struct.pack(">H6xHIIHH", 2 if big else 1, nch, H, W, bits, 3) + struct.pack(">I", 0) + struct.pack(">I", len(rs)) + rs + L(tot) + pre + head); tmp.seek(0); shutil.copyfileobj(tmp, f, 1 << 22); f.write(bytes(pad) + post + struct.pack(">H", 0))
            for i in range(nch): f.write(np.asarray(full[..., i], dt).tobytes())
    atomic(path, w)

# ------------------------------------------------ OpenRaster (GIMP, Krita, MyPaint …) und Krita
ORA = {"normal": "src-over", "multiply": "multiply", "screen": "screen", "overlay": "overlay", "darken": "darken", "lighten": "lighten", "dodge": "color-dodge", "burn": "color-burn", "hard": "hard-light", "soft": "soft-light", "diff": "difference", "colour": "color", "lum": "luminosity", "hue": "hue", "sat": "saturation", "add": "plus"}
def _zimg(z, n):
    i = z.getinfo(n)
    if i.file_size > 2 << 30: raise ValueError(T("Die Datei ist beschädigt.|The file is damaged."))
    a = cv2.imdecode(np.frombuffer(z.read(i), np.uint8), cv2.IMREAD_UNCHANGED)
    if a is None: raise ValueError(T("Die Datei ist beschädigt.|The file is damaged."))
    return rgba(a if a.ndim == 2 else a[..., [2, 1, 0] + ([3] if a.shape[2] == 4 else [])])
def load_ora(path):
    import zipfile, xml.etree.ElementTree as ET
    name = os.path.basename(path)
    try: z = zipfile.ZipFile(path)
    except zipfile.BadZipFile: raise ValueError(T("Die Datei ist beschädigt.|The file is damaged."))
    with z:
        ns = set(z.namelist())
        if "stack.xml" not in ns:       # Krita: fertig gerechnetes Gesamtbild
            if "mergedimage.png" not in ns: raise ValueError(T("In der Datei ist kein lesbares Bild enthalten.|The file contains no readable image."))
            d = from_array(_zimg(z, "mergedimage.png"), name); d.meta["Krita"] = T("Gesamtbild (Ebenen bitte in Krita als OpenRaster speichern)|Composite (save as OpenRaster in Krita for layers)"); return d
        x = z.read("stack.xml")
        if b"<!ENTITY" in x or b"<!DOCTYPE" in x: raise ValueError(T("Die Datei ist beschädigt.|The file is damaged."))
        r = ET.fromstring(x); W, H = int(r.get("w")), int(r.get("h")); inv_ = {v: k for k, v in ORA.items()}; im = {}
        def srcs(n): return [q for q in n.iter("layer") if q.get("src") in ns]
        for q in srcs(r): im[q.get("src")] = _zimg(z, q.get("src"))
        d = Document(W, H, 16 if any(a.dtype == np.uint16 for a in im.values()) else 8, name, dpi=float(r.get("xres") or 300))
        def rd(n, ox=0, oy=0):
            o = []
            for q in list(n)[::-1]:
                X, Y = ox + int(float(q.get("x", 0))), oy + int(float(q.get("y", 0)))
                if q.tag == "stack": l = Layer("group", q.get("name") or T("Gruppe|Group"), blend="normal" if q.get("isolation") == "isolate" else "pass"); l.children = rd(q, X, Y)
                elif q.tag == "layer" and q.get("src") in im: l = d.pixel_layer(im[q.get("src")], q.get("name") or "Ebene|Layer", X, Y)
                else: continue
                l.opacity = float(q.get("opacity", 1)); l.visible = q.get("visibility", "visible") == "visible"; b = inv_.get((q.get("composite-op") or "svg:src-over").split(":")[-1], "normal"); l.blend = b if b != "normal" else l.blend; o.append(l)
            return o
        d.layers = rd(r.find("stack"))
    if not d.layers: raise ValueError(T("In der Datei ist kein lesbares Bild enthalten.|The file contains no readable image."))
    d.active = d.layers[-1].id; return d
def save_ora(doc, path):
    import zipfile; from xml.sax.saxutils import quoteattr
    L = doc.layers; k = max([i for i, l in enumerate(L) if l.visible and (l.kind in ("adj", "flt") or l.clip or l.masks or l.fx or l.range or any(q.kind in ("adj", "flt") for q in l.walk()))] + [-1]); bits = 8 if doc.bits == 8 else 16
    def png(a):
        a = np.dstack([lin2srgb(a[..., :3]), a[..., 3]]) if doc.linear else a; a = np.dstack([color.convert(clip01(a[..., :3]), doc.icc, None), a[..., 3]]) if doc.icc and not doc.linear else a; ok, b = cv2.imencode(".png", np.ascontiguousarray(fromf(clip01(a), DT[bits])[..., [2, 1, 0, 3]])); return b.tobytes()
    def one(l): q = copy.copy(l); q.visible = True; q.opacity = 1.; q.blend = "pass" if l.kind == "group" else "normal"; return doc.render(layers=[q])
    it = ([(T("Zusammengefasst|Merged"), doc.render(layers=L[:k + 1]), 1., True, "normal")] if k >= 0 else []) + [(l.name, None, l.opacity, l.visible, l.blend, l) for l in L[k + 1:]]; full = doc.render(); xm = []
    def w(t):
        with zipfile.ZipFile(t, "w", zipfile.ZIP_STORED) as z:
            z.writestr("mimetype", "image/openraster")
            for i, q in enumerate(it): z.writestr(f"data/layer{i}.png", png(q[1] if q[1] is not None else one(q[5]))); xm.insert(0, f'<layer name={quoteattr(q[0])} src="data/layer{i}.png" x="0" y="0" opacity="{q[2]:.4f}" visibility="{"visible" if q[3] else "hidden"}" composite-op="svg:{ORA.get(q[4], "src-over")}"/>')
            z.writestr("stack.xml", f'<?xml version="1.0" encoding="UTF-8"?>\n<image version="0.0.3" w="{doc.w}" h="{doc.h}" xres="{int(doc.dpi)}" yres="{int(doc.dpi)}"><stack>' + "".join(xm) + "</stack></image>"); z.writestr("mergedimage.png", png(full)); f = min(1, 256 / max(doc.w, doc.h)); z.writestr("Thumbnails/thumbnail.png", png(cv2.resize(full, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)))
    return atomic(path, w)
