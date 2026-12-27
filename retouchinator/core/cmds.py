"""Alle Dokumentbefehle. Oberflaeche, Makros und Stapelverarbeitung benutzen dieselben Funktionen: run(doc, id, params)."""
import json, os, glob, copy, re
from .base import *
from .doc import *
from . import ai, select, blend, color, io as rio, paint
CMD = {}
def cmd(id, label, record=True):
    def d(f): CMD[id] = (label, f, record); return f
    return d
def run(d, id, prog=lambda f: None, **p):
    label, f, r = CMD[id]
    with d.edit(label): out = f(d, prog=prog, **p) if "prog" in f.__code__.co_varnames[:f.__code__.co_argcount] else f(d, **p)
    if d.rec is not None and r: d.rec.append([id, copy.deepcopy(p)])
    return out
def act(d):
    l = d.find(d.active)
    if l is None and d.layers: l = d.layers[-1]; d.active = l.id
    if l is None: raise ValueError(T("Keine Ebene ausgewählt.|No layer selected."))
    return l
def pix(d):
    l = act(d)
    if l.kind != "pixel": raise ValueError(T("Bitte eine Pixelebene wählen oder die Ebene rastern.|Select a pixel layer or rasterise the layer first."))
    if l.locked: raise ValueError(T("Die Ebene ist gesperrt.|The layer is locked."))
    paint.prepare(d, l); return l
def src(d):
    """Eingabe fuer KI und Aehnliches: die aktive Pixelebene, sonst das sichtbare Gesamtbild (-> Ebene, ist Gesamtbild?)"""
    l = act(d)
    if l.kind == "pixel": (paint.prepare(d, l) if not l.locked else None); return l, False
    d.active = d.layers[-1].id; return d.pixel_layer(fromf(d.flat(), d.dt), "Gesamtbild|Composite"), True
def selw(d, l=None):
    """Auswahl als Gewicht im Raster der Ebene"""
    if d.sel is None: return None
    if l is None: return tof(d.sel)
    h, w = l.px.a.shape[:2]; return sample(Buf(d.sel), mul(inv(l.M), eye()), (0, 0, w, h), 0) if (h, w) != (d.h, d.w) or not np.allclose(l.M, eye()) else tof(d.sel)
def setpx(d, l, a, w=None):
    """neuen Inhalt (float rgba) in Ebene schreiben, begrenzt auf die Auswahl"""
    r = (0, 0, l.px.a.shape[1], l.px.a.shape[0]); w = selw(d, l) if w is None else w; o = tof(l.px.a) if w is not None else None; a = a if w is None else o + (a - o) * w[..., None]; l.px = Buf(fromf(a, d.dt)); l.touch()
def selmask(d, l):
    if d.sel is not None: l.masks.append(Mask("pixel", Buf(d.sel.copy())))
# ------------------------------------------------ Ebenen
@cmd("add_adj", "Anpassung hinzufügen|Add adjustment")
def add_adj(d, op, params=None, name=None, blend="normal", opacity=1.): l = Layer("adj", name or T(ADJ[op].label), op=op, params={**ADJ[op].defaults(), **(params or {})}, blend=blend, opacity=opacity); selmask(d, l); return d.add(l)
@cmd("add_flt", "Live-Filter hinzufügen|Add live filter")
def add_flt(d, op, params=None, name=None, blend="normal", opacity=1.):
    l = Layer("flt", name or T(FLT[op].label), op=op, params={**FLT[op].defaults(), **(params or {})}, blend=blend, opacity=opacity)
    if op in ("depthblur", "relight"): l.aux["depth"] = depth_of(d)
    selmask(d, l); return d.add(l)
def depth_of(d): lv = max(0, math.ceil(math.log2(max(d.w, d.h) / 1600))) if max(d.w, d.h) > 1600 else 0; a = d.render(lvl=lv)[..., :3]; return fromf(ai.depth(lin2srgb(a) if d.linear else a), np.uint16)
def small(d, layers=None, n=420):
    """kleines sRGB-Bild des Dokuments (oder einzelner Ebenen) mit Deckkraft"""
    lv = 0
    while max(d.lsize(lv)) > n: lv += 1
    a = d.render(None, lv, layers=layers); a = np.dstack([lin2srgb(a[..., :3]), a[..., 3]]) if d.linear else a; return clip01(a)
@cmd("harmonize", "Ebene an Umgebung angleichen|Harmonise layer with background")
def harmonize(d):
    """Farbe, Helligkeit und Kontrast einer eingesetzten Ebene an das Bild darunter anpassen (als veraenderbare Anpassung)"""
    from .adjust import labstat
    l = act(d); i = next((k for k, q in enumerate(d.layers) if any(z is l for z in q.walk())), None); L = d.layers[i]
    if L.kind in ("adj", "flt") or not any(q.visible for q in d.layers[:i]): raise ValueError(T("Bitte die eingesetzte Ebene (z. B. ein ausgeschnittenes Motiv) markieren, die über einem anderen Bild liegt.|Select the inserted layer (e.g. a cut-out subject) that lies above another image."))
    s = small(d, [L]); b = small(d, d.layers[:i]); w = s[..., 3]
    if w.min() > .98: raise ValueError(T("Die markierte Ebene deckt das ganze Bild ab – es gibt keine Umgebung zum Angleichen.|The selected layer covers the whole image."))
    if w.max() < .05: raise ValueError(T("Die markierte Ebene ist leer.|The selected layer is empty."))
    k = max(3, int(max(w.shape) * .12)) | 1; near = clip01(cv2.dilate(w, np.ones((k, k), np.uint8)) - w) * b[..., 3]; near = near + b[..., 3] * (1 - w) * .15
    if near.sum() < 5: near = b[..., 3]
    m = Layer("adj", T(ADJ["match"].label), op="match", params={**ADJ["match"].defaults(), "src": labstat(s, w), "ref": labstat(b, near)}); m.clip = True; d.active = L.id; d.add(m); d.note = T("Angeglichen. Stärke, Helligkeit und Farbe lassen sich in den Eigenschaften nachstellen.|Harmonised. Fine-tune it in the properties."); return m
@cmd("match_file", "Farbstimmung übertragen|Transfer colour mood", record=True)
def match_file(d, path):
    from .adjust import labstat
    r = small(rio.load(path)); s = small(d); d.active = d.layers[-1].id if d.layers else None; return d.add(Layer("adj", T(ADJ["match"].label), op="match", params={**ADJ["match"].defaults(), "src": labstat(s, s[..., 3]), "ref": labstat(r, r[..., 3])}))
@cmd("swatches", "Bildfarben anpassen|Adjust image colours")
def swatches_(d):
    from .adjust import dominant
    return add_adj(d, "swatches", dict(sw=[[*c, 0., 0., 0.] for c in dominant(small(d))]))
@cmd("cleanup", "Ebenen aufräumen|Clean up layers")
def cleanup(d):
    """leere Ebenen entfernen, sprechende und eindeutige Namen vergeben"""
    n = r = 0
    for l in list(d.walk()):
        if d.find(l.id) is None or l.locked or len(list(d.walk())) < 2: continue
        if (l.kind == "group" and not l.children) or (l.kind == "pixel" and not l.px.a[..., 3].any()) or (l.kind == "text" and not str(l.vec.get("text", "")).strip()): d.remove(l); n += 1
    gen = re.compile(r"^(Pixelebene|Pixel layer|Ebene|Layer|Eingefügt|Pasted|Text|Gruppe|Group|Füllung|Fill|Form|Shape|Seite|Page|Hintergrund|Background)?( ?(Kopie|copy))*( ?\(?\d+\)?)?$"); seen = {}
    for l in d.walk():
        o = l.name
        if gen.match(o.strip()):
            if l.kind == "text": o = " ".join(str(l.vec["text"]).split())[:28]
            elif l.kind == "group": o = T("Gruppe: |Group: ") + ", ".join(c.name for c in l.children[:2])[:30]
            elif l.kind == "fill" and l.vec.get("type") == "solid": o = T("Farbe |Colour ") + "#" + "".join(f"{int(clip01(np.float32(v)) * 255 + .5):02x}" for v in l.vec["col"][:3])
            elif l.kind == "pixel": al = l.px.a[::8, ::8, 3] / MX[l.px.a.dtype]; f = float(al.mean()); o = T("Hintergrund|Background") if l is d.layers[0] and f > .98 else T("Bild|Image") if f > .98 else T("Freigestelltes Motiv|Cut-out") if f > .03 else T("Retusche|Retouching")
        k = seen[o] = seen.get(o, 0) + 1; o = o if k == 1 else f"{o} {k}"
        if o != l.name: l.name = o; l.touch(); r += 1
    if d.active is None or d.find(d.active) is None: d.active = d.layers[-1].id if d.layers else None
    d.note = T(f"Aufgeräumt: {n} leere Ebenen entfernt, {r} Ebenen benannt.|Cleaned up: {n} empty layers removed, {r} renamed.")
@cmd("apply", "Filter anwenden|Apply filter")
def apply(d, op, params=None, kind="flt"):
    l = pix(d); o = (FLT if kind == "flt" else ADJ)[op]; q = Layer(kind, op=op, params={**o.defaults(), **(params or {})}); 
    if op in ("depthblur", "relight"): q.aux["depth"] = depth_of(d)
    h, w = l.px.a.shape[:2]; a = tof(l.px.a); t = Document(w, h, d.bits); lv = 0
    while max(t.lsize(lv)) > 320: lv += 1
    st = l.px.mip(lv)[0]; r = t.run(o, q, a, (0, 0, w, h), 0, lambda: tof(st)[..., :3].copy()); setpx(d, l, np.dstack([r, a[..., 3]]) if kind == "adj" else r)
@cmd("new_layer", "Neue Pixelebene|New pixel layer")
def new_layer(d): return d.add(d.empty())
@cmd("fill_layer", "Füllebene|Fill layer")
def fill_layer(d, col=(1, 1, 1), g=None): v = dict(type="solid", col=list(col)) if g is None else dict(type="linear", a=[0, 0], b=[d.w, d.h], g=g); l = Layer("fill", T("Füllung|Fill"), vec=v); selmask(d, l); return d.add(l)
@cmd("group", "Gruppieren|Group")
def group(d, ids=None):
    ls = [l for l in d.walk() if l.id in (ids or [d.active])]; ls = [l for l in ls if not any(l is not g and any(q is l for q in g.walk()) for g in ls)]
    if not ls: return
    g = Layer("group", T("Gruppe|Group"), blend="pass"); p = d.parent(ls[-1]); i = next(k for k, q in enumerate(p) if q is ls[-1]); p.insert(i + 1, g)
    for l in ls: q = d.parent(l); q[:] = [x for x in q if x is not l]; g.children.append(l)
    d.active = g.id; return g
@cmd("ungroup", "Gruppierung aufheben|Ungroup")
def ungroup(d):
    g = act(d)
    if g.kind == "group": p = d.parent(g); i = next(k for k, q in enumerate(p) if q is g); p[i:i + 1] = g.children; d.active = g.children[-1].id if g.children else None
@cmd("delete", "Ebene löschen|Delete layer")
def delete(d, ids=None):
    for l in [q for q in d.walk() if q.id in (ids or [d.active])]:
        if d.find(l.id): d.remove(l)
@cmd("duplicate", "Ebene duplizieren|Duplicate layer")
def duplicate(d): l = act(d); c = l.clone(True); c.name += T(" Kopie| copy"); return d.add(c)
@cmd("rasterize", "Rastern|Rasterise")
def rasterize(d): l = act(d); (d.rasterize(l) if l.kind not in ("adj", "flt") else None)
@cmd("merge_down", "Nach unten zusammenfügen|Merge down")
def merge_down(d):
    l = act(d); p = d.parent(l); i = next(k for k, q in enumerate(p) if q is l)
    if i == 0: return
    b = p[i - 1]; c = b.clone(); c.opacity = 1.; c.blend = "normal"; c.clip = False; a = np.vstack([d.render((0, y, d.w, min(d.h, y + 2048)), 0, [c, l]) for y in range(0, d.h, 2048)]); n = d.pixel_layer(fromf(a, d.dt), b.name); n.opacity, n.blend, n.clip = b.opacity, b.blend, b.clip; p[i - 1:i + 1] = [n]; d.active = n.id
@cmd("merge_visible", "Sichtbare zusammenfügen (neue Ebene)|Merge visible (new layer)")
def merge_visible(d): return d.add(d.pixel_layer(fromf(d.flat(), d.dt), "Zusammengefügt|Merged"), above=d.layers[-1] if d.layers else None)
@cmd("flatten", "Auf Hintergrund reduzieren|Flatten")
def flatten(d): l = d.pixel_layer(fromf(d.flat(), d.dt), "Hintergrund|Background"); d.layers = [l]; d.active = l.id
@cmd("move", "Ebene verschieben|Move layer in stack")
def move(d, step): l = act(d); p = d.parent(l); i = next(k for k, q in enumerate(p) if q is l); j = min(max(0, i + step), len(p) - 1); p.insert(j, p.pop(i))
@cmd("set", "Ebeneneigenschaft|Layer property")
def setp(d, **k):
    l = act(d)
    for a, v in k.items():
        if a in ("opacity", "blend", "visible", "clip", "locked", "name", "range", "link", "fx"): setattr(l, a, v)
    l.touch()
@cmd("params", "Einstellungen|Settings")
def params(d, **k): l = act(d); l.params.update(k); l.touch()
@cmd("mask", "Maske hinzufügen|Add mask")
def mask(d, type="pixel", params=None, invert=False):
    l = act(d); m = Mask(type, None, params)
    if type == "pixel": m.px = Buf(d.sel.copy() if d.sel is not None else np.full((d.h, d.w), 255, np.uint8))
    if type == "depth": z = depth_of(d); m.px = Buf(z); m.M = np.array([[d.w / z.shape[1], 0, 0], [0, d.h / z.shape[0], 0]], float)
    m.invert = invert; l.masks.append(m); l.touch(); return m
@cmd("transform", "Transformieren|Transform")
def transform(d, m): l = act(d); l.M = mul(np.array(m, float), l.M); l.touch()
# ------------------------------------------------ Dokument
@cmd("resize", "Dokumentgröße|Resize document")
def resize(d, w, h, dpi=None):
    A = np.array([[w / d.w, 0, 0], [0, h / d.h, 0]], float); full = [l for l in d.walk() if l.kind == "pixel" and np.allclose(l.M, eye()) and l.px.a.shape[:2] == (d.h, d.w)]; d.transform_all(A, w, h); d.dpi = dpi or d.dpi
    for l in full: l.px = Buf(fromf(rio.resize(tof(l.px.a), w, h), d.dt)); l.M = eye(); l.touch()
@cmd("canvas", "Leinwandgröße|Resize canvas")
def canvas(d, w, h, ax=.5, ay=.5): d.transform_all(np.array([[1, 0, round((w - d.w) * ax)], [0, 1, round((h - d.h) * ay)]], float), w, h)
@cmd("crop", "Freistellen|Crop")
def crop(d, x, y, w, h, ang=0.):
    """x,y,w,h: Rahmen, ang: Drehung um die Rahmenmitte. Bildteile ausserhalb bleiben erhalten."""
    t = math.radians(ang); c, s = math.cos(t), math.sin(t); cx, cy = x + w / 2, y + h / 2; w, h = max(1, round(w)), max(1, round(h)); A = np.array([[c, s, w / 2 - c * cx - s * cy], [-s, c, h / 2 + s * cx - c * cy]])
    if ang == 0: A = np.array([[1, 0, -round(x)], [0, 1, -round(y)]], float)
    d.transform_all(A, w, h)
@cmd("reveal", "Leinwand freilegen|Unclip canvas")
def reveal(d): b = [d.bounds(l) for l in d.walk() if l.kind in ("pixel", "shape", "text")]; x0, y0 = math.floor(min(q[0] for q in b)), math.floor(min(q[1] for q in b)); crop(d, x0, y0, math.ceil(max(q[2] for q in b)) - x0, math.ceil(max(q[3] for q in b)) - y0)
@cmd("rotate", "Dokument drehen|Rotate document")
def rotate(d, deg): A, w, h = {90: ([[0, -1, d.h], [1, 0, 0]], d.h, d.w), 180: ([[-1, 0, d.w], [0, -1, d.h]], d.w, d.h), 270: ([[0, 1, 0], [-1, 0, d.w]], d.h, d.w)}[deg]; d.transform_all(np.array(A, float), w, h)
@cmd("flip", "Dokument spiegeln|Flip document")
def flip(d, axis="h"): d.transform_all(np.array([[-1, 0, d.w], [0, 1, 0]] if axis == "h" else [[1, 0, 0], [0, -1, d.h]], float), d.w, d.h)
@cmd("bits", "Farbtiefe ändern|Change bit depth")
def bits(d, bits): d.convert_bits(bits)
@cmd("profile", "Farbprofil|Colour profile")
def profile(d, name, convert=True):
    t = open(name, "rb").read() if os.path.exists(name) else color.make_profile(name)
    if convert and not d.linear:
        for l in d.walk():
            if l.px is not None: a = tof(l.px.a); l.px = Buf(fromf(np.dstack([color.convert(a[..., :3], d.icc, t), a[..., 3]]), d.dt)); l.touch()
    d.icc = t
# ------------------------------------------------ Auswahl
@cmd("sel", "Auswahl|Selection")
def sel(d, what, r=0., lo=0., hi=1., col=None, tol=.2):
    full = lambda: (lambda a: lin2srgb(a) if d.linear else a)(d.flat()[..., :3])
    if what == "all": d.sel = np.full((d.h, d.w), 255, np.uint8)
    elif what == "none": d.sel = None
    elif what == "invert": d.sel = 255 - d.sel if d.sel is not None else None
    elif what in ("grow", "feather", "border", "smoothen") and d.sel is not None: d.sel = getattr(select, what)(d.sel, r)
    elif what == "tonal": d.sel = select.tonal(full(), lo, hi)
    elif what == "colour": d.sel = select.colour_range(full(), col, tol)
    elif what == "alpha": l = act(d); d.sel = fromf(np.vstack([d.source(l, (0, y, d.w, min(d.h, y + 2048)), 0)[..., 3] for y in range(0, d.h, 2048)]), np.uint8)
    elif what == "refine" and d.sel is not None: d.sel = fromf(ai.refine(full(), tof(d.sel), max(2, r)), np.uint8)
    if d.sel is not None and not d.sel.any(): d.sel = None
@cmd("fill", "Füllen|Fill")
def fill(d, col=(0, 0, 0), opacity=1., mode="normal"): l = pix(d) if act(d).kind == "pixel" else d.add(d.empty()); a = tof(l.px.a); c = np.array(col[:3], F); c = srgb2lin(c.reshape(1, 1, 3))[0, 0] if d.linear else c; z = np.empty_like(a); z[..., :3] = c; z[..., 3] = 1; w = selw(d, l); setpx(d, l, blend.over(a, z, (w if w is not None else np.ones(a.shape[:2], F)) * F(opacity), mode, d.linear), np.ones(a.shape[:2], F) if False else None) if w is None else _put(d, l, blend.over(a, z, w * F(opacity), mode, d.linear))
def _put(d, l, a): l.px = Buf(fromf(a, d.dt)); l.touch()
@cmd("clear", "Löschen|Clear")
def clear(d): l = pix(d); a = tof(l.px.a); w = selw(d, l); a[..., 3] *= 0 if w is None else 1 - w; _put(d, l, a)
@cmd("sel_to_layer", "Auswahl auf neue Ebene|Selection to new layer")
def sel_to_layer(d): 
    l = act(d); a = np.vstack([d.source(l, (0, y, d.w, min(d.h, y + 2048)), 0) for y in range(0, d.h, 2048)]); a[..., 3] *= tof(d.sel) if d.sel is not None else 1; return d.add(d.pixel_layer(fromf(a, d.dt), l.name + T(" Ausschnitt| cutout")))
# ------------------------------------------------ Automatik
@cmd("auto", "Automatische Korrektur|Automatic correction")
def auto(d, what="levels"):
    lv = 0
    while max(d.lsize(lv)) > 1200: lv += 1
    a = d.render(lvl=lv)[..., :3]; a = lin2srgb(a) if d.linear else a; a = clip01(a); C = ADJ["curves"].defaults()["curve"]
    if what in ("levels", "colour"):
        for i, c in enumerate("RGB"): lo, hi = np.percentile(a[..., i], (.1, 99.9)); C[c] = [[0, 0], [float(lo), 0], [float(max(hi, lo + .02)), 1], [1, 1]] if hi < .999 or lo > .001 else C[c]
        if what == "colour":
            m = [apply_lut(np.median(a[..., i]).reshape(1), spline(C[c]))[0] for i, c in enumerate("RGB")]; t = float(np.mean(m))
            for v, c in zip(m, "RGB"): lo, hi = C[c][-3 if len(C[c]) == 4 else 0][0], C[c][-2 if len(C[c]) == 4 else -1][0]; x = lo + float(v) * (hi - lo); C[c] = [p for p in C[c] if p[0] < x - .03 or p[0] > x + .03] + [[x, float(v + (t - v) * .7)]]; C[c].sort()
        return add_adj(d, "curves", dict(curve=C), T("Auto-Tonwerte|Auto levels") if what == "levels" else T("Auto-Farbe|Auto colour"))
    if what == "contrast": l = lum(a); lo, hi = np.percentile(l, (.1, 99.9)); return add_adj(d, "levels", dict(black=float(lo), white=float(max(hi, lo + .02))), T("Auto-Kontrast|Auto contrast"))
    l = srgb2lin(a); mx, mn = mx3(a), mn3(a); k = (mx > .1) & (mx < .95) & ((mx - mn) / np.maximum(mx, 1e-3) < .35); m = l[k].mean(0) if k.sum() > 100 else l.reshape(-1, 3).mean(0); g = m.mean() / np.maximum(m, 1e-4); lg = np.log2(g / g[1]); return add_adj(d, "wb", dict(temp=float(np.clip((lg[0] - lg[2]) / 1.2, -1, 1)), tint=float(np.clip((lg[0] + lg[2]) / 2 / .45, -1, 1))), T("Auto-Weißabgleich|Auto white balance"))
@cmd("freqsep", "Frequenztrennung|Frequency separation")
def freqsep(d, r=10., tol=0.):
    """tiefe + hohe Frequenzen als zwei Ebenen; zusammen wieder das Original (bis auf Rundung)"""
    l, comp = src(d); a = tof(l.px.a); c = Ctx(w=a.shape[1], h=a.shape[0]); low = FLT["freqlow"].fn(a, dict(r=r, tol=tol), c); lo = Layer("pixel", T("Tiefe Frequenzen|Low frequencies"), px=Buf(fromf(low, d.dt)), M=l.M.copy()); lq = tof(lo.px.a); hi = np.dstack([(a[..., :3] - lq[..., :3]) / 2 + .5, a[..., 3]]); h = Layer("pixel", T("Hohe Frequenzen|High frequencies"), px=Buf(fromf(hi, d.dt)), M=l.M.copy(), blend="linear"); g = Layer("group", T("Frequenztrennung|Frequency separation"), blend="normal"); g.children = [lo, h]; d.add(g); (None if comp else (setattr(l, "visible", False), l.touch())); d.active = lo.id
# ------------------------------------------------ KI
def _in(d, l): a = tof(l.px.a); return (np.dstack([lin2srgb(a[..., :3]), a[..., 3]]) if d.linear else a)
def _out(d, a): return np.dstack([srgb2lin(a[..., :3]), a[..., 3]]) if d.linear else a
@cmd("ai_denoise", "KI-Entrauschen|AI denoise")
def ai_denoise(d, strength=1., colour=1., keep=0., new=True, prog=None):
    l, comp = src(d); new = new or comp or l.locked; a = _in(d, l); hdrs = np.maximum(a[..., :3].max(2, keepdims=True), 1) if d.linear else 1; r = ai.denoise(a[..., :3] / hdrs, strength, colour, keep, prog) * hdrs; r = _out(d, np.dstack([r, a[..., 3]])); return _res(d, l, r, "KI-Entrauscht|AI denoised", new)
def _res(d, l, r, name, new):
    if not new: setpx(d, l, r); return l
    n = Layer("pixel", T(name), px=Buf(fromf(r, d.dt)), M=l.M.copy()); selmask(d, n); return d.add(n)
@cmd("ai_stars", "KI: Sterne entfernen|AI: remove stars")
def ai_stars(d, split=True, passes=1, prog=None):
    """sternloses Bild + Sternebene (Negativ multiplizieren)"""
    l, _ = src(d); a = _in(d, l); r, s = ai.remove_stars(a[..., :3], prog, passes); n = Layer("pixel", T("Sternlos|Starless"), px=Buf(fromf(_out(d, np.dstack([r, a[..., 3]])), d.dt)), M=l.M.copy()); d.add(n)
    if split: d.add(Layer("pixel", T("Sterne|Stars"), px=Buf(fromf(_out(d, np.dstack([s, a[..., 3]])), d.dt)), M=l.M.copy(), blend="screen")); d.active = n.id
    return n
def _view(d): a = d.flat(); return np.dstack([lin2srgb(a[..., :3]), a[..., 3]]) if d.linear else a
@cmd("ai_subject", "KI: Motiv auswählen|AI: select subject")
def ai_subject(d, action="select", prog=None):
    a = _view(d); m = fromf(ai.subject(a[..., :3] * a[..., 3:] + (1 - a[..., 3:]) * .5), np.uint8)
    if action == "select": d.sel = m if m.any() else None
    else:
        l = act(d); k = Mask("pixel", Buf(m if action == "cutout" else 255 - m)); l.masks.append(k); l.touch()
@cmd("ai_fill", "KI: Inhaltssensitiv füllen|AI: content-aware fill")
def ai_fill(d, new=True, prog=None):
    if d.sel is None: raise ValueError(T("Bitte zuerst den Bereich auswählen.|Please select an area first."))
    if act(d).kind != "pixel" or new: a = _view(d); r = ai.inpaint(a[..., :3], tof(d.sel), prog); w = tof(select.grow(d.sel, 2)); w = np.maximum(gauss(w, 1), tof(d.sel)); return d.add(d.pixel_layer(fromf(_out(d, np.dstack([r, w])), d.dt), "KI-Füllung|AI fill"))
    l = pix(d); a = _in(d, l); w = selw(d, l); r = ai.inpaint(a[..., :3], w, prog); _put(d, l, _out(d, np.dstack([r, np.maximum(a[..., 3], w)]))); return l
@cmd("ai_expand", "KI: Bild erweitern|AI: expand image")
def ai_expand(d, l=0, t=0, r=0, b=0, prog=None):
    a = _view(d); o = ai.outpaint(a, int(l), int(t), int(r), int(b), prog); W, H = d.w + int(l + r), d.h + int(t + b); d.transform_all(np.array([[1, 0, l], [0, 1, t]], float), W, H); d.sel = None; w = np.ones((H, W), F); w[int(t):int(t) + a.shape[0], int(l):int(l) + a.shape[1]] = 0; w = np.maximum(gauss(w, 2), w); o[..., 3] = w; n = d.pixel_layer(fromf(_out(d, o), d.dt), "KI-Erweiterung|AI expansion"); d.layers.append(n); d.active = n.id; return n
@cmd("ai_upscale", "KI: Superauflösung|AI: super resolution")
def ai_upscale(d, factor=2, strength=1., prog=None):
    a = _view(d); r = ai.upscale(a, factor, prog)
    if strength < 1: q = rio.resize(a, d.w * factor, d.h * factor); r = q + (r - q) * strength
    resize(d, d.w * factor, d.h * factor); n = d.pixel_layer(fromf(_out(d, r), d.dt), f"KI ×{factor}|AI ×{factor}"); d.layers.append(n); d.active = n.id; return n
@cmd("ai_colorize", "KI: Kolorieren|AI: colourise")
def ai_colorize(d, sat=1., prog=None): a = _view(d); r = ai.colorize(a[..., :3], sat); n = d.pixel_layer(fromf(_out(d, np.dstack([r, a[..., 3]])), d.dt), "KI-Farbe|AI colour"); n.blend = "colour"; return d.add(n, above=d.layers[-1])
@cmd("ai_portrait", "KI: Porträtunschärfe|AI: portrait blur")
def ai_portrait(d, r=18.):
    a = _view(d); m = ai.subject(a[..., :3]); z = tof(depth_of(d)); s = cv2.resize(m, z.shape[1::-1], interpolation=cv2.INTER_AREA); f = float(np.median(z[s > .6])) if (s > .6).any() else .8; l = Layer("flt", T("Porträtunschärfe|Portrait blur"), op="depthblur", params={**FLT["depthblur"].defaults(), "r": r, "focus": f, "range": .12}); z = np.where(s > .5, f, z); l.aux["depth"] = fromf(z.astype(F), np.uint16); l.masks.append(Mask("pixel", Buf(fromf(1 - m, np.uint8)))); return d.add(l)
# ------------------------------------------------ Makros
def macro_save(rec, path, name): rio.atomic(path, lambda t: open(t, "w", encoding="utf-8").write(json.dumps(dict(format="Retouchinator-Makro", v=1, name=name, steps=rec), ensure_ascii=False, indent=1)))
def macro_load(path):
    j = json.load(open(path, encoding="utf-8"))
    if j.get("format") != "Retouchinator-Makro" or any(s[0] not in CMD for s in j["steps"]): raise ValueError(T("Keine gültige Makrodatei.|Not a valid macro file."))
    return j["name"], j["steps"]
def macro_run(d, steps, name="Makro|Macro", prog=lambda f: None):
    rec, d.rec = d.rec, None
    try:
        with d.edit(name):
            for i, (c, p) in enumerate(steps): run(d, c, **p); prog((i + 1) / len(steps))
    finally: d.rec = rec
def batch(files, outdir, fmt="jpg", steps=None, prog=lambda f, t="": None, stop=lambda: False, w=None, h=None, **save):
    """Stapelverarbeitung -> Liste der Fehler"""
    err = []; os.makedirs(outdir, exist_ok=True); used = set()
    for i, f in enumerate(files):
        if stop(): break
        try:
            d = rio.load(f)
            if steps: macro_run(d, steps)
            if w or h: k = min((w or 1e9) / d.w, (h or 1e9) / d.h); (run(d, "resize", w=max(1, round(d.w * k)), h=max(1, round(d.h * k))) if k < 1 else None)
            b = os.path.splitext(os.path.basename(f))[0]; o = os.path.join(outdir, b + "." + fmt); n = 1
            while o in used or os.path.exists(o): o = os.path.join(outdir, f"{b}_{n}.{fmt}"); n += 1
            used.add(o); rio.save(d, o, **save)
        except Exception as e: err.append(f"{os.path.basename(f)}: {e}")
        prog((i + 1) / len(files), os.path.basename(f))
    return err
