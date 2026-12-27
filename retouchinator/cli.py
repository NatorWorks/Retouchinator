"""Stapelverarbeitung ohne Fenster:  retouchinator --stapel --ziel ORDNER [--makro NAME|DATEI] [--format jpg] [--qualitaet 92] [--kante 2048] BILDER …"""
import argparse, os, sys
def macros():
    from .ui.panels import MACROS; from .core import astro
    r = {n: st for _, l in MACROS for n, st in l}; r.update({n: [["astro", dict(name=n)]] for _, l in astro.CATS for n, _ in l}); return r
def main(argv):
    from .core import cmds; from .core.base import T
    p = argparse.ArgumentParser(prog="retouchinator --stapel", description="Bilder ohne Fenster verarbeiten"); p.add_argument("--ziel"); p.add_argument("--makro", default=""); p.add_argument("--format", default="jpg"); p.add_argument("--qualitaet", type=int, default=92); p.add_argument("--kante", type=int, default=0); p.add_argument("--liste", action="store_true", help="alle Makros anzeigen"); p.add_argument("bilder", nargs="*"); a = p.parse_args(argv); m = macros()
    if a.liste: print("\n".join(T(n) for n in m)); return 0
    if not a.ziel or not a.bilder: p.error("--ziel und mindestens ein Bild werden gebraucht")
    st = None
    if a.makro: st = cmds.macro_load(a.makro)[1] if os.path.isfile(a.makro) else next((s for n, s in m.items() if a.makro.lower() in (n.lower(), T(n).lower())), 0)
    if st == 0: print(f"Makro nicht gefunden: {a.makro} (siehe --liste)", file=sys.stderr); return 2
    k = a.kante or None; e = cmds.batch(a.bilder, a.ziel, a.format, st, w=k, h=k, **({} if a.format in ("rtn", "psd", "ora") else dict(quality=a.qualitaet))); [print("Fehler:", q, file=sys.stderr) for q in e]; print(f"Fertig: {len(a.bilder) - len(e)} von {len(a.bilder)} Bildern in {a.ziel}"); return 1 if e else 0
