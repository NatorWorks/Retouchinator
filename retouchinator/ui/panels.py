"""Ebenen, Eigenschaften, Pinsel, Verlauf, Kanaele, Astro- und Makrobibliothek"""
import os, json, copy, time
from PySide6.QtWidgets import *
from PySide6.QtGui import *
from PySide6.QtCore import *
from ..core.base import *
from ..core.doc import *
from ..core import blend, adjust, filters, astro, paint, vector, cmds
from . import theme
from .widgets import *
def tb(ic, tip, fn, check=False): b = QToolButton(); b.setIcon(theme.icon(ic, 16)); b.setToolTip(T(tip)); b.setAccessibleName(T(tip)); b.setCheckable(check); b.clicked.connect(fn); return b
class Tree(QTreeWidget):
    moved = Signal()
    def dropEvent(s, e): super().dropEvent(e); s.moved.emit()
class Layers(QWidget):
    def __init__(s, m):
        super().__init__(); s.m = m; s.busy = False; L = QVBoxLayout(s); L.setContentsMargins(4, 4, 4, 4); L.setSpacing(4); h = QHBoxLayout(); s.bl = QComboBox(); s.bl.setAccessibleName(T("Mischmodus|Blend mode")); [s.bl.addItem(T(v[0]), k) for k, v in blend.MODES.items()]; s.bl.activated.connect(lambda i: m.cmd("set", blend=s.bl.itemData(i))); s.bl.highlighted.connect(s._prev); h.addWidget(s.bl, 1); L.addLayout(h); s.op = Slider(T("Deckkraft|Opacity"), 0, 100, 100, True); s.op.changed.connect(lambda v: m.live(m.lay(), lambda: setattr(m.lay(), "opacity", v / 100), "Deckkraft|Opacity", ["set", dict(opacity=v / 100)])); s.op.done.connect(m.commit); L.addWidget(s.op)
        s.t = Tree(); s.t.setHeaderHidden(True); s.t.setColumnCount(1); s.t.setSelectionMode(QAbstractItemView.ExtendedSelection); s.t.setDragDropMode(QAbstractItemView.InternalMove); s.t.setIconSize(QSize(46, 34)); s.t.setIndentation(14); s.t.setAccessibleName(T("Ebenen|Layers")); s.t.itemSelectionChanged.connect(s._sel); s.t.itemChanged.connect(s._chg); s.t.moved.connect(s._moved); s.t.itemExpanded.connect(lambda i: s._ex(i, True)); s.t.itemCollapsed.connect(lambda i: s._ex(i, False)); s.t.setContextMenuPolicy(Qt.CustomContextMenu); s.t.customContextMenuRequested.connect(lambda p: m.layer_menu().exec(s.t.viewport().mapToGlobal(p))); s.t.itemDoubleClicked.connect(s._dbl); L.addWidget(s.t, 1)
        h = QHBoxLayout(); h.setSpacing(2); am = QMenu(s); [am.addAction(a) for a in m.adj_actions]; fm = QMenu(s); [fm.addMenu(x) for x in m.live_menus(s)]
        b = tb("adj", "Anpassung hinzufügen|Add adjustment", lambda: None); b.setMenu(am); b.setPopupMode(QToolButton.InstantPopup); h.addWidget(b); b = tb("flt", "Live-Filter hinzufügen|Add live filter", lambda: None); b.setMenu(fm); b.setPopupMode(QToolButton.InstantPopup); h.addWidget(b); mm = QMenu(s); [mm.addAction(T(v), lambda k=k: m.add_mask(k)) for k, v in MASKT.items()]; b = tb("mask", "Maske hinzufügen|Add mask", lambda: None); b.setMenu(mm); b.setPopupMode(QToolButton.InstantPopup); h.addWidget(b); xm = QMenu(s); [xm.addAction(T(v[0]), lambda k=k: m.add_fx(k)) for k, v in FXD.items()]; b = tb("fx", "Ebeneneffekt|Layer effect", lambda: None); b.setMenu(xm); b.setPopupMode(QToolButton.InstantPopup); h.addWidget(b); h.addStretch()
        for a in (("group", "Gruppieren|Group", lambda: m.cmd("group", ids=s.ids())), ("new", "Neue Pixelebene|New pixel layer", lambda: m.cmd("new_layer")), ("dup", "Duplizieren|Duplicate", lambda: m.cmd("duplicate")), ("trash", "Löschen|Delete", lambda: m.cmd("delete", ids=s.ids()))): h.addWidget(tb(*a))
        L.addLayout(h)
    def ids(s): return [i.data(0, Qt.UserRole) for i in s.t.selectedItems()] or None
    def _prev(s, i): pass
    def fill(s):
        """Baum aus dem Dokument aufbauen"""
        s.busy = True; d = s.m.doc; s.t.clear(); cur = None
        def add(par, ls):
            nonlocal cur
            for l in reversed(ls):
                i = QTreeWidgetItem(); i.setText(0, ("↳ " if l.clip else "") + l.name + (" 🔒" if l.locked else "")); i.setData(0, Qt.UserRole, l.id); i.setCheckState(0, Qt.Checked if l.visible else Qt.Unchecked); i.setIcon(0, s.thumb(l)); fl = Qt.ItemIsSelectable | Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsDragEnabled | Qt.ItemIsEditable; i.setFlags(fl | Qt.ItemIsDropEnabled if l.kind == "group" else fl); i.setToolTip(0, T({"pixel": "Pixelebene|Pixel layer", "adj": "Anpassung|Adjustment", "flt": "Live-Filter|Live filter", "group": "Gruppe|Group", "shape": "Form|Shape", "text": "Text", "fill": "Füllung|Fill"}[l.kind]) + f" · {T(blend.MODES[l.blend][0])} · {l.opacity * 100:.0f} %" + (f" · {len(l.masks)} " + T("Maske(n)|mask(s)") if l.masks else "") + (" · FX" if l.fx else "")); (par.addChild(i) if par else s.t.addTopLevelItem(i))
                if l.kind == "group": add(i, l.children); i.setExpanded(l.open)
                if l.id == d.active: cur = i
        if d is not None: add(None, d.layers)
        if cur: s.t.setCurrentItem(cur)
        s.busy = False; s.sync()
    def thumb(s, l):
        p = QPixmap(46, 34); p.fill(QColor("#4a4e56")); q = QPainter(p)
        if l.kind == "pixel" and l.px is not None:
            k = max(0, int(math.log2(max(max(l.px.a.shape[:2]) / 64, 1)))); a, _ = l.px.mip(k); f = tof(a); u = f[..., :3] if s.m.doc.bits != 32 else lin2srgb(f[..., :3]); u = u * f[..., 3:] + .35 * (1 - f[..., 3:]); u = np.ascontiguousarray((clip01(u) * 255).astype(np.uint8)); im = QImage(u.data, u.shape[1], u.shape[0], u.shape[1] * 3, QImage.Format_RGB888).copy(); z = im.size().scaled(46, 34, Qt.KeepAspectRatio); q.drawImage(QRect((46 - z.width()) // 2, (34 - z.height()) // 2, z.width(), z.height()), im)
        elif l.kind == "fill" and l.vec.get("type") == "solid": q.fillRect(0, 0, 46, 34, qcol(l.vec["col"]))
        else: q.drawPixmap(12, 6, theme.pix({"adj": "adj", "flt": "flt", "group": "group", "shape": "shape", "text": "text", "fill": "gradient"}.get(l.kind, "frame"), 22))
        if l.masks: q.fillRect(36, 0, 10, 10, QColor(theme.BG)); q.setBrush(QColor(theme.ACC)); q.setPen(Qt.NoPen); q.drawEllipse(38, 2, 6, 6)
        q.end(); return QIcon(p)
    def sync(s):
        l = s.m.lay(); s.busy = True; s.bl.setEnabled(l is not None); s.op.setEnabled(l is not None)
        if l: s.bl.setCurrentIndex(s.bl.findData(l.blend)); s.op.set(l.opacity * 100)
        s.busy = False
    def _sel(s):
        if s.busy: return
        i = s.t.currentItem()
        if i: s.m.commit(); s.m.doc.active = i.data(0, Qt.UserRole); s.sync(); s.m.props.fill(); s.m.canvas.update()
    def _chg(s, i, c):
        if s.busy: return
        l = s.m.doc.find(i.data(0, Qt.UserRole)); v = i.checkState(0) == Qt.Checked; n = i.text(0).replace("↳ ", "").replace(" 🔒", "")
        if v != l.visible:
            with s.m.doc.edit("Sichtbarkeit|Visibility"): l.visible = v; l.touch()
        elif n != l.name and n:
            with s.m.doc.edit("Umbenennen|Rename"): l.name = n
        s.m.after_edit(False)
        QTimer.singleShot(0, s.fill)
    def _ex(s, i, v):
        if not s.busy: s.m.doc.find(i.data(0, Qt.UserRole)).open = v
    def _dbl(s, i, c): s.m.tools["move"].dbl(0, 0, 1, None) if s.m.lay() and ("raw" in s.m.lay().aux) else None
    def _moved(s):
        d = s.m.doc; by = {l.id: l for l in d.walk()}
        def rd(it, n): return [node(it(i)) for i in reversed(range(n))]
        def node(i):
            l = by[i.data(0, Qt.UserRole)]
            if l.kind == "group": l.children = rd(i.child, i.childCount())
            return l
        with d.edit("Ebenen anordnen|Reorder layers"): d.layers = rd(s.t.topLevelItem, s.t.topLevelItemCount()); [l.touch() for l in d.walk() if l.kind == "group"]
        s.m.after_edit()
def clear(L):
    while L.count():
        i = L.takeAt(0)
        if i.widget(): i.widget().hide(); i.widget().deleteLater()
        elif i.layout(): clear(i.layout())
class Section(QWidget):
    """aufklappbarer Abschnitt mit Schalter und Loeschknopf"""
    def __init__(s, title, w, on=None, toggle=None, rm=None, extra=()):
        super().__init__(); L = QVBoxLayout(s); L.setContentsMargins(0, 0, 0, 4); L.setSpacing(0); h = QHBoxLayout(); h.setContentsMargins(6, 3, 4, 3); s.b = QToolButton(); s.b.setText("▾ " + title); s.b.setStyleSheet("background:transparent;border:none;font-weight:600;padding:2px"); s.b.clicked.connect(lambda: (w.setVisible(w.isHidden()), s.b.setText(("▸ " if w.isHidden() else "▾ ") + title)))
        if toggle: c = QCheckBox(); c.setChecked(on); c.setAccessibleName(title); c.toggled.connect(toggle); h.addWidget(c)
        h.addWidget(s.b); h.addStretch(1); [h.addWidget(x) for x in extra]
        if rm: h.addWidget(tb("trash", "Entfernen|Remove", rm))
        q = QWidget(); q.setLayout(h); q.setStyleSheet(f"background:{theme.BG}"); L.addWidget(q); L.addWidget(w)
class Props(QScrollArea):
    """Eigenschaften der aktiven Ebene"""
    def __init__(s, m): super().__init__(); s.m = m; s.setWidgetResizable(True); s.w = QWidget(); s.L = QVBoxLayout(s.w); s.L.setContentsMargins(0, 0, 0, 0); s.L.setSpacing(2); s.setWidget(s.w); s.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); s.key = None; s.panel = None; s.txt = None
    def fill(s, force=True):
        l = s.m.lay(); k = None if l is None else (l.id, l.op, tuple(q.id for q in l.masks), tuple(f["t"] for f in l.fx), l.kind)
        if not force and k == s.key:
            if s.panel is not None and l.params: s.panel.v = l.params; s.panel.load(l.params)
            return
        s.key = k; s.panel = None; s.txt = None; clear(s.L)
        if l is None: s.L.addStretch(); return
        m = s.m; hist = m.scope.h; lay = lambda: m.lay()
        if l.kind in ("adj", "flt") and l.reg():
            o = l.reg(); p = s.panel = ParamPanel(o.params, l.params, hist); s.panel.v = {**l.params}; ch = lambda v: m.live(lay(), lambda: lay().params.update(copy.deepcopy(v)), o.label, ["params", copy.deepcopy(v)]); p.changed.connect(ch); p.done.connect(m.commit); r = QToolButton(); r.setText("↺"); r.setToolTip(T("Alles zurücksetzen|Reset all")); r.clicked.connect(lambda: (ch(o.defaults()), p.load(o.defaults()), m.commit())); s.L.addWidget(Section(T(o.label), p, extra=[r]))
            if l.op == "ocio": s.L.addWidget(QLabel("  z. B. sRGB - Texture → ACEScg"))
        elif l.kind in ("shape", "text"):
            v = l.vec; P_ = []
            if l.kind == "text":
                w = QWidget(); g = QVBoxLayout(w); g.setContentsMargins(6, 4, 6, 4); e = QPlainTextEdit(v["text"]); e.setFixedHeight(76); e.setAccessibleName("Text"); e.textChanged.connect(lambda: m.live(lay(), lambda: lay().vec.update(text=e.toPlainText()), "Text")); g.addWidget(e); f = QFontComboBox(); f.setCurrentFont(QFont(v.get("font", ""))); f.currentFontChanged.connect(lambda q: m.live(lay(), lambda: lay().vec.update(font=q.family()), "Schrift|Font")); g.addWidget(f); s.txt = e; s.L.addWidget(Section("Text", w))
                P_ = [P("size", "Größe|Size", v["size"], 4, max(1000, v["size"])), P("bold", "Fett|Bold", False, kind="bool"), P("italic", "Kursiv|Italic", False, kind="bool"), P("underline", "Unterstrichen|Underline", False, kind="bool"), P("align", "Ausrichtung|Alignment", "left", kind="choice", opts=[("left", "Links|Left"), ("center", "Mitte|Centre"), ("right", "Rechts|Right"), ("justify", "Blocksatz|Justify")]), P("lead", "Zeilenabstand|Leading", 1., .5, 3), P("track", "Laufweite|Tracking", 0., -.2, 1), P("frame", "Rahmenbreite (0 = frei)|Frame width (0 = free)", 0., 0, 10000)]
            elif v["shape"] not in ("path", "elements"): P_ = [P("w", "Breite|Width", v["w"], 1, 10000), P("h", "Höhe|Height", v["h"], 1, 10000), P("n", "Ecken/Zacken|Points", 5, 3, 40, "int"), P("k", "Rundung/Innenradius|Roundness", .5, 0, 1)]
            P_ += [P("fill", "Füllung|Fill", [1, 1, 1, 1], kind="color"), P("stroke", "Kontur|Stroke", [0, 0, 0, 1], kind="color"), P("sw", "Konturbreite|Stroke width", 0., 0, 200)]; p = ParamPanel(P_, {q.id: (v.get(q.id) if v.get(q.id) is not None else q.default) for q in P_}); p.changed.connect(lambda c: m.live(lay(), lambda: lay().vec.update(copy.deepcopy(c)), "Form|Shape")); p.done.connect(m.commit); s.L.addWidget(Section(T("Aussehen|Appearance"), p))
        elif l.kind == "fill":
            v = l.vec; P_ = [P("col", "Farbe|Colour", [1, 1, 1], kind="color")] if v["type"] == "solid" else [P("type", "Art|Type", "linear", kind="choice", opts=[("linear", "Linear"), ("radial", "Radial"), ("conical", "Konisch|Conical"), ("bilinear", "Raute|Diamond")]), P("g", "Verlauf|Gradient", v["g"], kind="gradient")]; p = ParamPanel(P_, dict(v)); p.changed.connect(lambda c: m.live(lay(), lambda: lay().vec.update(copy.deepcopy(c)), "Füllung|Fill")); p.done.connect(m.commit); s.L.addWidget(Section(T("Füllung|Fill"), p))
        elif "raw" in l.aux: b = QPushButton(T("RAW neu entwickeln …|Redevelop RAW …")); b.clicked.connect(m.redevelop); s.L.addWidget(b)
        for i, k in enumerate(l.masks): s.mask(l, i, k)
        for i, f in enumerate(l.fx):
            p = ParamPanel(FXD[f["t"]][1], dict(f["p"])); p.changed.connect(lambda c, i=i: m.live(lay(), lambda: lay().fx[i]["p"].update(copy.deepcopy(c)), "Effekt|Effect")); p.done.connect(m.commit); s.L.addWidget(Section("FX: " + T(FXD[f["t"]][0]), p, f["on"], lambda v, i=i: (m.live(lay(), lambda: lay().fx[i].update(on=v), "Effekt|Effect"), m.commit()), lambda _=0, i=i: (m.live(lay(), lambda: lay().fx.pop(i), "Effekt entfernen|Remove effect"), m.commit(), s.fill())))
        r = l.range or [[0, 0, 1, 1], [0, 0, 1, 1]]; w = ParamPanel([P(f"{a}{i}", f"{n}: {q}", d) for a, n in ((0, T("Diese Ebene|This layer")), (1, T("Darunter|Underlying"))) for i, q, d in ((0, T("dunkel aus|dark off"), 0.), (1, T("dunkel voll|dark full"), 0.), (2, T("hell voll|light full"), 1.), (3, T("hell aus|light off"), 1.))], {f"{a}{i}": r[a][i] for a in (0, 1) for i in range(4)})
        def rc(c):
            def f():
                x = lay(); x.range = copy.deepcopy(x.range or [[0, 0, 1, 1], [0, 0, 1, 1]])
                for k, v in c.items(): x.range[int(k[0])][int(k[1])] = v
            m.live(lay(), f, "Mischbereich|Blend range")
        w.changed.connect(rc); w.done.connect(m.commit); q = Section(T("Mischbereiche|Blend ranges"), w); s.L.addWidget(q); (q.b.click() if not l.range else None); s.L.addStretch()
    def mask(s, l, i, k):
        m = s.m; lay = lambda: m.lay(); w = QWidget(); L = QVBoxLayout(w); L.setContentsMargins(6, 4, 6, 4)
        def ed(f, n="Maske|Mask"): m.live(lay(), lambda: (f(lay().masks[i]), setattr(lay().masks[i], "ver", next(paint._ver))), n)
        if k.type == "pixel": t = QPushButton(T("Maske bemalen|Paint mask")); t.setCheckable(True); t.setChecked(m.mask_edit == k.id); t.toggled.connect(lambda v: (setattr(m, "mask_edit", k.id if v else None), m.hint(T("Pinsel: helle Farbe zeigt, dunkle verdeckt|Brush: light reveals, dark hides")) if v else None)); L.addWidget(t)
        if MASKP[k.type]: p = ParamPanel(MASKP[k.type], dict(k.params)); p.changed.connect(lambda c: ed(lambda q: q.params.update(c))); p.done.connect(m.commit); L.addWidget(p)
        h = QHBoxLayout(); c = QCheckBox(T("Umkehren|Invert")); c.setChecked(k.invert); c.toggled.connect(lambda v: (ed(lambda q: setattr(q, "invert", v)), m.commit())); h.addWidget(c); b = QComboBox(); [b.addItem(T(t), q) for q, t in (("mul", "Schnittmenge|Intersect"), ("add", "Vereinigen|Add"), ("sub", "Abziehen|Subtract"), ("xor", "Entweder-oder|Xor"))]; b.setCurrentIndex(b.findData(k.mode)); b.activated.connect(lambda _: (ed(lambda q: setattr(q, "mode", b.currentData())), m.commit())); b.setToolTip(T("Verknüpfung mit den Masken darüber|Combination with the masks above")); h.addWidget(b, 1); L.addLayout(h)
        s.L.addWidget(Section(T("Maske: |Mask: ") + T(k.name), w, k.on, lambda v: (ed(lambda q: setattr(q, "on", v)), m.commit()), lambda *_: (m.live(lay(), lambda: lay().masks.pop(i), "Maske entfernen|Remove mask"), m.commit(), s.m.refresh_all())))
class Brushes(QScrollArea):
    PRE = [("Weich rund|Soft round", dict(hard=0., size=120., flow=1., tip="round")), ("Hart rund|Hard round", dict(hard=.95, size=40., flow=1., tip="round")), ("Airbrush", dict(hard=0., size=200., flow=.08, spacing=.08, tip="round")), ("Kreide|Chalk", dict(tip="chalk", size=60., spacing=.1, jangle=.3)), ("Rau|Grunge", dict(tip="grunge", size=160., spacing=.3, jangle=1., flow=.7)), ("Sprühdose|Spray", dict(tip="spray", size=120., spacing=.15, jangle=1., flow=.4)), ("Borsten|Bristle", dict(tip="bristle", size=70., spacing=.03, follow=True, flow=.5)), ("Aquarell|Watercolour", dict(tip="watercolour", size=120., spacing=.2, flow=.18, jangle=1.)), ("Rauch|Smoke", dict(tip="smoke", size=260., spacing=.35, flow=.12, jangle=1., scatter=.2)), ("Laub|Foliage", dict(tip="leaf", size=50., spacing=.7, jangle=1., scatter=.9, jsize=.6)), ("Funkelsterne|Sparkles", dict(tip="starb", size=60., spacing=1.2, scatter=1.4, jsize=.8, jangle=.05)), ("Kalligrafie|Calligraphy", dict(tip="round", hard=.95, round=.2, angle=40., size=36., spacing=.03))]
    def __init__(s, m):
        super().__init__(); s.m = m; s.setWidgetResizable(True); s.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); w = QWidget(); L = QVBoxLayout(w); L.setContentsMargins(4, 4, 4, 4); s.l = QListWidget(); s.l.setFixedHeight(150); s.l.setIconSize(QSize(110, 24)); L.addWidget(s.l); s.f = os.path.join(m.cfgdir, "brushes.json"); s.own = []
        try: s.own = json.load(open(s.f, encoding="utf-8")) if os.path.exists(s.f) else []
        except (OSError, ValueError): pass
        h = QHBoxLayout(); a = QPushButton(T("Sichern …|Save …")); a.clicked.connect(s.save); h.addWidget(a); a = QPushButton(T("Spitze aus Bild …|Tip from image …")); a.clicked.connect(s.imp); h.addWidget(a); L.addLayout(h); s.l.itemClicked.connect(lambda i: s.use(i.data(Qt.UserRole)))
        s.P = [P("size", "Größe|Size", 60., 1, 2000), P("hard", "Härte|Hardness", .6), P("flow", "Fluss|Flow", 1., .01, 1), P("opacity", "Deckkraft|Opacity", 1.), P("spacing", "Abstand|Spacing", .12, .01, 3), P("tip", "Spitze|Tip", "round", kind="choice", opts=paint.TIPS), P("angle", "Winkel|Angle", 0., -180, 180), P("round", "Rundheit|Roundness", 1., .05, 1), P("jsize", "Größenstreuung|Size jitter", 0.), P("scatter", "Streuung|Scatter", 0., 0, 3), P("jangle", "Winkelstreuung|Angle jitter", 0.), P("psize", "Stiftdruck → Größe|Pressure → size", True, kind="bool"), P("pflow", "Stiftdruck → Fluss|Pressure → flow", False, kind="bool"), P("follow", "Der Strichrichtung folgen|Follow stroke", False, kind="bool"), P("stab", "Stabilisator|Stabiliser", 0.), P("sym", "Symmetrie|Symmetry", "none", kind="choice", opts=[("none", "Aus|Off"), ("v", "Links/rechts|Left/right"), ("h", "Oben/unten|Top/bottom"), ("both", "Beides|Both")])]
        s.p = ParamPanel(s.P, dict(m.brush.__dict__)); s.p.changed.connect(lambda c: ([setattr(m.brush, k, v) for k, v in c.items()], m.canvas.update(), m.sync_brushbar())); L.addWidget(s.p); L.addStretch(); s.setWidget(w); s.fill()
    def fill(s):
        s.l.clear()
        for n, v in s.PRE + [tuple(x) for x in s.own]:
            b = paint.Brush(**{**v, "size": 22 if v.get("tip", "round") == "round" else 24}); im = np.full((24, 110), 38, F); R = np.random.default_rng(3)
            for i in range(0, 90, max(1, int(24 * max(b.spacing, .05)))): q, n2 = paint.dab(b, 20, 0, 0, R.random() * 360 * b.jangle); y, x = 12 + int(4 * np.sin(i / 14)), 10 + i; y0, x0 = max(0, y - n2), max(0, x - n2); y1, x1 = min(24, y + n2 + 1), min(110, x + n2 + 1); z = q[y0 - y + n2:y1 - y + n2, x0 - x + n2:x1 - x + n2] * max(b.flow, .25); im[y0:y1, x0:x1] += (225 - im[y0:y1, x0:x1]) * z
            u = im.astype(np.uint8).copy(); i = QListWidgetItem(QIcon(QPixmap.fromImage(QImage(u.data, 110, 24, 110, QImage.Format_Grayscale8).copy())), T(n)); i.setData(Qt.UserRole, v); s.l.addItem(i)
    def use(s, v): b = s.m.brush; [setattr(b, k, x) for k, x in {**paint.Brush().__dict__, **v}.items()]; s.load(); s.m.sync_brushbar()
    def load(s): s.p.load(s.m.brush.__dict__)
    def save(s):
        n, ok = QInputDialog.getText(s, T("Pinsel sichern|Save brush"), T("Name:"))
        if ok and n: s.own.append([n, dict(s.m.brush.__dict__)]); json.dump(s.own, open(s.f, "w", encoding="utf-8")); s.fill()
    def imp(s):
        f, _ = QFileDialog.getOpenFileName(s, "", "", "PNG/JPG (*.png *.jpg)")
        if f: s.m.brush.tip = f; paint._tips.pop(f, None); s.m.hint(T("Pinselspitze geladen|Brush tip loaded"))
class History(QWidget):
    def __init__(s, m):
        super().__init__(); s.m = m; L = QVBoxLayout(s); L.setContentsMargins(4, 4, 4, 4); s.l = QListWidget(); s.l.itemClicked.connect(s.go); s.l.setContextMenuPolicy(Qt.CustomContextMenu); s.l.customContextMenuRequested.connect(s.menu); L.addWidget(s.l, 2); L.addWidget(QLabel(T("Schnappschüsse|Snapshots"))); s.s = QListWidget(); s.s.itemDoubleClicked.connect(lambda i: (m.commit(), m.doc.load_snapshot(s.s.row(i)), m.after_edit(), m.canvas.fit())); s.s.setToolTip(T("Doppelklick stellt den Stand wieder her|Double click to restore")); L.addWidget(s.s, 1); b = QPushButton(T("Schnappschuss anlegen|New snapshot")); b.clicked.connect(s.snap); L.addWidget(b)
    def fill(s):
        d = s.m.doc; s.l.clear(); s.s.clear()
        if d is None: return
        s.l.addItem(T("Geöffnet|Opened")); [s.l.addItem(("✎ " if i == s.m.history_src - 1 else "") + T(e["name"])) for i, e in enumerate(d.undo)]; s.l.setCurrentRow(len(d.undo))
        for e in reversed(d.redo): i = QListWidgetItem(T(e["name"])); i.setForeground(QColor(theme.DIM)); s.l.addItem(i)
        [s.s.addItem(n) for n, _ in d.snapshots]; s.l.scrollToItem(s.l.currentItem())
    def go(s, i):
        n = s.l.row(i); d = s.m.doc; s.m.commit()
        while len(d.undo) > n: d.do_undo()
        while len(d.undo) < n and d.redo: d.do_redo()
        s.m.after_edit()
    def menu(s, p):
        i = s.l.itemAt(p)
        if i: m = QMenu(s); m.addAction(T("Als Quelle für den Protokollpinsel|Use as undo brush source"), lambda n=s.l.row(i): (setattr(s.m, "history_src", n), s.fill())); m.exec(s.l.viewport().mapToGlobal(p))
    def snap(s):
        if s.m.doc is None: return
        n, ok = QInputDialog.getText(s, T("Schnappschuss|Snapshot"), T("Name:"), text=time.strftime("%H:%M"))
        if ok: s.m.commit(); s.m.doc.snapshot(n or time.strftime("%H:%M")); s.fill()
class Channels(QWidget):
    def __init__(s, m):
        super().__init__(); s.m = m; L = QVBoxLayout(s); L.setContentsMargins(4, 4, 4, 4); s.l = QListWidget(); L.addWidget(s.l); s.l.itemClicked.connect(s.show_); h = QHBoxLayout()
        for ic, tp, f in (("new", "Auswahl als Reservekanal sichern|Save selection as spare channel", s.save), ("rect", "Als Auswahl laden|Load as selection", s.load), ("dup", "Duplizieren|Duplicate", s.dup), ("mask", "Umkehren|Invert", s.inv), ("trash", "Löschen|Delete", s.rm)): h.addWidget(tb(ic, tp, f))
        h.addStretch(); L.addLayout(h)
    def fill(s):
        s.l.clear(); d = s.m.doc
        if d is None: return
        for n in (T("Alle Farben|Composite"), T("Rot|Red"), T("Grün|Green"), T("Blau|Blue"), "Alpha"): s.l.addItem(n)
        [s.l.addItem("★ " + n) for n, _ in d.channels]
    def show_(s, i): n = s.l.row(i); s.m.canvas.chan = None if n == 0 or n > 4 else n - 1; s.m.canvas.refresh()
    def cur(s): n = s.l.currentRow() - 5; return n if 0 <= n < len(s.m.doc.channels) else None
    def ed(s, f):
        if s.m.doc is None: return
        with s.m.doc.edit("Kanäle|Channels"): f(s.m.doc)
        s.m.after_edit(False); s.fill()
    def save(s):
        if s.m.doc is not None and s.m.doc.sel is not None: s.ed(lambda d: d.channels.append((T("Auswahl|Selection") + f" {len(d.channels) + 1}", d.sel.copy())))
        else: s.m.hint(T("Es gibt keine Auswahl.|There is no selection."))
    def load(s):
        n = s.cur()
        if n is not None: s.ed(lambda d: setattr(d, "sel", d.channels[n][1].copy())); return
        k = s.l.currentRow()
        if 1 <= k <= 4: s.ed(lambda d: setattr(d, "sel", fromf((lambda a: a[..., k - 1])((lambda a: np.dstack([lin2srgb(a[..., :3]), a[..., 3]]) if d.linear else a)(d.flat())), np.uint8)))
    def dup(s): n = s.cur(); (s.ed(lambda d: d.channels.append((d.channels[n][0] + T(" Kopie| copy"), d.channels[n][1].copy()))) if n is not None else None)
    def inv(s): n = s.cur(); (s.ed(lambda d: d.channels.__setitem__(n, (d.channels[n][0], 255 - d.channels[n][1]))) if n is not None else None)
    def rm(s): n = s.cur(); (s.ed(lambda d: d.channels.pop(n)) if n is not None else None)
class Library(QWidget):
    """Makro-Bibliothek; Doppelklick wendet an"""
    def __init__(s, m, kind):
        super().__init__(); s.m = m; s.kind = kind; L = QVBoxLayout(s); L.setContentsMargins(4, 4, 4, 4); s.q = QLineEdit(); s.q.setPlaceholderText(T("Suchen …|Search …")); s.q.textChanged.connect(s.flt); L.addWidget(s.q); s.t = QTreeWidget(); s.t.setHeaderHidden(True); s.t.itemDoubleClicked.connect(s.run); s.t.setIndentation(12); L.addWidget(s.t, 1); h = QHBoxLayout(); b = QPushButton(T("Anwenden|Apply")); b.clicked.connect(lambda: s.run(s.t.currentItem())); h.addWidget(b, 1)
        if kind == "macro":
            s.rec = QPushButton("● " + T("Aufnahme|Record")); s.rec.setCheckable(True); s.rec.toggled.connect(m.record); h.addWidget(s.rec); b = tb("trash", "Eigenes Makro löschen|Delete own macro", s.rm); h.addWidget(b)
        L.addLayout(h); s.fill()
    def fill(s):
        s.t.clear(); it = lambda n, d: (lambda i: (i.setData(0, Qt.UserRole, d), i)[1])(QTreeWidgetItem([T(n)]))
        if s.kind == "astro":
            for c, ms in astro.CATS: r = QTreeWidgetItem([f"{T(c)}  ({len(ms)})"]); r.addChildren([it(n, n) for n, _ in ms]); s.t.addTopLevelItem(r)
            s.t.topLevelItem(0).setExpanded(True)
        else:
            for c, ms in MACROS: r = QTreeWidgetItem([T(c)]); r.addChildren([it(n, st) for n, st in ms]); s.t.addTopLevelItem(r); r.setExpanded(True)
            r = QTreeWidgetItem([T("Eigene|Own")]); s.t.addTopLevelItem(r); d = s.m.macrodir
            for f in sorted(os.listdir(d)):
                if f.endswith(".rtmacro"):
                    try: n, st = cmds.macro_load(os.path.join(d, f)); i = it(n, st); i.setData(0, Qt.UserRole + 1, os.path.join(d, f)); r.addChild(i)
                    except Exception: pass
            r.setExpanded(True)
    def flt(s, t):
        for i in range(s.t.topLevelItemCount()):
            r = s.t.topLevelItem(i); n = 0
            for j in range(r.childCount()): c = r.child(j); h = t.lower() not in c.text(0).lower(); c.setHidden(h); n += not h
            r.setHidden(n == 0 and bool(t)); (r.setExpanded(True) if t else None)
    def run(s, i, *_):
        if i is None or i.data(0, Qt.UserRole) is None or s.m.doc is None: return
        d = i.data(0, Qt.UserRole)
        if s.kind == "astro": s.m.astro(d)
        else: s.m.macro(d, i.text(0))
    def rm(s):
        i = s.t.currentItem(); f = i.data(0, Qt.UserRole + 1) if i else None
        if f and QMessageBox.question(s, T("Makro löschen|Delete macro"), i.text(0) + "?") == QMessageBox.Yes: os.remove(f); s.fill()
A_ = lambda op, **p: ["add_adj", dict(op=op, params=p)]
F_ = lambda op, **p: ["add_flt", dict(op=op, params=p)]
def _c(m=((0, 0), (1, 1)), r=((0, 0), (1, 1)), g=((0, 0), (1, 1)), b=((0, 0), (1, 1))): return {k: [list(q) for q in v] for k, v in zip("MRGB", (m, r, g, b))}
MACROS = [("Bildstile|Looks", [("Film warm|Warm film", [A_("curves", curve=_c(((0, .04), (.25, .22), (.75, .8), (1, .97)), b=((0, .05), (1, .92)))), A_("vibrance", v=.2, s=-.08), F_("addnoise", amt=.06)]), ("Kino Türkis & Orange|Teal & orange", [A_("splittone", hh=35., hs=.45, sh=195., ss=.5), A_("brightcon", c=.2)]), ("Matt|Matte", [A_("curves", curve=_c(((0, .1), (.3, .3), (1, .95)))), A_("vibrance", s=-.15)]), ("Schwarzweiß kräftig|Punchy black & white", [A_("bw", r=.6, y=.7, g=.4, c=.2, b=0., m=.6), A_("brightcon", c=.4), F_("clarity", amt=.4)]), ("Silberglanz|Bleach bypass", [A_("vibrance", s=-.5), A_("brightcon", c=.5)]), ("Alte Aufnahme|Vintage", [A_("curves", curve=_c(r=((0, .06), (.5, .55), (1, 1)), b=((0, .12), (1, .85)))), F_("vignette", amt=-.9)]), ("Nachtblau|Night blue", [A_("exposure", ev=-1.), A_("wb", temp=-.6), F_("vignette", amt=-1.2)]), ("Goldene Stunde|Golden hour", [A_("wb", temp=.35), F_("glow", r=40., thr=.6, amt=.35), A_("vibrance", v=.3)])]),
 ("Korrektur|Correction", [("Automatik: Tonwerte + Klarheit|Auto: levels + clarity", [["auto", dict(what="levels")], F_("clarity", amt=.25), A_("vibrance", v=.2)]), ("Landschaft|Landscape", [A_("shadhigh", sh=.35, hi=-.35), F_("clarity", amt=.35), F_("haze", amt=.35), A_("vibrance", v=.4)]), ("Porträt weich|Soft portrait", [F_("clarity", amt=-.25), A_("shadhigh", sh=.2, hi=-.1), F_("glow", amt=.2, r=30.)]), ("Schärfen fürs Web|Sharpen for web", [F_("usm", r=.7, amt=.7)]), ("Dunst entfernen|Dehaze", [F_("haze", amt=.6)])])]
