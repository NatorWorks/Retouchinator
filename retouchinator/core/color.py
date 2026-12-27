"""ICC-Farbmanagement: Matrixprofile in float-Genauigkeit, alles uebrige ueber LittleCMS (Pillow)."""
import struct, io, os, functools
from PIL import ImageCms, Image
from .base import *
DATA = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
_D = {"sRGB": ([[.4360747, .3850649, .1430804], [.2225045, .7168786, .0606169], [.0139322, .0971045, .7141733]], "srgb"), "Adobe RGB (kompatibel)": ([[.6097559, .2052401, .1492240], [.3111242, .6256560, .0632197], [.0194811, .0608902, .7448387]], 563 / 256), "Display P3": ([[.5151187, .2919778, .1571035], [.2411892, .6922441, .0665668], [-.0010505, .0418791, .7840713]], "srgb"), "ProPhoto RGB (ROMM)": ([[.7976749, .1351917, .0313534], [.2880402, .7118741, .0000857], [0, 0, .8252100]], 1.8), "Rec. 2020": ([[.6734241, .1656411, .1251286], [.2790177, .6753402, .0456377], [-.0019300, .0299784, .7973330]], "srgb"), "sRGB linear": ([[.4360747, .3850649, .1430804], [.2225045, .7168786, .0606169], [.0139322, .0971045, .7141733]], 1.0)}
PROFILES = list(_D)
@functools.lru_cache(None)
def make_profile(name):
    m, g = _D[name]; s15 = lambda v: struct.pack(">i", int(round(v * 65536)))
    if g == "srgb": t = lin = srgb2lin(np.linspace(0, 1, 1024)); trc = b"curv" + bytes(4) + struct.pack(">I", 1024) + b"".join(struct.pack(">H", int(round(float(v) * 65535))) for v in t)
    elif g == 1.0: trc = b"curv" + bytes(4) + struct.pack(">I", 0)
    else: trc = b"curv" + bytes(4) + struct.pack(">IH", 1, int(round(g * 256)))
    xyz = lambda v: b"XYZ " + bytes(4) + b"".join(map(s15, v)); n = name.encode("ascii") + b"\0"; desc = b"desc" + bytes(4) + struct.pack(">I", len(n)) + n + bytes(12 + 67); cp = b"text" + bytes(4) + b"CC0 / public domain\0"
    tags = [(b"desc", desc), (b"cprt", cp), (b"wtpt", xyz((.9642, 1, .8249)))] + [(k, xyz([m[r][i] for r in range(3)])) for i, k in enumerate((b"rXYZ", b"gXYZ", b"bXYZ"))] + [(k, trc) for k in (b"rTRC", b"gTRC", b"bTRC")]
    off = 128 + 4 + 12 * len(tags); tab = struct.pack(">I", len(tags)); body = b""; seen = {}
    for k, d in tags:
        d += bytes(-len(d) % 4)
        if d not in seen: seen[d] = off + len(body); body += d
        tab += k + struct.pack(">II", seen[d], len(d))
    h = struct.pack(">I4sI4s4s4s", 128 + len(tab) + len(body), bytes(4), 0x02400000, b"mntr", b"RGB ", b"XYZ ") + struct.pack(">6H", 2026, 12, 26, 0, 0, 0) + b"acsp" + bytes(4 + 4 + 4 + 4 + 8 + 4) + s15(.9642) + s15(1) + s15(.8249) + bytes(48)
    return h[:128].ljust(128, b"\0") + tab + body
@functools.lru_cache(32)
def matrix_profile(icc):
    """-> (3x3 nach XYZ D50, Tonkurven-Tabellen) oder None"""
    try:
        if icc[16:20] != b"RGB ": return None
        n = struct.unpack(">I", icc[128:132])[0]; t = {icc[132 + 12 * i:136 + 12 * i]: struct.unpack(">II", icc[136 + 12 * i:144 + 12 * i]) for i in range(n)}
        if b"A2B0" in t or any(k not in t for k in (b"rXYZ", b"gXYZ", b"bXYZ", b"rTRC", b"gTRC", b"bTRC")): return None
        X = np.array([struct.unpack(">3i", icc[t[k][0] + 8:t[k][0] + 20]) for k in (b"rXYZ", b"gXYZ", b"bXYZ")]).T / 65536; x = np.linspace(0, 1, 65537); C = []
        for k in (b"rTRC", b"gTRC", b"bTRC"):
            o, l = t[k]; d = icc[o:o + l]
            if d[:4] == b"curv":
                c = struct.unpack(">I", d[8:12])[0]
                if c == 0: y = x
                elif c == 1: y = x ** (struct.unpack(">H", d[12:14])[0] / 256)
                else: q = np.frombuffer(d[12:12 + 2 * c], ">u2") / 65535; y = np.interp(x, np.linspace(0, 1, c), q)
            elif d[:4] == b"para":
                f = struct.unpack(">H", d[8:10])[0]; v = [z / 65536 for z in struct.unpack(">%di" % (1, 3, 4, 5, 7)[f], d[12:12 + 4 * (1, 3, 4, 5, 7)[f]])]; g = v[0]
                if f == 0: y = x**g
                else:
                    a, b = v[1], v[2]; c = v[3] if f > 1 else 0; e = v[5] if f == 4 else (c if f == 2 else 0); fo = v[6] if f == 4 else (c if f == 2 else 0); dd = v[4] if f > 2 else -b / a; lin = (v[3] * x if f > 2 else 0 * x); y = np.where(x >= dd, np.maximum(a * x + b, 0) ** g + e, lin + fo)
            else: return None
            C.append(y.astype(F))
        return X, C
    except Exception: return None
@functools.lru_cache(8)
def _inv(icc):
    """Umkehrung der Tonkurven als feine Tabelle ueber der Wurzel des Lichtwerts (genau auch in den Schatten)"""
    x = np.linspace(0, 1, 65537); return [np.interp(x * x, c, x).astype(F) for c in matrix_profile(icc)[1]]
def convert(a, src, dst):
    """rgb float32 von Profil src nach dst (bytes; None = sRGB)"""
    S = make_profile("sRGB"); src, dst = src or S, dst or S
    if src == dst: return a
    ms, md = matrix_profile(src), matrix_profile(dst)
    if ms and md:
        l = np.dstack([ms[1][i][(clip01(a[..., i]) * 65536 + .5).astype(np.int32)] for i in range(3)]).astype(F); M = np.linalg.inv(md[0]) @ ms[0]; l = cv2.sqrt(np.clip(cv2.transform(l, M.astype(F)), 0, 1)); l = cv2.multiply(l, (65536.,) * 4); T_ = _inv(dst); return cv2.merge([np.take(T_[i], (l[..., i] + .5).astype(np.int32)) for i in range(3)])
    im = Image.fromarray((clip01(a) * 255 + .5).astype(np.uint8)); return np.asarray(ImageCms.profileToProfile(im, prof(src), prof(dst), outputMode="RGB")).astype(F) / 255
def prof(b): return ImageCms.ImageCmsProfile(io.BytesIO(b))
def pname(b):
    try: return ImageCms.getProfileDescription(prof(b)).strip() if b else "sRGB"
    except Exception: return "ICC"
FOGRA = os.path.join(DATA, "FOGRA39L_coated.icc")
@functools.lru_cache(8)
def _tf(path, bpc, back):
    s = prof(make_profile("sRGB")); p = ImageCms.ImageCmsProfile(path); mode = {"CMYK": "CMYK", "GRAY": "L"}.get(p.profile.xcolor_space.strip(), "RGB"); fl = ImageCms.Flags.BLACKPOINTCOMPENSATION if bpc else 0
    return ImageCms.buildTransform(s, p, "RGB", mode, 1, flags=fl) if not back else ImageCms.buildTransform(p, s, mode, "RGB", 1, flags=fl)
@functools.lru_cache(8)
def _plut(path, bpc):
    n = 33; g = np.linspace(0, 255, n).round().astype(np.uint8); b, gg, r = np.meshgrid(g, g, g, indexing="ij"); im = np.stack([r, gg, b], -1).reshape(n * n, n, 3); q = Image.fromarray(im); o = ImageCms.applyTransform(ImageCms.applyTransform(q, _tf(path, bpc, False)), _tf(path, bpc, True)); return (np.asarray(o).astype(F) / 255).reshape(n, n, n, 3)
def proof(a, path, bpc=True, gamut=False):
    from .adjust import lut3d
    path = path if path and os.path.exists(path) else FOGRA; r = lut3d(a, _plut(path, bpc))
    if gamut: d = np.linalg.norm(rgb2lab(a) - rgb2lab(r), axis=2); r = np.where((d > 6)[..., None], F(.5), r).astype(F)
    return r
def to_cmyk(u8, path=None): return ImageCms.applyTransform(Image.fromarray(u8), _tf(path or FOGRA, True, False))
