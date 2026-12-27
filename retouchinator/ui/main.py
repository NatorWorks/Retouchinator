"""Hauptfenster"""
import os, sys, copy, glob, time, traceback, functools
from PySide6.QtWidgets import *
from PySide6.QtGui import *
from PySide6.QtCore import *
from .. import APP, VERSION, AUTHOR
from ..core import base
from ..core.base import *
from ..core.doc import *
from ..core import io as rio, raw, color, merge, ai, cmds, astro as astrom, paint, adjust, filters, vector, select
from . import theme
DONATE = "https://www.paypal.me/saschapape"; PROJECT = "https://github.com/NatorWorks/Retouchinator"
class Main(QMainWindow):
    def __init__(s, cfgdir=None):
        super().__init__(); from . import panels as PN, dialogs as DG; from .canvas import Canvas; from .tools import TOOLS, LQT; from .widgets import ColourPanel, Scope, ParamPanel
        s.PN, s.DG = PN, DG; s.cfgdir = cfgdir or os.path.join(QStandardPaths.writableLocation(QStandardPaths.GenericDataLocation), "Retouchinator"); s.macrodir = os.path.join(s.cfgdir, "macros"); s.autodir = os.path.join(s.cfgdir, "autosave"); [os.makedirs(x, exist_ok=True) for x in (s.macrodir, s.autodir)]; s.st = QSettings(os.path.join(s.cfgdir, "settings.ini"), QSettings.IniFormat)
        s.setWindowTitle(APP); s.resize(1500, 920); s.docs = []; s.acts = {}; s.brush = paint.Brush(); s.eras = False; s.mask_edit = None; s.history_src = 0; s._live = None; s.lastdir = s.st.value("dir", os.path.expanduser("~")); s.jobs = []; s.adj_actions = []; ai.engine.want = s.st.value("ai", "auto")
        s.tabs = QTabBar(); s.tabs.setTabsClosable(True); s.tabs.setExpanding(False); s.tabs.setMovable(False); s.tabs.currentChanged.connect(s._tab); s.tabs.tabCloseRequested.connect(s.close_doc); s.tabs.setDrawBase(False); s.canvas = Canvas(s); w = QWidget(); L = QVBoxLayout(w); L.setContentsMargins(0, 0, 0, 0); L.setSpacing(0); L.addWidget(s.tabs); L.addWidget(s.canvas, 1); s.setCentralWidget(w); s.colour = ColourPanel(); s.scope = Scope(); s.canvas.rendered.connect(s.scope.set); s.lb = QLabel(); s.lz = QLabel(); s.lh = QLabel(); s.statusBar().addWidget(s.lb); s.statusBar().addWidget(s.lh, 1); s.statusBar().addPermanentWidget(s.lz); s.canvas.info.connect(s.lb.setText); s.canvas.viewChanged.connect(lambda: s.lz.setText(f"{s.canvas.z * 100:.0f} %" + (f"  ·  {s.doc.w} × {s.doc.h}  ·  {s.doc.bits} Bit  ·  {color.pname(s.doc.icc)}" if s.doc else "")))
        s.tools = {}; s.tool = None; s.build_menus(); tb = QToolBar(T("Werkzeuge|Tools")); tb.setObjectName("tools"); tb.setIconSize(QSize(22, 22)); tb.setMovable(False); s.addToolBar(Qt.LeftToolBarArea, tb); s.tb = tb; s.tg = QActionGroup(s)
        gw = QWidget(); G = QGridLayout(gw); G.setContentsMargins(1, 1, 1, 1); G.setSpacing(1); row = 0; s.tgw = {"Foto": gw}
        def btn(cls, G, r, c):
            t = cls(s); s.tools[t.id] = t; a = QAction(theme.icon(t.icon), T(t.label), s); a.setCheckable(True); s.tg.addAction(a); a.triggered.connect(lambda _=0, i=t.id: s.set_tool(i)); s.reg("tool_" + t.id, a, t.keyc); t.act = a; b = QToolButton(); b.setDefaultAction(a); b.setIconSize(QSize(22, 22)); b.setStyleSheet("QToolButton{background:transparent;border:none;padding:4px}QToolButton:hover{background:#3b3f47}QToolButton:checked{background:%s}" % theme.ACC); b.setAccessibleName(T(t.label)); G.addWidget(b, r, c)
        for g in TOOLS:
            for i, c in enumerate(g): btn(c, G, row + i // 2, i % 2)
            row += (len(g) + 1) // 2; f = QFrame(); f.setFixedHeight(1); f.setStyleSheet("background:#3b3f47"); G.addWidget(f, row, 0, 1, 2); row += 1
        lw = QWidget(); G2 = QGridLayout(lw); G2.setContentsMargins(1, 1, 1, 1); G2.setSpacing(1); [btn(c, G2, i // 2, i % 2) for i, c in enumerate(LQT)]; s.tgw["Verflüssigen"] = lw; sc = QScrollArea(); sc.setWidgetResizable(True); sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); sc.setFrameShape(QFrame.NoFrame); q = QWidget(); z = QVBoxLayout(q); z.setContentsMargins(0, 0, 0, 0); z.setSpacing(0); z.addWidget(gw); z.addWidget(lw); z.addStretch(); lw.hide(); sc.setWidget(q); sc.setFixedWidth(76); tb.addWidget(sc)
        p = QToolBar(T("Arbeitsbereiche|Personas")); p.setObjectName("persona"); p.setMovable(False); s.addToolBar(Qt.TopToolBarArea, p); s.pg = QActionGroup(s)
        for k, n, ic in (("Foto", "Foto|Photo", "frame"), ("Verflüssigen", "Verflüssigen|Liquify", "push"), ("Entwickeln", "Entwickeln|Develop", "adj"), ("ToneMapping", "HDR-Dynamik|Tone Mapping", "dodge"), ("Astro", "Astro", "inpaint"), ("Export", "Export", "slice")): a = QAction(theme.icon(ic, 18), T(n), s); a.setCheckable(True); s.pg.addAction(a); a.triggered.connect(lambda _=0, k=k: s.persona(k)); p.addAction(a); p.widgetForAction(a).setToolButtonStyle(Qt.ToolButtonTextBesideIcon); setattr(s, "pa_" + k[:3], a)
        s.pa_Fot.setChecked(True); sp = QWidget(); sp.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred); p.addWidget(sp); a = QAction(theme.icon("cup", 20), T("Kaffee spendieren (PayPal)|Buy me a coffee (PayPal)"), s); a.triggered.connect(lambda: s.web(DONATE)); p.addAction(a); s.addToolBarBreak(); s.ob = QToolBar(T("Werkzeugoptionen|Tool options")); s.ob.setObjectName("opts"); s.ob.setMovable(False); s.ob.setFixedHeight(40); s.addToolBar(Qt.TopToolBarArea, s.ob)
        s.props = PN.Props(s); s.layers = PN.Layers(s); s.brushes = PN.Brushes(s); s.hist = PN.History(s); s.chans = PN.Channels(s); s.alib = PN.Library(s, "astro"); s.mlib = PN.Library(s, "macro"); s.meta = QTableWidget(0, 2); s.meta.horizontalHeader().setStretchLastSection(True); s.meta.horizontalHeader().hide(); s.meta.verticalHeader().hide(); s.meta.setEditTriggers(QAbstractItemView.NoEditTriggers); s.setDockOptions(QMainWindow.AnimatedDocks | QMainWindow.AllowTabbedDocks | QMainWindow.AllowNestedDocks); s.setTabPosition(Qt.RightDockWidgetArea, QTabWidget.North); D = {}
        for k, n, w in (("scope", "Histogramm|Histogram", s.scope), ("props", "Eigenschaften|Properties", s.props), ("colour", "Farbe|Colour", s.colour), ("brush", "Pinsel|Brushes", s.brushes), ("astro", "Astro-Makros|Astro macros", s.alib), ("layers", "Ebenen|Layers", s.layers), ("macro", "Makros|Macros", s.mlib), ("hist", "Protokoll|History", s.hist), ("chans", "Kanäle|Channels", s.chans), ("meta", "Info", s.meta)): d = QDockWidget(T(n), s); d.setObjectName(k); d.setWidget(w); D[k] = d; s.addDockWidget(Qt.RightDockWidgetArea, d); d.setMinimumWidth(290); d.setTitleBarWidget(QWidget()); s.vm.addAction(d.toggleViewAction())
        for a, b in (("props", "colour"), ("props", "brush"), ("props", "astro"), ("layers", "macro"), ("layers", "hist"), ("layers", "chans"), ("layers", "meta")): s.tabifyDockWidget(D[a], D[b])
        D["props"].raise_(); D["layers"].raise_(); s.docks = D; s.resizeDocks([D["scope"], D["props"], D["layers"]], [120, 360, 400], Qt.Vertical); s.resizeDocks([D["props"]], [320], Qt.Horizontal)
        if s.st.value("state"): s.restoreGeometry(s.st.value("geo")); s.restoreState(s.st.value("state"))
        s.set_tool("move"); s.refresh_all(); s.au = QTimer(s); s.au.timeout.connect(s.autosave); s.au.start(180000); s.ct = QTimer(s); s.ct.setSingleShot(True); s.ct.timeout.connect(s.commit); s.setAcceptDrops(True)
    doc = property(lambda s: s.canvas.doc)
    def lay(s): d = s.doc; return d.find(d.active) if d is not None else None
    def hint(s, t): s.lh.setText(t)
    def error(s, e):
        if e is None or isinstance(e, Cancel): return
        m = str(e) or repr(e); s.hint(m)
        if not isinstance(e, ValueError): traceback.print_exception(e)
        if not s.st.value("quiet"): QMessageBox.warning(s, APP, m if isinstance(e, (ValueError, ai.AIError, OSError)) else T("Unerwarteter Fehler: |Unexpected error: ") + m)
    def web(s, url):
        """einziger Weg ins Internet: nur nach ausdruecklicher Bestaetigung, im Browser des Nutzers"""
        if QMessageBox.question(s, T("Internetseite öffnen?|Open web page?"), T(f"{APP} öffnet diese Adresse in deinem Browser:\n\n{url}\n\nEs werden keine Bilder oder Daten übertragen. Fortfahren?|{APP} will open this address in your browser:\n\n{url}\n\nNo images or data are transmitted. Continue?"), QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes: QDesktopServices.openUrl(QUrl(url))
    # ------------------------------------------------ Menues
    def reg(s, k, a, key=""): s.acts[k] = a; v = s.st.value("keys/" + k); a.setShortcut(QKeySequence(v if v is not None else key)); s.addAction(a); return a
    def act(s, m, k, text, fn, key="", doc=True, check=None):
        a = QAction(T(text), s); s.reg(k, a, key); m.addAction(a); a.need = doc
        if check is not None: a.setCheckable(True); a.setChecked(check); a.toggled.connect(lambda v: s.guard(fn, v))
        else: a.triggered.connect(lambda *_: s.guard(fn) if not doc or s.doc is not None else s.hint(T("Bitte zuerst ein Bild öffnen.|Please open an image first.")))
        return a
    def guard(s, f, *a):
        try: s.commit(); return f(*a)
        except Exception as e: s.error(e)
    def live_menus(s, par):
        c = {}
        for k, o in FLT.items():
            if not o.hidden: c.setdefault(o.cat, []).append((k, o))
        r = []
        for n, os_ in c.items(): m = QMenu(T(n), par); [m.addAction(T(o.label), lambda k=k: s.guard(lambda: s.add_live(k))) for k, o in os_]; r.append(m)
        return r
    def build_menus(s):
        # Symbol und Name links neben dem Menü
        w = QWidget(s.menuBar()); w.setObjectName("appname"); h = QHBoxLayout(w); h.setContentsMargins(8, 0, 8, 0); h.setSpacing(7); i = QLabel(); i.setPixmap(QIcon(os.path.join(color.DATA, "retouchinator.svg")).pixmap(QSize(20, 20), s.devicePixelRatioF())); h.addWidget(i); h.addWidget(QLabel(APP)); s.menuBar().setCornerWidget(w, Qt.TopLeftCorner)
        B = s.menuBar(); M = lambda t: B.addMenu(T(t)); C = lambda *a, **k: (lambda: s.cmd(*a, **k)); A = s.act
        f = M("&Datei|&File"); A(f, "new", "Neu …|New …", s.new, "Ctrl+N", False); A(f, "open", "Öffnen …|Open …", s.open, "Ctrl+O", False); s.rm = f.addMenu(T("Zuletzt geöffnet|Open recent")); s.rm.aboutToShow.connect(s.recent); A(f, "aslayers", "Als Ebenen laden …|Load as layers …", s.as_layers, "", False); A(f, "clip", "Neu aus Zwischenablage|New from clipboard", s.from_clip, "Ctrl+Alt+Shift+N", False); f.addSeparator()
        A(f, "save", "Speichern|Save", s.save, "Ctrl+S"); A(f, "saveas", "Speichern unter …|Save as …", lambda: s.save(True), "Ctrl+Shift+S"); A(f, "export", "Exportieren …|Export …", s.export, "Ctrl+Alt+Shift+S"); A(f, "slices", "Bereiche exportieren …|Export slices …", lambda: s.export(True)); f.addSeparator()
        for k, t, fn in (("hdr", "HDR zusammenfügen …|HDR merge …", s.hdr), ("pano", "Panorama …|Panorama …", s.pano), ("focus", "Fokuskombination …|Focus merge …", s.focus), ("stack", "Bildstapel …|Image stack …", s.stack), ("astack", "Astro-Stapeln …|Astro stacking …", s.astack), ("batch", "Stapelverarbeitung …|Batch job …", s.batch)): A(f, k, t, fn, "", False)
        f.addSeparator(); A(f, "print", "Drucken als PDF …|Print to PDF …", s.pdf, "Ctrl+P"); A(f, "close", "Schließen|Close", lambda: s.close_doc(s.tabs.currentIndex()), "Ctrl+W"); A(f, "quit", "Beenden|Quit", s.close, "Ctrl+Q", False)
        e = M("&Bearbeiten|&Edit"); A(e, "undo", "Rückgängig|Undo", s.undo, "Ctrl+Z"); A(e, "redo", "Wiederholen|Redo", s.redo, "Ctrl+Shift+Z"); e.addSeparator(); A(e, "cut", "Ausschneiden|Cut", lambda: (s.copy(), s.cmd("clear")), "Ctrl+X"); A(e, "copy", "Kopieren|Copy", s.copy, "Ctrl+C"); A(e, "copym", "Zusammengefügt kopieren|Copy merged", lambda: s.copy(True), "Ctrl+Shift+C"); A(e, "paste", "Einfügen|Paste", s.paste, "Ctrl+V"); A(e, "clear", "Löschen|Clear", s.clear, "Del"); e.addSeparator(); A(e, "fill", "Mit Farbe füllen|Fill with colour", lambda: s.cmd("fill", col=s.colour.col()), "Shift+F5"); A(e, "aifill", "KI: Inhaltssensitiv füllen|AI: content-aware fill", lambda: s.aicmd("ai_fill", new=True), "Ctrl+Shift+F5"); e.addSeparator(); A(e, "keys", "Tastenkürzel …|Keyboard shortcuts …", lambda: s.DG.Keys(s).exec(), "", False); A(e, "prefs", "Einstellungen …|Preferences …", s.prefs, "Ctrl+,", False)
        d = M("D&okument|&Document"); A(d, "resize", "Bildgröße …|Resize document …", s.resize_, "Ctrl+Alt+I"); A(d, "canvas", "Leinwandgröße …|Resize canvas …", s.canvas_, "Ctrl+Alt+C"); A(d, "reveal", "Leinwand freilegen|Unclip canvas", lambda: s.cmd("reveal", _fit=True)); A(d, "cropsel", "Auf Auswahl zuschneiden|Crop to selection", s.cropsel); d.addSeparator(); [A(d, f"rot{q}", t, lambda q=q: s.cmd("rotate", deg=q, _fit=True)) for q, t in ((90, "90° rechts|Rotate 90° right"), (270, "90° links|Rotate 90° left"), (180, "180°|Rotate 180°"))]; A(d, "fliph", "Waagrecht spiegeln|Flip horizontal", C("flip", axis="h")); A(d, "flipv", "Senkrecht spiegeln|Flip vertical", C("flip", axis="v")); d.addSeparator(); b = d.addMenu(T("Farbtiefe|Bit depth")); [A(b, f"bits{q}", t, lambda q=q: s.cmd("bits", bits=q)) for q, t in ((8, "8 Bit"), (16, "16 Bit"), (32, "32 Bit linear (HDR)"))]; b = d.addMenu(T("Farbprofil umwandeln|Convert profile")); [A(b, "prof_" + q, q, lambda q=q: s.cmd("profile", name=q)) for q in color.PROFILES[:5]]; b = d.addMenu(T("Farbprofil zuweisen|Assign profile")); [A(b, "aprof_" + q, q, lambda q=q: s.cmd("profile", name=q, convert=False)) for q in color.PROFILES[:5]]; d.addSeparator(); A(d, "expand", "KI: Bild erweitern …|AI: expand image …", s.expand); A(d, "sr", "KI: Superauflösung …|AI: super resolution …", s.sr)
        l = M("&Ebene|&Layer"); s.lm = l; n = l.addMenu(T("Neue Anpassungsebene|New adjustment layer")); keys = dict(levels="Ctrl+L", curves="Ctrl+M", hsl="Ctrl+U", invert="Ctrl+I", colbal="Ctrl+B", bw="Ctrl+Alt+Shift+B"); cats = {}
        for k, o in ADJ.items(): m = cats.get(o.cat) or cats.setdefault(o.cat, n.addMenu(T(o.cat))); s.adj_actions.append(A(m, "adj_" + k, o.label, lambda k=k: s.cmd("add_adj", op=k), keys.get(k, "")))
        n = l.addMenu(T("Neue Live-Filterebene|New live filter layer")); [n.addMenu(m) for m in s.live_menus(n)]; n = l.addMenu(T("Neue Maske|New mask")); [A(n, "mask_" + k, t, lambda k=k: s.add_mask(k)) for k, t in MASKT.items()]; n = l.addMenu(T("Ebeneneffekte|Layer effects")); [A(n, "fx_" + k, v[0], lambda k=k: s.add_fx(k)) for k, v in FXD.items()]; l.addSeparator()
        A(l, "newl", "Neue Pixelebene|New pixel layer", C("new_layer"), "Ctrl+Shift+N"); A(l, "newf", "Neue Füllebene|New fill layer", lambda: s.cmd("fill_layer", col=s.colour.col())); A(l, "tidy", "Ebenen aufräumen|Clean up layers", lambda: (s.cmd("cleanup"), s.refresh_all(), s.hint(s.doc.note))); A(l, "dupl", "Duplizieren|Duplicate", C("duplicate"), "Ctrl+J"); A(l, "sel2l", "Auswahl auf neue Ebene|Selection to new layer", C("sel_to_layer"), "Ctrl+Shift+J"); A(l, "dell", "Löschen|Delete", lambda: s.cmd("delete", ids=s.layers.ids())); l.addSeparator(); A(l, "grp", "Gruppieren|Group", lambda: s.cmd("group", ids=s.layers.ids()), "Ctrl+G"); A(l, "ugrp", "Gruppierung aufheben|Ungroup", C("ungroup"), "Ctrl+Shift+G"); A(l, "clipl", "Auf Ebene darunter begrenzen|Clip to layer below", lambda: s.cmd("set", clip=not s.lay().clip), "Ctrl+Alt+G"); A(l, "lock", "Sperren / Entsperren|Lock / unlock", lambda: s.cmd("set", locked=not s.lay().locked), "Ctrl+Alt+L"); A(l, "link", "Verknüpfen (gemeinsam bewegen)|Link (move together)", s.linkl); l.addSeparator(); A(l, "up", "Nach oben|Move up", C("move", step=1), "Ctrl+]"); A(l, "down", "Nach unten|Move down", C("move", step=-1), "Ctrl+["); l.addSeparator(); A(l, "rast", "Rastern|Rasterise", C("rasterize")); A(l, "md", "Nach unten zusammenfügen|Merge down", C("merge_down"), "Ctrl+E"); A(l, "mv", "Sichtbare zusammenfügen|Merge visible", C("merge_visible"), "Ctrl+Alt+Shift+E"); A(l, "flat", "Auf Hintergrund reduzieren|Flatten", C("flatten")); b = l.addMenu(T("Formen verknüpfen|Boolean geometry")); [A(b, "bool_" + k, t, lambda k=k: s.boolean(k)) for k, t in (("add", "Vereinigen|Add"), ("sub", "Abziehen|Subtract"), ("int", "Schnittmenge|Intersect"), ("xor", "Ausschließen|Xor"))]
        q = M("&Auswahl|&Select"); [A(q, "sel_" + w, t, C("sel", what=w), k) for w, t, k in (("all", "Alles|All", "Ctrl+A"), ("none", "Aufheben|Deselect", "Ctrl+D"), ("invert", "Umkehren|Invert", "Ctrl+Shift+I"))]; q.addSeparator(); A(q, "subj", "KI: Motiv auswählen|AI: select subject", lambda: s.aicmd("ai_subject"), "Ctrl+Alt+A"); A(q, "refine", "Kanten verfeinern (Haare) …|Refine edges (hair) …", lambda: s.selr("refine", "Kantenbreite|Edge width", 8, 60)); q.addSeparator(); A(q, "rng", "Farbbereich (aktuelle Farbe) …|Colour range (current colour) …", s.colrange); [A(q, "ton" + str(i), t, C("sel", what="tonal", lo=a, hi=b)) for i, (t, a, b) in enumerate((("Schatten|Shadows", 0., .25), ("Mitteltöne|Midtones", .3, .7), ("Lichter|Highlights", .75, 1.)))]; A(q, "alpha", "Aus Ebeneninhalt|From layer content", C("sel", what="alpha")); q.addSeparator(); [A(q, "sel_" + w, t, lambda w=w, n=n: s.selr(w, n)) for w, t, n in (("grow", "Vergrößern / verkleinern …|Grow / shrink …", "Pixel (negativ = kleiner)|Pixels (negative = smaller)"), ("feather", "Weiche Kante …|Feather …", "Radius"), ("border", "Rahmen …|Border …", "Breite|Width"), ("smoothen", "Glätten …|Smooth …", "Radius"))]; q.addSeparator(); A(q, "quick", "Maskierungsmodus|Quick mask", s.quick, "Q", True, False)
        i = M("&Filter|F&ilter"); s.fm = i; c = {}; [A(i, "auto_" + w, t, C("auto", what=w), k) for w, t, k in (("levels", "Auto-Tonwerte|Auto levels", "Ctrl+Shift+L"), ("contrast", "Auto-Kontrast|Auto contrast", "Ctrl+Alt+Shift+L"), ("colour", "Auto-Farbe|Auto colours", "Ctrl+Shift+B"), ("wb", "Auto-Weißabgleich|Auto white balance", ""))]; i.addSeparator()
        A(i, "swat", "Bildfarben anpassen …|Adjust image colours …", lambda: (s.cmd("swatches"), s.docks["props"].raise_())); A(i, "harm", "Eingesetzte Ebene angleichen|Harmonise inserted layer", lambda: (s.cmd("harmonize"), s.docks["props"].raise_(), s.hint(s.doc.note))); A(i, "mood", "Farbstimmung aus anderem Bild …|Colour mood from another image …", s.mood); A(i, "negf", "Filmnegativ umwandeln|Convert film negative", lambda: (s.cmd("add_adj", op="negative"), s.docks["props"].raise_())); i.addSeparator()
        for k, o in FLT.items():
            if not o.hidden and k not in ("liquify", "mesh", "persp", "puppet", "relight"): m = c.get(o.cat) or c.setdefault(o.cat, i.addMenu(T(o.cat))); A(m, "flt_" + k, T(o.label) + " …", lambda k=k: s.filter_(k))
        i.addSeparator(); A(i, "fsep", "Frequenztrennung …|Frequency separation …", s.freqsep); A(i, "lmesh", "Gitterverzerrung (live)|Mesh warp (live)", lambda: s.add_live("mesh")); A(i, "lpersp", "Perspektive (live)|Perspective (live)", lambda: s.add_live("persp")); A(i, "lpup", "Marionettenverformung (live)|Puppet warp (live)", lambda: s.set_tool("puppet")); A(i, "lliq", "Verflüssigen|Liquify", lambda: s.persona("Verflüssigen"))
        k = M("&KI|&AI"); A(k, "ai_subj", "Motiv auswählen|Select subject", lambda: s.aicmd("ai_subject")); A(k, "ai_cut", "Hintergrund entfernen|Remove background", lambda: s.aicmd("ai_subject", action="cutout")); A(k, "ai_dn", "Entrauschen …|Denoise …", s.denoise); A(k, "ai_fill2", "Auswahl entfernen und auffüllen|Remove selection and fill", lambda: s.aicmd("ai_fill", new=True)); A(k, "ai_exp", "Bild erweitern …|Expand image …", s.expand); A(k, "ai_sr", "Superauflösung …|Super resolution …", s.sr); A(k, "ai_col", "Kolorieren|Colourise", lambda: s.aicmd("ai_colorize")); A(k, "ai_port", "Porträtunschärfe|Portrait blur", lambda: s.aicmd("ai_portrait")); A(k, "ai_db", "Tiefenunschärfe (live)|Depth blur (live)", lambda: s.aicmd("add_flt", op="depthblur")); A(k, "ai_rel", "Neu beleuchten (live)|Relight (live)", lambda: s.add_live("relight")); A(k, "ai_dm", "Tiefenmaske|Depth mask", lambda: s.add_mask("depth")); k.addSeparator(); A(k, "ai_star", "Sterne vom Hintergrund trennen|Separate stars from background", lambda: s.aicmd("ai_stars", split=True)); A(k, "ai_star2", "Sterne entfernen|Remove stars", lambda: s.aicmd("ai_stars", split=False)); k.addSeparator(); A(k, "ai_info", "KI-Status …|AI status …", s.ai_info, "", False)
        v = M("A&nsicht|&View"); A(v, "fit", "Einpassen|Zoom to fit", s.canvas.fit, "Ctrl+0"); A(v, "z100", "100 %", lambda: s.canvas.zoom(1 / s.devicePixelRatioF()), "Ctrl+1"); A(v, "zin", "Vergrößern|Zoom in", lambda: s.canvas.zoom(s.canvas.z * 1.4), "Ctrl++"); A(v, "zout", "Verkleinern|Zoom out", lambda: s.canvas.zoom(s.canvas.z / 1.4), "Ctrl+-"); v.addSeparator()
        def tog(n): return lambda x: (setattr(s.canvas, n, x), s.canvas.refresh() if n in ("before", "gamut") else s.canvas.update())
        A(v, "before", "Vorher zeigen|Show before", tog("before"), "Y", True, False); A(v, "split", "Vorher/Nachher geteilt|Before/after split", s.split_, "Shift+V", True, False); A(v, "clipw", "Über-/Unterbelichtung zeigen|Show clipping", tog("gamut"), "Shift+Y", True, False); A(v, "grid", "Raster|Grid", tog("show_grid"), "Ctrl+'", True, False); A(v, "rul", "Lineale|Rulers", tog("show_rulers"), "Ctrl+R", True, True); A(v, "gclr", "Hilfslinien löschen|Clear guides", lambda: (s.doc.guides.clear(), s.canvas.update())); v.addSeparator(); s.vm = v.addMenu(T("Paletten|Panels")); A(v, "tabkey", "Paletten ein/aus|Toggle panels", s.toggle_ui, "Tab", False)
        h = M("&Hilfe|&Help"); A(h, "find", "Befehl suchen …|Find command …", s.find_cmd, "Ctrl+K", False); A(h, "help", "Kurzanleitung|Quick guide", s.help, "F1", False); A(h, "proj", "Projektseite (GitHub) …|Project page (GitHub) …", lambda: s.web(PROJECT), "", False); A(h, "coffee", "Kaffee spendieren …|Buy me a coffee …", lambda: s.web(DONATE), "", False); A(h, "about", f"Über {APP}|About {APP}", s.about, "", False)
        for a, k in (("bsm", "["), ("bbg", "]")): x = QAction("", s); x.setText(T("Pinsel kleiner|Smaller brush") if k == "[" else T("Pinsel größer|Larger brush")); s.reg(a, x, k); x.triggered.connect(lambda _=0, z=-120 if k == "[" else 120: s.brush_size_step(z))
        x = QAction(T("Vorder-/Weiß/Schwarz wechseln|Toggle white/black"), s); s.reg("bwcol", x, "X"); x.triggered.connect(lambda: s.colour.set([0, 0, 0] if sum(s.colour.col()) > 1.5 else [1, 1, 1]))
    def split_(s, on): c = s.canvas; c.split = .5 if on else None; c.bimg = c.bkey = None; c.refresh(); c.update()
    def mood(s):
        f, _ = QFileDialog.getOpenFileName(s, T("Bild mit der gewünschten Farbstimmung wählen|Choose an image with the desired mood"), s.lastdir, s.DG.flt_open())
        if f: d = s.doc; s.job(T("Farbstimmung übertragen …|Transferring colour mood …"), lambda p: cmds.run(d, "match_file", path=f), lambda _: (s.after_edit(), s.refresh_all(), s.docks["props"].raise_()))
    def find_cmd(s): s.DG.Finder(s).exec()
    def layer_menu(s):
        m = QMenu(s); l = s.lay()
        if l is None: return m
        if "raw" in l.aux: m.addAction(T("RAW neu entwickeln …|Redevelop RAW …"), s.redevelop)
        for k in ("dupl", "dell", None, "grp", "ugrp", "clipl", "lock", "link", None, "rast", "md", "mv", None, "alpha", "ai_cut"): (m.addSeparator() if k is None else m.addAction(s.acts[k]))
        return m
    # ------------------------------------------------ Aendern
    def live(s, l, f, name="Einstellungen|Settings", rec=None):
        """fortlaufende Aenderung (Regler ziehen) zu einem einzigen Protokollschritt zusammenfassen"""
        d = s.doc
        if d is None or l is None: return
        with d.lock:
            if s._live and s._live[0] is not d: s.commit()
            if not s._live: s._live = [d, d.state(), name, {}]
            f(); d.find(d.active) and l.touch(); d.hot = l.id
        if rec: (s._live[3].setdefault(rec[0], {}).update(rec[1]))
        s.ct.start(1500); s.canvas.deb.start(8); s.canvas.update()
    def commit(s):
        s.ct.stop()
        if not s._live: return
        d, pre, name, rec = s._live; s._live = None
        with d.lock: d._push(T(name), pre, [])
        if d.rec is not None: d.rec += [[k, v] for k, v in rec.items()]
        s.hist.fill(); s.title(); (s.layers.sync() if d is s.doc else None)
    def cmd(s, id, _fit=False, **p):
        if s.doc is None: return
        try: s.commit(); r = cmds.run(s.doc, id, **p)
        except Exception as e: s.error(e); s.refresh_all(); return
        s.after_edit(); (s.canvas.fit() if _fit or id in ("crop", "canvas", "resize", "reveal", "rotate") else None); return r
    def after_edit(s, full=True, patch=None):
        if s.doc is None: return
        (s.canvas.patch(patch) if patch else s.canvas.refresh()); s.canvas.antk = None if s.doc.sel is None else s.canvas.antk; s.hist.fill(); s.title(); (s.refresh_layers() if full else None); s.canvas.update()
    def refresh_layers(s): s.layers.fill(); s.props.fill()
    def refresh_all(s):
        s.refresh_layers(); s.hist.fill(); s.chans.fill(); s.title(); m = {**({T("Größe|Size"): f"{s.doc.w} × {s.doc.h} px", "DPI": f"{s.doc.dpi:g}", T("Farbtiefe|Depth"): f"{s.doc.bits} Bit", T("Profil|Profile"): color.pname(s.doc.icc)} if s.doc else {}), **(s.doc.meta if s.doc else {})}; s.meta.setRowCount(len(m)); [(s.meta.setItem(i, 0, QTableWidgetItem(EXIF.get(k, str(k)) if base.LANG == "de" else str(k))), s.meta.setItem(i, 1, QTableWidgetItem(str(v)[:300]))) for i, (k, v) in enumerate(m.items())]
        if s.doc: s.canvas.refresh()
    def title(s):
        i = s.tabs.currentIndex(); d = s.doc; s.setWindowTitle((f"{d.name}{' *' if d.modified else ''} – " if d is not None else "") + APP)
        if d is not None and i >= 0: s.tabs.setTabText(i, d.name + (" *" if d.modified else ""))
    def undo(s): s.commit(); (s.doc.do_undo() and s.after_edit()); s.canvas.view()
    def redo(s): s.commit(); (s.doc.do_redo() and s.after_edit()); s.canvas.view()
    def job(s, text, fn, done=None):
        """lange Aufgabe im Hintergrund mit Fortschritt und Abbruch"""
        D = QProgressDialog(text, T("Abbrechen|Cancel"), 0, 1000, s); D.setWindowTitle(APP); D.setWindowModality(Qt.WindowModal); D.setMinimumDuration(2**31 - 1); tm = QTimer(D); tm.setSingleShot(True); tm.timeout.connect(D.show); tm.start(300); D.setAutoClose(False); D.setAutoReset(False); D.setRange(0, 0); j = s.DG.Job(fn); s.jobs.append(j); j.prog.connect(lambda f: (D.setRange(0, 1000), D.setValue(int(f * 1000))) if not D.wasCanceled() else None); D.canceled.connect(lambda: setattr(j, "stop", True)); s.canvas.setEnabled(False)
        def end(r, e=None, ok=False):
            tm.stop(); j.wait(); D.canceled.disconnect(); D.hide(); D.deleteLater(); s.canvas.setEnabled(True); s.jobs.remove(j)
            if ok:
                if done:
                    try: done(r)
                    except Exception as x: s.error(x)
            else: s.error(e); s.refresh_all()
        j.ok.connect(lambda r: end(r, ok=True)); j.bad.connect(lambda e: end(None, e)); j.start(); return j
    def aicmd(s, id, **p):
        if s.doc is None: return
        s.commit(); d = s.doc; s.job(T(cmds.CMD[id][0]) + " …", lambda prog: cmds.run(d, id, prog=prog, **p), lambda _: (s.after_edit(), s.refresh_all(), s.canvas.fit() if id in ("ai_upscale", "ai_expand") else None, s.hint(ai.engine.note and T("Hinweis KI: |AI note: ") + ai.engine.note)))
    # ------------------------------------------------ Dokumente
    def add_doc(s, d):
        d.orig = d.state() if d.orig is None else d.orig; s.docs.append(d); s.tabs.blockSignals(True); i = s.tabs.addTab(d.name); s.tabs.setCurrentIndex(i); s.tabs.blockSignals(False); s._tab(i); return d
    def _tab(s, i):
        s.commit(); (s.tool.abort() if s.tool else None); s.history_src = 0; s.mask_edit = None; s.canvas.chan = None; s.canvas.set_doc(s.docs[i] if 0 <= i < len(s.docs) else None); s.refresh_all(); (s.tool.on() if s.tool else None); s.canvas.view()
    def close_doc(s, i):
        if not 0 <= i < len(s.docs): return True
        s.commit(); d = s.docs[i]
        if d.modified:
            s.tabs.setCurrentIndex(i); r = QMessageBox.question(s, APP, T(f"„{d.name}“ wurde geändert. Speichern?|'{d.name}' has been changed. Save?"), QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
            if r == QMessageBox.Cancel or r == QMessageBox.Save and not s.save(wait=True): return False
        s._rmauto(d); s.docs.pop(i); s.tabs.blockSignals(True); s.tabs.removeTab(i); s.tabs.blockSignals(False); s._tab(s.tabs.currentIndex()); return True
    def new(s):
        P_ = [P("pre", "Vorlage|Preset", "c", kind="choice", opts=[("c", "Eigene Maße|Custom"), ("a4", "A4 300 dpi"), ("a3", "A3 300 dpi"), ("1015", "10 × 15 cm 300 dpi"), ("fhd", "Full HD"), ("4k", "4K UHD"), ("sq", "2048 × 2048")]), P("w", "Breite|Width", 3000, 1, 100000, "int"), P("h", "Höhe|Height", 2000, 1, 100000, "int"), P("dpi", "DPI", 300, 30, 2400, "int"), P("bits", "Farbtiefe|Bit depth", 8, kind="choice", opts=[(8, "8 Bit"), (16, "16 Bit"), (32, "32 Bit (HDR)")]), P("tr", "Transparenter Hintergrund|Transparent background", False, kind="bool")]; v = s.DG.ask(s, "Neues Dokument|New document", P_)
        if not v: return
        w, h = {"a4": (2480, 3508), "a3": (3508, 4961), "1015": (1772, 1181), "fhd": (1920, 1080), "4k": (3840, 2160), "sq": (2048, 2048)}.get(v["pre"], (v["w"], v["h"])); d = Document(w, h, v["bits"], dpi=v["dpi"]); l = d.empty("Hintergrund|Background"); l.px.set(np.full_like(l.px.a, MX[l.px.a.dtype]) if not v["tr"] else l.px.a); d.add(l); s.add_doc(d)
    def open(s, *_): fs, _ = QFileDialog.getOpenFileNames(s, T("Öffnen|Open"), s.lastdir, s.DG.flt_open()); s.load(fs)
    def load(s, fs):
        fs = [f for f in fs if f]
        for f in fs:
            s.lastdir = os.path.dirname(f); s.st.setValue("dir", s.lastdir); r = [x for x in (s.st.value("recent") or []) if x != f] if isinstance(s.st.value("recent"), list) else []; s.st.setValue("recent", ([f] + r)[:15])
            if rio.ext(f) in raw.EXT: s.guard(s.develop, f)
            else: s.job(T("Öffne |Opening ") + os.path.basename(f), lambda p, f=f: rio.load(f), lambda d: (s.add_doc(d), s.hint(d.meta.get("PSD", ""))))
    def develop(s, f, values=None, layer=None):
        D = s.DG.Develop(s, f, values)
        if layer: D.out.setCurrentIndex(D.out.findData(s.doc.bits)); D.out.setEnabled(False)
        if not D.exec(): return
        v, b, dn = copy.deepcopy(D.v), D.out.currentData(), D.dn.isChecked()
        def done(d):
            if layer is None: s.add_doc(d); return
            with s.doc.edit("RAW neu entwickeln|Redevelop RAW"): l = s.doc.find(layer); l.px = Buf(d.layers[0].px.a); l.aux = d.layers[0].aux; l.touch()
            s.after_edit()
        s.job(T("RAW wird entwickelt …|Developing RAW …"), lambda p: s.DG.develop_doc(f, v, b, dn, p), done)
    def redevelop(s):
        l = s.lay(); f = l.aux.get("raw") if l else None
        if not f or not os.path.exists(f): raise ValueError(T("Die RAW-Datei wurde nicht gefunden: |RAW file not found: ") + str(f))
        s.develop(f, {**raw.defaults(), **l.aux.get("rawv", {})}, l.id)
    def recent(s): s.rm.clear(); r = s.st.value("recent"); [s.rm.addAction(f, lambda f=f: s.load([f])) for f in (r if isinstance(r, list) else [r] if r else []) if os.path.exists(f)]
    def drop(s, fs):
        fs = [f for f in fs if rio.ext(f) in rio.OPENABLE]
        if s.doc is not None and fs and QApplication.keyboardModifiers() & Qt.ShiftModifier: s.place(fs)
        else: s.load(fs)
    def dragEnterEvent(s, e): (e.acceptProposedAction() if e.mimeData().hasUrls() else None)
    def dropEvent(s, e): s.drop([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])
    def place(s, fs, into=None):
        d = into or s.doc
        def work(p):
            r = []
            for i, f in enumerate(fs): q = rio.load(f); a = q.flat(); r.append((os.path.basename(f), srgb2lin4(a) if d.linear and not q.linear else lin2srgb4(a) if q.linear and not d.linear else a)); p((i + 1) / len(fs))
            return r
        def done(r):
            with d.edit("Bilder einfügen|Place images"):
                for n, a in r: d.add(d.pixel_layer(fromf(a, d.dt), n))
            s.after_edit()
        s.job(T("Bilder laden …|Loading images …"), work, done)
    def as_layers(s):
        fs, _ = QFileDialog.getOpenFileNames(s, T("Als Ebenen laden|Load as layers"), s.lastdir, s.DG.flt_open())
        if not fs: return
        def work(p):
            d = rio.load(fs[0]); d.layers = [d.pixel_layer(fromf(d.flat(), d.dt), os.path.basename(fs[0]))]
            for i, f in enumerate(fs[1:]): q = rio.load(f); a = q.flat(); a = srgb2lin4(a) if d.linear and not q.linear else lin2srgb4(a) if q.linear and not d.linear else a; d.layers.append(d.pixel_layer(fromf(a, d.dt), os.path.basename(f))); p((i + 2) / len(fs))
            d.active = d.layers[-1].id; return d
        s.job(T("Bilder laden …|Loading images …"), work, s.add_doc)
    def save(s, as_=False, wait=False):
        d = s.doc; p = d.path
        if as_ or not p or rio.ext(p) not in ("rtn",):
            b = os.path.splitext(d.name)[0]; p, _ = QFileDialog.getSaveFileName(s, T("Speichern unter|Save as"), os.path.join(s.lastdir, b + ".rtn"), "Retouchinator (*.rtn);;Photoshop (*.psd);;TIFF (*.tif);;PNG (*.png);;JPEG (*.jpg)")
            if not p: return False
            if not rio.ext(p): p += ".rtn"
        def work(prog): rio.save(d, p)
        def done(_):
            if rio.ext(p) == "rtn": d.path = p; d.name = os.path.basename(p); s._rmauto(d)
            d.saved_at = len(d.undo); s.lastdir = os.path.dirname(p); s.title(); s.hint(T("Gespeichert: |Saved: ") + p)
        if wait:
            try: work(None); done(None); return True
            except Exception as e: s.error(e); return False
        s.job(T("Speichern …|Saving …"), work, done); return True
    def export(s, slices=False):
        d = s.doc; E = s.DG.Export(s, d, slices)
        if not E.exec(): return
        s.st.setValue("export", dict(E.v)); v = E.v; kw = E.kw(); f = v["fmt"]; b = os.path.splitext(d.name)[0]
        if v["area"] == "slices":
            if not d.slices: raise ValueError(T("Noch keine Exportbereiche angelegt (Werkzeug „Exportbereich“).|No slices yet (slice tool)."))
            o = QFileDialog.getExistingDirectory(s, T("Zielordner|Target folder"), s.lastdir)
            if o: s.job(T("Exportieren …|Exporting …"), lambda p: [(rio.save(d, os.path.join(o, f"{b}_{z['name']}.{f}"), region=(z["x"], z["y"], z["x"] + z["w"], z["y"] + z["h"]), **kw), p((i + 1) / len(d.slices))) for i, z in enumerate(d.slices)], lambda _: s.hint(T("Exportiert nach |Exported to ") + o))
            return
        r = None
        if v["area"] == "sel" and d.sel is not None: ys, xs = np.nonzero(d.sel > 10); r = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
        p, _ = QFileDialog.getSaveFileName(s, T("Exportieren|Export"), os.path.join(s.lastdir, f"{b}.{f}"), f"*.{f}")
        if p: p = p if rio.ext(p) else p + "." + f; s.job(T("Exportieren …|Exporting …"), lambda _: rio.save(d, p, region=r, **kw), lambda _: s.hint(T("Exportiert: |Exported: ") + p))
    def pdf(s): p, _ = QFileDialog.getSaveFileName(s, "PDF", os.path.join(s.lastdir, os.path.splitext(s.doc.name)[0] + ".pdf"), "PDF (*.pdf)"); (s.job("PDF …", lambda _: rio.save(s.doc, p, quality=95), lambda _: s.hint(T("PDF gespeichert – von dort drucken.|PDF saved – print from there."))) if p else None)
    def autosave(s):
        for d in s.docs:
            if d.modified and not s.jobs and not s._live and getattr(d, "auto_at", None) != len(d.undo):
                f = os.path.join(s.autodir, f"{os.getpid()}_{id(d)}.rtn"); path, sa, n = d.path, d.saved_at, len(d.undo)
                def work(prog, d=d, f=f, n=n): save_native(frozen(d), f); d.auto = f; d.auto_at = n
                j = s.DG.Job(work); s.jobs.append(j); j.finished.connect(lambda j=j: s.jobs.remove(j)); j.start()
    def _rmauto(s, d):
        f = getattr(d, "auto", None)
        if f and os.path.exists(f): os.remove(f)
    def recover(s):
        """nach einem Absturz gesicherte Dokumente anbieten"""
        fs = [f for f in glob.glob(os.path.join(s.autodir, "*.rtn")) if not alive(os.path.basename(f).split("_")[0])]
        if not fs: return
        if QMessageBox.question(s, APP, T(f"{len(fs)} nicht gespeicherte(s) Dokument(e) aus der letzten Sitzung gefunden. Wiederherstellen?|{len(fs)} unsaved document(s) from the last session found. Restore?")) == QMessageBox.Yes:
            for f in fs:
                try: d = load_native(f); d.path = None; d.saved_at = -1; d.name = T("Wiederhergestellt|Recovered") + ".rtn"; s.add_doc(d)
                except Exception as e: s.error(e)
        else: [os.remove(f) for f in fs]
    # ------------------------------------------------ Zwischenablage
    def copy(s, merged=False):
        d = s.doc; l = s.lay()
        if not merged and l is None: return
        a = d.flat() if merged else d.render(layers=[l]) if l.kind not in ("adj", "flt") else d.flat(); a = lin2srgb4(a) if d.linear else a
        if d.sel is not None: a = a.copy(); a[..., 3] *= tof(d.sel); ys, xs = np.nonzero(d.sel > 2); x0, y0, x1, y1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1; a = a[y0:y1, x0:x1]; s.cpos = (int(x0), int(y0))
        else: s.cpos = (0, 0)
        u = np.ascontiguousarray(fromf(a, np.uint8)); im = QImage(u.data, u.shape[1], u.shape[0], u.shape[1] * 4, QImage.Format_RGBA8888).copy(); QApplication.clipboard().setImage(im); s.cbuf = (im.cacheKey(), fromf(a, np.uint16)); s.hint(T("Kopiert|Copied"))
    def _clip(s):
        im = QApplication.clipboard().image()
        if im.isNull(): raise ValueError(T("Kein Bild in der Zwischenablage.|No image on the clipboard."))
        if hasattr(s, "cbuf") and s.cbuf[1].shape[:2] == (im.height(), im.width()) and QApplication.clipboard().ownsClipboard(): return tof(s.cbuf[1]), s.cpos
        im = im.convertToFormat(QImage.Format_RGBA8888); return tof(np.frombuffer(im.constBits(), np.uint8).reshape(im.height(), im.bytesPerLine() // 4, 4)[:, :im.width()].copy()), (0, 0)
    def paste(s):
        if s.doc is None: return s.from_clip()
        a, p = s._clip(); d = s.doc; a = srgb2lin4(a) if d.linear else a
        with d.edit("Einfügen|Paste"): d.add(d.pixel_layer(fromf(a, d.dt), "Eingefügt|Pasted", *p))
        s.after_edit()
    def from_clip(s): a, _ = s._clip(); s.add_doc(rio.from_array(fromf(a, np.uint8), T("Zwischenablage|Clipboard")))
    def clear(s): (s.cmd("clear") if s.doc.sel is not None and s.lay() and s.lay().kind == "pixel" else s.cmd("delete", ids=s.layers.ids()))
    # ------------------------------------------------ Werkzeuge
    def set_tool(s, i):
        if s.tool: s.guard(s.tool.off)
        s.tool = s.canvas.tool = s.tools[i]; s.tool.act.setChecked(True); s.hint(T(s.tool.label)); s.tool.on(); s.tool_opts(); s.canvas.update()
    def tool_opts(s):
        from .tools import BrushTool; from .widgets import qcol; o = s.ob; o.clear(); t = s.tool; l = QLabel("  " + T(t.label).split(" (")[0] + "  "); l.setStyleSheet("font-weight:600"); o.addWidget(l); s.bw = {}
        if isinstance(t, BrushTool):
            for k, n, lo, hi, m in (("size", "Größe|Size", 1, 2000, 1), ("hard", "Härte %|Hardness %", 0, 100, 100), ("opacity", "Deckkraft %|Opacity %", 1, 100, 100), ("flow", "Fluss %|Flow %", 1, 100, 100)): q = QSpinBox(); q.setRange(lo, hi); q.setValue(int(getattr(s.brush, k) * m)); q.setKeyboardTracking(False); q.setAccessibleName(T(n)); q.valueChanged.connect(lambda v, k=k, m=m: (setattr(s.brush, k, v / m if m > 1 else float(v)), s.brushes.load(), s.canvas.update())); o.addWidget(QLabel(" " + T(n) + " ")); o.addWidget(q); s.bw[k] = (q, m)
            if t.op in ("paint", "clone"): c = QComboBox(); from ..core.blend import MODES; [c.addItem(T(v[0]), k) for k, v in MODES.items() if k != "pass"]; c.setCurrentIndex(c.findData(s.brush.mode)); c.activated.connect(lambda _, c=c: setattr(s.brush, "mode", c.currentData())); o.addWidget(QLabel(" ")); o.addWidget(c)
        for p in t.opts:
            v = t.v[p.id]; f = lambda x, p=p: (t.v.__setitem__(p.id, x), t.changed())
            if p.kind == "bool": w = QCheckBox(T(p.label)); w.setChecked(v); w.toggled.connect(f)
            elif p.kind == "choice": w = QComboBox(); [w.addItem(T(n), k) for k, n in p.opts]; w.setCurrentIndex(max(0, w.findData(v))); w.activated.connect(lambda _, w=w, f=f: f(w.currentData())); o.addWidget(QLabel(" " + T(p.label) + " "))
            else: w = QSpinBox() if p.kind == "int" else QDoubleSpinBox(); w.setRange(p.lo, p.hi); w.setValue(v); (w.setSingleStep(.1 if p.hi - p.lo < 60 else 1) if p.kind != "int" else None); w.valueChanged.connect(f); o.addWidget(QLabel(" " + T(p.label) + " "))
            w.setAccessibleName(T(p.label)); o.addWidget(w)
        if t.id == "crop": b = QPushButton(T("Übernehmen|Apply")); b.clicked.connect(lambda: s.guard(t.apply)); o.addWidget(QLabel(" ")); o.addWidget(b)
        if t.id.startswith("lq_"): b = QPushButton(T("Fertig|Done")); b.clicked.connect(lambda: (s.pa_Fot.setChecked(True), s.persona("Foto"))); o.addWidget(QLabel(" ")); o.addWidget(b)
    def sync_brushbar(s):
        for k, (q, m) in s.bw.items(): q.blockSignals(True); q.setValue(int(round(getattr(s.brush, k) * m))); q.blockSignals(False)
    def brush_size_step(s, d):
        if not d: return False
        s.brush.size = min(max(s.brush.size * (1.12 if d > 0 else 1 / 1.12) + (.5 if d > 0 else -.5), 1), 2000); s.sync_brushbar(); s.brushes.load(); s.canvas.update(); return True
    def eraser(s, v): s.eras = v
    def mask_target(s, l): return next((m for m in l.masks if m.id == s.mask_edit and m.type == "pixel"), None) if s.mask_edit and l else None
    def focus_text(s): s.docks["props"].raise_(); QTimer.singleShot(50, lambda: (s.props.txt.setFocus(), s.props.txt.selectAll()) if s.props.txt else None)
    def toggle_ui(s): v = not s.docks["layers"].isVisible() and not s.docks["props"].isVisible(); [d.setVisible(v) for d in s.docks.values()]
    def persona(s, k):
        s.commit(); lq = k == "Verflüssigen"; s.tgw["Foto"].setVisible(not lq); s.tgw["Verflüssigen"].setVisible(lq); d = s.doc
        def back(): s.pa_Fot.setChecked(True)
        if lq: (s.set_tool("lq_push") if d is not None else (back(), s.persona("Foto")))
        elif s.tool.id.startswith("lq_"): s.set_tool("move")
        if k == "Astro": s.docks["astro"].show(); s.docks["astro"].raise_()
        elif k == "Foto": s.docks["props"].raise_()
        elif d is None: s.hint(T("Bitte zuerst ein Bild öffnen.|Please open an image first.")); back()
        elif k == "Entwickeln":
            l = s.lay(); (s.guard(s.redevelop) if l is not None and "raw" in l.aux else s.dev_layers()); back()
        elif k == "ToneMapping": s.cmd("add_flt", op="tonemap"); s.docks["props"].raise_(); back()
        elif k == "Export": s.guard(s.export); back()
    def dev_layers(s):
        """Entwickeln-Regler fuer gewoehnliche Bilder: als veraenderbare Ebenengruppe"""
        d = s.doc
        with d.edit("Entwickeln|Develop"):
            g = Layer("group", T("Entwickeln|Develop"), blend="pass"); g.children = [Layer(k, T((ADJ if k == "adj" else FLT)[o].label), op=o, params=(ADJ if k == "adj" else FLT)[o].defaults()) for k, o in (("adj", "exposure"), ("adj", "wb"), ("adj", "shadhigh"), ("adj", "brightcon"), ("flt", "clarity"), ("adj", "vibrance"), ("flt", "denoise"), ("flt", "usm"))]
            for c in g.children: ([c.params.update({q: 0. for q in ("amt", "l", "c") if q in c.params})] if c.kind == "flt" else None)
            d.layers.append(g); d.active = g.children[0].id
        s.after_edit(); s.docks["props"].raise_(); s.hint(T("Die Entwicklungsschritte liegen als Gruppe in den Ebenen – einfach anklicken und einstellen.|The develop steps are a group in the layers panel – click and adjust."))
    # ------------------------------------------------ Befehle mit Rueckfrage
    def add_live(s, k):
        if s.doc is None: return
        if k in ("depthblur", "relight"): s.aicmd("add_flt", op=k); s.set_tool("move") if k == "relight" else None
        else:
            s.cmd("add_flt", op=k); s.docks["props"].raise_()
            if k in ("mesh", "persp") or "cx" in (s.lay().params if s.lay() else {}): s.set_tool("move")
    def add_mask(s, k): (s.aicmd("mask", type=k) if k == "depth" else s.cmd("mask", type=k)); s.docks["props"].raise_()
    def add_fx(s, k):
        l = s.lay()
        if l is None or l.kind in ("adj", "flt"): return s.hint(T("Effekte gehen auf Pixel-, Text-, Form- und Gruppenebenen.|Effects work on pixel, text, shape and group layers."))
        s.cmd("set", fx=copy.deepcopy(l.fx) + [dict(t=k, on=True, p={p.id: copy.deepcopy(p.default) for p in FXD[k][1]})]); s.docks["props"].raise_()
    def filter_(s, k):
        """Filter mit Live-Vorschau fest anwenden"""
        if cmds.act(s.doc).kind != "pixel" or s.lay().locked: s.add_live(k); s.hint(T("Es ist keine Pixelebene markiert – der Filter liegt jetzt als Live-Filterebene darüber.|No pixel layer selected – the filter was added as a live filter layer.")); return
        l = cmds.pix(s.doc); d = s.doc; o = FLT[k]; q = Layer("flt", T(o.label), op=k, params=o.defaults(), clip=True)
        if k == "depthblur": s.add_live(k); return
        if not o.params: s.cmd("apply", op=k); return
        p = d.parent(l); i = next(n for n, z in enumerate(p) if z is l)
        with d.lock: p.insert(i + 1, q)
        s.canvas.refresh(); D = s.DG.Ask(s, o.label, o.params, "", "Anwenden|Apply"); c = QCheckBox(T("Vorschau|Preview")); c.setChecked(True); D.L.insertWidget(1, c); b = QPushButton(T("Als Live-Filter behalten|Keep as live filter")); D.L.insertWidget(2, b); b.clicked.connect(lambda: D.done(2))
        def ch(v): q.params.update(copy.deepcopy(v)); q.touch(); d.hot = q.id; s.canvas.deb.start(10)
        D.p.changed.connect(ch); c.toggled.connect(lambda v: (setattr(q, "visible", v), q.touch(), s.canvas.refresh())); r = D.exec()
        with d.lock: p[:] = [z for z in p if z is not q]
        if r == 2: s.cmd("add_flt", op=k, params=D.v)
        elif r: s.job(T(o.label) + " …", lambda pr: cmds.run(d, "apply", op=k, params=copy.deepcopy(D.v)), lambda _: s.after_edit())
        else: s.after_edit(False)
    def selr(s, w, n, dv=10., hi=500):
        if s.doc.sel is None: raise ValueError(T("Es gibt keine Auswahl.|There is no selection."))
        v = s.DG.ask(s, "Auswahl ändern|Modify selection", [P("r", n, float(dv), -hi if w == "grow" else 0, hi)]); (s.cmd("sel", what=w, r=v["r"]) if v else None)
    def colrange(s): v = s.DG.ask(s, "Farbbereich|Colour range", [P("tol", "Toleranz|Tolerance", .2, .01, 1)]); (s.cmd("sel", what="colour", col=s.colour.col(), tol=v["tol"]) if v else None)
    def quick(s, v): s.canvas.quick = v; s.canvas.antk = None; s.canvas.update()
    def resize_(s):
        d = s.doc; k = d.w / d.h; D = s.DG.Ask(s, "Bildgröße|Resize", [P("w", "Breite|Width", d.w, 1, 100000, "int"), P("h", "Höhe|Height", d.h, 1, 100000, "int"), P("lk", "Seitenverhältnis beibehalten|Keep aspect ratio", True, kind="bool"), P("dpi", "DPI", int(d.dpi), 30, 2400, "int")])
        def ch(v):
            if D.v["lk"]: o = "h" if "w" in v else "w" if "h" in v else None; (D.v.__setitem__(o, max(1, round(D.v["w"] / k if o == "h" else D.v["h"] * k))), D.p.w[o][1](D.v[o])) if o else None
        D.p.changed.connect(ch); (s.cmd("resize", w=D.v["w"], h=D.v["h"], dpi=float(D.v["dpi"])) if D.exec() else None)
    def canvas_(s): v = s.DG.ask(s, "Leinwandgröße|Canvas size", [P("w", "Breite|Width", s.doc.w, 1, 100000, "int"), P("h", "Höhe|Height", s.doc.h, 1, 100000, "int"), P("ax", "Anker waagrecht|Horizontal anchor", .5), P("ay", "Anker senkrecht|Vertical anchor", .5)]); (s.cmd("canvas", **v) if v else None)
    def cropsel(s):
        if s.doc.sel is None: raise ValueError(T("Es gibt keine Auswahl.|There is no selection."))
        ys, xs = np.nonzero(s.doc.sel > 10); s.cmd("crop", x=int(xs.min()), y=int(ys.min()), w=int(np.ptp(xs)) + 1, h=int(np.ptp(ys)) + 1)
    def linkl(s):
        ids = s.layers.ids() or []; d = s.doc; ls = [l for l in d.walk() if l.id in ids]; n = 0 if ls and all(l.link for l in ls) else int(time.time())
        with d.edit("Verknüpfen|Link"): [setattr(l, "link", n) for l in ls]
        s.after_edit(); s.hint(T("Verknüpft|Linked") if n else T("Verknüpfung gelöst|Unlinked"))
    def boolean(s, k):
        ids = s.layers.ids() or []; ls = [l for l in s.doc.walk() if l.id in ids and l.kind in ("shape", "text")]
        if len(ls) != 2: raise ValueError(T("Bitte genau zwei Formen in den Ebenen markieren.|Select exactly two shapes in the layers panel."))
        e = vector.boolean(ls[0], ls[1], k)
        with s.doc.edit("Formen verknüpfen|Boolean"): n = Layer("shape", T("Form|Shape"), vec=dict(shape="elements", w=1, h=1, el=e, **{q: ls[0].vec.get(q) for q in ("fill", "stroke", "sw")})); s.doc.active = ls[1].id; s.doc.add(n); [s.doc.remove(l) for l in ls]; s.doc.active = n.id
        s.after_edit()
    def freqsep(s): v = s.DG.ask(s, "Frequenztrennung|Frequency separation", [P("r", "Radius", 10., .5, 100), P("tol", "Kanten erhalten|Preserve edges", 0.)]); (s.cmd("freqsep", **v) if v else None)
    def denoise(s): v = s.DG.ask(s, "KI-Entrauschen|AI denoise", [P("strength", "Stärke (1 = gemessenes Rauschen)|Strength (1 = measured noise)", 1., .1, 2.5), P("colour", "Farbrauschen|Colour noise", 1.), P("keep", "Körnung erhalten|Keep grain", .0), P("new", "Auf neue Ebene|On new layer", True, kind="bool")], "Rechnet auf deinem PC – es wird nichts hochgeladen.|Runs on your PC – nothing is uploaded."); (s.aicmd("ai_denoise", **v) if v else None)
    def expand(s): v = s.DG.ask(s, "KI: Bild erweitern|AI: expand image", [P(k, n, 0, 0, 4000, "int") for k, n in (("l", "Links|Left"), ("t", "Oben|Top"), ("r", "Rechts|Right"), ("b", "Unten|Bottom"))], "Am besten bei Himmel, Wiese, Wasser und Wänden und bis etwa ein Viertel der Bildbreite.|Works best with sky, grass, water and walls, up to about a quarter of the image width."); (s.aicmd("ai_expand", **v) if v and any(v.values()) else None)
    def sr(s): v = s.DG.ask(s, "KI: Superauflösung|AI: super resolution", [P("factor", "Faktor|Factor", 2, kind="choice", opts=[(2, "2×"), (3, "3×"), (4, "4×")]), P("strength", "KI-Anteil|AI strength", .85)]); (s.aicmd("ai_upscale", **v) if v else None)
    # ------------------------------------------------ Makros
    def macro(s, st, name): s.commit(); d = s.doc; s.job(name, lambda p: cmds.macro_run(d, st, name, p), lambda _: s.after_edit())
    def astro(s, name):
        s.commit(); d = s.doc; st = astrom.by_name(name); s.job(T(name), lambda p: astrom.run_macro(d, st, name, p), lambda _: (s.after_edit(), s.hint(d.note or T("Alle Schritte liegen als veränderbare Ebenen oben im Stapel.|All steps are editable layers at the top of the stack."))))
    def record(s, v):
        if s.doc is None: s.mlib.rec.blockSignals(True); s.mlib.rec.setChecked(False); s.mlib.rec.blockSignals(False); return
        s.commit()
        if v: s.doc.rec = []; s.hint(T("Aufnahme läuft …|Recording …")); return
        r, s.doc.rec = s.doc.rec, None
        if not r: return s.hint(T("Nichts aufgenommen.|Nothing recorded."))
        n, ok = QInputDialog.getText(s, T("Makro sichern|Save macro"), T("Name:"))
        if ok and n: cmds.macro_save(r, os.path.join(s.macrodir, "".join(c if c.isalnum() or c in " -_" else "_" for c in n) + ".rtmacro"), n); s.mlib.fill()
    # ------------------------------------------------ Zusammenfuegen
    def _files(s, *a, need=2, key="files", **k):
        D = s.DG.Files(s, *a, **k)
        if not D.exec(): return None
        if len(D.files(key)) < need: raise ValueError(T(f"Bitte mindestens {need} Bilder wählen.|Please choose at least {need} images."))
        return D
    def hdr(s):
        D = s._files("HDR zusammenfügen|HDR merge", [P("align", "Ausrichten|Align", True, kind="bool"), P("ghost", "Geisterbilder entfernen|Remove ghosts", .5), P("tm", "HDR-Dynamik als Ebene hinzufügen|Add tone mapping layer", True, kind="bool")], note="Belichtungsreihe aus RAW, TIFF oder JPEG. Ergebnis: 32-Bit-Dokument.|Bracketed RAW, TIFF or JPEG. Result: 32-bit document.")
        def fin(a):
            d = rio.from_array(a, "HDR", linear=True); s.add_doc(d); (s.cmd("add_flt", op="tonemap") if D.v["tm"] else None)
        if D: s.job("HDR …", lambda p: merge.hdr(D.files(), D.v["align"], D.v["ghost"], p), fin)
    def pano(s):
        D = s._files("Panorama", [P("mode", "Art|Type", "pano", kind="choice", opts=[("pano", "Panorama (gedreht)|Panorama (rotated)"), ("scan", "Scans / verschobene Kamera|Scans / shifted camera")]), P("crop", "Ränder abschneiden|Crop borders", True, kind="bool")])
        if D: s.job("Panorama …", lambda p: merge.panorama(D.files(), D.v["mode"], D.v["crop"], p), lambda a: s.add_doc(rio.from_array(fromf(a, np.uint8), "Panorama")))
    def focus(s):
        D = s._files("Fokuskombination|Focus merge", [P("align", "Ausrichten|Align", True, kind="bool")])
        if D: s.job(T("Fokuskombination …|Focus merge …"), lambda p: merge.focus(D.files(), D.v["align"], p), lambda a: s.add_doc(rio.from_array(fromf(a, np.uint16), T("Fokus|Focus"))))
    def stack(s):
        D = s._files("Bildstapel|Image stack", [P("op", "Verfahren|Operator", "median", kind="choice", opts=merge.OPS), P("align", "Ausrichten|Align", True, kind="bool")])
        if D: s.job(T("Bildstapel …|Stacking …"), lambda p: merge.stack(D.files(), D.v["op"], D.v["align"], p), lambda a: s.add_doc(rio.from_array(fromf(a, np.uint16), T("Stapel|Stack"))))
    def astack(s):
        D = s._files("Astro-Stapeln|Astro stacking", [P("op", "Verfahren|Method", "sigma", kind="choice", opts=merge.OPS[:3]), P("k", "Kappa (Sigma)", 2.5, 1, 5), P("st", "Danach automatisch strecken|Then auto stretch", True, kind="bool")], (("files", "Aufnahmen|Lights"), ("darks", "Dunkelbilder|Darks"), ("flats", "Weißbilder|Flats"), ("bias", "Nullbilder|Bias")), "RAW, FITS oder TIFF. Ausrichtung über Sternmuster, Ergebnis linear in 32 Bit.|RAW, FITS or TIFF. Star pattern alignment, linear 32-bit result.")
        def fin(r):
            s.add_doc(rio.from_array(r[0], "Astro", linear=True)); (s.astro("Automatisch: neutraler Hintergrund|Automatic: neutral") if D.v["st"] else None); QMessageBox.information(s, T("Astro-Stapeln|Astro stacking"), "\n".join(r[1][:40]))
        if D: s.job(T("Astro-Stapeln …|Astro stacking …"), lambda p: merge.astro(D.files(), D.files("darks"), D.files("flats"), D.files("bias"), D.v["op"], D.v["k"], p), fin)
    def batch(s):
        ms = [("", T("– kein Makro –|– no macro –"))]; reg = {"": None}
        for c, l in s.PN.MACROS:
            for n, st in l: ms.append((n, T(n))); reg[n] = st
        for c, l in astrom.CATS:
            for n, _ in l: ms.append((n, "Astro: " + T(n))); reg[n] = [["astro", dict(name=n)]]
        for f in glob.glob(os.path.join(s.macrodir, "*.rtmacro")):
            try: n, st = cmds.macro_load(f); ms.append((f, "★ " + n)); reg[f] = st
            except Exception: pass
        D = s._files("Stapelverarbeitung|Batch job", [P("m", "Makro|Macro", "", kind="choice", opts=ms), P("fmt", "Format", "jpg", kind="choice", opts=[(k, k.upper()) for k in ("jpg", "png", "tif", "webp", "avif", "psd", "rtn")]), P("q", "Qualität|Quality", 92, 1, 100, "int"), P("mx", "Längste Seite max. (0 = Original)|Longest side max. (0 = original)", 0, 0, 20000, "int")], need=1)
        if not D: return
        o = QFileDialog.getExistingDirectory(s, T("Zielordner|Target folder"), s.lastdir)
        if o: kw = {} if D.v["fmt"] in ("rtn", "psd") else dict(quality=D.v["q"]); s.job(T("Stapelverarbeitung …|Batch …"), lambda p: cmds.batch(D.files(), o, D.v["fmt"], reg[D.v["m"]], p, w=D.v["mx"] or None, h=D.v["mx"] or None, **kw), lambda e: QMessageBox.information(s, APP, T(f"Fertig. Gespeichert in:\n{o}|Done. Saved in:\n{o}") + (T("\n\nFehler:\n|\n\nErrors:\n") + "\n".join(e) if e else "")))
    # ------------------------------------------------ Sonstiges
    def prefs(s):
        v = s.DG.ask(s, "Einstellungen|Preferences", [P("lang", "Sprache (nach Neustart)|Language (after restart)", base.LANG, kind="choice", opts=[("de", "Deutsch"), ("en", "English")]), P("ai", "KI rechnet auf|AI runs on", "auto", kind="choice", opts=[("auto", "Automatisch (Grafikkarte, sonst Prozessor)|Automatic (GPU, else CPU)"), ("cpu", "Nur Prozessor|CPU only")])], "Die KI rechnet immer nur auf diesem PC. Das Programm baut von sich aus keine Internetverbindung auf.|The AI always runs on this PC only. The program never connects to the internet by itself.", values=dict(ai=ai.engine.want, lang=s.st.value("lang", base.LANG)))
        if v: s.st.setValue("lang", v["lang"]); s.st.setValue("ai", v["ai"]); ai.engine.want = v["ai"]; ai.engine.checked = None; ai.engine.bad = {"colorize"}
    def ai_info(s):
        def fin(r):
            g = r["gpu"] is not None and r["same"] is not False; sec = lambda v: f"{v:.2f} s".replace(".", "," if base.LANG == "de" else ".") if v else "–"; k = r["cpu"] / max(r["gpu"], 1e-3) if g and r["cpu"] else 0
            z = [T("Prüfung abgeschlossen.|Check finished."), "", ("✓ " if g else "✗ ") + (T("Grafikkarte: funktioniert|GPU: works") + (" (DirectX 12)" if WIN else " (Vulkan)") if g else T("Grafikkarte: nicht nutzbar, der Prozessor übernimmt|GPU: not usable, the CPU takes over"))]
            if g: z += [T("Ergebnis stimmt mit dem Prozessor überein.|Result matches the CPU."), "", T("Zeit je Bildkachel:|Time per image tile:"), f"   {T('Grafikkarte|GPU')}: {sec(r['gpu'])}", f"   {T('Prozessor|CPU')}: {sec(r['cpu'])}", (T("Die Grafikkarte ist |The GPU is ") + f"{k:.1f}".replace(".", "," if base.LANG == "de" else ".") + T("-mal so schnell.| times as fast.")) if k > 1.1 else T("Die Grafikkarte bringt hier keinen Vorteil. Unter „Einstellungen“ lässt sich auf „Nur Prozessor“ stellen.|The GPU gives no advantage here. You can choose 'CPU only' in the preferences.")]
            z += ["", T("Verwendet wird: |In use: ") + (T("Prozessor (so eingestellt)|CPU (your setting)") if ai.engine.want == "cpu" else T("Grafikkarte|GPU") if g else T("Prozessor|CPU")), ""] + [f"{'✓' if os.path.exists(os.path.join(ai.MODELS, k + '.onnx')) else '✗'} {T(a)} – {T(b)}" for k, (a, b) in ai.INFO.items()] + ["", T("Kolorieren rechnet immer auf dem Prozessor. Alle Modelle liegen auf diesem PC, es wird nichts hochgeladen.|Colourising always runs on the CPU. All models are stored on this PC, nothing is uploaded.")]
            QMessageBox.information(s, T("KI-Status|AI status"), "\n".join(z))
        s.job(T("Grafikkarte wird geprüft …|Checking GPU …"), lambda p: ai.engine.bench(p), fin)
    def about(s): QMessageBox.about(s, f"{T('Über|About')} {APP}", f"<h2>{APP} {VERSION}</h2><p>{T('Projekt von Sascha Pape|A project by Sascha Pape')}<br>© 2026 {AUTHOR}</p><p>{T('Freie Software unter GPL 3. KI und Bilder bleiben auf deinem PC.|Free software under GPL 3. AI and images stay on your PC.')}</p><p style='color:#969ba5'>{T('Die Astro-Makros sind eigenständig programmiert und thematisch angeregt durch die JR Astrophotography Macros von James Ritson. Keine Verbindung zu Affinity, Canva oder Adobe.|The astro macros are original code, thematically inspired by the JR Astrophotography Macros by James Ritson. Not affiliated with Affinity, Canva or Adobe.')}</p>")
    def help(s): QMessageBox.information(s, T("Kurzanleitung|Quick guide"), T("""Leertaste + Ziehen: Ansicht verschieben · Mausrad: Zoom
Alt + Mausrad oder [ ]: Pinselgröße · X: Schwarz/Weiß
Alt + Klick beim Pinsel: Farbe aufnehmen, beim Stempel: Quelle setzen
Umschalt/Alt bei Auswahlwerkzeugen: hinzufügen/abziehen
Strg+K: Befehl suchen · Umschalt+V: Vorher/Nachher geteilt
Y: Vorher zeigen · Q: Maskierungsmodus · Tab: Paletten ausblenden
Doppelklick auf einen Reglernamen: Standardwert

Anpassungen und Live-Filter liegen als eigene Ebenen im Stapel. Das Original bleibt unverändert; alles lässt sich später im Bereich „Eigenschaften“ ändern.

Dateien auf das Fenster ziehen: öffnen · mit Umschalt: als Ebene einfügen|Space + drag: pan · wheel: zoom
Alt + wheel or [ ]: brush size · X: black/white
Alt + click with brush: pick colour, with clone: set source
Shift/Alt with selection tools: add/subtract
Ctrl+K: find command · Shift+V: before/after split
Y: show before · Q: quick mask · Tab: hide panels
Double click a slider name: default value

Adjustments and live filters are layers of their own. The original stays untouched; everything can be changed later under 'Properties'.

Drop files on the window: open · with Shift: place as layer"""))
    def closeEvent(s, e):
        s.commit()
        if s.jobs and any(j.isRunning() for j in s.jobs): e.ignore(); s.hint(T("Bitte warten, eine Aufgabe läuft noch.|Please wait, a task is still running.")); return
        while s.docs:
            if not s.close_doc(len(s.docs) - 1): e.ignore(); return
        s.st.setValue("geo", s.saveGeometry()); s.st.setValue("state", s.saveState()); s.st.sync(); s.canvas.shutdown(); ai.engine.stop(); e.accept()
EXIF = dict(Make="Hersteller", Model="Kamera", LensModel="Objektiv", LensMake="Objektivhersteller", ExposureTime="Belichtungszeit (s)", FNumber="Blende", ISOSpeedRatings="ISO", PhotographicSensitivity="ISO", FocalLength="Brennweite (mm)", FocalLengthIn35mmFilm="Brennweite Kleinbild (mm)", DateTime="Geändert am", DateTimeOriginal="Aufgenommen am", DateTimeDigitized="Digitalisiert am", Software="Software", Orientation="Ausrichtung", ExposureBiasValue="Belichtungskorrektur", ExposureProgram="Belichtungsprogramm", ExposureMode="Belichtungsmodus", MeteringMode="Messmethode", Flash="Blitz", WhiteBalance="Weißabgleich", ImageWidth="Bildbreite", ImageLength="Bildhöhe", ExifImageWidth="Bildbreite (Exif)", ExifImageHeight="Bildhöhe (Exif)", XResolution="Auflösung X", YResolution="Auflösung Y", ResolutionUnit="Auflösungseinheit", ColorSpace="Farbraum", Artist="Fotograf", Copyright="Urheberrecht", ImageDescription="Beschreibung", ShutterSpeedValue="Verschlusszeit (APEX)", ApertureValue="Blende (APEX)", MaxApertureValue="Größte Blende (APEX)", BrightnessValue="Helligkeit (APEX)", SubjectDistance="Motivabstand", LightSource="Lichtquelle", SceneCaptureType="Motivprogramm", DigitalZoomRatio="Digitalzoom", CustomRendered="Bildverarbeitung", Contrast="Kontrast", Saturation="Sättigung", Sharpness="Schärfe", GainControl="Verstärkung", SensitivityType="ISO-Art", SubsecTime="Sekundenbruchteil", SubsecTimeOriginal="Sekundenbruchteil (Aufnahme)", SubsecTimeDigitized="Sekundenbruchteil (digital)", BodySerialNumber="Seriennummer", LensSerialNumber="Objektiv-Seriennummer", Compression="Kompression", PhotometricInterpretation="Farbdeutung", BitsPerSample="Bit je Kanal", SamplesPerPixel="Kanäle", YCbCrPositioning="Farblage", ExifOffset="Exif-Position", CompressedBitsPerPixel="Bit je Pixel", RowsPerStrip="Zeilen je Streifen", PlanarConfiguration="Kanalanordnung")
def srgb2lin4(a): return np.dstack([srgb2lin(a[..., :3]), a[..., 3]])
def lin2srgb4(a): return np.dstack([lin2srgb(a[..., :3]), a[..., 3]])
def run(argv):
    QCoreApplication.setApplicationName("retouchinator"); QGuiApplication.setDesktopFileName("io.github.natorworks.Retouchinator"); app = QApplication(argv[:1]); theme.apply(app); cfg = os.path.join(QStandardPaths.writableLocation(QStandardPaths.GenericDataLocation), "Retouchinator"); q = QSettings(os.path.join(cfg, "settings.ini"), QSettings.IniFormat); base.set_lang(q.value("lang") or ("de" if QLocale.system().language() == QLocale.German else "en")); tr = QTranslator(app)
    if base.LANG == "de": QLocale.setDefault(QLocale(QLocale.German, QLocale.Germany)); (app.installTranslator(tr) if tr.load(os.path.join(color.DATA, "qtbase_de.qm")) else None)
    ic = os.path.join(color.DATA, "retouchinator.svg"); app.setWindowIcon(QIcon(ic)); w = Main()
    sys.excepthook = lambda t, v, b: (traceback.print_exception(t, v, b), w.error(v)); theme.on_screen(w); w.showMaximized(); [QTimer.singleShot(t, lambda: theme.on_screen(w)) for t in (0, 150)]; QTimer.singleShot(200, lambda: (w.recover(), w.load([os.path.abspath(a) for a in argv[1:] if not a.startswith("-")]))); return app.exec()
