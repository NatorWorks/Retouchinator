"""RAW-Entwicklung: LibRaw -> lineares Bild -> Entwicklungsschritte aus den gleichen, getesteten Bausteinen wie die Ebenen."""
import os, math
from .base import *
from . import adjust, filters
EXT = "3fr ari arw bay braw crw cr2 cr3 cap data dcs dcr dng drf eip erf fff gpr iiq k25 kdc mdc mef mos mrw nef nrw obm orf pef ptx pxn r3d raf raw rwl rw2 rwz sr2 srf srw x3f".split()
DEV = [("Grundlagen|Basic", [P("ev", "Belichtung|Exposure", 0., -5, 5), P("black", "Schwarzpunkt|Blackpoint", 0., -.1, .3), P("bright", "Helligkeit|Brightness", 0., -1, 1), P("con", "Kontrast|Contrast", .15, -1, 1), P("clar", "Klarheit|Clarity", 0., -1, 1), P("sat", "Sättigung|Saturation", 0., -1, 1), P("vib", "Dynamik|Vibrance", .15, -1, 1)]),
 ("Weißabgleich|White balance", [P("temp", "Temperatur|Temperature", 0., -1, 1), P("tint", "Farbton|Tint", 0., -1, 1)]),
 ("Schatten & Lichter|Shadows & highlights", [P("sh", "Schatten|Shadows", 0., -1, 1), P("hi", "Lichter|Highlights", 0., -1, 1)]),
 ("Objektiv|Lens", [P("lens", "Objektivprofil anwenden|Apply lens profile", True, kind="bool"), P("dist", "Verzeichnung manuell|Manual distortion", 0., -1, 1), P("car", "Farbfehler Rot/Cyan|CA red/cyan", 0., -10, 10), P("cab", "Farbfehler Blau/Gelb|CA blue/yellow", 0., -10, 10), P("defr", "Farbsäume entfernen|Defringe", 0., 0, 1), P("vig", "Vignettierung ausgleichen|Remove vignette", 0., 0, 1)]),
 ("Details", [P("dn", "Rauschen entfernen (klassisch)|Denoise (classic)", 0., 0, 1), P("dnc", "Farbrauschen entfernen|Colour denoise", .35, 0, 1), P("shr", "Schärferadius|Sharpen radius", 1.2, .3, 10), P("sha", "Schärfen|Sharpen", .4, 0, 3), P("grain", "Filmkorn|Film grain", 0., 0, 1)]),
 ("Tonkurve & Tonung|Curve & toning", [P("curve", "Kurve|Curve", {"M": [[0, 0], [1, 1]], "R": [[0, 0], [1, 1]], "G": [[0, 0], [1, 1]], "B": [[0, 0], [1, 1]]}, kind="curve"), P("bw", "Schwarzweiß|Black & white", False, kind="bool"), P("shue", "Schatten-Farbton|Shadow hue", 220., 0, 360), P("ssat", "Schatten-Tonung|Shadow toning", 0., 0, 1), P("hhue", "Lichter-Farbton|Highlight hue", 40., 0, 360), P("hsat", "Lichter-Tonung|Highlight toning", 0., 0, 1), P("pvig", "Vignette (Effekt)|Post vignette", 0., -3, 3)])]
def defaults(): import copy; return {p.id: copy.deepcopy(p.default) for _, g in DEV for p in g}
def decode(path, half=False, highlight=True):
    """-> (linear float32 rgb sRGB-Primaerfarben, Infos)"""
    import rawpy
    with open(path, "rb") as fh, rawpy.imread(fh) as r:
        kw = dict(gamma=(1, 1), no_auto_bright=True, output_bps=16, use_camera_wb=True, output_color=rawpy.ColorSpace.sRGB, half_size=half)
        if highlight: kw["highlight_mode"] = rawpy.HighlightMode.Blend
        a = r.postprocess(**kw)
    return a.astype(F) / 65535
def exif(path):
    d = {}
    try:
        from PIL import Image, ExifTags
        with Image.open(path) as im:
            e = im.getexif(); q = dict(e); q.update(e.get_ifd(0x8769)); d = {ExifTags.TAGS.get(k, str(k)): v for k, v in q.items() if isinstance(v, (str, int, float)) or hasattr(v, "numerator")}
    except Exception: pass
    return d
_db = None
def lens_maps(info, w, h):
    """Verzeichnung + Vignettierung + CA aus der eingebauten Lensfun-Datenbank -> (Koordinaten h,w,3,2 ; Vignette)"""
    global _db
    import lensfunpy as L
    if _db is None: _db = L.Database()
    mk, md, ln = (str(info.get(k, "")).strip("\0 ") for k in ("Make", "Model", "LensModel")); cams = _db.find_cameras(mk, md) if md else []
    if not cams: return None
    ls = _db.find_lenses(cams[0], None, ln) if ln else []
    if not ls: return None
    fl, ap = float(info.get("FocalLength", 50) or 50), float(info.get("FNumber", 8) or 8); m = L.Modifier(ls[0], cams[0].crop_factor, w, h); m.initialize(fl, ap, 1000, pixel_format=np.float32); return m, f"{cams[0].maker} {cams[0].model} + {ls[0].model}"
def lens_correct(a, info):
    try: r = lens_maps(info, a.shape[1], a.shape[0])
    except Exception: r = None
    if not r: return a, None
    m, name = r; a = np.ascontiguousarray(a).copy(); m.apply_color_modification(a); q = m.apply_subpixel_geometry_distortion()
    if q is not None: a = np.dstack([cv2.remap(np.ascontiguousarray(a[..., i]), q[..., i, 0], q[..., i, 1], cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE) for i in range(3)])
    else:
        q = m.apply_geometry_distortion()
        if q is not None: a = cv2.remap(a, q[..., 0], q[..., 1], cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE)
    return np.maximum(a, 0), name
def develop(lin, v, s=1., linear_out=False):
    """lin: lineares rgb (Objektivprofil schon angewandt), v: Regler, s: Massstab der Vorschau"""
    h, w = lin.shape[:2]; c = Ctx(s=s, w=w, h=h); c.stats = lambda: cv2.resize(a, (max(8, w * 256 // max(w, h)), max(8, h * 256 // max(w, h))), interpolation=cv2.INTER_AREA)
    A = lambda k, x, **q: adjust.ADJ[k].fn(x, {**adjust.ADJ[k].defaults(), **q}, c)
    def Fx(k, x, **q): return FLT[k].fn(np.dstack([x, np.ones(x.shape[:2], F)]), {**FLT[k].defaults(), **q}, c)[..., :3]
    a = lin
    if v["dist"]: a = Fx("lensdist", a, k=v["dist"])
    if v["car"] or v["cab"]: a = Fx("ca", a, r=v["car"], b=v["cab"])
    if v["vig"]: a = Fx("vignette", a, amt=v["vig"] * 1.6, hard=0., shape=1.)
    if v["temp"] or v["tint"]: a = A("wb", a, temp=v["temp"], tint=v["tint"])
    if v["ev"]: a = a * F(2 ** v["ev"])
    if v["black"]: a = np.maximum(a - v["black"] * .1, 0) / (1 - v["black"] * .1)
    if linear_out: return a.astype(F)
    k = .8; a = np.where(a > k, k + (1 - k) * np.tanh((a - k) / (1 - k)), a).astype(F)     # sanftes Auslaufen der Lichter
    a = lin2srgb(a)
    if v["dn"] or v["dnc"]: a = Fx("denoise", a, l=v["dn"], c=v["dnc"] * .7, d=.4)
    if v["sh"] or v["hi"]: a = A("shadhigh", a, sh=v["sh"], hi=v["hi"])
    if v["bright"] or v["con"]: a = A("brightcon", a, b=v["bright"], c=v["con"])
    if v["clar"]: a = Fx("clarity", a, amt=v["clar"])
    if v["sat"] or v["vib"]: a = A("vibrance", a, v=v["vib"], s=v["sat"])
    if v["defr"]: b = Fx("defringe", a); a = a + (b - a) * v["defr"]
    if v["sha"]: a = Fx("usm", a, r=v["shr"], amt=v["sha"], thr=.004)
    a = A("curves", a, curve=v["curve"])
    if v["bw"]: a = A("bw", a)
    if v["ssat"] or v["hsat"]: a = A("splittone", a, hh=v["hhue"], hs=v["hsat"], sh=v["shue"], ss=v["ssat"])
    if v["pvig"]: a = lin2srgb(Fx("vignette", srgb2lin(np.maximum(a, 0)), amt=v["pvig"]))
    if v["grain"]: a = Fx("addnoise", a, amt=v["grain"] * .25, size=1.5)
    return clip01(a).astype(F)
