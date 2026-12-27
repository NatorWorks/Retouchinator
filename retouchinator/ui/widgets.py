"""Bedienelemente: Regler, Kurven, Verlaeufe, Farbwahl, Histogramm; Regler werden automatisch aus der Parameterbeschreibung gebaut"""
import copy, math
from PySide6.QtWidgets import *
from PySide6.QtGui import *
from PySide6.QtCore import *
from ..core.base import *
from . import theme
def qcol(c): return QColor.fromRgbF(*[float(min(max(x, 0), 1)) for x in list(c)[:4]])
class Slider(QWidget):
    changed = Signal(float); done = Signal()
    def __init__(s, label, lo, hi, val, integer=False, dec=None, log=False):
        super().__init__(); s.lo, s.hi, s.int, s.d = lo, hi, integer, val; g = QGridLayout(s); g.setContentsMargins(0, 1, 0, 1); g.setSpacing(2); s.lb = QLabel(label); s.sl = QSlider(Qt.Horizontal); s.sl.setRange(0, 1000); s.log = log or (lo >= 0 and hi / max(lo, .5) > 80 and not integer); s.sp = QSpinBox() if integer else QDoubleSpinBox(); s.sp.setRange(lo, hi); s.sp.setButtonSymbols(QAbstractSpinBox.NoButtons); s.sp.setFixedWidth(62); s.sp.setAlignment(Qt.AlignRight); s.sp.setKeyboardTracking(False); s.sp.setAccessibleName(label); s.sl.setAccessibleName(label)
        if not integer: s.sp.setDecimals(dec if dec is not None else 1 if hi - lo > 50 else 2 if hi - lo > .2 else 4); s.sp.setSingleStep((hi - lo) / 100)
        g.addWidget(s.lb, 0, 0); g.addWidget(s.sp, 0, 1); g.addWidget(s.sl, 1, 0, 1, 2); s.set(val); s.sl.valueChanged.connect(s._sl); s.sp.valueChanged.connect(s._sp); s.sl.sliderReleased.connect(s.done); s.lb.setToolTip(T("Doppelklick: Standardwert|Double click: default")); s.lb.installEventFilter(s); s.sl.installEventFilter(s)
    def eventFilter(s, o, e):
        if e.type() == QEvent.MouseButtonDblClick: s.set(s.d); s.changed.emit(s.value()); s.done.emit(); return True
        if e.type() == QEvent.Wheel and o is s.sl and not s.sl.hasFocus(): e.ignore(); return True
        return False
    def _to(s, v): t = (v - s.lo) / max(s.hi - s.lo, 1e-9); return t ** (1 / 3) if s.log else t
    def _fr(s, t): t = t**3 if s.log else t; return s.lo + t * (s.hi - s.lo)
    def value(s): return s.sp.value()
    def set(s, v):
        for w in (s.sl, s.sp): w.blockSignals(True)
        s.sp.setValue(int(v) if s.int else float(v)); s.sl.setValue(int(round(s._to(float(v)) * 1000)))
        for w in (s.sl, s.sp): w.blockSignals(False)
    def _sl(s, i): v = s._fr(i / 1000); s.sp.blockSignals(True); s.sp.setValue(int(round(v)) if s.int else v); s.sp.blockSignals(False); s.changed.emit(s.value()); (s.done.emit() if not s.sl.isSliderDown() else None)
    def _sp(s, v): s.sl.blockSignals(True); s.sl.setValue(int(round(s._to(float(v)) * 1000))); s.sl.blockSignals(False); s.changed.emit(s.value()); s.done.emit()
class ColourButton(QPushButton):
    changed = Signal(list)
    def __init__(s, col): super().__init__(); s.setFixedHeight(24); s.set(col); s.clicked.connect(s._pick)
    def set(s, c): s.col = list(c); s.setStyleSheet(f"background:{qcol(c).name()};border:1px solid #111;border-radius:4px"); s.setToolTip(qcol(c).name())
    def _pick(s):
        c = QColorDialog.getColor(qcol(s.col), s.window(), T("Farbe wählen|Choose colour"), QColorDialog.ShowAlphaChannel if len(s.col) > 3 else QColorDialog.ColorDialogOption(0))
        if c.isValid(): s.set([c.redF(), c.greenF(), c.blueF()] + ([c.alphaF()] if len(s.col) > 3 else [])); s.changed.emit(s.col)
class CurveEdit(QWidget):
    changed = Signal(dict); done = Signal()
    COL = {"M": "#e2e4e8", "R": "#ff6b5e", "G": "#6bd36b", "B": "#6ba4ff"}
    def __init__(s, val): super().__init__(); s.v = copy.deepcopy(val); s.ch = "M"; s.sel = None; s.hist = None; s.setMinimumHeight(210); s.setCursor(Qt.CrossCursor); s.setFocusPolicy(Qt.ClickFocus)
    def sizeHint(s): return QSize(230, 230)
    def _r(s): return QRectF(8, 8, s.width() - 16, s.height() - 16)
    def _p(s, x, y): r = s._r(); return QPointF(r.x() + x * r.width(), r.bottom() - y * r.height())
    def _i(s, p): r = s._r(); return min(max((p.x() - r.x()) / r.width(), 0), 1), min(max((r.bottom() - p.y()) / r.height(), 0), 1)
    def paintEvent(s, e):
        q = QPainter(s); q.setRenderHint(QPainter.Antialiasing); r = s._r(); q.fillRect(r, QColor(theme.BG)); q.setPen(QColor("#42464e"))
        if s.hist is not None:
            h = s.hist[{"M": 3, "R": 0, "G": 1, "B": 2}[s.ch]]; m = max(float(np.sort(h)[-4]), 1); pp = QPainterPath(r.bottomLeft()); [pp.lineTo(r.x() + i / 255 * r.width(), r.bottom() - min(h[i] / m, 1) * r.height() * .85) for i in range(256)]; pp.lineTo(r.bottomRight()); q.fillPath(pp, QColor(130, 138, 150, 60))
        for i in range(5): q.drawLine(s._p(i / 4, 0), s._p(i / 4, 1)); q.drawLine(s._p(0, i / 4), s._p(1, i / 4))
        for c in ("R", "G", "B", "M"):
            if c != s.ch and is_id(s.v[c]): continue
            t = spline(s.v[c], 129); pp = QPainterPath(s._p(0, t[0])); [pp.lineTo(s._p(i / 128, t[i])) for i in range(1, 129)]; k = QColor(s.COL[c]); k.setAlpha(255 if c == s.ch else 90); q.setPen(QPen(k, 2 if c == s.ch else 1)); q.drawPath(pp)
        for i, (x, y) in enumerate(s.v[s.ch]): q.setPen(QPen(QColor(s.COL[s.ch]), 1.5)); q.setBrush(QColor(theme.ACC) if i == s.sel else QColor(theme.PAN)); q.drawEllipse(s._p(x, y), 4.5, 4.5)
    def _hit(s, p): d = [(QLineF(s._p(*k), p).length(), i) for i, k in enumerate(s.v[s.ch])]; m = min(d) if d else (99, 0); return m[1] if m[0] < 11 else None
    def mousePressEvent(s, e):
        i = s._hit(e.position()); P_ = s.v[s.ch]
        if e.button() == Qt.RightButton:
            if i is not None and 0 < i < len(P_) - 1: P_.pop(i); s.sel = None; s._em(True)
            return
        if i is None: x, y = s._i(e.position()); P_.append([x, y]); P_.sort(); i = P_.index([x, y])
        s.sel = i; s._em()
    def mouseMoveEvent(s, e):
        if s.sel is None or not e.buttons() & Qt.LeftButton: return
        x, y = s._i(e.position()); P_ = s.v[s.ch]; i = s.sel; lo = P_[i - 1][0] + .004 if i else 0; hi = P_[i + 1][0] - .004 if i < len(P_) - 1 else 1; P_[i] = [min(max(x, lo), hi), y]; s._em()
    def mouseReleaseEvent(s, e): s.done.emit()
    def keyPressEvent(s, e):
        if e.key() in (Qt.Key_Delete, Qt.Key_Backspace) and s.sel and 0 < s.sel < len(s.v[s.ch]) - 1: s.v[s.ch].pop(s.sel); s.sel = None; s._em(True)
        else: super().keyPressEvent(e)
    def _em(s, d=False): s.update(); s.changed.emit(copy.deepcopy(s.v)); (s.done.emit() if d else None)
    def setch(s, c): s.ch = c; s.sel = None; s.update()
    def reset(s): s.v[s.ch] = [[0, 0], [1, 1]]; s.sel = None; s._em(True)
class GradEdit(QWidget):
    changed = Signal(list); done = Signal()
    def __init__(s, v): super().__init__(); s.v = copy.deepcopy(v); s.sel = 0; s.setFixedHeight(46); s.setToolTip(T("Klick: Stopp setzen · Doppelklick: Farbe · Rechtsklick: entfernen|Click: add stop · double click: colour · right click: remove"))
    def _x(s, t): return 8 + t * (s.width() - 16)
    def paintEvent(s, e):
        q = QPainter(s); q.setRenderHint(QPainter.Antialiasing); g = QLinearGradient(8, 0, s.width() - 8, 0); [g.setColorAt(min(max(p, 0), 1), qcol(c)) for p, c in s.v]; q.fillRect(QRectF(8, 4, s.width() - 16, 22), g)
        for i, (p, c) in enumerate(s.v): x = s._x(p); q.setBrush(qcol(c)); q.setPen(QPen(QColor(theme.ACC if i == s.sel else "#ddd"), 2)); q.drawPolygon(QPolygonF([QPointF(x, 27), QPointF(x + 6, 34), QPointF(x + 6, 42), QPointF(x - 6, 42), QPointF(x - 6, 34)]))
    def _hit(s, x): d = min((abs(s._x(p) - x), i) for i, (p, _) in enumerate(s.v)); return d[1] if d[0] < 9 else None
    def mousePressEvent(s, e):
        i = s._hit(e.position().x())
        if e.button() == Qt.RightButton:
            if i is not None and len(s.v) > 2: s.v.pop(i); s.sel = 0; s._em(); s.done.emit()
            return
        if i is None: t = min(max((e.position().x() - 8) / max(s.width() - 16, 1), 0), 1); c = [float(z) for z in pick(np.array([t], F), grad_table(s.v))[0]]; s.v.append([t, c]); i = len(s.v) - 1
        s.sel = i; s._em()
    def mouseMoveEvent(s, e):
        if e.buttons() & Qt.LeftButton: s.v[s.sel][0] = min(max((e.position().x() - 8) / max(s.width() - 16, 1), 0), 1); s._em()
    def mouseReleaseEvent(s, e): s.done.emit()
    def mouseDoubleClickEvent(s, e):
        i = s._hit(e.position().x())
        if i is None: return
        c = QColorDialog.getColor(qcol(s.v[i][1]), s.window(), "", QColorDialog.ShowAlphaChannel)
        if c.isValid(): s.v[i][1] = [c.redF(), c.greenF(), c.blueF(), c.alphaF()]; s._em(); s.done.emit()
    def _em(s): s.update(); s.changed.emit(copy.deepcopy(sorted(s.v, key=lambda q: q[0])))
class HueCurve(QWidget):
    """Farbtonkurve: waagerecht der Farbkreis, senkrecht die Aenderung; Klick setzt Punkte, Rechtsklick entfernt sie"""
    changed = Signal(dict); done = Signal()
    def __init__(s, v): super().__init__(); s.v = copy.deepcopy(v); s.ch = "S"; s.sel = None; s.setMinimumHeight(170); s.setFocusPolicy(Qt.ClickFocus); s.setToolTip(T("Klick: Punkt setzen und ziehen · Rechtsklick: Punkt entfernen|Click: add and drag a point · right click: remove"))
    def _r(s): return QRectF(8, 8, s.width() - 16, s.height() - 16)
    def _p(s, x, y): r = s._r(); return QPointF(r.x() + x * r.width(), r.bottom() - y * r.height())
    def pts(s): return [p for p in s.v[s.ch] if not (p[0] in (0, 1) and p[1] == .5)]
    def paintEvent(s, e):
        from ..core.adjust import hue_curve
        q = QPainter(s); q.setRenderHint(QPainter.Antialiasing); r = s._r(); g = QLinearGradient(r.left(), 0, r.right(), 0); [g.setColorAt(i / 12, QColor.fromHsvF(i / 12 % 1, .75, .55)) for i in range(13)]; q.fillRect(r, g); q.fillRect(r, QColor(20, 22, 26, 120)); q.setPen(QPen(QColor(255, 255, 255, 90), 1, Qt.DashLine)); q.drawLine(s._p(0, .5), s._p(1, .5))
        t = hue_curve(s.v[s.ch], 241) / 2 + .5; pp = QPainterPath(s._p(0, t[0])); [pp.lineTo(s._p(i / 240, t[i])) for i in range(1, 241)]; q.setPen(QPen(QColor("white"), 2)); q.drawPath(pp)
        for p in s.pts(): q.setBrush(QColor(theme.ACC) if p is s.sel else QColor(theme.PAN)); q.drawEllipse(s._p(*p), 5, 5)
    def mousePressEvent(s, e):
        r = s._r(); x = min(max((e.position().x() - r.x()) / r.width(), 0), .999); y = min(max((r.bottom() - e.position().y()) / r.height(), 0), 1); h = min(((QLineF(s._p(*p), e.position()).length(), i) for i, p in enumerate(s.pts())), default=(99, 0)); P_ = s.pts()
        if e.button() == Qt.RightButton:
            if h[0] < 12: P_.pop(h[1]); s.v[s.ch] = P_ or [[0, .5], [1, .5]]; s.sel = None; s._em(); s.done.emit()
            return
        if h[0] < 12: s.sel = P_[h[1]]
        else: s.sel = [x, y]; P_.append(s.sel); P_.sort()
        s.v[s.ch] = P_; s._em()
    def mouseMoveEvent(s, e):
        if s.sel is None or not e.buttons() & Qt.LeftButton: return
        r = s._r(); s.sel[0] = min(max((e.position().x() - r.x()) / r.width(), .001), .999); y = min(max((r.bottom() - e.position().y()) / r.height(), 0), 1); s.sel[1] = .5001 if abs(y - .5) < .02 else y; s.v[s.ch].sort(); s._em()
    def mouseReleaseEvent(s, e): s.done.emit()
    def _em(s): s.update(); s.changed.emit(copy.deepcopy(s.v))
    def setch(s, c): s.ch = c; s.sel = None; s.update()
    def reset(s): s.v[s.ch] = [[0, .5], [1, .5]]; s.sel = None; s._em(); s.done.emit()
class Swatches(QWidget):
    """Farbfelder des Bildes; das angeklickte bekommt drei Regler"""
    changed = Signal(list); done = Signal()
    def __init__(s, v):
        super().__init__(); s.v = copy.deepcopy(v); s.i = 0; L = QVBoxLayout(s); L.setContentsMargins(0, 0, 0, 0); L.setSpacing(3); L.addWidget(QLabel(T("Farbe anklicken, dann verändern:|Click a colour, then change it:"))); s.h = QHBoxLayout(); s.h.setSpacing(4); L.addLayout(s.h); s.b = []; s.sl = []
        for i in range(len(v)): b = QPushButton(); b.setFixedHeight(34); b.setMinimumWidth(8); b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed); b.setCheckable(True); b.setAccessibleName(T("Farbe |Colour ") + str(i + 1)); b.clicked.connect(lambda _, i=i: s.pick(i)); s.h.addWidget(b); s.b.append(b)
        for j, (n, lo, hi) in enumerate((("Farbton|Hue", -180, 180), ("Sättigung|Saturation", -1, 1), ("Helligkeit|Lightness", -1, 1))): w = Slider(T(n), lo, hi, 0., False); w.d = 0.; w.changed.connect(lambda x, j=j: s._set(j, x)); w.done.connect(s.done); L.addWidget(w); s.sl.append(w); w.setEnabled(bool(v))
        s.show_()
    def show_(s):
        from ..core.adjust import swatches
        for i, (b, q) in enumerate(zip(s.b, s.v)):
            n = swatches(np.array(q[:3], F).reshape(1, 1, 3), dict(sw=[q], tol=.5), None)[0, 0]; h = lambda c: "#%02x%02x%02x" % tuple(int(min(max(float(z), 0), 1) * 255 + .5) for z in c); b.setChecked(i == s.i); b.setStyleSheet(f"QPushButton{{border:{3 if i == s.i else 1}px solid {theme.ACC if i == s.i else '#555'};border-radius:5px;min-width:8px;padding:0;background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {h(q[:3])},stop:.49 {h(q[:3])},stop:.5 {h(n)},stop:1 {h(n)})}}")
        if s.v: [(w.blockSignals(True), w.set(s.v[s.i][3 + j]), w.blockSignals(False)) for j, w in enumerate(s.sl)]
    def pick(s, i): s.i = i; s.show_()
    def _set(s, j, x):
        if s.v and s.v[s.i][3 + j] != x: s.v[s.i][3 + j] = x; s.show_(); s.changed.emit(copy.deepcopy(s.v))
    def set(s, v):
        if len(v) == len(s.v): s.v = copy.deepcopy(v); s.show_()
class ParamPanel(QWidget):
    """Regler fuer eine Parameterliste; changed(dict) bei jeder Bewegung, done() beim Loslassen"""
    changed = Signal(dict); done = Signal()
    def __init__(s, params, values, hist=None):
        super().__init__(); s.v = values; s.w = {}; L = QVBoxLayout(s); L.setContentsMargins(6, 4, 6, 4); L.setSpacing(3); s.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        for p in params:
            v = values.get(p.id, p.default); lb = T(p.label); em = lambda x, k=p.id: s._em(k, x); row = None
            if p.kind in ("float", "int"): w = Slider(lb, p.lo, p.hi, v, p.kind == "int"); w.d = p.default; w.changed.connect((lambda x, k=p.id: s._em(k, int(x))) if p.kind == "int" else em); w.done.connect(s.done); st = w.set
            elif p.kind == "bool": w = QCheckBox(lb); w.setChecked(bool(v)); w.toggled.connect(em); w.toggled.connect(lambda *_: s.done.emit()); st = w.setChecked
            elif p.kind == "choice":
                w = QComboBox(); [w.addItem(T(t), k) for k, t in p.opts]; w.setCurrentIndex(max(0, w.findData(v))); w.currentIndexChanged.connect(lambda i, w=w, k=p.id: (s._em(k, w.itemData(i)), s.done.emit())); w.setFocusPolicy(Qt.StrongFocus); w.wheelEvent = lambda e: e.ignore(); st = lambda v, w=w: w.setCurrentIndex(max(0, w.findData(v))); row = lb
            elif p.kind == "color": w = ColourButton(v); w.changed.connect(em); w.changed.connect(lambda *_: s.done.emit()); st = w.set; row = lb
            elif p.kind == "gradient": w = GradEdit(v); w.changed.connect(em); w.done.connect(s.done); st = lambda v, w=w: (setattr(w, "v", copy.deepcopy(v)), w.update())
            elif p.kind == "curve":
                w = QWidget(); c = CurveEdit(v); c.hist = hist; b = QHBoxLayout(); b.setSpacing(2); g = QButtonGroup(w)
                for k in "MRGB": q = QPushButton(T({"M": "Gesamt|Master", "R": "Rot|R", "G": "Grün|G", "B": "Blau|B"}[k])); q.setCheckable(True); q.setChecked(k == "M"); q.clicked.connect(lambda _, k=k, c=c: c.setch(k)); g.addButton(q); b.addWidget(q)
                q = QPushButton("↺"); q.setToolTip(T("Kurve zurücksetzen|Reset curve")); q.clicked.connect(c.reset); b.addWidget(q); z = QVBoxLayout(w); z.setContentsMargins(0, 0, 0, 0); z.addLayout(b); z.addWidget(c); c.changed.connect(em); c.done.connect(s.done); w.curve = c; st = lambda v, c=c: (setattr(c, "v", copy.deepcopy(v)), c.update())
            elif p.kind == "huecurve":
                w = QWidget(); c = HueCurve(v); b = QHBoxLayout(); b.setSpacing(2); g = QButtonGroup(w)
                for k, n in (("H", "Farbton|Hue"), ("S", "Sättigung|Saturation"), ("L", "Helligkeit|Lightness")): q = QPushButton(T(n)); q.setCheckable(True); q.setChecked(k == "S"); q.clicked.connect(lambda _, k=k, c=c: c.setch(k)); g.addButton(q); b.addWidget(q)
                q = QPushButton("↺"); q.setToolTip(T("Kurve zurücksetzen|Reset curve")); q.clicked.connect(c.reset); b.addWidget(q); z = QVBoxLayout(w); z.setContentsMargins(0, 0, 0, 0); z.addLayout(b); z.addWidget(c); c.changed.connect(em); c.done.connect(s.done); w.curve = c; st = lambda v, c=c: (setattr(c, "v", copy.deepcopy(v)), setattr(c, "sel", None), c.update()) if v != c.v else None
            elif p.kind == "swatches": w = Swatches(v); w.changed.connect(em); w.done.connect(s.done); st = w.set
            elif p.kind == "file":
                w = QPushButton(QFileInfo(v).fileName() or T("Datei wählen …|Choose file …")); st = lambda v, w=w: w.setText(QFileInfo(v).fileName() or "…"); row = lb
                def ch(_, w=w, p=p):
                    f, _ = QFileDialog.getOpenFileName(s.window(), T(p.label), "", " ".join(p.opts)); 
                    if f: w.setText(QFileInfo(f).fileName()); s._em(p.id, f); s.done.emit()
                w.clicked.connect(ch)
            elif p.kind == "text": w = QLineEdit(str(v)); w.editingFinished.connect(lambda w=w, k=p.id: (s._em(k, w.text()), s.done.emit()) if s.v.get(k) != w.text() else None); st = w.setText; row = lb
            elif p.kind == "matrix":
                w = QWidget(); g = QGridLayout(w); g.setContentsMargins(0, 0, 0, 0); g.setSpacing(2); c = []; n = int(len(v) ** .5)
                for i, x in enumerate(v): q = QDoubleSpinBox(); q.setRange(-99, 99); q.setButtonSymbols(QAbstractSpinBox.NoButtons); q.setValue(x); q.valueChanged.connect(lambda *_, k=p.id, c=c: (s._em(k, [z.value() for z in c]), s.done.emit())); c.append(q); g.addWidget(q, i // n, i % n)
                st = lambda v, c=c: [q.setValue(x) for q, x in zip(c, v)]
            elif p.kind == "points":
                w = QWidget(); b = QHBoxLayout(w); b.setContentsMargins(0, 0, 0, 0); t = QLabel(T("Punkte im Bild ziehen|Drag points in the image")); t.setStyleSheet(f"color:{theme.DIM}"); b.addWidget(t, 1); q = QPushButton("↺"); q.clicked.connect(lambda _, p=p: (s._em(p.id, copy.deepcopy(p.default)), s.done.emit())); b.addWidget(q); st = lambda v: None
                if p.id == "pts" and len(p.default) == 16:
                    c = QComboBox(); [c.addItem(f"{n}×{n}", n) for n in (3, 4, 5, 6, 8)]; c.setCurrentIndex(1); from ..core.filters import MESH0; c.activated.connect(lambda i, c=c, p=p: (s._em(p.id, MESH0(c.itemData(i))), s.done.emit())); b.addWidget(c)
            else: continue
            s.w[p.id] = (w, st)
            if row: h = QHBoxLayout(); q = QLabel(row); q.setBuddy(w); h.addWidget(q); h.addWidget(w, 1); L.addLayout(h); w.setAccessibleName(row)
            else: L.addWidget(w)
    def _em(s, k, v): s.v[k] = v; s.changed.emit({k: v})
    def load(s, values):
        s.blockSignals(True)
        for k, v in values.items():
            if k in s.w: s.w[k][1](v)
        s.blockSignals(False)
class ColourPanel(QWidget):
    changed = Signal(list)
    def __init__(s):
        super().__init__(); s.h, s.s, s.v = 0., 0., 0.; s.recent = []; s.setMinimumHeight(170); s.drag = None; L = QVBoxLayout(s); L.setContentsMargins(6, 136, 6, 4); h = QHBoxLayout(); s.hex = QLineEdit("#000000"); s.hex.setMaximumWidth(84); s.hex.setAccessibleName("Hex"); s.hex.editingFinished.connect(lambda: s.set(QColor(s.hex.text())) if QColor(s.hex.text()).isValid() else None); h.addWidget(s.hex); s.sw = [QPushButton() for _ in range(8)]; [(b.setFixedSize(18, 18), h.addWidget(b), b.clicked.connect(lambda _, i=i: s.set(QColor(*s.recent[i])) if i < len(s.recent) else None)) for i, b in enumerate(s.sw)]; h.addStretch(); L.addLayout(h)
    def col(s): c = QColor.fromHsvF(min(s.h, .9999), s.s, s.v); return [c.redF(), c.greenF(), c.blueF()]
    def set(s, c): c = QColor(c) if not isinstance(c, (list, tuple)) else qcol(c); h, a, v, _ = c.getHsvF(); s.h = h if h >= 0 else s.h; s.s, s.v = a, v; s._em()
    def _em(s): s.hex.setText(qcol(s.col()).name()); s.update(); s.changed.emit(s.col())
    def used(s):
        c = qcol(s.col()).getRgb()[:3]
        if c in s.recent: return
        s.recent = [c] + s.recent[:7]; [b.setStyleSheet(f"background:{QColor(*k).name()};border:1px solid #111;border-radius:3px;padding:0") for b, k in zip(s.sw, s.recent)]
    def _R(s): return QRectF(6, 6, s.width() - 40, 122), QRectF(s.width() - 26, 6, 18, 122)
    def paintEvent(s, e):
        q = QPainter(s); a, b = s._R(); g = QLinearGradient(a.topLeft(), a.topRight()); g.setColorAt(0, Qt.white); g.setColorAt(1, QColor.fromHsvF(min(s.h, .9999), 1, 1)); q.fillRect(a, g); g = QLinearGradient(a.topLeft(), a.bottomLeft()); g.setColorAt(0, QColor(0, 0, 0, 0)); g.setColorAt(1, Qt.black); q.fillRect(a, g); g = QLinearGradient(b.topLeft(), b.bottomLeft()); [g.setColorAt(i / 6, QColor.fromHsvF(i / 6 % 1, 1, 1)) for i in range(7)]; q.fillRect(b, g); q.setRenderHint(QPainter.Antialiasing); q.setPen(QPen(Qt.white if s.v < .6 else Qt.black, 2)); q.drawEllipse(QPointF(a.x() + s.s * a.width(), a.bottom() - s.v * a.height()), 5, 5); q.setPen(QPen(Qt.white, 2)); y = b.y() + s.h * b.height(); q.drawLine(QPointF(b.x() - 2, y), QPointF(b.right() + 2, y))
    def mousePressEvent(s, e): a, b = s._R(); s.drag = "a" if a.adjusted(-5, -5, 5, 5).contains(e.position()) else "b" if b.adjusted(-5, -5, 5, 5).contains(e.position()) else None; s.mouseMoveEvent(e)
    def mouseMoveEvent(s, e):
        a, b = s._R(); p = e.position(); k = lambda v: min(max(v, 0), 1)
        if s.drag == "a": s.s, s.v = k((p.x() - a.x()) / a.width()), k((a.bottom() - p.y()) / a.height()); s._em()
        elif s.drag == "b": s.h = k((p.y() - b.y()) / b.height()); s._em()
class Scope(QWidget):
    """Histogramm, Wellenform, RGB-Parade, Vektorskop"""
    def __init__(s): super().__init__(); s.im = None; s.h = None; s.mode = "hist"; s.setFixedHeight(118); s.setToolTip(T("Klick wechselt: Histogramm, Wellenform, Parade, Vektorskop|Click to switch: histogram, waveform, parade, vectorscope"))
    def mousePressEvent(s, e): m = ["hist", "wave", "parade", "vec"]; s.mode = m[(m.index(s.mode) + 1) % 4]; s._calc(); s.update()
    def set(s, rgb): s.a = rgb; s._calc(); s.update()
    def _calc(s):
        a = getattr(s, "a", None)
        if a is None or not a.size: return
        k = max(1, int(math.sqrt(a.shape[0] * a.shape[1] / 90000))); b = np.ascontiguousarray(a[::k, ::k]); l = cv2.cvtColor(b, cv2.COLOR_RGB2GRAY); s.h = [cv2.calcHist([x], [0], None, [256], [0, 256]).ravel() for x in (*cv2.split(b), l)]
        if s.mode == "hist": s.im = None; return
        o = np.zeros((128, 384, 3), F)
        if s.mode == "vec":
            y = cv2.cvtColor(b, cv2.COLOR_RGB2YCrCb).reshape(-1, 3); H = np.histogram2d(255 - y[:, 1], y[:, 2], bins=128, range=[[0, 256]] * 2)[0]; H = np.clip(np.sqrt(H / max(H.max(), 1)) * 2.5, 0, 1); o = np.zeros((128, 384, 3), F); o[:, 128:256] = H[..., None] * np.array([.6, 1, .7]); cv2.circle(o, (192, 64), 60, (.3, .3, .3), 1); cv2.line(o, (192, 64), (175, 12), (.45, .35, .25), 1)
        else:
            w = b.shape[1]
            for c in range(3):
                x = np.tile(np.arange(w), b.shape[0]); W = 128 if s.mode == "parade" else 384; H = np.histogram2d(255 - b[..., c].ravel(), x, bins=[128, W], range=[[0, 256], [0, w]])[0]; H = np.clip(np.sqrt(H / max(np.percentile(H, 99.8), 1)), 0, 1); o[:, (c * 128 if s.mode == "parade" else 0):(c * 128 if s.mode == "parade" else 0) + W, c] += H
        u = np.ascontiguousarray((clip01(o) * 255).astype(np.uint8)); s.im = QImage(u.data, 384, 128, 384 * 3, QImage.Format_RGB888).copy()
    def paintEvent(s, e):
        q = QPainter(s); r = QRectF(6, 4, s.width() - 12, s.height() - 8); q.fillRect(r, QColor(theme.BG))
        if s.im: q.setRenderHint(QPainter.SmoothPixmapTransform); q.drawImage(r, s.im); return
        if s.h is None: return
        q.setRenderHint(QPainter.Antialiasing); q.setCompositionMode(QPainter.CompositionMode_Plus); m = max(float(np.sort(np.concatenate([x[2:254] for x in s.h[:3]]))[-6]), 1)
        for h, c in zip(s.h, ("#b04038", "#3f9a45", "#3c66b8")):
            p = QPainterPath(r.bottomLeft()); [p.lineTo(r.x() + i / 255 * r.width(), r.bottom() - min(h[i] / m, 1) * (r.height() - 4)) for i in range(256)]; p.lineTo(r.bottomRight()); q.fillPath(p, QColor(c))
        q.setCompositionMode(QPainter.CompositionMode_SourceOver); t = sum(s.h[3]) or 1
        for i, x in ((0, r.x() + 4), (255, r.right() - 9)):
            if s.h[3][i] / t > .005: q.setBrush(QColor(theme.ACC)); q.setPen(Qt.NoPen); q.drawEllipse(QPointF(x + 2, r.y() + 7), 3.5, 3.5)
