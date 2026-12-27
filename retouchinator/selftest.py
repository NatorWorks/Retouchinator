"""Selbsttest: retouchinator --selftest   (prueft Rechenkern, Formate und jede KI-Funktion auf diesem PC)"""
import os, sys, time, tempfile
def run():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen"); from PySide6.QtWidgets import QApplication; app = QApplication.instance() or QApplication([]); from .core import io as R, ai, cmds, astro, color; from .core.doc import np, cv2, F, Document, tof; from .core.base import ADJ, FLT, T; bad = 0
    def ok(n, f):
        nonlocal bad
        t = time.time()
        try: r = f(); print(f"[ OK ] {n}  {time.time() - t:.1f} s" + (f"  {r}" if isinstance(r, str) else ""), flush=True)
        except Exception as e: bad += 1; print(f"[FEHLER] {n}: {e!r}", flush=True)
    g = np.random.default_rng(1); y, x = np.mgrid[:256, :320].astype(F); im = np.dstack([.5 + .4 * np.sin(x / 25), .5 + .4 * np.cos(y / 31), .4 + .3 * np.sin((x + y) / 40)]).astype(F); cv2.circle(im, (160, 128), 50, (.9, .3, .1), -1, cv2.LINE_AA); d = R.from_array((im * 65535).astype(np.uint16), "t")
    def every():
        for k in list(ADJ) + list(FLT): q = R.from_array((im * 255).astype(np.uint8), "t"); cmds.run(q, "add_adj" if k in ADJ else "add_flt", op=k); assert np.isfinite(q.render()).all(), k
        return f"{len(ADJ)} Anpassungen, {len(FLT)} Filter"
    ok("Anpassungen und Filter", every)
    def macros():
        n = 0
        for c, ms in astro.CATS:
            for name, st in ms:
                if any(z[1] in ("compose", "ai_stars", "ai_denoise") for z in st): continue
                q = R.from_array((im * 65535).astype(np.uint16), "t"); astro.run_macro(q, st, name); assert np.isfinite(q.render()).all(), name; n += 1
        return f"{n} Makros"
    ok("Astro-Makros", macros)
    def files():
        r = []; f = []
        with tempfile.TemporaryDirectory() as t:
            for e in R.SAVE:
                if e == "eps": continue
                try: p = os.path.join(t, "a." + e); R.save(d, p); q = R.load(p); assert abs(q.w / q.h - d.w / d.h) < .02; r.append(e)
                except Exception as x: f.append(f"{e}: {x!r}")
        assert not f, f
        return " ".join(r)
    ok("Dateiformate", files); g_ = ai.engine.gpu_ok(); print("KI rechnet auf:", "Grafikkarte" if g_ else "Prozessor", ai.engine.note)
    nz = np.clip(im + g.normal(0, .08, im.shape).astype(F), 0, 1); mask = np.zeros(im.shape[:2], F); mask[110:150, 140:180] = 1
    for n, f in (("KI Entrauschen", lambda: (lambda r: (None if np.abs(r - im).mean() < np.abs(nz - im).mean() * .6 else 1 / 0, f"Rauschen {np.abs(nz - im).mean():.4f} -> {np.abs(r - im).mean():.4f}")[1])(ai.denoise(nz))), ("KI Sterne entfernen", lambda: ai.remove_stars(im)[0].shape and ""), ("KI Motiv", lambda: ai.subject(im).shape and ""), ("KI Objekt", lambda: ai.Sam(im).mask([(160, 128, 1)]).shape and ""), ("KI Fuellen", lambda: ai.inpaint(im, mask).shape and ""), ("KI Tiefe", lambda: ai.depth(im).shape and ""), ("KI Kolorieren", lambda: ai.colorize(im).shape and ""), ("KI Hochskalieren", lambda: ai.upscale(np.dstack([im, np.ones(im.shape[:2], F)]), 2).shape and "")): ok(n, f)
    ai.engine.stop(); print("Ergebnis:", "alles in Ordnung" if not bad else f"{bad} Fehler"); return 1 if bad else 0
