"""Zeichenflaeche: rechnet im Hintergrund nur den sichtbaren Ausschnitt, erst grob, dann fein"""
import math, time, threading, traceback
from PySide6.QtWidgets import QWidget
from PySide6.QtGui import *
from PySide6.QtCore import *
from ..core.base import *
from ..core.doc import Cancel, fromf
from ..core import color, select
from . import theme
class Renderer(QThread):
    ready = Signal(object); failed = Signal(str)
    def __init__(s, c): super().__init__(); s.c = c; s.cv = threading.Condition(); s.job = None; s.patches = []; s.gen = 0; s.stop = False; s.osig = None; s.busy = False; s.tm = .05
    def post(s, doc, reg, lvl, before):
        with s.cv: s.gen += 1; s.job = (doc, reg, lvl, before, s.gen); s.patches = []; s.cv.notify()
    def patch(s, doc, r):
        with s.cv: s.patches.append((doc, r)); s.cv.notify()
    def run(s):
        while True:
            with s.cv:
                while not (s.job or s.patches or s.stop):
                    if s.over(): continue
                    s.busy = False; s.cv.wait()
                if s.stop: return
                job, s.job = s.job, None; pt = [] if job else s.patches; s.patches = s.patches if job else []; s.busy = True
            try:
                if job: s._full(*job)
                elif pt: s._patch(pt)
            except Cancel: pass
            except Exception as e: traceback.print_exc(); s.failed.emit(str(e))
    def over(s):
        """Leerlauf: Uebersicht des ganzen Bildes erneuern; sie liegt immer unter dem scharfen Ausschnitt"""
        d = s.c.doc
        if d is None or s.stop: return False
        k = (id(d), d.w, d.h, d.bits, tuple(l.sig() for l in d.layers), s.c.chan, s.c.gamut)
        if k == s.osig: return False
        g = s.gen; s.cv.release()
        try:
            l = 0
            while max(d.lsize(l)) > 1100: l += 1
            with d.lock:
                d.cancel = lambda: s.gen != g or s.stop or bool(s.patches)
                try: a = d.render(None, l)
                finally: d.cancel = None
            u, al = s.c.display(d, a); s.osig = k; s.ready.emit((d, (0, 0, *d.lsize(l)), l, u, al, "over"))
        except Cancel: pass
        except Exception: traceback.print_exc(); s.osig = k
        finally: s.cv.acquire()
        return True
    def _full(s, doc, reg, lvl, before, gen):
        chk = lambda: gen != s.gen or s.stop
        steps = [lvl] if s.tm < .18 else [lvl + 2, lvl]
        for l in steps:
            k = 2 ** (l - lvl); w, h = doc.lsize(l); r = (reg[0] // k, reg[1] // k, min(w, math.ceil(reg[2] / k)), min(h, math.ceil(reg[3] / k)))
            if r[2] <= r[0] or r[3] <= r[1]: continue
            t = time.time()
            with doc.lock:
                doc.cancel = chk
                try: a = doc.render(r, l, layers=doc.before() if before else None)
                finally: doc.cancel = None
            if chk(): return
            u, al = s.c.display(doc, a)
            if l == lvl: s.tm = time.time() - t
            s.ready.emit((doc, r, l, u, al, gen))
        if s.c.split is not None and not before:        # linke Haelfte des geteilten Vergleichs
            k = (id(doc), r, lvl, tuple(q.sig() for q in doc.before()), doc.w, doc.h)
            if k != s.c.bkey:
                with doc.lock:
                    doc.cancel = chk
                    try: a = doc.render(r, lvl, layers=doc.before())
                    finally: doc.cancel = None
                if chk(): return
                u, al = s.c.display(doc, a); s.c.bkey = k; s.ready.emit((doc, r, lvl, u, al, "split"))
    def _patch(s, pt):
        doc = pt[-1][0]; rs = [r for d, r in pt if d is doc]; b = s.c.base
        if b is None or b["doc"] is not doc: return
        l, B = b["lvl"], b["reg"]; pad = 2 + max([int((o.pad(q.params) if o.pad else 0)) for q in doc.walk() if q.kind == "flt" and (o := q.reg()) and not o.glob] or [0]); S = 2**l
        if any(q.kind == "flt" and q.reg() and q.reg().glob for q in doc.walk()): r = B
        else: r = (max(B[0], (min(x[0] for x in rs) - pad) // S), max(B[1], (min(x[1] for x in rs) - pad) // S), min(B[2], (max(x[2] for x in rs) + pad) // S + 1), min(B[3], (max(x[3] for x in rs) + pad) // S + 1))
        if r[2] <= r[0] or r[3] <= r[1]: return
        with doc.lock: a = doc.render(r, l)
        u, al = s.c.display(doc, a); s.ready.emit((doc, r, l, u, al, "patch"))
class Canvas(QWidget):
    info = Signal(str); rendered = Signal(object); viewChanged = Signal(); picked = Signal(list)
    def __init__(s, main):
        super().__init__(); s.main = main; s.doc = None; s.z = 1.; s.o = QPointF(0, 0); s.base = None; s.img = None; s.ov = None; s.tool = None; s.space = False; s.pan = None; s.mouse = None; s.before = False; s.chan = None; s.fitted = False; s.split = None; s.bimg = None; s.bkey = None; s.sdrag = False; s.quick = False; s.show_grid = False; s.show_rulers = True; s.gamut = False; s.ants = None; s.antk = None; s.ph = 0; s.setMouseTracking(True); s.setFocusPolicy(Qt.StrongFocus); s.setAttribute(Qt.WA_OpaquePaintEvent); s.setMinimumSize(300, 200); s.setAcceptDrops(True); s.setAccessibleName(T("Zeichenfläche|Canvas")); s.r = Renderer(s); s.r.ready.connect(s._ready); s.r.failed.connect(lambda m: s.info.emit(m)); s.r.start(); s.t = QTimer(s); s.t.timeout.connect(s._tick); s.t.start(180); s.deb = QTimer(s); s.deb.setSingleShot(True); s.deb.timeout.connect(s._post); s.tabp = None
    def shutdown(s):
        with s.r.cv: s.r.stop = True; s.r.gen += 1; s.r.cv.notify()
        s.r.wait(5000)
    # -- Dokument und Ansicht
    def set_doc(s, d):
        if s.doc is not None: s.doc.view = (s.z, QPointF(s.o), s.fitted)       # am Dokument selbst, nie ueber dessen Nummer: die wird nach dem Schliessen neu vergeben
        s.doc = d; s.base = s.img = s.ov = s.bimg = s.bkey = None; s.ants = None; s.antk = None
        v = getattr(d, "view", None)
        if v and not v[2]: s.z, s.o, s.fitted = v
        elif d is not None: s.fit()
        s.refresh(); s.update()
    def fit(s):
        if s.doc: m = 26; s.z = min((s.width() - m * 2) / s.doc.w, (s.height() - m * 2) / s.doc.h, 8.); s.z = max(s.z, .002); s.o = QPointF((s.width() - s.doc.w * s.z) / 2, (s.height() - s.doc.h * s.z) / 2); s.fitted = True; s.view()
    def zoom(s, z, at=None): s.fitted = False; at = at or QPointF(s.width() / 2, s.height() / 2); d = s.to_doc(at); s.z = min(max(z, .002), 64.); s.o = QPointF(at.x() - d.x() * s.z, at.y() - d.y() * s.z); s.view()
    def view(s): s.viewChanged.emit(); s.update(); s.deb.start(25)
    def to_doc(s, p): return QPointF((p.x() - s.o.x()) / s.z, (p.y() - s.o.y()) / s.z)
    def to_view(s, x, y): return QPointF(x * s.z + s.o.x(), y * s.z + s.o.y())
    def resizeEvent(s, e): (s.fit() if s.fitted and s.doc else s.view())      # eingepasstes Bild bleibt beim Vergroessern des Fensters eingepasst
    def lvl(s): r = s.devicePixelRatioF(); return max(0, int(math.floor(math.log2(1 / min(s.z * r, 1)) + .01)))
    def refresh(s): s.deb.stop(); s._post()
    def _post(s):
        if s.doc is None: return
        l = s.lvl(); S = 2**l; w, h = s.doc.lsize(l); a, b = s.to_doc(QPointF(0, 0)), s.to_doc(QPointF(s.width(), s.height())); m = 96; r = (max(0, int(a.x() / S) - m), max(0, int(a.y() / S) - m), min(w, int(b.x() / S) + m), min(h, int(b.y() / S) + m))
        if r[2] > r[0] and r[3] > r[1]: s.r.post(s.doc, r, l, s.before)
    def patch(s, r):
        if s.doc is not None and r: s.r.patch(s.doc, r)
    def display(s, d, a):
        """Dokumentwerte -> Bildschirm-sRGB 8 Bit"""
        c = a[..., :3]
        if d.linear: c = lin2srgb(c)
        elif d.icc: c = color.convert(c, d.icc, None)
        if s.gamut: k = ((c > .999).any(2), (c < .001).all(2))
        if s.chan is not None: c = np.repeat((a[..., 3] if s.chan == 3 else c[..., s.chan])[..., None], 3, 2)
        u = (np.clip(c, 0, 1) * 255 + .5).astype(np.uint8)
        if s.gamut: u[k[0]] = (255, 60, 60); u[k[1]] = (60, 90, 255)
        return u, (np.clip(a[..., 3], 0, 1) if s.chan is None else np.ones(a.shape[:2], F))
    def _ready(s, m):
        d, r, l, u, al, gen = m
        if d is not s.doc: return
        if al.min() < .999:
            yy, xx = np.ogrid[r[1]:r[3], r[0]:r[2]]; ck = np.where(((xx // 8 + yy // 8) & 1).astype(bool), 102, 76).astype(F)[..., None]; v = (u * al[..., None] + ck * (1 - al[..., None]) + .5).astype(np.uint8)
        else: v = u
        if gen == "over":
            v = np.ascontiguousarray(v).copy(); s.ov = (d, r, l, v, QImage(v.data, v.shape[1], v.shape[0], v.shape[1] * 3, QImage.Format_RGB888)); s.update(); return
        if gen == "split":
            v = np.ascontiguousarray(v).copy(); s.bimg = (d, r, l, v, QImage(v.data, v.shape[1], v.shape[0], v.shape[1] * 3, QImage.Format_RGB888)); s.update(); return
        if gen == "patch":
            b = s.base
            if b is None or b["lvl"] != l: return
            B = b["reg"]; x, y = r[0] - B[0], r[1] - B[1]
            if x < 0 or y < 0 or r[2] > B[2] or r[3] > B[3]: return
            b["v"][y:y + v.shape[0], x:x + v.shape[1]] = v; b["u"][y:y + v.shape[0], x:x + v.shape[1]] = u
        else:
            if gen != s.r.gen: return
            s.base = dict(doc=d, reg=r, lvl=l, v=np.ascontiguousarray(v).copy(), u=u); v = s.base["v"]; s.img = QImage(v.data, v.shape[1], v.shape[0], v.shape[1] * 3, QImage.Format_RGB888); s.rendered.emit(u)
        s.update()
    def covered(s):
        """deckt der gerechnete Ausschnitt die Ansicht in der richtigen Schaerfe ab?"""
        d, B = s.doc, s.base
        if d is None or B is None or B["doc"] is not d or B["lvl"] != s.lvl(): return False
        S = 2 ** B["lvl"]; r = B["reg"]; a, z = s.to_doc(QPointF(0, 0)), s.to_doc(QPointF(s.width(), s.height())); return r[0] * S <= max(0, a.x()) + S and r[1] * S <= max(0, a.y()) + S and r[2] * S >= min(d.w, z.x()) - S and r[3] * S >= min(d.h, z.y()) - S
    def _tick(s):
        # Waechter: fehlt etwas in der Ansicht und rechnet niemand, wird neu angefordert
        if s.doc is not None and s.isVisible() and s.pan is None and not s.deb.isActive() and not s.r.busy and not s.r.job and not s.covered():
            a, z = s.to_doc(QPointF(0, 0)), s.to_doc(QPointF(s.width(), s.height()))
            if z.x() > 0 and z.y() > 0 and a.x() < s.doc.w and a.y() < s.doc.h: s._post()
        if s.doc is not None and s.doc.sel is not None and s.isVisible(): s.ph = (s.ph + 1) % 8; s.update()
    # -- Zeichnen
    def paintEvent(s, e):
        q = QPainter(s); q.fillRect(s.rect(), QColor("#1f2125")); d = s.doc
        if d is None:
            q.setPen(QColor(theme.DIM)); f = q.font(); f.setPixelSize(16); q.setFont(f); q.drawText(s.rect(), Qt.AlignCenter, T("Bild hierher ziehen oder Strg+O drücken|Drop an image here or press Ctrl+O")); return
        if s.ov is not None and s.ov[0] is d and not s.before:
            S = 2 ** s.ov[2]; r = s.ov[1]; q.save(); q.setRenderHint(QPainter.SmoothPixmapTransform, True); q.setClipRect(QRectF(s.to_view(0, 0), s.to_view(d.w, d.h))); q.drawImage(QRectF(s.to_view(0, 0), s.to_view(r[2] * S, r[3] * S)), s.ov[4]); q.restore()
        if s.img is not None and s.base["doc"] is d:
            S = 2 ** s.base["lvl"]; r = s.base["reg"]; q.setRenderHint(QPainter.SmoothPixmapTransform, s.z < 2.5); full = QRectF(s.to_view(0, 0), s.to_view(d.w, d.h)); q.save(); q.setClipRect(full); q.drawImage(QRectF(s.to_view(r[0] * S, r[1] * S), s.to_view(r[2] * S, r[3] * S)), s.img); q.restore()
        if s.split is not None and not s.before:
            X = s.split * s.width(); f = q.font(); f.setPixelSize(13); f.setBold(True); q.setFont(f)
            if s.bimg is not None and s.bimg[0] is d: S = 2 ** s.bimg[2]; r = s.bimg[1]; q.save(); q.setClipRect(QRectF(s.to_view(0, 0), s.to_view(d.w, d.h)).intersected(QRectF(0, 0, X, s.height()))); q.drawImage(QRectF(s.to_view(r[0] * S, r[1] * S), s.to_view(r[2] * S, r[3] * S)), s.bimg[4]); q.restore()
            q.setPen(QPen(QColor("white"), 2)); q.drawLine(QPointF(X, 0), QPointF(X, s.height())); q.setBrush(QColor(theme.ACC)); q.setRenderHint(QPainter.Antialiasing); q.drawEllipse(QPointF(X, s.height() / 2), 11, 11); q.setBrush(Qt.NoBrush)
            for t, x in ((T("Vorher|Before"), X - 86), (T("Nachher|After"), X + 14)): q.fillRect(QRectF(x, 26, 72, 24), QColor(20, 22, 26, 190)); q.setPen(QColor("white")); q.drawText(QRectF(x, 26, 72, 24), Qt.AlignCenter, t)
        if s.show_grid and s.z > 6:
            q.setPen(QColor(128, 128, 128, 70)); a, b = s.to_doc(QPointF(0, 0)), s.to_doc(QPointF(s.width(), s.height())); [q.drawLine(s.to_view(x, max(0, a.y())), s.to_view(x, min(d.h, b.y()))) for x in range(max(0, int(a.x())), min(d.w, int(b.x()) + 1) + 1)]; [q.drawLine(s.to_view(max(0, a.x()), y), s.to_view(min(d.w, b.x()), y)) for y in range(max(0, int(a.y())), min(d.h, int(b.y()) + 1) + 1)]
        elif s.show_grid: q.setPen(QColor(255, 255, 255, 80)); [(q.drawLine(s.to_view(d.w * i / 3, 0), s.to_view(d.w * i / 3, d.h)), q.drawLine(s.to_view(0, d.h * i / 3), s.to_view(d.w, d.h * i / 3))) for i in (1, 2)]
        q.setRenderHint(QPainter.Antialiasing); q.setPen(QColor(90, 200, 255, 200)); [q.drawLine(*((s.to_view(v, -1e4), s.to_view(v, 1e5)) if o == "v" else (s.to_view(-1e4, v), s.to_view(1e5, v)))) for o, v in d.guides]
        if d.sel is not None: s._sel(q, d)
        if s.tool and s.isEnabled(): s.tool.paint(q)
        if s.show_rulers: s._rulers(q, d)
        if s.before: q.setPen(QColor(theme.ACC)); q.drawText(30, 40, T("Vorher|Before"))
    def _sel(s, q, d):
        l = min(s.lvl(), 4); k = (id(d.sel), l)
        if s.antk != k:
            s.antk = k; p = QPainterPath(); S = 2**l
            for c in select.outline(d.sel, 1 / S):
                if len(c) > 1: f = QPolygonF([QPointF((x + .5) * S, (y + .5) * S) for x, y in c.tolist()]); p.addPolygon(f); p.closeSubpath()
            s.ants = p; s.keep = d.sel
            if s.quick: w = cv2.resize(d.sel, None, fx=1 / S, fy=1 / S, interpolation=cv2.INTER_AREA) if S > 1 else d.sel; o = np.zeros((*w.shape, 4), np.uint8); o[..., 0] = 0; o[..., 2] = 150 - (w * .59).astype(np.uint8); o[..., 3] = o[..., 2]; s.qm = QImage(o.data, o.shape[1], o.shape[0], o.shape[1] * 4, QImage.Format_ARGB32_Premultiplied).copy()
        if s.quick and hasattr(s, "qm"): q.drawImage(QRectF(s.to_view(0, 0), s.to_view(d.w, d.h)), s.qm)
        q.save(); q.translate(s.o); q.scale(s.z, s.z)
        for c, o in ((QColor(0, 0, 0), 0), (QColor(255, 255, 255), 4)): pen = QPen(c, 0); pen.setDashPattern([4, 4]); pen.setDashOffset(s.ph + o); q.setPen(pen); q.setBrush(Qt.NoBrush); q.drawPath(s.ants)
        q.restore()
    def _rulers(s, q, d):
        q.setPen(Qt.NoPen); q.fillRect(0, 0, s.width(), 16, QColor(theme.BG)); q.fillRect(0, 0, 16, s.height(), QColor(theme.BG)); f = q.font(); f.setPixelSize(9); q.setFont(f); st = 10 ** math.ceil(math.log10(60 / s.z)); st = st / 5 if st * s.z > 300 else st / 2 if st * s.z > 150 else st; q.setPen(QColor(theme.DIM)); a, b = s.to_doc(QPointF(0, 0)), s.to_doc(QPointF(s.width(), s.height()))
        v = math.floor(a.x() / st) * st
        while v < b.x(): x = s.to_view(v, 0).x(); q.drawLine(QPointF(x, 0), QPointF(x, 16)); q.drawText(QPointF(x + 2, 10), f"{v:g}"); v += st
        v = math.floor(a.y() / st) * st
        while v < b.y(): y = s.to_view(0, v).y(); q.drawLine(QPointF(0, y), QPointF(16, y)); q.save(); q.translate(10, y + 2); q.rotate(90); q.drawText(0, 0, f"{v:g}"); q.restore(); v += st
        q.fillRect(0, 0, 16, 16, QColor(theme.BG))
    # -- Eingabe
    def _ev(s, e, kind, p=1.):
        pos = e.position(); s.mouse = pos; d = s.to_doc(pos)
        if s.tool is not None and s.doc is not None:
            try: getattr(s.tool, kind)(d.x(), d.y(), p, e)
            except Exception as x: s.tool.abort(); s.main.error(x)
    def tabletEvent(s, e):
        k = {QEvent.TabletPress: "press", QEvent.TabletMove: "move", QEvent.TabletRelease: "release"}.get(e.type())
        if k and not s.space: s.tabp = time.time(); s.main.eraser(e.pointerType() == QPointingDevice.PointerType.Eraser); s._ev(e, k if k != "move" or e.buttons() else "hover", max(e.pressure(), .01)); e.accept(); s.update()
        else: e.ignore()
    def mousePressEvent(s, e):
        s.setFocus()
        if s.tabp and time.time() - s.tabp < .4: return
        if s.split is not None and s.doc and e.button() == Qt.LeftButton and abs(e.position().x() - s.split * s.width()) < 9: s.sdrag = True; return
        if s.show_rulers and s.doc and (e.position().x() < 16 or e.position().y() < 16) and e.button() == Qt.LeftButton: s.drag_guide = "v" if e.position().x() < 16 else "h"; return
        if e.button() == Qt.MiddleButton or s.space: s.pan = (e.position(), QPointF(s.o)); s.setCursor(Qt.ClosedHandCursor); return
        if s.doc is not None: s._ev(e, "press"); s.update()
    def mouseMoveEvent(s, e):
        if s.sdrag: s.split = min(max(e.position().x() / max(s.width(), 1), .02), .98); s.update(); return
        if s.pan: s.fitted = False; s.o = s.pan[1] + e.position() - s.pan[0]; s.view(); return
        s.mouse = e.position()
        if s.doc is not None:
            d = s.to_doc(e.position()); t = f"X {d.x():.0f}  Y {d.y():.0f}"; b = s.base
            if b: S = 2 ** b["lvl"]; x, y = int(d.x() / S) - b["reg"][0], int(d.y() / S) - b["reg"][1]; t += "   RGB %d %d %d" % tuple(b["u"][y, x]) if 0 <= y < b["u"].shape[0] and 0 <= x < b["u"].shape[1] else ""
            s.info.emit(t)
            if not (s.tabp and time.time() - s.tabp < .4): s._ev(e, "move" if e.buttons() & (Qt.LeftButton | Qt.RightButton) else "hover")
        s.update()
    def mouseReleaseEvent(s, e):
        if s.sdrag: s.sdrag = False; return
        if getattr(s, "drag_guide", None):
            d = s.to_doc(e.position()); v = d.x() if s.drag_guide == "v" else d.y()
            if 0 < v < (s.doc.w if s.drag_guide == "v" else s.doc.h): s.doc.guides.append((s.drag_guide, round(v)))
            s.drag_guide = None; s.update(); return
        if s.pan: s.pan = None; s.setCursor(Qt.OpenHandCursor if s.space else (s.tool.cursor if s.tool else Qt.ArrowCursor)); return
        if s.tabp and time.time() - s.tabp < .4: return
        if s.doc is not None: s._ev(e, "release"); s.update()
    def mouseDoubleClickEvent(s, e):
        if s.doc is not None: s._ev(e, "dbl"); s.update()
    def leaveEvent(s, e): s.mouse = None; s.update()
    def wheelEvent(s, e):
        d = e.angleDelta(); m = e.modifiers()
        if s.doc is None: return
        if m & Qt.AltModifier and s.main.brush_size_step(d.x() or d.y()): return
        s.fitted = False
        if m & Qt.ShiftModifier: s.o += QPointF(d.y() + d.x(), 0) * .6; s.view()
        elif e.source() == Qt.MouseEventSynthesizedBySystem and not m & Qt.ControlModifier: s.o += QPointF(e.pixelDelta()); s.view()
        else: s.zoom(s.z * 1.0016 ** d.y(), e.position())
    def event(s, e):
        if e.type() == QEvent.NativeGesture and e.gestureType() == Qt.ZoomNativeGesture: s.zoom(s.z * (1 + e.value()), e.position()); return True
        return super().event(e)
    def keyPressEvent(s, e):
        if e.key() == Qt.Key_Space and not e.isAutoRepeat(): s.space = True; s.setCursor(Qt.OpenHandCursor); return
        if s.tool and s.doc is not None and s.tool.key(e): s.update(); return
        super().keyPressEvent(e)
    def keyReleaseEvent(s, e):
        if e.key() == Qt.Key_Space and not e.isAutoRepeat(): s.space = False; s.setCursor(s.tool.cursor if s.tool else Qt.ArrowCursor); return
        super().keyReleaseEvent(e)
    def dragEnterEvent(s, e): (e.acceptProposedAction() if e.mimeData().hasUrls() else None)
    def dropEvent(s, e): s.main.drop([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])
