"""Dialoge"""
import os, copy
from PySide6.QtWidgets import *
from PySide6.QtGui import *
from PySide6.QtCore import *
from ..core.base import *
from ..core.doc import *
from ..core import io as rio, raw, color, merge, ai, cmds
from . import theme
from .widgets import *
class Ask(QDialog):
    """Dialog aus einer Parameterliste -> .v"""
    def __init__(s, par, title, params, note="", ok=None, values=None):
        super().__init__(par); s.setWindowTitle(T(title)); s.setMinimumWidth(340); s.v = {**{p.id: copy.deepcopy(p.default) for p in params}, **(values or {})}; L = QVBoxLayout(s); s.p = ParamPanel(params, s.v); L.addWidget(s.p)
        if note: n = QLabel(T(note)); n.setWordWrap(True); n.setStyleSheet(f"color:{theme.DIM}"); L.addWidget(n)
        s.L = L; b = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); b.button(QDialogButtonBox.Ok).setText(T(ok or "OK")); b.button(QDialogButtonBox.Cancel).setText(T("Abbrechen|Cancel")); b.accepted.connect(s.accept); b.rejected.connect(s.reject); L.addWidget(b)
def ask(par, title, params, note="", ok=None, values=None): d = Ask(par, title, params, note, ok, values); return d.v if d.exec() else None
class Files(QDialog):
    """Dateiliste + Regler (HDR, Panorama, Fokus, Stapel, Stapelverarbeitung)"""
    def __init__(s, par, title, params=(), lists=(("files", "Bilder|Images"),), note="", ok="Start"):
        super().__init__(par); s.setWindowTitle(T(title)); s.resize(620, 520); L = QVBoxLayout(s); s.ls = {}; s.v = {p.id: copy.deepcopy(p.default) for p in params}; t = QTabWidget(); L.addWidget(t, 1); s.setAcceptDrops(True); s.t = t
        for k, n in lists:
            w = QWidget(); g = QVBoxLayout(w); l = QListWidget(); l.setSelectionMode(QAbstractItemView.ExtendedSelection); g.addWidget(l); h = QHBoxLayout(); a = QPushButton(T("Hinzufügen …|Add …")); a.clicked.connect(lambda _, l=l: s.add(l)); h.addWidget(a); a = QPushButton(T("Entfernen|Remove")); a.clicked.connect(lambda _, l=l: [l.takeItem(l.row(i)) for i in l.selectedItems()]); h.addWidget(a); h.addStretch(); g.addLayout(h); s.ls[k] = l; t.addTab(w, T(n))
        if len(lists) == 1: t.tabBar().hide()
        if params: s.p = ParamPanel(list(params), s.v); L.addWidget(s.p)
        if note: n = QLabel(T(note)); n.setWordWrap(True); n.setStyleSheet(f"color:{theme.DIM}"); L.addWidget(n)
        b = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); b.button(QDialogButtonBox.Ok).setText(T(ok)); b.button(QDialogButtonBox.Cancel).setText(T("Abbrechen|Cancel")); b.accepted.connect(s.accept); b.rejected.connect(s.reject); L.addWidget(b)
    def add(s, l): fs, _ = QFileDialog.getOpenFileNames(s, T("Bilder wählen|Choose images"), s.parent().lastdir if hasattr(s.parent(), "lastdir") else "", flt_open()); l.addItems(fs)
    def files(s, k="files"): return [s.ls[k].item(i).text() for i in range(s.ls[k].count())]
    def dragEnterEvent(s, e): (e.acceptProposedAction() if e.mimeData().hasUrls() else None)
    def dropEvent(s, e): list(s.ls.values())[s.t.currentIndex()].addItems([u.toLocalFile() for u in e.mimeData().urls() if rio.ext(u.toLocalFile()) in rio.OPENABLE])
def flt_open(): e = lambda x: " ".join(f"*.{q} *.{q.upper()}" for q in x); return f"{T('Alle Bilder|All images')} ({e(rio.OPENABLE)});;RAW ({e(raw.EXT)});;Retouchinator (*.rtn);;Photoshop (*.psd *.psb);;{T('Alle Dateien|All files')} (*)"
class Finder(QDialog):
    """Befehlssuche: tippen, Pfeiltasten, Eingabe"""
    def __init__(s, m):
        super().__init__(m); s.m = m; s.setWindowTitle(T("Befehl suchen|Find command")); s.resize(520, 420); L = QVBoxLayout(s); s.e = QLineEdit(); s.e.setPlaceholderText(T("z. B. Schärfen, Sterne, Export …|e.g. sharpen, stars, export …")); L.addWidget(s.e); s.l = QListWidget(); L.addWidget(s.l); s.all = []
        def walk(menu, path):
            for a in menu.actions():
                if a.menu() is not None: walk(a.menu(), path + [a.text().replace("&", "")])
                elif not a.isSeparator() and a.text(): s.all.append((a.text().replace("&", ""), " › ".join(path), a))
        for a in m.menuBar().actions():
            if a.menu() is not None: walk(a.menu(), [a.text().replace("&", "")])
        s.all += [(T(t.label).split(" (")[0], T("Werkzeug|Tool"), t.act) for t in m.tools.values()]; s.e.textChanged.connect(s.fill); s.e.returnPressed.connect(s.go); s.l.itemActivated.connect(lambda _: s.go()); s.e.installEventFilter(s); s.fill("")
    @staticmethod
    def norm(t): t = t.lower(); [t := t.replace(a, b) for a, b in (("ä", "a"), ("ö", "o"), ("ü", "u"), ("ß", "ss"), ("ae", "a"), ("oe", "o"), ("ue", "u"))]; return t
    def fill(s, t):
        s.l.clear(); w = s.norm(t).split(); r = []
        for n, p, a in s.all:
            z, y = s.norm(n), s.norm(n + " " + p)
            if all(q in y for q in w): r.append((0 if w and z.startswith(w[0]) else 1 if all(q in z for q in w) else 2, len(r), n, p, a))
        for _, _, n, p, a in sorted(r, key=lambda q: q[:2])[:200]: k = a.shortcut().toString(QKeySequence.NativeText); i = QListWidgetItem(f"{n}   –   {p}" + (f"   [{k}]" if k else "")); i.setData(Qt.UserRole, a); s.l.addItem(i)
        s.l.setCurrentRow(0)
    def eventFilter(s, o, e):
        if e.type() == QEvent.KeyPress and e.key() in (Qt.Key_Down, Qt.Key_Up): s.l.setCurrentRow(min(max(s.l.currentRow() + (1 if e.key() == Qt.Key_Down else -1), 0), s.l.count() - 1)); return True
        return super().eventFilter(o, e)
    def go(s):
        i = s.l.currentItem()
        if i is not None: a = i.data(Qt.UserRole); s.accept(); QTimer.singleShot(0, a.trigger)
class Job(QThread):
    prog = Signal(float); ok = Signal(object); bad = Signal(object)
    def __init__(s, fn): super().__init__(); s.fn = fn; s.stop = False
    def run(s):
        def p(f, t=""):
            if s.stop: raise ai.Stop()
            s.prog.emit(float(f))
        try: r = s.fn(p)
        except ai.Stop: s.bad.emit(None)
        except BaseException as e:
            import traceback; traceback.print_exc(); s.bad.emit(e)
        else: s.ok.emit(r)
class Export(QDialog):
    F = [("jpg", "JPEG"), ("png", "PNG"), ("tif", "TIFF"), ("webp", "WebP"), ("avif", "AVIF"), ("jxl", "JPEG XL"), ("heic", "HEIC"), ("psd", "Photoshop PSD"), ("psb", "Photoshop PSB"), ("exr", "OpenEXR"), ("hdr", "Radiance HDR"), ("fits", "FITS"), ("pdf", "PDF"), ("svg", "SVG"), ("eps", "EPS"), ("gif", "GIF"), ("bmp", "BMP"), ("tga", "Targa"), ("jp2", "JPEG 2000")]
    def __init__(s, par, d, slices=False):
        super().__init__(par); s.d = d; s.setWindowTitle(T("Exportieren|Export")); s.setMinimumWidth(380); L = QVBoxLayout(s); s.v = dict(fmt="jpg", q=92, bits=8, icc="sRGB", w=d.w, meta=True, cmyk=False, ll=False, scale=1., area="slices" if slices else "all"); st = par.st.value("export"); 
        if isinstance(st, dict): s.v.update({k: v for k, v in st.items() if k in ("fmt", "q", "bits", "icc", "meta")})
        s.p = ParamPanel([P("fmt", "Format", "jpg", kind="choice", opts=s.F), P("area", "Bereich|Area", "all", kind="choice", opts=[("all", "Ganzes Dokument|Whole document"), ("sel", "Nur Auswahlbereich|Selection area only"), ("slices", "Alle Exportbereiche|All slices")]), P("q", "Qualität (JPEG, WebP, AVIF, JXL, HEIC)|Quality (JPEG, WebP, AVIF, JXL, HEIC)", 92, 1, 100, "int"), P("ll", "Verlustfrei (WebP, JXL)|Lossless (WebP, JXL)", False, kind="bool"), P("bits", "Farbtiefe (PNG, TIFF, PSD)|Bit depth (PNG, TIFF, PSD)", 8, kind="choice", opts=[(8, "8 Bit"), (16, "16 Bit"), (32, "32 Bit float (TIFF)")]), P("scale", "Skalierung|Scale", 1., .05, 3), P("icc", "Farbprofil|Colour profile", "sRGB", kind="choice", opts=[("doc", "Wie Dokument|As document")] + [(k, k) for k in color.PROFILES[:5]]), P("cmyk", "CMYK (FOGRA39) für TIFF, JPEG, PDF|CMYK (FOGRA39) for TIFF, JPEG, PDF", False, kind="bool"), P("meta", "Aufnahmedaten übernehmen (JPEG, PNG, WebP, AVIF, HEIC)|Keep metadata (JPEG, PNG, WebP, AVIF, HEIC)", True, kind="bool")], s.v); L.addWidget(s.p); s.i = QLabel(); s.i.setStyleSheet(f"color:{theme.DIM}"); L.addWidget(s.i); s.p.changed.connect(s.upd); s.upd(); b = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel); b.button(QDialogButtonBox.Save).setText(T("Exportieren …|Export …")); b.button(QDialogButtonBox.Cancel).setText(T("Abbrechen|Cancel")); b.accepted.connect(s.accept); b.rejected.connect(s.reject); L.addWidget(b)
    def upd(s, *_): s.i.setText(f"{round(s.d.w * s.v['scale'])} × {round(s.d.h * s.v['scale'])} px")
    def kw(s): v = s.v; return dict(quality=v["q"], bits=v["bits"], icc=v["icc"], cmyk=v["cmyk"], meta=v["meta"], lossless=v["ll"], scale=v["scale"])
class Develop(QDialog):
    """RAW-Entwicklung mit eigener Vorschau"""
    def __init__(s, par, path, values=None):
        super().__init__(par); s.setWindowTitle(T("Entwickeln – |Develop – ") + os.path.basename(path)); s.resize(1180, 780); theme.on_screen(s); s.setWindowFlag(Qt.WindowMaximizeButtonHint); s.path = path; s.v = values or raw.defaults(); s.info = raw.exif(path); h = QHBoxLayout(s); s.view = QLabel(); s.view.setMinimumSize(500, 400); s.view.setAlignment(Qt.AlignCenter); s.view.setStyleSheet("background:#1f2125"); s.view.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored); h.addWidget(s.view, 1); r = QVBoxLayout(); s.scope = Scope(); r.addWidget(s.scope); sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFixedWidth(310); sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); w = QWidget(); L = QVBoxLayout(w); L.setContentsMargins(0, 0, 0, 0); s.pn = []; from .panels import Section
        for n, ps in raw.DEV: p = ParamPanel(ps, s.v); p.changed.connect(lambda c: (s.v.update(c), s.tm.start(30))); s.pn.append(p); L.addWidget(Section(T(n), p))
        L.addStretch(); sc.setWidget(w); r.addWidget(sc, 1); s.ln = QLabel(); s.ln.setWordWrap(True); s.ln.setStyleSheet(f"color:{theme.DIM}"); r.addWidget(s.ln); r.addWidget(QLabel(T("Ergebnis|Output"))); s.out = QComboBox(); [s.out.addItem(T(t), k) for k, t in ((16, "16 Bit"), (8, "8 Bit"), (32, "32 Bit linear (HDR/Astro)"))]; r.addWidget(s.out); s.dn = QCheckBox(T("Danach KI-Entrauschen|Then AI denoise")); r.addWidget(s.dn); g = QHBoxLayout(); b = QPushButton("↺ " + T("Zurücksetzen|Reset")); b.clicked.connect(s.reset); g.addWidget(b); b = QPushButton(T("Abbrechen|Cancel")); b.clicked.connect(s.reject); g.addWidget(b); b = QPushButton(T("Entwickeln|Develop")); b.setDefault(True); b.clicked.connect(s.accept); g.addWidget(b); r.addLayout(g); h.addLayout(r); s.tm = QTimer(s); s.tm.setSingleShot(True); s.tm.timeout.connect(s.render); s.full = None; QApplication.setOverrideCursor(Qt.WaitCursor)
        try: a = raw.decode(path, half=True); a, s.lens = raw.lens_correct(a, s.info); s.a0 = raw.decode(path, half=True) if s.lens else a; k = min(1, 1600 / max(a.shape[:2])); R = lambda z: cv2.resize(z, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else z; s.p1, s.p0 = R(a), R(s.a0); s.sc = k * .5
        finally: QApplication.restoreOverrideCursor()
        s.ln.setText((T("Objektivprofil: |Lens profile: ") + s.lens) if s.lens else T("Kein Objektivprofil gefunden|No lens profile found")); s.tm.start(10)
    def reset(s): s.v.update(raw.defaults()); [p.load(s.v) for p in s.pn]; s.tm.start(10)
    def render(s): a = raw.develop(s.p1 if s.v["lens"] else s.p0, s.v, s.sc); u = np.ascontiguousarray((a * 255 + .5).astype(np.uint8)); s.scope.set(u); s.im = QImage(u.data, u.shape[1], u.shape[0], u.shape[1] * 3, QImage.Format_RGB888).copy(); s.show_()
    def show_(s): (s.view.setPixmap(QPixmap.fromImage(s.im).scaled(s.view.size() * s.devicePixelRatioF(), Qt.KeepAspectRatio, Qt.SmoothTransformation)) if hasattr(s, "im") else None)
    def resizeEvent(s, e): super().resizeEvent(e); s.show_()
def develop_doc(path, v, bits, denoise=False, prog=lambda f: None):
    a = raw.decode(path); info = raw.exif(path); lens = None; prog(.3)
    if v["lens"]: a, lens = raw.lens_correct(a, info)
    name = os.path.basename(path); r = raw.develop(a, v, 1., linear_out=bits == 32); prog(.5)
    if denoise and bits != 32: r = ai.denoise(r, 1., 1., .05, lambda f: prog(.5 + f / 2))
    d = rio.from_array(fromf(r, DT[bits]), name, linear=True); d.meta = {k: str(x) for k, x in info.items()}; d.meta["Lensfun"] = lens or "–"; d.layers[0].name = "RAW: " + name; d.layers[0].aux = dict(raw=path, rawv=v, rawdn=bool(denoise)); return d
class Keys(QDialog):
    def __init__(s, m):
        super().__init__(m); s.setWindowTitle(T("Tastenkürzel|Keyboard shortcuts")); s.resize(560, 620); L = QVBoxLayout(s); s.m = m; q = QLineEdit(); q.setPlaceholderText(T("Suchen …|Search …")); L.addWidget(q); t = QTableWidget(len(m.acts), 2); t.setHorizontalHeaderLabels([T("Befehl|Command"), T("Kürzel|Shortcut")]); t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch); t.verticalHeader().hide(); s.e = {}
        for i, (k, a) in enumerate(sorted(m.acts.items(), key=lambda x: x[1].text())): it = QTableWidgetItem(a.text().replace("&", "")); it.setFlags(Qt.ItemIsEnabled); t.setItem(i, 0, it); e = QKeySequenceEdit(a.shortcut()); t.setCellWidget(i, 1, e); s.e[k] = e
        q.textChanged.connect(lambda x: [t.setRowHidden(i, x.lower() not in t.item(i, 0).text().lower()) for i in range(t.rowCount())]); L.addWidget(t); b = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); b.accepted.connect(s.ok); b.rejected.connect(s.reject); L.addWidget(b)
    def ok(s):
        seen = {}
        for k, e in s.e.items():
            t = e.keySequence().toString()
            if t and t in seen: QMessageBox.warning(s, T("Doppelt belegt|Conflict"), f"{t}: {s.m.acts[k].text()} / {s.m.acts[seen[t]].text()}"); return
            seen[t] = k
        for k, e in s.e.items():
            if e.keySequence() != s.m.acts[k].shortcut(): s.m.acts[k].setShortcut(e.keySequence()); s.m.st.setValue("keys/" + k, e.keySequence().toString())
        s.accept()
