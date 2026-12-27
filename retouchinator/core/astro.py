"""Astro-Werkzeuge. Eigenstaendig programmierte Bearbeitungsschritte fuer Deep-Sky, Sonne und Mond; angeregt durch die Themenbereiche
der JR Astrophotography Macros von James Ritson, ohne deren Dateien oder Code. Jeder Eintrag legt veraenderbare Ebenen an."""
from .base import *
from .doc import *
from . import cmds
A = lambda op, name=None, blend="normal", opacity=1., masks=(), **p: ("adj", op, name, blend, opacity, masks, p)
L = lambda op, name=None, blend="normal", opacity=1., masks=(), **p: ("flt", op, name, blend, opacity, masks, p)
C = lambda op, **p: ("cmd", op, p)
S0 = (("stars", {}, True),); ST = (("stars", {}, False),); BG = (("lum", dict(a=0., b=0., c=.25, d=.55), False),); NB = (("lum", dict(a=.12, b=.4, c=1., d=1.), False), ("stars", {}, True)); HL = (("lum", dict(a=.5, b=.85, c=1., d=1.), False),); MID = (("lum", dict(a=.1, b=.3, c=.7, d=.95), False),)
def cur(*pts, ch="M"): c = {k: [[0, 0], [1, 1]] for k in "MRGB"}; c[ch] = [list(p) for p in pts]; return c
CATS = [
 ("Tonwertstreckung|Tone stretching", [
  ("Einfache Streckung|Basic stretch", [A("stretch", kind="basic", amt=.5)]), ("Arcsinh-Streckung|Arcsinh stretch", [A("stretch", kind="asinh", amt=.6)]), ("Strukturbetonte Streckung|Structural stretch", [A("stretch", kind="struct", amt=.6)]), ("Logarithmische Streckung|Logarithmic stretch", [A("stretch", kind="log", amt=.6)]), ("Farberhaltende Streckung|Colour preserving stretch", [A("stretch", kind="colour", amt=.6)]), ("Mitteltonfunktion (MTF)|Midtone transfer (MTF)", [A("stretch", kind="mtf", amt=.6)]),
  ("Automatisch: neutraler Hintergrund|Automatic: neutral", [A("stretch", kind="asinh", auto="neutral")]), ("Automatisch: normalisiert|Automatic: normalised", [A("stretch", kind="asinh", auto="linked")]), ("Automatisch: logarithmisch|Automatic: logarithmic", [A("stretch", kind="log", auto="neutral")]), ("Automatisch: farberhaltend|Automatic: colour preserving", [A("stretch", kind="colour", auto="neutral")]), ("Automatisch: strukturbetont|Automatic: structural", [A("stretch", kind="struct", auto="neutral")]), ("Automatisch: mit Lichterschutz|Automatic: highlight protected", [A("stretch", kind="asinh", auto="neutral", hp=.8), A("tonecomp", con=0., hi=.5)])]),
 ("Monochrome Daten|Mono data", [
  ("Mono-Streckung|Mono stretch", [A("bw", "Mono"), A("stretch", kind="asinh", auto="linked")]), ("Mono-Log-Streckung|Mono log stretch", [A("bw", "Mono"), A("stretch", kind="log", auto="linked")]), ("Aktive Ebene strecken|Stretch selected layer", [C("clip_stretch")]), ("Mono-Ebenen verstärken|Boost mono layer", [C("clip_boost", ev=.7)]), ("Gestrecktes Ergebnis abdunkeln|Darken stretched result", [A("curves", "Abdunkeln|Darken", curve=cur([0, 0], [.2, .1], [.6, .52], [1, 1]))]), ("Lichter zurückholen|Highlight recovery", [A("tonecomp", "Lichter zurückholen|Highlight recovery", con=0., hi=1.)])]),
 ("Schärfen|Sharpening", [
  ("Mehrband-Schärfung|Multi-bandpass", [L("multiband", masks=S0)]), ("Mehrband: feine Details|Multi-bandpass: fine", [L("multiband", b1=.8, b2=.6, b3=.2, b4=0., b5=0., masks=S0)]), ("Mehrband: grobe Details|Multi-bandpass: wide", [L("multiband", b1=0., b2=.1, b3=.4, b4=.5, b5=.4, b6=.2, masks=S0)]), ("Gauß-subtraktiv|Gaussian subtractive", [L("usm", r=2., amt=1.2, masks=S0)]), ("Gauß mit Kantenmaske|Gaussian edge mask", [L("usm", r=1.6, amt=1.6, masks=(("band", dict(lo=1., hi=6., g=20.), False), ("stars", {}, True)))]), ("Gewichtet nach Helligkeit|Weighted intensity", [L("usm", r=2.5, amt=1.4, masks=NB)]), ("Nichtlinear (ohne Halos um Sterne)|Non-linear (no star halos)", [L("multiband", b1=1., b2=.8, b3=.5, b4=.3, halo=1.)]), ("Entfaltung (Richardson-Lucy)|Deconvolution", [L("deconv", r=1.4, n=10, ring=.8)])]),
 ("Komposition|Composition", [(f"{p} " + t, [C("compose", pal=p)]) for p, t in (("RGB", "aus Einzelebenen|from layers"), ("LRGB", "aus Einzelebenen|from layers"), ("SHO", "(Hubble)"), ("HOS", "aus Einzelebenen|from layers"), ("HSO", "aus Einzelebenen|from layers"), ("HOO", "aus Einzelebenen|from layers"), ("HaRGB", "aus Einzelebenen|from layers"), ("HaLRGB", "aus Einzelebenen|from layers"))] + [
  ("HaOIII aus Dualband-Farbbild|HaOIII from dual band colour", [A("nbmix", pal="HaOIII", oiii=1.6)]), ("HOO aus Dualband-Farbbild|HOO from dual band colour", [A("nbmix", pal="HOO", oiii=1.6)]), ("SHO-Farben aus Dualband-Farbbild|SHO look from dual band colour", [A("nbmix", pal="SHO", oiii=1.8, mag=.5)]), ("Dynamische Palette (Foraxx-Art)|Dynamic palette (Foraxx style)", [A("nbmix", pal="Foraxx", oiii=1.6)]), ("Gestapelte Ebenen umbenennen|Rename stacked layers", [C("rename")])]),
 ("Farbe & Luminanz|Colour & luminosity", [
  ("Gewichtete Luminanz|Weighted luminosity", [C("luminance", w=(.3, .4, .3))]), ("Ha als Luminanz|Ha as luminosity", [C("luminance", w=(1., 0., 0.))]), ("Mono einfärben|Mono colour mapping", [A("tint")]), ("Kräftige Farben|Vivid colour boost", [A("vibrance", "Kräftige Farben|Vivid colour", v=.8, s=.25, masks=NB)]), ("Kanäle tauschen (R↔B)|Channel swap (R↔B)", [A("chmix", "Kanaltausch|Channel swap", RR=0., RB=1., BB=0., BR=1.)]), ("Dynamischer Schmalband-Mix|Dynamic narrowband mix", [A("nbmix", pal="Foraxx", dual=False)]), ("Dualband-Farbmischer|Dual band colour mixer", [A("nbmix", pal="HOO", oiii=2., opacity=.8)]), ("Gewichteter Intensitätsmischer|Weighted intensity mixer", [A("chmix", "Intensitätsmischer|Intensity mixer", RR=1.1, GG=.95, BB=1.15, masks=NB)]), ("Farbstich korrigieren|Colour cast", [A("colbal", "Farbstich|Colour cast", masks=BG)]), ("Grünstich entfernen (SCNR)|Remove green cast", [A("scnr")]), ("Magentastich entfernen|Remove magenta cast", [A("invert"), A("scnr"), A("invert")]),
  ("Rot-Luminanz|Red luminosity", [A("selcol", "Rot-Luminanz|Red luminosity", rng="R", k=-.5)]), ("Blau-Luminanz|Blue luminosity", [A("selcol", "Blau-Luminanz|Blue luminosity", rng="B", k=-.5)]), ("Cyan/OIII-Luminanz|Cyan/OIII luminosity", [A("selcol", "OIII-Luminanz|OIII luminosity", rng="C", k=-.6)])]),
 ("Kontrast & Tonwerte|Contrast & tone", [
  ("Tonwertkompression: Kontrast|Tone compression: contrast", [A("tonecomp", con=.5, hi=.5)]), ("Tonwertkompression: Gamma|Tone compression: gamma", [A("tonecomp", con=0., gam=1.4, hi=.5)]), ("Polynomkontrast|Polynomial contrast", [A("tonecomp", "Polynomkontrast|Polynomial contrast", con=0., poly=.6)]), ("Biss & Sättigung|Punch & saturation", [A("tonecomp", "Biss|Punch", con=.4, poly=.2), A("vibrance", v=.5, s=.15)]), ("Lichter stauchen|Compress highlights", [A("tonecomp", con=0., hi=.8)]), ("Maskiertes Gamma|Masked gamma", [A("tonecomp", "Maskiertes Gamma|Masked gamma", con=0., gam=1.5, masks=NB)]), ("Maskierte Kurve|Masked curves", [A("curves", curve=cur([0, 0], [.3, .38], [.7, .78], [1, 1]), masks=NB)]), ("Maskierter Kontrast|Masked contrast", [A("brightcon", c=.4, masks=MID)]), ("Geschützte Aufhellung|Highlight protected lift", [A("tonecomp", con=0., lift=.7)]), ("Nichtlineare Tonanhebung|Non-linear tone boost", [A("tonecomp", con=.2, lift=.5, hi=.5)]), ("Gewichtete RGB-Tonanhebung|Weighted RGB tonal boost", [A("curves", curve={"M": [[0, 0], [1, 1]], "R": [[0, 0], [.4, .47], [1, 1]], "G": [[0, 0], [.4, .43], [1, 1]], "B": [[0, 0], [.4, .47], [1, 1]]}, masks=NB)]), ("Gamma-Mischung nach Streckung|Post-stretch gamma mix", [A("tonecomp", con=0., gam=1.8, opacity=.5)]), ("Log-Transformation nach Streckung|Post-stretch log transform", [A("stretch", "Log-Transformation|Log transform", kind="log", amt=.18, opacity=.6)]), ("Hintergrund abdunkeln|Darken background", [A("curves", "Hintergrund|Background", curve=cur([0, 0], [.25, .15], [.5, .5], [1, 1]), masks=BG + S0)]), ("Abschluss: Balance, Farbe, Kontrast|Final: balance, colour, contrast", [A("wb", "Balance"), A("vibrance", v=.35), A("tonecomp", con=.25, hi=.3)])]),
 ("Sterne & Hintergrund|Stars & background", [
  ("Sterne verkleinern|Star size reducer", [L("starsize")]), ("Sterne abdunkeln|Reduce star intensity", [L("starint")]), ("Sternkerne aufhellen|Brighten star centres", [L("starcore")]), ("Sternfarben verstärken|Boost star colour", [A("vibrance", "Sternfarben|Star colour", v=1., s=.5, masks=ST)]), ("KI: Sterne und Hintergrund trennen|AI: star & background separation", [C("ai_stars", split=True)]), ("KI: Sterne ganz entfernen|AI: remove stars completely", [C("ai_stars", split=False)]), ("Live-Sternmaske auf aktive Ebene|Live star mask on active layer", [C("mask", type="stars")]), ("Live-Hintergrundmaske auf aktive Ebene|Live background mask on active layer", [C("mask", type="lum", params=dict(a=0., b=0., c=.25, d=.5))]), ("Lichtverschmutzung entfernen|Remove light pollution", [L("gradient")]), ("Lichtverschmutzung: stark verlaufend|Light pollution: complex", [L("gradient", deg=3, tol=1.2)])]),
 ("Leuchten & Struktur|Glow & structure", [
  ("Diffuses Leuchten|Diffuse glow", [L("glow", r=30., thr=.35, amt=.4)]), ("Starkes Leuchten|Strong bloom", [L("blackglow")]), ("Superstruktur|Super structure", [L("structure", amt=1.2, r=40.)]), ("Laplace-Struktur|Laplacian structure", [L("structure", mode="lap", amt=.7, r=10.)]), ("Gauß-Differenz-Struktur|Gaussian difference structure", [L("structure", mode="dog", amt=.7, r=24.)]), ("Nebelstruktur verstärken|Enhance nebula structure", [L("structure", amt=.9, r=30., masks=NB), L("clarity", amt=.3, r=60., masks=NB)]), ("Supertextur|Super texture", [L("structure", amt=1., r=6., masks=NB)]), ("Sanfte Konturen|Subtle contouring", [L("structure", mode="contour", amt=.4, r=14.)]), ("Harte Konturen|Harsh contouring", [L("structure", mode="contour", amt=1.3, r=14.)])]),
 ("Entrauschen|Denoise", [
  ("Live-Entrauschen: Farbe|Live denoise: chroma", [L("denoise", l=0., c=.9)]), ("Live-Entrauschen: Farbe & Luminanz|Live denoise: chroma & luma", [L("denoise", l=.4, c=.8)]), ("Vor der Streckung entrauschen|Pre-stretch denoise", [L("denoise", l=.15, c=.5, d=.7)]), ("Nach der Streckung (nur Hintergrund)|Post-stretch (background only)", [L("denoise", l=.6, c=1., d=.3, masks=BG + S0)]), ("KI-Entrauschen|AI denoise", [C("ai_denoise", strength=1.)])]),
 ("Sonne & Mond|Sun & moon", [
  ("Sonne einfärben|Solar false colour", [A("solar")]), ("Sonne einfärben, invertiert|Solar false colour, inverted", [A("solar", inv=True)]), ("Mond: Details|Moon processing", [L("deconv", r=1.2, n=8, ring=.8), L("clarity", amt=.35, r=30.), A("tonecomp", con=.2, hi=.4)]), ("Mond: farbig|Moon: colourful", [L("deconv", r=1.2, n=8, ring=.8), L("clarity", amt=.3, r=30.), A("vibrance", v=1., s=1.), A("vibrance", v=1., s=.8)])])]
def run_macro(d, steps, name, prog=lambda f: None):
    d.note = ""
    with d.edit(name):
        for s in steps:
            if s[0] == "cmd":
                if s[1] in LOCAL: LOCAL[s[1]](d, **s[2])
                else: f = cmds.CMD[s[1]][1]; f(d, **({**s[2], "prog": prog} if "prog" in f.__code__.co_varnames[:f.__code__.co_argcount] else s[2]))
            else:
                k, op, n, bl, o, ms, p = s; top = d.layers[-1] if d.layers else None
                if d.find(d.active) is None and top: d.active = top.id
                l = (cmds.add_adj if k == "adj" else cmds.add_flt)(d, op, p, T(n) if n else None, bl, o)
                for t, mp, iv in ms: m = Mask(t, None, {**{q.id: q.default for q in MASKP[t]}, **mp}); m.invert = iv; l.masks.append(m)
                l.touch()
    if d.rec is not None: d.rec.append(["astro", dict(name=name)])
def by_name(n): return next((s for _, ms in CATS for m, s in ms if m == n), None)
@cmds.cmd("astro", "Astro-Makro|Astro macro", record=False)
def _astro(d, name, prog=lambda f: None):
    s = by_name(name)
    if s is None: raise ValueError(name)
    rec, d.rec = d.rec, None
    try: run_macro(d, s, name, prog)
    finally: d.rec = rec
def monos(d): return [l for l in d.layers if l.kind == "pixel"]
FN = {"L": "L", "R": "R", "G": "G", "B": "B", "H": "Ha", "O": "OIII", "S": "SII"}
TOK = {"l": "L", "lum": "L", "luminanz": "L", "luminance": "L", "r": "R", "red": "R", "rot": "R", "g": "G", "green": "G", "grün": "G", "gruen": "G", "b": "B", "blue": "B", "blau": "B", "h": "H", "ha": "H", "halpha": "H", "o": "O", "oiii": "O", "o3": "O", "s": "S", "sii": "S", "s2": "S"}
def which(n):
    """Filter aus dem Ebenen- oder Dateinamen lesen (nur ganze Woerter: M42_Ha_300s -> H); None, wenn keiner erkennbar ist"""
    import re
    n = re.sub(r"\.(fits?|fts|tiff?|png|jpe?g|xisf)$", "", n.lower().strip()); n = re.sub(r"h[\s_-]?(alpha|α)", "ha", n); n = re.sub(r"\bo[\s_-]iii\b", "oiii", n); n = re.sub(r"\bs[\s_-]ii\b", "sii", n); t = [x for x in re.split(r"[^a-zäöüß0-9]+", n) if x]
    for lang in (True, False):          # eindeutige Namen zuerst, einzelne Buchstaben zuletzt
        for x in reversed(t):
            if x in TOK and (len(x) > 1) == lang: return TOK[x]
    return None
def _rename(d):
    n = 0
    for l in monos(d):
        k = which(l.name)
        if k and l.name != FN[k]: l.name = FN[k]; l.touch(); n += 1
    d.note = T(f"{n} Ebene(n) umbenannt.|{n} layer(s) renamed.") if n else T("Keine Ebene umbenannt: In den Namen steht kein Filter (z. B. Ha, OIII, SII, L, R, G, B).|No layer renamed: the names contain no filter (e.g. Ha, OIII, SII, L, R, G, B).")
def assign(ls, need):
    """Ebenen den Filtern zuordnen: erst nach Namen, der Rest nach Reihenfolge von unten nach oben"""
    m = {}
    for l in ls:
        k = which(l.name)
        if k is not None and k in need and k not in m: m[k] = l
    rest = [l for l in ls if not any(l is q for q in m.values())]
    for k in need:
        if k not in m and rest: m[k] = rest.pop(0)
    return m
def compose(d, pal):
    """Einzelaufnahmen (Ebenen Ha, OIII, SII, L, R, G, B) zu einem Farbbild verbinden. Gibt es nur ein Farbbild, werden die Anteile daraus abgeleitet."""
    col = {"R": (1, 0, 0), "G": (0, 1, 0), "B": (0, 0, 1)}; need = {"RGB": "RGB", "LRGB": "LRGB", "SHO": "SHO", "HOS": "HOS", "HSO": "HSO", "HOO": "HO", "HaRGB": "HRGB", "HaLRGB": "HLRGB"}[pal]; ls = monos(d)
    if len(ls) < len(need):
        if not ls and not d.layers: raise ValueError(T("Das Dokument ist leer.|The document is empty."))
        if pal in ("SHO", "HOS", "HSO", "HOO"):     # Schmalband-Look: Rot = Ha, Gruen/Blau = OIII
            if d.find(d.active) is None or d.layers: d.active = d.layers[-1].id
            l = Layer("adj", pal, op="nbmix", params={**ADJ["nbmix"].defaults(), "pal": pal, "oiii": 1.6, "mag": .5 if pal == "SHO" else 0.}); d.layers.append(l); d.active = l.id
            d.note = T(f"{pal} aus einem Farbbild abgeleitet (Rot als Ha, Grün/Blau als OIII). Für echte Schmalbanddaten: „Datei → Als Ebenen laden“.|{pal} derived from one colour image (red as Ha, green/blue as OIII). For real narrowband data: File → Load as layers."); return
        a = d.flat(); al = a[..., 3]; mk = lambda n, v: Layer("pixel", n, px=Buf(fromf(np.dstack([v, v, v, al]).astype(F), d.dt))); old = list(d.layers); m = {k: mk(FN[k], a[..., "RGB".index(k)]) for k in "RGB"}
        if "L" in need: m["L"] = mk("L", srgb2lin(np.maximum(lum(lin2srgb(a[..., :3])), 0)[..., None])[..., 0] if d.linear else np.maximum(lum(a[..., :3]), 0))
        if "H" in need: m["H"] = mk("Ha", a[..., 0])
        d.note = T(f"{pal} aus einem Farbbild abgeleitet: Die Kanäle liegen jetzt als einzelne Ebenen in der Gruppe. Für echte Filteraufnahmen: „Datei → Als Ebenen laden“.|{pal} derived from one colour image: its channels are now separate layers in the group. For real filter data: File → Load as layers.")
        for l in old: l.visible = False; l.touch()
    else: m = assign(ls, need); d.note = T("Zuordnung: |Assignment: ") + ", ".join(f"{FN[k]} = {l.name}" for k, l in m.items())
    g = Layer("group", pal, blend="normal"); base = Layer("fill", T("Schwarz|Black"), vec=dict(type="solid", col=[0, 0, 0])); g.children = [base]
    asg = [(m[k], c) for k, c in zip(need, ((1, 0, 0), (0, 1, 0), (0, 0, 1)))] if pal in ("SHO", "HOS", "HSO") else [(m["H"], (1, 0, 0)), (m["O"], (0, 1, 1))] if pal == "HOO" else [(m[k], col[k]) for k in "RGB"]
    if pal.startswith("Ha"): asg.append((m["H"], (.55, .04, .08)))
    used = []
    for l, c in asg: g.children += [l]; l.blend = "add"; l.visible = True; l.clip = False; l.touch(); g.children.append(Layer("adj", T("Farbe|Colour"), op="tint", params=dict(col=list(c), g=1.), clip=True)); used.append(l)
    if "L" in need: used.append(m["L"]); m["L"].blend = "lum"; m["L"].visible = True; m["L"].clip = False; m["L"].touch(); g.children.append(m["L"])
    d.layers = [l for l in d.layers if not any(l is u for u in used)] + [g]; d.active = g.id
def luminance(d, w):
    a = d.flat(); y = np.clip(a[..., 0] * w[0] + a[..., 1] * w[1] + a[..., 2] * w[2], 0, None); l = d.pixel_layer(fromf(np.dstack([y, y, y, a[..., 3]]), d.dt), "Luminanz|Luminosity"); l.blend = "lum"; d.add(l, above=d.layers[-1])
def clip_adj(d, op, **p): a = cmds.act(d); l = Layer("adj", T(ADJ[op].label), op=op, params={**ADJ[op].defaults(), **p}, clip=True); q = d.parent(a); q.insert(next(i for i, z in enumerate(q) if z is a) + 1, l); d.active = l.id
LOCAL = {"compose": compose, "luminance": luminance, "rename": _rename, "clip_stretch": lambda d: clip_adj(d, "stretch", kind="asinh", auto="linked"), "clip_boost": lambda d, ev: clip_adj(d, "exposure", ev=ev)}
