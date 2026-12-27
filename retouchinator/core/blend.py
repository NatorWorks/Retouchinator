"""Mischmodi. b = Hintergrund, s = Quelle, beide float32 rgb."""
from .base import *
E = 1e-5
def _setlum(c, l): d = l - lum3(c); c = c + d; n, x = mn3(c, True), mx3(c, True); L = l; c = np.where(n < 0, L + (c - L) * L / np.maximum(L - n, E), c); return np.where(x > 1, L + (c - L) * (1 - L) / np.maximum(x - L, E), c).astype(F)
def _sat(c): return mx3(c, True) - mn3(c, True)
def _setsat(c, s): n = mn3(c, True); return (c - n) * s / np.maximum(mx3(c, True) - n, E)
def _burn(b, s): return 1 - np.minimum(1, (1 - b) / np.maximum(s, E))
def _dodge(b, s): return np.where(b <= 0, 0, np.minimum(1, b / np.maximum(1 - s, E)))
def _soft(b, s): d = np.where(b <= .25, ((16 * b - 12) * b + 4) * b, np.sqrt(np.maximum(b, 0))); return np.where(s <= .5, b - (1 - 2 * s) * b * (1 - b), b + (2 * s - 1) * (d - b))
def _hard(b, s): return np.where(s <= .5, 2 * b * s, 1 - 2 * (1 - b) * (1 - s))
MODES = {
 "normal": ("Normal", None), "darken": ("Abdunkeln|Darken", np.minimum), "multiply": ("Multiplizieren|Multiply", lambda b, s: b * s), "burn": ("Farbig nachbelichten|Colour burn", _burn), "lburn": ("Linear nachbelichten|Linear burn", lambda b, s: np.maximum(b + s - 1, 0)), "darker": ("Dunklere Farbe|Darker colour", lambda b, s: np.where(lum3(b) < lum3(s), b, s)),
 "lighten": ("Aufhellen|Lighten", np.maximum), "screen": ("Negativ multiplizieren|Screen", lambda b, s: b + s - b * s), "dodge": ("Farbig abwedeln|Colour dodge", _dodge), "add": ("Addieren|Add", lambda b, s: b + s), "lighter": ("Hellere Farbe|Lighter colour", lambda b, s: np.where(lum3(b) > lum3(s), b, s)),
 "overlay": ("Überlagern|Overlay", lambda b, s: _hard(s, b)), "soft": ("Weiches Licht|Soft light", _soft), "hard": ("Hartes Licht|Hard light", _hard), "vivid": ("Strahlendes Licht|Vivid light", lambda b, s: np.where(s <= .5, _burn(b, 2 * s), _dodge(b, 2 * s - 1))), "linear": ("Lineares Licht|Linear light", lambda b, s: b + 2 * s - 1), "pin": ("Punktuelles Licht|Pin light", lambda b, s: np.where(s <= .5, np.minimum(b, 2 * s), np.maximum(b, 2 * s - 1))), "hardmix": ("Hart mischen|Hard mix", lambda b, s: (b + s >= 1).astype(F)),
 "diff": ("Differenz|Difference", lambda b, s: np.abs(b - s)), "excl": ("Ausschluss|Exclusion", lambda b, s: b + s - 2 * b * s), "sub": ("Subtrahieren|Subtract", lambda b, s: np.maximum(b - s, 0)), "div": ("Dividieren|Divide", lambda b, s: b / np.maximum(s, E)),
 "hue": ("Farbton|Hue", lambda b, s: _setlum(_setsat(s, _sat(b)), lum3(b))), "sat": ("Sättigung|Saturation", lambda b, s: _setlum(_setsat(b, _sat(s)), lum3(b))), "colour": ("Farbe|Colour", lambda b, s: _setlum(s, lum3(b))), "lum": ("Luminosität|Luminosity", lambda b, s: _setlum(b, lum3(s))),
 "avg": ("Durchschnitt|Average", lambda b, s: (b + s) / 2), "neg": ("Negation", lambda b, s: 1 - np.abs(1 - b - s)), "reflect": ("Reflektieren|Reflect", lambda b, s: np.minimum(1, b * b / np.maximum(1 - s, E))), "glowm": ("Leuchten|Glow", lambda b, s: np.minimum(1, s * s / np.maximum(1 - b, E))), "cneg": ("Kontrast umkehren|Contrast negate", lambda b, s: 1 - _hard(b, s)), "grainx": ("Korn extrahieren|Grain extract", lambda b, s: b - s + .5), "grainm": ("Korn mischen|Grain merge", lambda b, s: b + s - .5), "erase": ("Radieren|Erase", None), "pass": ("Durchreichen|Passthrough", None)}
def over(bg, src, w, mode="normal", linear=False):
    """src (rgba) mit Gewicht w (HxW oder Zahl) auf bg (rgba) mischen"""
    ab = bg[..., 3:]; as_ = src[..., 3:] * (w[..., None] if isinstance(w, np.ndarray) else F(w))
    if mode == "erase": r = bg.copy(); r[..., 3:] = ab * (1 - as_); return r
    f = MODES[mode][1]; cb, cs = bg[..., :3], src[..., :3]; full = ab.min() >= .9999
    B = cs if f is None else mixfn(f, cb, cs, linear)
    if full: return np.dstack([cb + (B - cb) * as_, ab]).astype(F)
    ao = as_ + ab * (1 - as_); c = ((1 - as_) * ab * cb + as_ * (1 - ab) * cs + as_ * ab * B) / np.maximum(ao, 1e-6); return np.dstack([c, ao]).astype(F)
def mixfn(f, b, s, linear):
    if linear: return srgb2lin(np.asarray(f(lin2srgb(b), lin2srgb(s)), F)) if f not in (MODES["add"][1], MODES["multiply"][1], MODES["sub"][1]) else np.asarray(f(b, s), F)
    return np.clip(np.asarray(f(clip01(b), clip01(s)), F), 0, 1)
