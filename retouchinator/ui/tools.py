"""Werkzeuge der Zeichenflaeche"""
import math, copy
from PySide6.QtGui import *
from PySide6.QtCore import *
from PySide6.QtWidgets import QInputDialog, QMenu
from ..core.base import *
from ..core.doc import *
from ..core import paint as pt, select, vector, ai, cmds
from ..core.filters import MESH0
from . import theme
ACC = QColor(theme.ACC)
class Tool:
    """opts: Reglerbeschreibung fuer die Werkzeugleiste"""
    id = label = icon = ""; keyc = ""; cursor = Qt.CrossCursor; opts = []; grp = "Foto"
    def __init__(s, m): s.m = m; s.v = {p.id: copy.deepcopy(p.default) for p in s.opts}; s.a = s.b = None
    c = property(lambda s: s.m.canvas); d = property(lambda s: s.m.canvas.doc)
    def on(s): s.c.setCursor(s.cursor)
    def off(s): s.abort()
    def abort(s): s.a = s.b = None
    def press(s, x, y, p, e): pass
    def move(s, x, y, p, e): pass
    def release(s, x, y, p, e): pass
    def hover(s, x, y, p, e): pass
    def dbl(s, x, y, p, e): s.press(x, y, p, e)
    def paint(s, q): pass
    def key(s, e): return False
    def changed(s): s.c.update()
    def lay(s): return s.d.find(s.d.active)
def pen(q, w=1.5, col=ACC, dash=None): k = QPen(QColor(col), w); k.setCosmetic(True); (k.setDashPattern(dash) if dash else None); q.setPen(k)
class Hand(Tool): 
    id, label, icon, keyc, cursor = "hand", "Ansicht verschieben|Pan", "hand", "H", Qt.OpenHandCursor
    def press(s, x, y, p, e): s.a = (e.position(), QPointF(s.c.o)); s.c.setCursor(Qt.ClosedHandCursor)
    def move(s, x, y, p, e):
        if s.a: s.c.fitted = False; s.c.o = s.a[1] + e.position() - s.a[0]; s.c.view()
    def release(s, *_): s.a = None; s.c.setCursor(s.cursor)
class Zoom(Tool):
    id, label, icon, keyc = "zoom", "Zoom", "zoom", "Z"
    def press(s, x, y, p, e): s.c.zoom(s.c.z * (.5 if e.modifiers() & Qt.AltModifier or e.button() == Qt.RightButton else 2), e.position())
class Picker(Tool):
    id, label, icon, keyc = "picker", "Farbpipette|Colour picker", "picker", "I"
    def press(s, x, y, p, e): s.move(x, y, p, e)
    def move(s, x, y, p, e):
        if 0 <= x < s.d.w and 0 <= y < s.d.h: r = s.d.render((int(x), int(y), int(x) + 1, int(y) + 1)); s.m.colour.set([float(v) for v in clip01(lin2srgb(r[..., :3]) if s.d.linear else r[..., :3])[0, 0]])
class Handles:
    """Verschiebbare Punkte fuer Filter mit Mittelpunkt oder Gitter"""
    def pts(s, l):
        d = s.d
        if l is None or l.kind not in ("flt", "fill"): return []
        if l.kind == "fill": return [("ga", *(l.M @ [*l.vec["a"], 1])), ("gb", *(l.M @ [*l.vec["b"], 1]))] if l.vec.get("type") != "solid" else []
        if "pins" in l.params: return [(i, q[2] * d.w, q[3] * d.h) for i, q in enumerate(l.params["pins"])]
        if "pts" in l.params: return [(i, x * d.w, y * d.h) for i, (x, y) in enumerate(l.params["pts"])]
        return [("c", l.params["cx"] * d.w, l.params["cy"] * d.h)] if "cx" in l.params else []
    def grab(s, x, y):
        k = [(math.hypot(px - x, py - y) * s.c.z, i) for i, px, py in s.pts(s.lay())]; m = min(k, key=lambda t: t[0], default=None); return m[1] if m and m[0] < 12 else None
    def drag(s, i, x, y):
        l, d = s.lay(), s.d
        if i in ("ga", "gb"): v = inv(l.M) @ [x, y, 1]; s.m.live(l, lambda: l.vec.__setitem__(i[1], [float(v[0]), float(v[1])])); return
        if i == "c": s.m.live(l, lambda: l.params.update(cx=min(max(x / d.w, 0), 1), cy=min(max(y / d.h, 0), 1)))
        elif "pins" in l.params: s.m.live(l, lambda: l.params["pins"].__setitem__(i, [*l.params["pins"][i][:2], x / d.w, y / d.h]))
        else: s.m.live(l, lambda: l.params["pts"].__setitem__(i, [x / d.w, y / d.h]))
    def paint_h(s, q):
        l = s.lay(); P_ = s.pts(l)
        if not P_: return
        V = [s.c.to_view(x, y) for _, x, y in P_]; pen(q, 1)
        if l.kind == "flt" and "pts" in l.params:
            n = 2 if len(V) == 4 else int(round(len(V) ** .5))
            if len(V) == 4: q.drawPolygon(QPolygonF(V))
            else: [q.drawPolyline(QPolygonF(V[j * n:j * n + n])) for j in range(n)]; [q.drawPolyline(QPolygonF(V[i::n])) for i in range(n)]
        elif len(V) == 2: q.drawLine(V[0], V[1])
        q.setBrush(QColor(theme.PAN)); pen(q, 2); [q.drawEllipse(v, 5, 5) for v in V]; q.setBrush(Qt.NoBrush)
class Move(Tool, Handles):
    id, label, icon, keyc, cursor = "move", "Verschieben & Transformieren|Move & transform", "move", "V", Qt.ArrowCursor
    opts = [P("auto", "Ebene per Klick wählen|Auto-select layer", False, kind="bool")]
    def box(s):
        l = s.lay()
        if l is None or l.kind in ("adj", "flt", "fill"): return None
        if l.kind == "group": b = s.d.bounds(l); return np.array([[b[0], b[1]], [b[2], b[1]], [b[2], b[3]], [b[0], b[3]]], float)
        r = (0, 0, *l.px.a.shape[1::-1]) if l.kind == "pixel" else vector.local_bounds(l); return (l.M @ np.array([[r[0], r[2], r[2], r[0]], [r[1], r[1], r[3], r[3]], [1, 1, 1, 1]], float)).T
    def hs(s): b = s.box(); return None if b is None else [b[0], (b[0] + b[1]) / 2, b[1], (b[1] + b[2]) / 2, b[2], (b[2] + b[3]) / 2, b[3], (b[3] + b[0]) / 2]
    def press(s, x, y, p, e):
        g = s.grab(x, y)
        if g is not None: s.a = ("pt", g); return
        H = s.hs(); s.a = None
        if H is not None:
            for i, h in enumerate(H):
                if math.hypot(h[0] - x, h[1] - y) * s.c.z < 9: s.a = ("sc", i, H)
            t = (H[1] + (H[1] - H[5]) / max(np.linalg.norm(H[1] - H[5]), 1e-6) * 26 / s.c.z)
            if math.hypot(t[0] - x, t[1] - y) * s.c.z < 10: s.a = ("rot", (H[0] + H[4]) / 2)
        if s.a is None:
            if s.v["auto"]:
                for l in reversed(s.d.layers):
                    if l.visible and l.kind not in ("adj", "flt") and s.d.source(l, (int(x), int(y), int(x) + 1, int(y) + 1), 0)[0, 0, 3] > .1: s.d.active = l.id; s.m.refresh_layers(); break
            s.a = ("mv",)
        l = s.lay()
        if l is None or l.locked: s.a = None; return
        s.st = (x, y); s.M0 = {q.id: (q, q.M.copy(), [m.M.copy() for m in q.masks]) for g in [l] + ([z for z in s.d.walk() if z.link and z.link == l.link] if l.link else []) for q in g.walk()}
    def move(s, x, y, p, e):
        if not s.a: return
        if s.a[0] == "pt": s.drag(s.a[1], x, y); return
        x0, y0 = s.st; sh = e.modifiers() & Qt.ShiftModifier; l = s.lay()
        if s.a[0] == "mv": dx, dy = round(x - x0), round(y - y0); (dx, dy) = ((dx, 0) if abs(dx) > abs(dy) else (0, dy)) if sh else (dx, dy); A = np.array([[1, 0, dx], [0, 1, dy]], float)
        elif s.a[0] == "rot": c = s.a[1]; t = math.atan2(y - c[1], x - c[0]) - math.atan2(y0 - c[1], x0 - c[0]); t = round(t / (math.pi / 12)) * math.pi / 12 if sh else t; A = np.array([[math.cos(t), -math.sin(t), c[0] - c[0] * math.cos(t) + c[1] * math.sin(t)], [math.sin(t), math.cos(t), c[1] - c[0] * math.sin(t) - c[1] * math.cos(t)]])
        else:
            i, H = s.a[1], s.a[2]; o = (H[0] + H[4]) / 2 if e.modifiers() & Qt.AltModifier else H[(i + 4) % 8]; u = H[2] - H[0]; v = H[6] - H[0]; B = np.column_stack([u, v])
            if abs(np.linalg.det(B)) < 1e-6: return
            I = np.linalg.inv(B); a = I @ (H[i] - o); b = I @ (np.array([x, y]) - o); sx = b[0] / a[0] if abs(a[0]) > .01 else 1; sy = b[1] / a[1] if abs(a[1]) > .01 else 1
            if i % 2 == 0 and not sh: sx = sy = max(sx, sy, key=abs)
            sx, sy = [math.copysign(max(abs(z), .01), z) for z in (sx, sy)]; Q = B @ np.diag([sx, sy]) @ I; A = np.column_stack([Q, o - Q @ o])
        def f():
            for q, M, ms in s.M0.values():
                q.M = mul(A, M); q.touch()
                for m, z in zip(q.masks, ms): m.M = mul(A, z)
        s.m.live(l, f, "Transformieren|Transform", ["transform", dict(m=A.tolist())])
    def release(s, *_): s.a = None; s.m.commit()
    def key(s, e):
        k = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}.get(e.key())
        if not k or s.lay() is None: return False
        n = 10 if e.modifiers() & Qt.ShiftModifier else 1; s.m.cmd("transform", m=[[1, 0, k[0] * n], [0, 1, k[1] * n]]); return True
    def dbl(s, x, y, p, e):
        l = s.lay()
        if l and l.kind == "text": s.m.set_tool("text"); s.m.tool.edit(l)
        elif l and "raw" in l.aux: s.m.redevelop()
    def paint(s, q):
        s.paint_h(q); H = s.hs()
        if H is None: return
        V = [s.c.to_view(*h) for h in H]; pen(q, 1, "#7ab8ff"); q.drawPolygon(QPolygonF(V[::2])); d = V[1] - V[5]; n = max(math.hypot(d.x(), d.y()), 1); t = V[1] + d * (26 / n); q.drawLine(V[1], t); q.setBrush(QColor("white")); [q.drawRect(QRectF(v.x() - 4, v.y() - 4, 8, 8)) for v in V]; q.drawEllipse(t, 5, 5); q.setBrush(Qt.NoBrush)
class Crop(Tool):
    id, label, icon, keyc = "crop", "Freistellen|Crop", "crop", "C"
    opts = [P("ratio", "Verhältnis|Ratio", "free", kind="choice", opts=[("free", "Frei|Free"), ("orig", "Original"), ("1:1", "1:1"), ("3:2", "3:2"), ("4:3", "4:3"), ("16:9", "16:9"), ("5:4", "5:4"), ("2:3", "2:3"), ("3:4", "3:4"), ("9:16", "9:16"), ("1.414:1", "DIN A")]), P("ang", "Ausrichten °|Straighten °", 0., -45, 45), P("grid", "Raster|Overlay", "third", kind="choice", opts=[("third", "Drittel|Thirds"), ("gold", "Goldener Schnitt|Golden ratio"), ("diag", "Diagonal"), ("none", "Aus|None")])]
    def on(s): super().on(); s.r = [0, 0, s.d.w, s.d.h] if s.d else None; s.m.hint(T("Enter: übernehmen · Esc: abbrechen|Enter: apply · Esc: cancel"))
    def changed(s):
        if s.r and s.v["ratio"] != "free": x, y, w, h = s.r; k = s.rat(); cx, cy = x + w / 2, y + h / 2; w2 = min(w, h * k); h2 = w2 / k; s.r = [cx - w2 / 2, cy - h2 / 2, w2, h2]
        s.c.update()
    def rat(s): v = s.v["ratio"]; return s.d.w / s.d.h if v == "orig" else float(v.split(":")[0]) / float(v.split(":")[1])
    def press(s, x, y, p, e):
        if s.r is None: s.on()
        X, Y, w, h = s.r; t = 12 / s.c.z; L, R, U, B = abs(x - X) < t, abs(x - X - w) < t, abs(y - Y) < t, abs(y - Y - h) < t; iny, inx = Y - t < y < Y + h + t, X - t < x < X + w + t
        if (L or R) and iny or (U or B) and inx: s.a = ("e", L, R, U, B)
        elif X < x < X + w and Y < y < Y + h: s.a = ("m", x - X, y - Y)
        else: s.a = ("n", x, y)
    def move(s, x, y, p, e):
        if not s.a: return
        X, Y, w, h = s.r
        if s.a[0] == "m": s.r[:2] = [x - s.a[1], y - s.a[2]]; return
        if s.a[0] == "n": a, b = s.a[1:]; n = [min(a, x), min(b, y), max(abs(x - a), 4), max(abs(y - b), 4)]
        else:
            _, L, R, U, B = s.a; n = [X, Y, w, h]
            if L: n[0] = min(x, X + w - 4); n[2] = X + w - n[0]
            if R: n[2] = max(4, x - X)
            if U: n[1] = min(y, Y + h - 4); n[3] = Y + h - n[1]
            if B: n[3] = max(4, y - Y)
        if s.v["ratio"] != "free":
            k = s.rat(); o = list(n)
            if s.a[0] == "e" and (s.a[3] or s.a[4]) and not (s.a[1] or s.a[2]): n[2] = n[3] * k
            else:
                n[3] = n[2] / k
                if s.a[0] == "e" and s.a[3]: n[1] = o[1] + o[3] - n[3]
        s.r = n
    def release(s, *_): s.a = None
    def dbl(s, *_): s.apply()
    def apply(s): x, y, w, h = s.r; s.m.cmd("crop", x=x, y=y, w=w, h=h, ang=s.v["ang"]); s.v["ang"] = 0.; s.r = [0, 0, s.d.w, s.d.h]; s.m.tool_opts(); s.c.fit(); s.m.refresh_all()
    def key(s, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter): s.apply(); return True
        if e.key() == Qt.Key_Escape: s.r = [0, 0, s.d.w, s.d.h]; s.v["ang"] = 0.; s.m.tool_opts(); return True
        return False
    def paint(s, q):
        if not s.r: return
        x, y, w, h = s.r; c = s.c.to_view(x + w / 2, y + h / 2); r = QRectF(-w * s.c.z / 2, -h * s.c.z / 2, w * s.c.z, h * s.c.z); o = QPainterPath(); o.addRect(QRectF(s.c.rect())); i = QPainterPath(); i.addRect(r); tr = QTransform().translate(c.x(), c.y()).rotate(s.v["ang"]); q.fillPath(o.subtracted(tr.map(i)), QColor(0, 0, 0, 140)); q.save(); q.setTransform(tr, True); pen(q, 1.5, "white"); q.drawRect(r); pen(q, .7, QColor(255, 255, 255, 130)); f = {"third": (1 / 3, 2 / 3), "gold": (.382, .618)}.get(s.v["grid"], ())
        [(q.drawLine(QPointF(r.x() + r.width() * k, r.y()), QPointF(r.x() + r.width() * k, r.bottom())), q.drawLine(QPointF(r.x(), r.y() + r.height() * k), QPointF(r.right(), r.y() + r.height() * k))) for k in f]
        if s.v["grid"] == "diag": q.drawLine(r.topLeft(), r.bottomRight()); q.drawLine(r.topRight(), r.bottomLeft())
        q.restore()
SM = [P("mode", "Modus|Mode", "new", kind="choice", opts=[("new", "Neu|New"), ("add", "Hinzufügen (Umschalt)|Add (Shift)"), ("sub", "Abziehen (Alt)|Subtract (Alt)"), ("int", "Schnittmenge|Intersect")])]
class SelTool(Tool):
    def mode(s, e): m = e.modifiers(); return "int" if m & Qt.ShiftModifier and m & Qt.AltModifier else "add" if m & Qt.ShiftModifier else "sub" if m & Qt.AltModifier else s.v["mode"]
    def put(s, m, e_mode, name="Auswahl|Selection"):
        with s.d.edit(name): n = select.comb(s.d.sel, m, e_mode); s.d.sel = n if n is not None and n.any() else None
        s.m.after_edit(False)
    def flat(s):
        k = (tuple(l.sig() for l in s.d.layers), s.d.w, s.d.h, s.d.bits)
        if getattr(s, "fk", None) != k: a = s.d.flat(); s.fa = clip01(lin2srgb(a[..., :3]) if s.d.linear else a[..., :3]); s.fk = k
        return s.fa
    def off(s): super().off(); s.fk = None; s.fa = None
class Rect(SelTool):
    id, label, icon, keyc, opts = "rect", "Rechteckauswahl|Rectangular marquee", "rect", "M", SM; fn = staticmethod(select.rect)
    def press(s, x, y, p, e): s.a = s.b = (x, y); s.k = s.mode(e)
    def move(s, x, y, p, e):
        if s.a:
            s.b = (x, y)
            if e.modifiers() & Qt.ControlModifier: w = max(abs(x - s.a[0]), abs(y - s.a[1])); s.b = (s.a[0] + math.copysign(w, x - s.a[0]), s.a[1] + math.copysign(w, y - s.a[1]))
    def release(s, *_):
        if s.a and abs(s.a[0] - s.b[0]) + abs(s.a[1] - s.b[1]) > 2: s.put(s.fn(s.d, *s.a, *s.b), s.k)
        elif s.a and s.k == "new" and s.d.sel is not None: s.m.cmd("sel", what="none")
        s.a = None
    def paint(s, q):
        if s.a: pen(q, 1.2, "white", [4, 3]); r = QRectF(s.c.to_view(*s.a), s.c.to_view(*s.b)).normalized(); (q.drawEllipse if s.id == "ellipse" else q.drawRect)(r)
class Ell(Rect): id, label, icon, keyc = "ellipse", "Ellipsenauswahl|Elliptical marquee", "ellipse", "Shift+M"; fn = staticmethod(select.ellipse)
class Lasso(SelTool):
    id, label, icon, keyc, opts = "lasso", "Lasso", "lasso", "L", SM
    def press(s, x, y, p, e): s.a = [(x, y)]; s.k = s.mode(e)
    def move(s, x, y, p, e): (s.a.append((x, y)) if s.a else None)
    def release(s, *_): (s.put(select.poly(s.d, s.a), s.k) if s.a and len(s.a) > 3 else None); s.a = None
    def paint(s, q):
        if s.a: pen(q, 1.2, "white", [4, 3]); q.drawPolyline(QPolygonF([s.c.to_view(*p) for p in s.a]))
class Poly(SelTool):
    id, label, icon, keyc, opts = "poly", "Polygon-Lasso|Polygonal lasso", "poly", "Shift+L", SM; mag = False
    def press(s, x, y, p, e):
        if not s.a: s.a = [(x, y)]; s.k = s.mode(e); s.t = (x, y); s.m.hint(T("Klicken: Punkt · Doppelklick/Enter: schließen · Rück: letzter Punkt weg|Click: point · double click/Enter: close · Backspace: remove last")); return
        if len(s.a) > 2 and math.hypot(x - s.a[0][0], y - s.a[0][1]) * s.c.z < 9: s.fin(); return
        s.a += s.seg(s.a[-1], (x, y))
    def seg(s, a, b):
        if not s.mag: return [b]
        f = s.flat(); q = lambda p: (int(min(max(p[0], 0), s.d.w - 1)), int(min(max(p[1], 0), s.d.h - 1))); a, b = q(a), q(b); k = max(1, int(math.hypot(a[0] - b[0], a[1] - b[1]) / 400)); r = select.magnetic(f if k == 1 else f[::k, ::k], (a[0] // k, a[1] // k), (min(b[0] // k, (s.d.w - 1) // k), min(b[1] // k, (s.d.h - 1) // k))); return [(x * k, y * k) for x, y in r[1:]] + ([b] if k > 1 else [])
    def hover(s, x, y, p, e): s.t = (x, y)
    move = hover
    def dbl(s, *_): s.fin()
    def fin(s):
        if s.a and len(s.a) > 2:
            if s.mag: s.a += s.seg(s.a[-1], s.a[0])
            s.put(select.poly(s.d, s.a), s.k)
        s.a = None
    def key(s, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and s.a: s.fin(); return True
        if e.key() == Qt.Key_Escape and s.a: s.a = None; return True
        if e.key() == Qt.Key_Backspace and s.a: s.a = s.a[:-1] if not s.mag else s.a[:max(1, len(s.a) - 40)]; return True
        return False
    def paint(s, q):
        if s.a: pen(q, 1.4, "white", [4, 3]); q.drawPolyline(QPolygonF([s.c.to_view(*p) for p in s.a + [s.t]]))
class Magnet(Poly): id, label, icon, keyc = "magnet", "Magnetisches Lasso|Magnetic lasso", "magnet", ""; mag = True
class Wand(SelTool):
    id, label, icon, keyc, opts = "wand", "Zauberstab (Flutauswahl)|Flood select", "wand", "W", SM + [P("tol", "Toleranz %|Tolerance %", 12., 0, 100), P("cont", "Zusammenhängend|Contiguous", True, kind="bool")]
    def press(s, x, y, p, e):
        if 0 <= x < s.d.w and 0 <= y < s.d.h: s.put(select.flood(s.flat(), int(x), int(y), s.v["tol"] / 100, s.v["cont"]), s.mode(e))
class ObjSel(SelTool):
    id, label, icon, keyc, opts = "object", "KI-Objektauswahl (Klick oder Rahmen)|AI object selection (click or box)", "object", "O", SM
    def off(s): super().off(); s.sam = None
    def press(s, x, y, p, e): s.a = s.b = (x, y); s.k = s.mode(e)
    def move(s, x, y, p, e): s.b = (x, y) if s.a else None
    def release(s, x, y, p, e):
        if not s.a: return
        a, b = s.a, s.b or s.a; s.a = None; k = s.k; bx = None; pts = [(*a, 1)]
        if math.hypot(a[0] - b[0], a[1] - b[1]) * s.c.z > 8: bx = (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])); pts = []
        s.ask(pts, bx, k)
    def ask(s, pts, bx, k):
        f = s.flat(); key = s.fk
        def work(prog):
            if getattr(s, "sk", None) != key or getattr(s, "sam", None) is None: s.sam = ai.Sam(f); s.sk = key
            return fromf(s.sam.mask(pts, bx), np.uint8)
        s.m.job(T("Objekt wird erkannt …|Detecting object …"), work, lambda m: s.put(m, k, "KI-Objektauswahl|AI object selection"))
    def paint(s, q):
        if s.a and s.b: pen(q, 1.4); q.drawRect(QRectF(s.c.to_view(*s.a), s.c.to_view(*s.b)).normalized())
class BrushTool(Tool):
    op = "paint"; cursor = Qt.BlankCursor; name = "Pinsel|Brush"; opts = []; big = True
    def b(s): return s.m.brush
    b_ = property(lambda s: s.m.brush)
    def __init__(s, m): super().__init__(m); s.s = None
    def target(s):
        l = s.lay()
        if l is None: raise ValueError(T("Keine Ebene ausgewählt.|No layer selected."))
        m = s.m.mask_target(l)
        if m is None and l.kind in ("adj", "flt") and s.op in ("paint", "erase"):
            m = next((q for q in l.masks if q.type == "pixel"), None)
            if m is None: s.m.cmd("mask", type="pixel", invert=False); l = s.lay(); m = l.masks[-1]
        return l, m
    def kw(s): return {}
    def press(s, x, y, p, e):
        if e.button() == Qt.RightButton: return
        if e.modifiers() & Qt.AltModifier and s.op in ("paint", "pixel", "recolour"): s.m.tools["picker"].press(x, y, p, e); return
        s.m.commit(); l, m = s.target(); s.last = getattr(s, "last", None); b = copy.copy(s.b_); s.s = pt.Stroke(s.d, l, "erase" if s.m.eras and s.op == "paint" else s.op, b, s.m.colour.col(), mask=m, **s.kw()); s.m.colour.used()
        if e.modifiers() & Qt.ShiftModifier and s.last: s.s.point(*s.last, 1.)
        s.upd(s.s.point(x, y, p))
    def upd(s, r):
        if r and s.s.op != "mark": s.d.hot = s.d.active; s.c.patch(r)
    def move(s, x, y, p, e):
        if s.s: s.upd(s.s.point(x, y, p))
    def release(s, x, y, p, e):
        if s.s:
            q, s.s = s.s, None; s.last = (x, y); b = q.end(s.name); s.done(q, b); s.m.after_edit(False, patch=(b[0] + q.ox, b[1] + q.oy, b[2] + q.ox, b[3] + q.oy) if b and q.op != "mark" else None)
    def done(s, q, b): pass
    def abort(s):
        if s.s:
            q, s.s = s.s, None
            try: q.end(ok=False)
            except Exception: pass
            s.m.after_edit()
    def paint(s, q):
        if s.s and s.s.op == "mark" and len(s.s.pts): k = QPen(QColor(255, 60, 60, 110), s.b_.size * s.c.z, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin); q.setPen(k); V = [s.c.to_view(*p) for p in s.s.pts]; q.drawPolyline(QPolygonF(V + V[-1:]))
        if s.c.mouse is not None: r = s.b_.size * s.c.z / 2; q.setBrush(Qt.NoBrush); [(pen(q, 1, c), q.drawEllipse(s.c.mouse, max(r + o, 1), max(r + o, 1))) for c, o in (("black", 1), ("white", 0))]
def bt(id_, label_, icon_, key_, name_, op_=None, opts_=(), **k): return type(id_, (BrushTool,), dict(id=id_, label=label_, icon=icon_, keyc=key_, name=name_, op=op_ or id_, opts=list(opts_), **k))
RNG = [P("rng", "Bereich|Range", "mid", kind="choice", opts=[("sh", "Schatten|Shadows"), ("mid", "Mitteltöne|Midtones"), ("hi", "Lichter|Highlights"), ("all", "Alle|All")])]
class Dodge(bt("dodge", "Abwedeln|Dodge", "dodge", "D", "Abwedeln|Dodge", opts_=RNG)):
    def kw(s): return dict(rng=s.v["rng"])
class Burn(bt("burn", "Nachbelichten|Burn", "burn", "Shift+D", "Nachbelichten|Burn", opts_=RNG)):
    def kw(s): return dict(rng=s.v["rng"])
class Sponge(bt("sponge", "Schwamm|Sponge", "sponge", "", "Schwamm|Sponge", opts_=[P("m", "Wirkung|Effect", "sponge", kind="choice", opts=[("sponge", "Sättigen|Saturate"), ("desat", "Entsättigen|Desaturate")])])):
    def press(s, *a): s.op = s.v["m"]; super().press(*a)
class BgErase(bt("bgerase", "Hintergrund-Radierer|Background eraser", "bgerase", "", "Hintergrund radieren|Background erase", opts_=[P("tol", "Toleranz %|Tolerance %", 18., 1, 100)])):
    def kw(s): return dict(tol=s.v["tol"] / 100)
class Undo(bt("undo", "Protokollpinsel|Undo brush", "undo", "", "Protokollpinsel|Undo brush")):
    def kw(s):
        i = min(max(s.m.history_src, 0), len(s.d.undo) - 1); a = pt.layer_at(s.d, i, s.lay().id) if s.d.undo else None
        if a is None: raise ValueError(T("Zu diesem Protokollschritt gab es die Ebene noch nicht. Quelle im Protokoll per Rechtsklick wählen.|The layer did not exist at that history step. Choose the source by right-clicking in the history."))
        if s.lay().px.a.shape != a.shape: pt.prepare(s.d, s.lay())
        return dict(src=a)
class Clone(bt("clone", "Kopierstempel|Clone", "clone", "S", "Kopierstempel|Clone", opts_=[P("al", "Ausgerichtet|Aligned", True, kind="bool"), P("all", "Alle Ebenen|All layers", False, kind="bool")])):
    src = None; of = None
    def press(s, x, y, p, e):
        if e.modifiers() & Qt.AltModifier: s.src = (x, y); s.of = None; s.m.hint(T("Quelle gesetzt|Source set")); return
        if s.src is None: raise ValueError(T("Zuerst mit Alt+Klick die Quelle festlegen.|First set the source with Alt+click."))
        if s.of is None or not s.v["al"]: s.of = (s.src[0] - x, s.src[1] - y)
        super().press(x, y, p, e)
    def kw(s): return dict(off=s.of, src_img=s.d.flat() if s.v["all"] else None)
    def paint(s, q):
        super().paint(q); p = None
        if s.of and s.c.mouse is not None: m = s.c.to_doc(s.c.mouse); p = s.c.to_view(m.x() + s.of[0], m.y() + s.of[1])
        elif s.src: p = s.c.to_view(*s.src)
        if p: pen(q, 1.5); q.drawLine(p + QPointF(-7, 0), p + QPointF(7, 0)); q.drawLine(p + QPointF(0, -7), p + QPointF(0, 7))
class Heal(Clone): id, label, icon, keyc, name, op = "heal", "Reparaturpinsel|Healing brush", "heal", "J", "Reparaturpinsel|Healing", "heal"; src = None; of = None
class Inpaint(bt("inpaint", "KI-Entfernen-Pinsel (Objekt übermalen)|AI inpainting brush (paint over object)", "inpaint", "K", "KI-Entfernen|AI inpainting", "mark", opts_=[P("new", "Auf neue Ebene|On new layer", False, kind="bool")])):
    def target(s):
        l = s.lay()
        if l is None: raise ValueError(T("Keine Ebene ausgewählt.|No layer selected."))
        t = Layer("pixel", px=Buf(np.zeros((s.d.h, s.d.w, 4), np.uint8))); return t, None
    def release(s, x, y, p, e):
        if not s.s: return
        q, s.s = s.s, None; m = q.cov.copy(); q.end(ok=False); m = fromf(clip01(m * 4), np.uint8); new = s.v["new"] or s.lay().kind != "pixel"; d = s.d
        def work(prog):
            with d.edit("KI-Entfernen|AI inpainting"):
                old, d.sel = d.sel, m if d.sel is None else np.minimum(m, d.sel)
                if d.sel.any(): cmds.CMD["ai_fill"][1](d, new=new, prog=prog)
                d.sel = old
        s.m.job(T("Stelle wird aufgefüllt …|Filling area …"), work, lambda _: s.m.after_edit())
class Patch(SelTool):
    id, label, icon, opts = "patch", "Ausbessern (Auswahl auf saubere Stelle ziehen)|Patch (drag selection to clean area)", "patch", []
    def press(s, x, y, p, e):
        if s.d.sel is not None and 0 <= x < s.d.w and 0 <= y < s.d.h and s.d.sel[int(y), int(x)] > 40: s.a = ("mv", x, y); s.b = (x, y)
        else: s.a = [(x, y)]; s.m.hint(T("Bereich umranden, dann in den Bereich klicken und auf eine saubere Stelle ziehen|Outline the area, then drag it onto a clean area"))
    def move(s, x, y, p, e):
        if s.a and s.a[0] == "mv": s.b = (x, y)
        elif s.a: s.a.append((x, y))
    def release(s, x, y, p, e):
        a, s.a = s.a, None
        if not a: return
        if a[0] != "mv": (s.put(select.poly(s.d, a), "new") if len(a) > 3 else None); return
        l = s.lay(); d = s.d; b = pt.Brush(size=10); st = pt.Stroke(d, l, "heal", b, off=(x - a[1], y - a[2]))
        try: st.cov[:] = 0; ys, xs = np.nonzero(d.sel); st.cov[-st.oy:-st.oy + d.h, -st.ox:-st.ox + d.w] = 1; st.box = (int(xs.min()) - st.ox, int(ys.min()) - st.oy, int(xs.max()) + 1 - st.ox, int(ys.max()) + 1 - st.oy); st._apply(st.box); st.end("Ausbessern|Patch")
        except BaseException: st.end(ok=False) if st.d._open is st.e else None; raise
        s.m.after_edit()
    def paint(s, q):
        if s.a and s.a[0] == "mv": pen(q, 1.5); q.save(); q.translate(s.c.to_view(s.b[0] - s.a[1], s.b[1] - s.a[2])); q.scale(s.c.z, s.c.z); (q.drawPath(s.c.ants) if s.c.ants else None); q.restore()
        elif s.a: Lasso.paint(s, q)
class RedEye(BrushTool):
    id, label, icon, name = "redeye", "Rote Augen entfernen|Red eye removal", "redeye", "Rote Augen|Red eye"
    def press(s, x, y, p, e):
        with s.d.edit(s.name): cmds.pix(s.d); pt.redeye(s.d, s.lay(), x, y, s.b_.size / 2)
        s.m.after_edit()
class Fill(SelTool):
    id, label, icon, keyc, opts = "fill", "Farbeimer|Flood fill", "fill", "G", [P("tol", "Toleranz %|Tolerance %", 12., 0, 100), P("cont", "Zusammenhängend|Contiguous", True, kind="bool"), P("er", "Löschen statt füllen|Erase instead of fill", False, kind="bool")]
    def press(s, x, y, p, e):
        d = s.d
        if not (0 <= x < d.w and 0 <= y < d.h): return
        m = select.flood(s.flat(), int(x), int(y), s.v["tol"] / 100, s.v["cont"])
        with d.edit(s.label):
            old = d.sel; d.sel = m if old is None else np.minimum(m, old); (cmds.CMD["clear"][1](d) if s.v["er"] else cmds.CMD["fill"][1](d, col=s.m.colour.col())); d.sel = old
        s.m.after_edit()
class Grad(Tool, Handles):
    id, label, icon, keyc = "gradient", "Verlauf|Gradient", "gradient", "Shift+G"
    opts = [P("t", "Art|Type", "linear", kind="choice", opts=[("linear", "Linear"), ("radial", "Radial"), ("conical", "Konisch|Conical"), ("bilinear", "Raute|Diamond")]), P("tr", "Farbe → transparent|Colour → transparent", False, kind="bool")]
    def press(s, x, y, p, e):
        g = s.grab(x, y); s.a = ("pt", g) if g is not None else ("n", x, y); s.b = (x, y)
    def move(s, x, y, p, e):
        if s.a and s.a[0] == "pt": s.drag(s.a[1], x, y)
        elif s.a: s.b = (x, y)
    def release(s, x, y, p, e):
        a, s.a = s.a, None
        if not a or a[0] == "pt": s.m.commit(); return
        if math.hypot(x - a[1], y - a[2]) < 3: return
        l = s.lay(); m = s.m.mask_target(l) if l else None; d = s.d
        if m is not None:   # Verlauf direkt in die Maske
            with d.edit("Maskenverlauf|Mask gradient"): pt.prepare_mask(d, m); X, Y = np.meshgrid(np.arange(d.w, dtype=F), np.arange(d.h, dtype=F)); from ..core.doc import gradient; v = gradient(dict(type=s.v["t"], a=a[1:], b=(x, y), g=[[0, [1, 1, 1]], [1, [0, 0, 0]]]), X, Y)[..., 0]; m.px = Buf(fromf(v, np.uint8)); m.ver = next(pt._ver)
        else:
            c = s.m.colour.col(); c2 = c + [0.] if s.v["tr"] else [1., 1., 1., 1.]
            with d.edit(s.label): n = Layer("fill", T("Verlauf|Gradient"), vec=dict(type=s.v["t"], a=[a[1], a[2]], b=[x, y], g=[[0, c + [1.]], [1, c2]])); cmds.selmask(d, n); d.add(n)
        s.m.after_edit()
    def paint(s, q):
        s.paint_h(q)
        if s.a and s.a[0] == "n": pen(q, 1.5); q.drawLine(s.c.to_view(*s.a[1:]), s.c.to_view(*s.b))
class Puppet(Tool, Handles):
    """Marionette: Klick setzt eine Nadel, Ziehen verformt, Rechtsklick entfernt sie"""
    id, label, icon, keyc = "puppet", "Marionette (Bild mit Nadeln verformen)|Puppet warp", "puppet", "Shift+M"
    def layer(s, make=False):
        l = s.lay()
        if l is None or l.op != "puppet": l = next((q for q in s.d.layers[::-1] if q.op == "puppet"), None)
        if l is None and make: s.m.cmd("add_flt", op="puppet"); l = s.lay()
        if l is not None and s.d.active != l.id: s.d.active = l.id; s.m.refresh_all()
        return l
    def on(s): s.m.hint(T("Klick: Nadel setzen · Ziehen: verformen · Rechtsklick: Nadel entfernen. Erst die Stellen festpinnen, die bleiben sollen.|Click: add pin · drag: warp · right click: remove pin. First pin the parts that should stay."))
    def press(s, x, y, p, e):
        from ..core.filters import puppet_map, pins_c
        l = s.layer(e.button() != Qt.RightButton); s.a = None
        if l is None: return
        g = s.grab(x, y); d = s.d
        if e.button() == Qt.RightButton:
            if g is not None: s.m.live(l, lambda: l.params["pins"].pop(g), "Nadel entfernen|Remove pin"); s.m.commit()
            return
        if g is None:
            if not (0 <= x <= d.w and 0 <= y <= d.h): return
            asp = d.w / d.h; a, b = pins_c(l.params, asp); v = puppet_map(np.array([x / d.w + 1j * y / d.h / asp]), a, b, l.params["stiff"])[0]; s.m.live(l, lambda: l.params["pins"].append([float(v.real), float(v.imag * asp), x / d.w, y / d.h]), "Nadel setzen|Add pin"); s.m.commit(); g = len(l.params["pins"]) - 1
        s.a = g
    def move(s, x, y, p, e):
        if s.a is not None: s.drag(s.a, x, y)
    def release(s, *_): s.a = None; s.m.commit()
    def abort(s): s.a = None
    def paint(s, q):
        l = s.lay()
        if l is None or l.op != "puppet": return
        V = [(s.c.to_view(a * s.d.w, b * s.d.h), s.c.to_view(c * s.d.w, f * s.d.h)) for a, b, c, f in l.params["pins"]]
        for a, b in V: pen(q, 1, ACC, [3, 3]); q.drawLine(a, b)
        for _, b in V: q.setBrush(QColor(theme.ACC)); pen(q, 2, "#ffffff"); q.drawEllipse(b, 6, 6)
        q.setBrush(Qt.NoBrush)
class Shape(Tool):
    id, label, icon, keyc = "shape", "Formen|Shapes", "shape", "U"
    opts = [P("s", "Form|Shape", "rect", kind="choice", opts=list(vector.SHAPES.items())), P("n", "Ecken/Zacken|Points", 5, 3, 40, "int"), P("k", "Rundung/Innenradius|Roundness/inner radius", .5, 0, 1), P("sw", "Kontur|Stroke", 0., 0, 100), P("fill", "Füllen|Fill", True, kind="bool")]
    def press(s, x, y, p, e): s.a = s.b = (x, y)
    def move(s, x, y, p, e):
        if s.a: s.b = (x, y); s.b = (s.a[0] + math.copysign(max(abs(x - s.a[0]), abs(y - s.a[1])), x - s.a[0]), s.a[1] + math.copysign(max(abs(x - s.a[0]), abs(y - s.a[1])), y - s.a[1])) if e.modifiers() & Qt.ShiftModifier else s.b
    def release(s, *_):
        if s.a and abs(s.a[0] - s.b[0]) > 2 and abs(s.a[1] - s.b[1]) > 2:
            c = s.m.colour.col() + [1.]; x0, x1 = sorted((s.a[0], s.b[0])); y0, y1 = sorted((s.a[1], s.b[1])); v = dict(shape=s.v["s"], w=x1 - x0, h=y1 - y0, n=s.v["n"], k=s.v["k"], fill=c if s.v["fill"] else None, stroke=([1., 1., 1., 1.] if s.v["fill"] else c) if s.v["sw"] else None, sw=s.v["sw"])
            with s.d.edit(s.label): s.d.add(Layer("shape", T(vector.SHAPES[s.v["s"]]), vec=v, M=np.array([[1, 0, x0], [0, 1, y0]], float)))
            s.m.after_edit()
        s.a = None
    def paint(s, q):
        if s.a: pen(q, 1.4); x0, y0 = min(s.a[0], s.b[0]), min(s.a[1], s.b[1]); q.save(); q.translate(s.c.to_view(x0, y0)); q.scale(s.c.z, s.c.z); q.drawPath(vector.shape_path(dict(shape=s.v["s"], w=max(abs(s.a[0] - s.b[0]), 1), h=max(abs(s.a[1] - s.b[1]), 1), n=s.v["n"], k=s.v["k"]))); q.restore()
class Pen(Tool):
    id, label, icon, keyc = "pen", "Zeichenstift|Pen", "pen", "P"
    opts = [P("sw", "Konturbreite|Stroke width", 4., 0, 200), P("fill", "Füllen|Fill", False, kind="bool")]
    def press(s, x, y, p, e):
        if not s.a: s.a = []; s.m.hint(T("Klick: Ecke · Ziehen: Kurve · auf Anfang klicken: schließen · Enter: fertig|Click: corner · drag: curve · click start: close · Enter: finish"))
        if len(s.a) > 1 and math.hypot(x - s.a[0][0], y - s.a[0][1]) * s.c.z < 9: s.fin(True); return
        s.a.append([x, y, x, y, x, y]); s.dr = True
    def move(s, x, y, p, e):
        if s.a and getattr(s, "dr", False): q = s.a[-1]; q[4:6] = [x, y]; q[2:4] = [2 * q[0] - x, 2 * q[1] - y]
    def release(s, *_): s.dr = False
    def hover(s, x, y, *_): s.t = (x, y)
    def dbl(s, *_): s.fin(False)
    def fin(s, closed):
        a, s.a = s.a, None
        if a and len(a) > 1:
            x0, y0 = min(q[0] for q in a), min(q[1] for q in a); pts = [[v - (x0 if i % 2 == 0 else y0) for i, v in enumerate(q)] for q in a]; c = s.m.colour.col() + [1.]
            with s.d.edit(s.label): s.d.add(Layer("shape", T("Pfad|Path"), vec=dict(shape="path", w=1, h=1, subs=[dict(closed=closed, pts=pts)], fill=c if s.v["fill"] else None, stroke=c if s.v["sw"] and not s.v["fill"] else None, sw=s.v["sw"]), M=np.array([[1, 0, x0], [0, 1, y0]], float)))
            s.m.after_edit()
    def key(s, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and s.a: s.fin(False); return True
        if e.key() == Qt.Key_Escape and s.a: s.a = None; return True
        if e.key() == Qt.Key_Backspace and s.a: s.a.pop(); return True
        return False
    def paint(s, q):
        if not s.a: return
        pen(q, 1.6); p = QPainterPath(s.c.to_view(*s.a[0][:2])); [p.cubicTo(s.c.to_view(*a[4:]), s.c.to_view(*b[2:4]), s.c.to_view(*b[:2])) for a, b in zip(s.a, s.a[1:])]; q.drawPath(p); q.setBrush(QColor("white")); [q.drawRect(QRectF(s.c.to_view(*a[:2]) - QPointF(3, 3), QSizeF(6, 6))) for a in s.a]; q.setBrush(Qt.NoBrush); a = s.a[-1]; pen(q, 1, "#7ab8ff"); q.drawLine(s.c.to_view(*a[2:4]), s.c.to_view(*a[4:]))
class Node(Tool):
    id, label, icon, keyc, cursor = "node", "Knoten bearbeiten|Edit nodes", "node", "A", Qt.ArrowCursor
    def P(s):
        l = s.lay(); return [] if l is None or l.kind != "shape" or l.vec["shape"] != "path" else [(i, j, k, *(l.M @ [q[2 * k], q[2 * k + 1], 1])) for i, u in enumerate(l.vec["subs"]) for j, q in enumerate(u["pts"]) for k in (1, 2, 0)]
    def press(s, x, y, p, e): c = [(math.hypot(a - x, b - y) * s.c.z + (0 if k == 0 else 1), i, j, k) for i, j, k, a, b in s.P()]; m = min(c, default=None); s.a = m[1:] if m and m[0] < 11 else None; (s.m.hint(T("Nur Pfade des Zeichenstifts haben bearbeitbare Knoten|Only pen paths have editable nodes")) if not c else None)
    def move(s, x, y, p, e):
        if not s.a: return
        l = s.lay(); v = inv(l.M) @ [x, y, 1]; i, j, k = s.a; q = l.vec["subs"][i]["pts"][j]
        def f():
            if k == 0: dx, dy = v[0] - q[0], v[1] - q[1]; q[:] = [z + (dx if n % 2 == 0 else dy) for n, z in enumerate(q)]
            else: q[2 * k], q[2 * k + 1] = float(v[0]), float(v[1]); o = 3 - k; (q.__setitem__(slice(2 * o, 2 * o + 2), [2 * q[0] - v[0], 2 * q[1] - v[1]]) if not e.modifiers() & Qt.AltModifier else None)
        s.m.live(l, f, "Knoten|Nodes")
    def release(s, *_): s.a = None; s.m.commit()
    def paint(s, q):
        A = {(i, j): (a, b) for i, j, k, a, b in s.P() if k == 0}
        for i, j, k, a, b in s.P(): v = s.c.to_view(a, b); (pen(q, 1, "#7ab8ff"), q.drawLine(v, s.c.to_view(*A[i, j])), q.drawEllipse(v, 3, 3)) if k else (q.setBrush(QColor("white")), pen(q, 1.5), q.drawRect(QRectF(v - QPointF(4, 4), QSizeF(8, 8))), q.setBrush(Qt.NoBrush))
class Text(Tool):
    id, label, icon, keyc, cursor = "text", "Text", "text", "T", Qt.IBeamCursor
    def press(s, x, y, p, e):
        for l in reversed(list(s.d.walk())):
            if l.kind == "text" and l.visible: b = s.d.bounds(l); 
            else: continue
            if b[0] <= x <= b[2] and b[1] <= y <= b[3]: s.edit(l); return
        s.a = s.b = (x, y)
    def move(s, x, y, p, e): s.b = (x, y) if s.a else None
    def release(s, x, y, p, e):
        if not s.a: return
        a, s.a = s.a, None; w = abs(x - a[0]); fr = w if w * s.c.z > 20 else 0
        with s.d.edit(s.label): l = Layer("text", "Text", vec=dict(text="Text", size=max(12., round(s.d.h / 14)), font=QFont().family(), fill=s.m.colour.col() + [1.], align="left", frame=fr, lead=1., track=0.), M=np.array([[1, 0, min(a[0], x) if fr else a[0]], [0, 1, a[1]]], float)); s.d.add(l)
        s.m.after_edit(); s.edit(l)
    def edit(s, l): s.d.active = l.id; s.m.refresh_layers(); s.m.focus_text()
    def paint(s, q):
        if s.a and s.b: pen(q, 1.2, "white", [4, 3]); q.drawRect(QRectF(s.c.to_view(*s.a), s.c.to_view(*s.b)).normalized())
class Slice(Tool):
    id, label, icon = "slice", "Exportbereich|Slice", "slice"
    def press(s, x, y, p, e):
        if e.button() == Qt.RightButton: s.d.slices = [z for z in s.d.slices if not (z["x"] < x < z["x"] + z["w"] and z["y"] < y < z["y"] + z["h"])]; return
        s.a = s.b = (x, y); s.m.hint(T("Rechtsklick entfernt einen Bereich. Speichern über „Datei → Bereiche exportieren“|Right click removes a slice. Export via File → Export slices"))
    def move(s, x, y, p, e): s.b = (x, y) if s.a else None
    def release(s, x, y, p, e):
        if s.a and abs(x - s.a[0]) > 3 and abs(y - s.a[1]) > 3: x0, y0 = max(0, round(min(x, s.a[0]))), max(0, round(min(y, s.a[1]))); s.d.slices.append(dict(name=T("Bereich|Slice") + f"{len(s.d.slices) + 1}", x=x0, y=y0, w=min(s.d.w, round(max(x, s.a[0]))) - x0, h=min(s.d.h, round(max(y, s.a[1]))) - y0))
        s.a = None
    def paint(s, q):
        for z in s.d.slices: r = QRectF(s.c.to_view(z["x"], z["y"]), s.c.to_view(z["x"] + z["w"], z["y"] + z["h"])); q.fillRect(r, QColor(232, 131, 58, 34)); pen(q, 1.5); q.drawRect(r); q.drawText(r.topLeft() + QPointF(5, 14), z["name"])
        if s.a and s.b: pen(q, 1.2, "white", [4, 3]); q.drawRect(QRectF(s.c.to_view(*s.a), s.c.to_view(*s.b)).normalized())
class Measure(Tool):
    id, label, icon = "measure", "Messen & gerade ausrichten|Measure & straighten", "measure"
    opts = [P("st", "Nach dem Ziehen gerade ausrichten|Straighten after dragging", False, kind="bool")]
    def press(s, x, y, p, e): s.a = s.b = (x, y); s.k = True
    def move(s, x, y, p, e):
        if s.a and s.k: s.b = (x, y); dx, dy = x - s.a[0], s.a[1] - y; s.m.hint(f"{math.hypot(dx, dy):.1f} px   {math.degrees(math.atan2(dy, dx)):.2f}°")
    def release(s, x, y, p, e):
        s.k = False
        if s.v["st"] and s.a and math.hypot(x - s.a[0], y - s.a[1]) > 20: t = math.degrees(math.atan2(y - s.a[1], x - s.a[0])); t = (t + 45) % 90 - 45; w, h = s.d.w, s.d.h; r = math.radians(abs(t)); k = 1 / (math.cos(r) + max(w / h, h / w) * math.sin(r)); s.a = None; s.m.cmd("crop", x=w * (1 - k) / 2, y=h * (1 - k) / 2, w=w * k, h=h * k, ang=t); s.c.fit()
    def paint(s, q):
        if s.a: pen(q, 1.6); q.drawLine(s.c.to_view(*s.a), s.c.to_view(*s.b)); [q.drawEllipse(s.c.to_view(*z), 4, 4) for z in (s.a, s.b)]
class SelBrush(BrushTool):
    id, label, icon, keyc, name = "selbrush", "Auswahlpinsel (KI-Kanten)|Selection brush (AI edges)", "selbrush", "Shift+W", "Auswahlpinsel|Selection brush"; op = "mark"
    opts = [P("mode", "Modus|Mode", "add", kind="choice", opts=[("add", "Hinzufügen|Add"), ("sub", "Abziehen (Alt)|Subtract (Alt)")]), P("snap", "An Kanten ausrichten (KI)|Snap to edges (AI)", True, kind="bool")]
    def press(s, x, y, p, e): s.k = "sub" if e.modifiers() & Qt.AltModifier else s.v["mode"]; t = Layer("pixel", px=Buf(np.zeros((s.d.h, s.d.w, 4), np.uint8))); s.old = s.d.sel; s.s = pt.Stroke(s.d, t, "mark", copy.copy(s.b_)); s.s.point(x, y, p)
    def release(s, x, y, p, e):
        if not s.s: return
        q, s.s = s.s, None; m = fromf(clip01(q.cov * 1.5), np.uint8); P_ = q.pts; q.end(ok=False); o = s.m.tools["object"]
        if s.v["snap"] and s.k == "add":
            n = min(6, len(P_)); pts = [(*P_[int(i)], 1) for i in np.linspace(0, len(P_) - 1, n)]; f = o.flat(); key = o.fk; r = s.b_.size
            def work(prog):
                if getattr(o, "sk", None) != key or getattr(o, "sam", None) is None: o.sam = ai.Sam(f); o.sk = key
                z = fromf(o.sam.mask(pts), np.uint8); near = select.grow(m, min(r, 200)); return np.maximum(np.minimum(z, near), m if (np.minimum(z, m) > 127).sum() < .5 * (m > 127).sum() else 0)
            s.m.job(T("Kanten werden gesucht …|Finding edges …"), work, lambda z: SelTool.put(s, z, "add"))
        else: SelTool.put(s, m, s.k)
class Liquify(BrushTool):
    grp = "Verflüssigen"
    def layer(s):
        l = s.lay()
        if l is None or l.op != "liquify": l = next((q for q in s.d.layers[::-1] if q.op == "liquify"), None)
        if l is None: s.m.cmd("add_flt", op="liquify"); l = s.lay()
        s.d.active = l.id; return l
    def press(s, x, y, p, e): s.m.commit(); s.l = s.layer(); s.s = None; s.a = (x, y); s.m.live(s.l, lambda: s.l.aux.update({k: v.copy() for k, v in s.l.aux.items() if isinstance(v, np.ndarray)}), s.label); s.step(x, y, 0, 0, p)
    def step(s, x, y, dx, dy, p): s.m.live(s.l, lambda: pt.liquify(s.l, s.d, s.id[3:], x, y, dx, dy, s.b_.size, s.b_.flow * p), s.label)
    def move(s, x, y, p, e):
        if s.a:
            dx, dy = x - s.a[0], y - s.a[1]; n = max(1, int(math.hypot(dx, dy) / max(s.b_.size * .12, 1))); [s.step(s.a[0] + dx * (i + 1) / n, s.a[1] + dy * (i + 1) / n, dx / n, dy / n, p) for i in range(n)]; s.a = (x, y)
    def release(s, *_): s.a = None; s.m.commit()
    def abort(s): s.a = None
    def paint(s, q):
        l = s.lay()
        if l is not None and l.kind == "flt" and "freeze" in l.aux: f = l.aux["freeze"]; o = np.zeros((*f.shape, 4), np.uint8); v = (f * 110).astype(np.uint8); o[..., 2] = v; o[..., 3] = v; q.drawImage(QRectF(s.c.to_view(0, 0), s.c.to_view(s.d.w, s.d.h)), QImage(o.data, f.shape[1], f.shape[0], f.shape[1] * 4, QImage.Format_ARGB32_Premultiplied).copy())
        super().paint(q)
LQL = dict(push="Schieben|Push forward", left="Nach links schieben|Push left", twirl="Wirbeln|Twirl", pinch="Einziehen|Pinch", punch="Aufblasen|Punch", turb="Turbulenz|Turbulence", reconstruct="Zurückformen|Reconstruct", freeze="Einfrieren|Freeze", thaw="Auftauen|Thaw")
LQT = [type("lq_" + k, (Liquify,), dict(id="lq_" + k, label=v, icon=k)) for k, v in LQL.items()]
TOOLS = [[Hand, Zoom, Move, Picker], [Crop, Measure, Slice], [Rect, Ell, Lasso, Poly, Magnet, Wand, SelBrush, ObjSel], [bt("brush", "Pinsel|Paint brush", "brush", "B", "Pinsel|Brush", "paint"), bt("pixel", "Pixelwerkzeug|Pixel tool", "pixel", "Shift+B", "Pixel"), bt("recolour", "Farbe ersetzen|Colour replacement", "recolour", "", "Farbe ersetzen|Colour replacement"), Undo, bt("erase", "Radierer|Eraser", "erase", "E", "Radierer|Eraser"), BgErase, Grad, Fill], [Clone, Heal, Patch, Inpaint, RedEye, Puppet], [Dodge, Burn, Sponge, bt("blur", "Weichzeichner-Pinsel|Blur brush", "blur", "", "Weichzeichnen|Blur"), bt("sharpen", "Scharfzeichner-Pinsel|Sharpen brush", "sharpen", "", "Schärfen|Sharpen"), bt("median", "Median-Pinsel|Median brush", "median", "", "Median"), bt("smudge", "Wischfinger|Smudge", "smudge", "", "Wischen|Smudge")], [Pen, Node, Shape, Text]]
