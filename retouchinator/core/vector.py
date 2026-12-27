"""Formen, Pfade und Text; immer scharf in der jeweiligen Zoomstufe gezeichnet."""
import math
from .base import *
from PySide6.QtGui import QPainter, QImage, QPainterPath, QColor, QPen, QTransform, QFont, QFontMetricsF, QPainterPathStroker, QTextLayout, QTextOption
from PySide6.QtCore import QRectF, QPointF, Qt
SHAPES = {"rect": "Rechteck|Rectangle", "ellipse": "Ellipse", "round": "Abgerundetes Rechteck|Rounded rectangle", "triangle": "Dreieck|Triangle", "diamond": "Raute|Diamond", "polygon": "Vieleck|Polygon", "star": "Stern|Star", "arrow": "Pfeil|Arrow", "heart": "Herz|Heart", "cog": "Zahnrad|Cog", "donut": "Ring|Donut", "pie": "Kreissegment|Pie", "cloud": "Wolke|Cloud", "tear": "Tropfen|Tear", "callout": "Sprechblase|Callout"}
def shape_path(v):
    t = v["shape"]; w, h = v["w"], v["h"]; n = int(v.get("n", 5)); k = v.get("k", .5); p = QPainterPath(); poly = lambda pts: (p.moveTo(*pts[0]), [p.lineTo(*q) for q in pts[1:]], p.closeSubpath())
    pol = lambda a, r=1: (w / 2 + math.sin(a) * w / 2 * r, h / 2 - math.cos(a) * h / 2 * r)
    if t == "path":
        for sub in v["subs"]:
            q = sub["pts"]     # je Punkt: [x,y, ein-x,ein-y, aus-x,aus-y]
            if len(q) < 1: continue
            p.moveTo(q[0][0], q[0][1])
            for a, b in list(zip(q, q[1:])) + ([(q[-1], q[0])] if sub["closed"] and len(q) > 1 else []): p.cubicTo(a[4], a[5], b[2], b[3], b[0], b[1])
            if sub["closed"]: p.closeSubpath()
    elif t == "elements":
        i = 0; e = v["el"]
        while i < len(e):
            if e[i][0] == 0: p.moveTo(*e[i][1:]); i += 1
            elif e[i][0] == 1: p.lineTo(*e[i][1:]); i += 1
            else: p.cubicTo(*e[i][1:], *e[i + 1][1:], *e[i + 2][1:]); i += 3
    elif t == "ellipse": p.addEllipse(QRectF(0, 0, w, h))
    elif t == "round": r = min(w, h) * k / 2; p.addRoundedRect(QRectF(0, 0, w, h), r, r)
    elif t == "triangle": poly([(w * k, 0), (w, h), (0, h)])
    elif t == "diamond": poly([(w / 2, 0), (w, h / 2), (w / 2, h), (0, h / 2)])
    elif t == "polygon": poly([pol(2 * math.pi * i / max(n, 3)) for i in range(max(n, 3))])
    elif t == "star": poly([pol(math.pi * i / max(n, 3), 1 if i % 2 == 0 else k) for i in range(2 * max(n, 3))])
    elif t == "arrow": a = h * (1 - k) / 2; b = w - min(h * .8, w * .6); poly([(0, a), (b, a), (b, 0), (w, h / 2), (b, h), (b, h - a), (0, h - a)])
    elif t == "heart": p.moveTo(w / 2, h); p.cubicTo(-w * .35, h * .45, w * .1, -h * .28, w / 2, h * .22); p.cubicTo(w * .9, -h * .28, w * 1.35, h * .45, w / 2, h)
    elif t == "cog": m = max(n, 5); poly([pol(2 * math.pi * (i + f) / m, r) for i in range(m) for f, r in ((-.32, .78), (-.2, 1), (.2, 1), (.32, .78))]); c = QPainterPath(); c.addEllipse(QRectF(w * (1 - k) / 2, h * (1 - k) / 2, w * k, h * k)); p = p.subtracted(c)
    elif t == "donut": p.addEllipse(QRectF(0, 0, w, h)); c = QPainterPath(); c.addEllipse(QRectF(w * (1 - k) / 2, h * (1 - k) / 2, w * k, h * k)); p = p.subtracted(c)
    elif t == "pie": p.moveTo(w / 2, h / 2); p.arcTo(QRectF(0, 0, w, h), 90, -360 * max(k, .01)); p.closeSubpath()
    elif t == "cloud":
        for i in range(max(n, 5)): x, y = pol(2 * math.pi * i / max(n, 5), .62); c = QPainterPath(); c.addEllipse(QPointF(x, y), w * .2, h * .2); p = p.united(c)
        c = QPainterPath(); c.addEllipse(QPointF(w / 2, h / 2), w * .34, h * .34); p = p.united(c)
    elif t == "tear": p.moveTo(w / 2, 0); p.cubicTo(w * .55, h * .3, w, h * .42, w, h * .67); p.cubicTo(w, h * 1.11, 0, h * 1.11, 0, h * .67); p.cubicTo(0, h * .42, w * .45, h * .3, w / 2, 0)
    elif t == "callout": p.addRoundedRect(QRectF(0, 0, w, h * .75), h * .12, h * .12); c = QPainterPath(); c.moveTo(w * .2, h * .7); c.lineTo(w * .15, h); c.lineTo(w * .45, h * .7); c.closeSubpath(); p = p.united(c)
    else: p.addRect(QRectF(0, 0, w, h))
    return p
def font(v):
    f = QFont(v.get("font", "Sans Serif")); f.setPixelSize(max(1, int(round(v["size"] * 16)))); f.setBold(v.get("bold", False)); f.setItalic(v.get("italic", False)); f.setUnderline(v.get("underline", False)); f.setKerning(True); f.setHintingPreference(QFont.PreferNoHinting); f.setLetterSpacing(QFont.AbsoluteSpacing, v.get("track", 0) * v["size"] * 16); return f
def text_path(v):
    f = font(v); m = QFontMetricsF(f); lead = m.height() * v.get("lead", 1.); fw = v.get("frame", 0) * 16; lines = []
    for para in v["text"].split("\n"):
        if fw <= 0: lines.append((para, True)); continue
        cur = ""
        for w in para.split(" "):
            t = (cur + " " + w).strip() if cur else w
            if cur and m.horizontalAdvance(t) > fw: lines.append((cur, False)); cur = w
            else: cur = t
        lines.append((cur, True))
    W = fw or max([m.horizontalAdvance(l) for l, _ in lines] or [0]); p = QPainterPath(); al = v.get("align", "left"); y = m.ascent()
    for l, last in lines:
        a = m.horizontalAdvance(l)
        if al == "justify" and fw and not last and " " in l:
            ws = l.split(" "); gap = (fw - sum(m.horizontalAdvance(w) for w in ws)) / (len(ws) - 1); x = 0
            for w in ws: p.addText(QPointF(x, y), f, w); x += m.horizontalAdvance(w) + gap
        else: p.addText(QPointF({"center": (W - a) / 2, "right": W - a}.get(al, 0), y), f, l)
        y += lead
    if v.get("underline"):
        y = m.ascent()
        for l, _ in lines: a = m.horizontalAdvance(l); x = {"center": (W - a) / 2, "right": W - a}.get(al, 0); (None if "underline_native" in v else p.addRect(QRectF(x, y + m.underlinePos(), a, m.lineWidth()))); y += lead
    p.setFillRule(Qt.WindingFill); return QTransform.fromScale(1 / 16, 1 / 16).map(p)
def path(l): return text_path(l.vec) if l.kind == "text" else shape_path(l.vec)
def local_bounds(l):
    b = path(l).boundingRect(); s = l.vec.get("sw", 0) / 2 if l.vec.get("stroke") else 0; return (b.left() - s, b.top() - s, b.right() + s, b.bottom() + s) if b.width() or b.height() else (0, 0, 1, 1)
def render(l, reg, lvl):
    w, h = reg[2] - reg[0], reg[3] - reg[1]; p = path(l); im = QImage(w, h, QImage.Format_RGBA64_Premultiplied); im.fill(0); q = QPainter(im); q.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing); s = 2.**-lvl; M = l.M; v = l.vec
    q.setTransform(QTransform(M[0, 0] * s, M[1, 0] * s, M[0, 1] * s, M[1, 1] * s, M[0, 2] * s - reg[0], M[1, 2] * s - reg[1])); C = lambda c: QColor.fromRgbF(*[float(min(max(x, 0), 1)) for x in c[:4]])
    if v.get("fill"): q.fillPath(p, C(v["fill"]))
    if v.get("stroke") and v.get("sw", 0) > 0:
        pen = QPen(C(v["stroke"]), v["sw"], Qt.PenStyle(v.get("dash", 1)), Qt.RoundCap, Qt.RoundJoin); q.strokePath(p, pen)
    q.end(); a = np.frombuffer(im.constBits(), np.uint16).reshape(h, im.bytesPerLine() // 8, 4)[:, :w].astype(F) / 65535; al = a[..., 3:]; return np.dstack([a[..., :3] / np.maximum(al, 1e-5), al]).astype(F)
def to_elements(p): return [[{0: 0, 1: 1, 2: 2, 3: 3}[p.elementAt(i).type.value], p.elementAt(i).x, p.elementAt(i).y] for i in range(p.elementCount())]
def boolean(a, b, op):
    """Formen verknuepfen (in Dokumentkoordinaten)"""
    Q = lambda l: QTransform(l.M[0, 0], l.M[1, 0], l.M[0, 1], l.M[1, 1], l.M[0, 2], l.M[1, 2]).map(path(l)); x, y = Q(a), Q(b); return to_elements({"add": x.united, "sub": x.subtracted, "int": x.intersected}[op](y) if op != "xor" else x.united(y).subtracted(x.intersected(y)))
