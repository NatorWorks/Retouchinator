import os, sys, tempfile
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen"); sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np, cv2, pytest
from PySide6.QtWidgets import QApplication
app = QApplication.instance() or QApplication([])
from retouchinator.core import io as R, cmds, astro, paint, merge, color
from retouchinator.core.base import ADJ, FLT, lin2srgb, srgb2lin, F
from retouchinator.core.doc import *
g = np.random.default_rng(1); Y, X = np.mgrid[:300, :360].astype(F)
IM = np.clip(np.dstack([.5 + .4 * np.sin(X / 25), .5 + .4 * np.cos(Y / 31), .4 + .3 * np.sin((X + Y) / 40)]) + cv2.GaussianBlur(g.normal(0, 1, (300, 360, 3)).astype(F), (0, 0), 2) * .5, 0, 1).astype(F)
def D(bits=16):
    d = R.from_array((IM * 65535 + .5).astype(np.uint16), "t"); (d.convert_bits(bits) if bits != 16 else None); return d
@pytest.mark.parametrize("bits", [8, 16, 32])
@pytest.mark.parametrize("op", list(ADJ) + list(FLT))
def test_op_ausschnitt_gleich_ganzbild(op, bits):
    d = D(bits); cmds.run(d, "add_adj" if op in ADJ else "add_flt", op=op); a = d.render(); assert np.isfinite(a).all(); d.cache.clear(); r = (90, 70, 220, 200)
    tol = {"fft": 1}.get(op, .02); assert np.abs(d.render(r) - a[r[1]:r[3], r[0]:r[2]]).max() <= tol * max(1, a.max())
@pytest.mark.parametrize("bits", [8, 16, 32])
@pytest.mark.parametrize("op", "paint erase pixel clone heal dodge burn sponge blur sharpen median smudge recolour bgerase".split())
def test_pinsel_und_rueckgaengig(op, bits):
    d = D(bits); o = d.render(); s = paint.Stroke(d, d.layers[0], op, paint.Brush(size=40), (1, .2, 0), off=(90, 60)); [s.point(80 + i * 9, 120 + i * 3, .8) for i in range(12)]; s.end(); r = d.render(); assert np.abs(r - o).max() > .004; d.do_undo(); assert np.array_equal(d.render(), o); d.do_redo(); assert np.array_equal(d.render(), r)
@pytest.mark.parametrize("name,steps", [(n, s) for _, m in astro.CATS for n, s in m if not any(z[1] in ("compose", "ai_stars", "ai_denoise") for z in s)])
def test_astro_makro(name, steps):
    d = D(16); o = d.render(); astro.run_macro(d, steps, name); assert np.isfinite(d.render()).all(); d.do_undo(); assert np.array_equal(d.render(), o)
@pytest.mark.parametrize("ext,tol", [("rtn", 0), ("psd", 2e-5), ("psb", 2e-5), ("tif", 2e-5), ("png", 2e-5), ("jpg", .03), ("webp", .05), ("avif", .06), ("jxl", .05), ("heic", .06), ("exr", 2e-3), ("jp2", 2e-3), ("bmp", 3e-3), ("tga", 3e-3), ("fits", 2e-3)])
def test_format(ext, tol):
    d = D(16)
    with tempfile.TemporaryDirectory() as t: p = f"{t}/a.{ext}"; R.save(d, p); q = R.load(p); a = q.render()[..., :3]; a = lin2srgb(a) if q.linear else a; assert np.abs(a - d.render()[..., :3]).mean() <= tol
def test_rtn_vollstaendig():
    d = D(16); cmds.run(d, "add_adj", op="curves"); cmds.run(d, "mask", type="lum"); cmds.run(d, "add_flt", op="clarity"); cmds.run(d, "group"); d.snapshot("a"); a = d.render()
    with tempfile.TemporaryDirectory() as t: save_native(d, t + "/x.rtn"); q = load_native(t + "/x.rtn"); assert np.array_equal(q.render(), a) and len(q.snapshots) == 1
def test_fehler_im_befehl_aendert_nichts():
    d = D(8); o = d.render(); n = len(d.undo)
    with pytest.raises(RuntimeError):
        with d.edit("x"): d.layers[0].px.set(d.layers[0].px.a * 0); d.layers.clear(); raise RuntimeError
    assert len(d.undo) == n and len(d.layers) == 1
def test_farbprofile_hin_und_zurueck():
    for p in color.PROFILES[:5]: b = color.make_profile(p); assert np.abs(color.convert(color.convert(IM, None, b), b, None) - IM).max() < 1e-3
def test_frequenztrennung():
    d = D(16); o = d.render(); cmds.run(d, "freqsep"); assert np.abs(d.render() - o).max() < 1e-3
def test_formel_sicher():
    from retouchinator.core.filters import expr
    for t in ("__import__('os')", "x.__class__", "(lambda: 1)()"):
        with pytest.raises(ValueError): expr(t, {"x": 1})
def test_sternabgleich():
    p = g.uniform(20, 900, (60, 2)); t = np.deg2rad(3.3); M = np.array([[np.cos(t), -np.sin(t), 14], [np.sin(t), np.cos(t), -22]]); q = p @ M[:, :2].T + M[:, 2] + g.normal(0, .1, p.shape); A, n = merge.match(p, q[g.permutation(60)[:52]] if False else q[:52]); assert n > 40 and np.abs(A - M).max() < .6
KOMP = [(n, s) for _, m in astro.CATS for n, s in m if any(z[1] == "compose" for z in s)]
@pytest.mark.parametrize("bits", [8, 16, 32])
@pytest.mark.parametrize("name,steps", KOMP)
def test_komposition_mit_einem_farbbild(name, steps, bits):
    d = D(bits); d.layers[0].name = "M42 fertig.jpg"; o = d.render(); astro.run_macro(d, steps, name); r = d.render(); assert np.isfinite(r).all() and r[..., :3].max() > .1 and d.note
    if name[:3] in ("RGB", "LRG"): assert np.abs(r - o).max() < .03      # Kanaele zusammengesetzt = Original
    d.do_undo(); assert np.array_equal(d.render(), o)
@pytest.mark.parametrize("namen", [["M42_R_300s.fits", "M42_G.fits", "M42-B.fits", "Lum.fits", "M42_H-alpha.fits", "O III.fits", "SII.fits"], ["a", "b", "c", "d", "e", "f", "g"], ["Schatten", "", "Ebene Kopie", "Hintergrund", "x", "y", "z"]])
@pytest.mark.parametrize("name,steps", KOMP)
def test_komposition_mit_einzelebenen(name, steps, namen):
    d = D(16); q = d.layers[0]; d.layers = [d.pixel_layer(q.px.a.copy(), "x") for _ in namen]
    for l, n in zip(d.layers, namen): l.name = n
    d.active = d.layers[0].id; astro.run_macro(d, steps, name); assert np.isfinite(d.render()).all() and d.layers[-1].kind == "group"
def test_filternamen():
    for n, k in (("Schatten", None), ("Hintergrund", None), ("RAW: IMG_1.CR2", None), ("", None), ("M42_Ha_300s.fits", "H"), ("H-alpha", "H"), ("o iii", "O"), ("NGC7000 SII", "S"), ("Rot", "R"), ("M42_L.tif", "L"), ("Blau Kopie", "B")): assert astro.which(n) == k, n
@pytest.mark.parametrize("aktiv", ["pixel", "adj", "flt", "text", "group", "gesperrt", "nichts"])
@pytest.mark.parametrize("bits", [8, 32])
def test_ki_mit_jeder_markierten_ebene(aktiv, bits, monkeypatch):
    from retouchinator.core import ai
    monkeypatch.setattr(ai, "denoise", lambda a, *k: a * .9); monkeypatch.setattr(ai, "remove_stars", lambda a, *k: (a * .8, a * .2)); d = D(bits)
    if aktiv == "adj": cmds.run(d, "add_adj", op="curves")
    if aktiv == "flt": cmds.run(d, "add_flt", op="clarity")
    if aktiv == "text": d.add(Layer("text", "T", vec=dict(text="Hallo", size=40., fill=[1, 1, 1, 1])))
    if aktiv == "group": cmds.run(d, "group")
    if aktiv == "gesperrt": d.layers[0].locked = True
    if aktiv == "nichts": d.active = None
    for c, p in (("ai_denoise", {}), ("ai_denoise", dict(new=False)), ("ai_stars", {}), ("freqsep", {}), ("fill", dict(col=(1, 0, 0)))):
        if aktiv == "gesperrt" and c == "fill": continue
        a, n, o = d.active, len(d.undo), d.render(); cmds.run(d, c, **p); assert np.isfinite(d.render()).all() and len(d.undo) == n + 1; d.do_undo(); d.active = a; assert np.array_equal(d.render(), o)
def _gross(w=1200, h=900): return cv2.resize(IM, (w, h), interpolation=cv2.INTER_CUBIC).clip(0, 1)
@pytest.mark.parametrize("op", list(ADJ) + list(FLT))
def test_mehrkern_gleich_einkern(op, monkeypatch):
    from retouchinator.core import doc as DM
    d = R.from_array((_gross() * 65535).astype(np.uint16), "t"); cmds.run(d, "add_adj" if op in ADJ else "add_flt", op=op); cmds.run(d, "add_adj", op="stretch", params=dict(auto="neutral")); m = d.layers[1]; m.masks.append(Mask("stars")); m.touch()
    monkeypatch.setattr(DM, "CORES", 1); a = d.render(); d.cache.clear(); monkeypatch.setattr(DM, "CORES", 4); b = d.render(); assert np.abs(a - b).max() <= .02 * max(1, a.max())
def test_sicherungskopie_unabhaengig():
    d = D(8); from retouchinator.core.doc import frozen; f = frozen(d); o = f.render(); d.layers[0].px.a[:] = 0; assert np.array_equal(f.render(), o)
# ------------------------------------------------ Ergebnisse pruefen, nicht nur Abstuerze
NEUTRAL = "levels curves exposure brightcon shadhigh wb hsl vibrance selcol chmix colbal huecurves swatches match lut".split()
@pytest.mark.parametrize("op", NEUTRAL)
def test_neutrale_regler_aendern_nichts(op): d = D(16); a = d.render(); cmds.run(d, "add_adj", op=op); assert np.abs(d.render() - a).max() < 2e-3
def test_hsl_richtig():
    from retouchinator.core.base import rgb2hsl, hsl2rgb
    assert np.abs(hsl2rgb(*rgb2hsl(IM)) - IM).max() < 1e-3
    r = np.zeros((4, 4, 3), F); r[..., 0] = 1; f = lambda **p: ADJ["hsl"].fn(r, {**ADJ["hsl"].defaults(), **p}, None)[0, 0]
    assert np.allclose(f(h=120.), [0, 1, 0], atol=.01) and np.allclose(f(s=-1.), [.5, .5, .5], atol=.01) and np.allclose(f(l=1.), [1, 1, 1], atol=.01)
    v = ADJ["recolour"].fn(r, dict(h=240., s=1., l=0.), None)[0, 0]; assert v[2] > v[0] + .2 and abs(v[0] - v[1]) < .02
def test_farbtonkurve_und_farbfelder():
    from retouchinator.core.adjust import dominant
    a = np.zeros((40, 80, 3), F); a[:, :40] = (.8, .1, .1); a[:, 40:] = (.1, .2, .8); r = ADJ["huecurves"].fn(a, dict(hc=dict(H=[[0, .5]], S=[[0., .5], [.33, .5], [.64, 0.], [.9, .5]], L=[[0, .5]])), None)
    assert np.abs(r[:, :40] - a[:, :40]).max() < .03 and np.ptp(r[0, 60]) < .1
    c = dominant(a); assert len(c) == 2; s = [[*q, 0., -1. if q[2] > .5 else 0., 0.] for q in c]; r = ADJ["swatches"].fn(a, dict(sw=s, tol=.5), None); assert np.abs(r[:, :40] - a[:, :40]).max() < .02 and np.ptp(r[0, 60]) < .1
def test_filmnegativ():
    p = np.clip(IM, .05, .95); n = np.array([.9, .5, .3], F) * np.power(np.maximum(srgb2lin(p), .002), -.5) * .05; d = R.from_array((lin2srgb(np.clip(n, 0, 1)) * 65535).astype(np.uint16), "n"); cmds.run(d, "add_adj", op="negative"); r = d.render()[..., :3]
    assert min(np.corrcoef(r[..., i].ravel(), p[..., i].ravel())[0, 1] for i in range(3)) > .95
def _einsatz():
    d = D(8); a = np.zeros((300, 360, 4), np.uint8); a[100:200, 120:240] = (250, 200, 40, 255); d.add(d.pixel_layer(a, "Eingefügt")); return d
def test_angleichen_und_aufraeumen():
    d = _einsatz(); o = d.render(); cmds.run(d, "harmonize"); r = d.render(); assert np.abs(r[:90] - o[:90]).max() < 1e-3 and np.abs(r[150, 180, :3] - o[150, 180, :3]).max() > .05; f = lambda z: np.linalg.norm(z[110:190, 130:230, :3].mean((0, 1)) - o[..., :3][:90].mean((0, 1))); assert f(r) < f(o)
    cmds.run(d, "new_layer"); cmds.run(d, "group"); cmds.run(d, "cleanup"); n = [l.name for l in d.walk()]; assert len(set(n)) == len(n) and np.array_equal(d.render(), r); d.do_undo()
    with pytest.raises(ValueError): cmds.run(D(8), "harmonize")
def test_marionette():
    from retouchinator.core.filters import puppet_map
    s = np.array([.2 + .2j, .8 + .2j, .5 + .8j]); assert np.allclose(puppet_map(s, s, s), s); t = s * np.exp(.3j) + .1; assert np.allclose(puppet_map(np.array([.4 + .4j]) * np.exp(.3j) + .1, s, t), [.4 + .4j], atol=1e-6)
    d = D(16); o = d.render(); cmds.run(d, "add_flt", op="puppet", params=dict(pins=[[.5, .5, .6, .5]])); r = d.render(); assert np.abs(r[150, 216] - o[150, 180]).max() < .03 and np.abs(r[:3, :3] - o[:3, :3]).max() < .05
def test_licht():
    d = D(16); from retouchinator.core.doc import Layer; l = Layer("flt", "Licht", op="relight", params={**FLT["relight"].defaults(), "cx": .2, "cy": .5, "rad": .3}); l.aux["depth"] = (np.tile(np.linspace(0, 1, 200), (160, 1)) * 65535).astype(np.uint16); d.add(l); a = d.render(); q = (100, 60, 260, 220); o = D(16).render(); k = a[..., :3].mean(2) / o[..., :3].mean(2); assert k[140:160, 60:90].mean() > k[140:160, 300:].mean() * 1.4
    d.cache.clear(); assert np.abs(d.render(q) - a[q[1]:q[3], q[0]:q[2]]).max() < .02
@pytest.mark.parametrize("bits", [8, 16])
def test_openraster(bits):
    d = D(bits); a = np.zeros((80, 90, 4), np.uint8); a[...] = (200, 30, 60, 180); l = d.pixel_layer(a, "Oben <&>", 40, 50); l.blend = "multiply"; l.opacity = .7; d.add(l); r = d.render()
    with tempfile.TemporaryDirectory() as t:
        R.save(d, t + "/a.ora"); q = R.load(t + "/a.ora"); assert [x.name for x in q.layers][1] == "Oben <&>" and np.abs(q.render() - r).max() < .01
        cmds.run(d, "add_adj", op="invert"); R.save(d, t + "/b.ora"); assert np.abs(R.load(t + "/b.ora").render() - d.render()).max() < .01
        open(t + "/c.ora", "wb").write(b"kaputt"); pytest.raises(ValueError, R.load, t + "/c.ora")
def test_vorher_bleibt_original():
    d = D(8); d.orig = d.state(); o = d.render(); s = paint.Stroke(d, d.layers[0], "paint", paint.Brush(size=60), (1, 0, 0)); [s.point(50 + i * 10, 90, 1) for i in range(9)]; s.end(); d.cache.clear(); assert np.array_equal(d.render(layers=d.before()), o) and not np.array_equal(d.render(), o); cmds.run(d, "rotate", **({"deg": 90} if "deg" in cmds.CMD["rotate"][1].__code__.co_varnames else {})); d.render(layers=d.before())
def test_befehlszeile():
    from retouchinator.cli import main
    with tempfile.TemporaryDirectory() as t: R.save(D(8), t + "/ä.png"); assert main(["--ziel", t + "/o", "--makro", "Film warm", "--kante", "100", t + "/ä.png"]) == 0 and max(R.load(t + "/o/ä.jpg").render().shape) == 100
def test_neues_bild_ist_immer_eingepasst():
    """Fehler in 1.0.0: ein neues Bild uebernahm Zoom und Lage eines geschlossenen (gleiche Speichernummer)"""
    from retouchinator.ui.main import Main
    with tempfile.TemporaryDirectory() as t:
        m = Main(t); m.st.setValue("quiet", 1); m.resize(1200, 800); C = m.canvas
        for i in range(12):
            d = R.from_array(np.zeros((300 + i, 500, 3), np.uint8), "x"); m.add_doc(d); a, b = C.to_view(0, 0), C.to_view(d.w, d.h); assert a.x() >= 0 and a.y() >= 0 and b.x() <= C.width() + 1 and b.y() <= C.height() + 1
            C.zoom(4.); d.saved_at = len(d.undo); m.close_doc(0); del d
        C.shutdown()
