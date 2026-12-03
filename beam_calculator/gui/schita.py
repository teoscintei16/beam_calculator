"""Schița etajului: grinzi, stâlpi, pereți; selecția grinzilor care formează o grindă continuă.

`scena_etaj` construiește desenul (folosit și de fereastră, și de exportul SVG/PNG);
`SchitaEtaj` este vederea interactivă: zoom cu rotița, deplasare prin tragere, clic pe grinzi.
Unități în scenă: metri, cu axa Y întoarsă (Y din ETABS crește în sus).
"""

from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QImage, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsLineItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsView,
)

from ..etabs.continuitate.continuity import Chain
from ..etabs.continuitate.models import COLUMN
from ..etabs.lanturi import ModelLanturi

CULOARE_GRINDA = QColor("#6b7280")
CULOARE_SELECTIE = QColor("#2563eb")
CULOARE_STALP = QColor("#374151")
CULOARE_PERETE = QColor("#9ca3af")
CULORI_LANTURI = [QColor(c) for c in (
    "#dc2626", "#16a34a", "#d97706", "#9333ea", "#0891b2", "#db2777", "#65a30d", "#ea580c", "#4f46e5", "#0d9488",
)]
CULORI_REAZEM = {"column": "#111827", "wall": "#6b7280", "column+wall": "#111827", "beam": "#d97706",
                 "restraint": "#111827"}
GROSIME = 3  # px (creion cosmetic: grosimea nu depinde de zoom)
GROSIME_SELECTIE = 6


def _xy(p) -> QPointF:
    return QPointF(p[0], -p[1])


def _creion(culoare: QColor, grosime: float) -> QPen:
    c = QPen(culoare, grosime)
    c.setCosmetic(True)
    c.setCapStyle(Qt.PenCapStyle.RoundCap)
    return c


class BaraSchita(QGraphicsLineItem):
    """O grindă din schiță; `nume` = numele unic ETABS."""

    def __init__(self, nume: str, eticheta: str, p1, p2):
        super().__init__(p1.x(), p1.y(), p2.x(), p2.y())
        self.nume, self.eticheta = nume, eticheta
        self.setAcceptHoverEvents(True)
        self.setToolTip(f"{eticheta}  (nume ETABS {nume})")
        self.setZValue(2)
        self.coloreaza(CULOARE_GRINDA)

    def coloreaza(self, culoare: QColor, grosime: float = GROSIME) -> None:
        self.setPen(_creion(culoare, grosime))

    def shape(self):  # zonă de clic mai lată decât linia
        from PySide6.QtGui import QPainterPath, QPainterPathStroker
        cale = QPainterPath(self.line().p1())
        cale.lineTo(self.line().p2())
        s = QPainterPathStroker()
        s.setWidth(0.25)  # m
        return s.createStroke(cale)


class ScenaEtaj(QGraphicsScene):
    def __init__(self, ml: ModelLanturi, etaj: str):
        super().__init__()
        self.ml, self.etaj = ml, etaj
        self.bare: dict[str, BaraSchita] = {}
        self._marcaje: list[QGraphicsItem] = []
        md = ml.model
        self._puncte = {}
        for f in md.frames.values():
            self._puncte.setdefault(f.p1, f.start)
            self._puncte.setdefault(f.p2, f.end)

        for w in md.walls.values():
            if w.story == etaj:
                self._perete(w)
        for f in md.frames.values():
            if f.story == etaj and f.orientation == COLUMN:
                self._stalp(f)
        for nume in md.beam_names:
            f = md.frames[nume]
            if f.story == etaj:
                self.bare[nume] = BaraSchita(nume, f.label, _xy(f.start), _xy(f.end))
                self.addItem(self.bare[nume])
        # limitele din desen, înainte de etichete (ele ignoră zoom-ul și ar umfla dreptunghiul)
        self.setSceneRect(self.itemsBoundingRect().adjusted(-1, -1, 1, 1))
        font = QFont("Segoe UI", 8)
        for nume, bara in self.bare.items():
            f = md.frames[nume]
            text = QGraphicsSimpleTextItem(f.label)
            text.setFont(font)
            text.setBrush(QBrush(QColor("#1f2937")))
            text.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
            mijloc = (_xy(f.start) + _xy(f.end)) / 2
            text.setPos(mijloc)
            text.setZValue(3)
            self.addItem(text)

    def _stalp(self, f) -> None:
        sec = self.ml.model.sections.get(f.section)
        T3, T2 = (sec.depth or 0.3, sec.width or sec.depth or 0.3) if sec else (0.3, 0.3)
        a = math.radians(f.angle)
        u = (math.cos(a) * T3 / 2, math.sin(a) * T3 / 2)  # axa locală 2: adâncimea T3
        v = (-math.sin(a) * T2 / 2, math.cos(a) * T2 / 2)  # axa locală 3: lățimea T2
        x, y = f.start[0], f.start[1]
        colturi = [(x + su * u[0] + sv * v[0], y + su * u[1] + sv * v[1]) for su, sv in ((1, 1), (1, -1), (-1, -1), (-1, 1))]
        p = self.addPolygon(QPolygonF([_xy(c) for c in colturi]), _creion(CULOARE_STALP, 1), QBrush(CULOARE_STALP))
        p.setToolTip(f"stâlp {f.label} ({f.section})")
        p.setZValue(1)

    def _perete(self, w) -> None:
        d = w.direction
        n = (-d[1], d[0])
        pts = [(p[0], p[1]) for p in w.points]
        t = [x * d[0] + y * d[1] for x, y in pts]
        s = sum(x * n[0] + y * n[1] for x, y in pts) / len(pts)
        h = w.thickness / 2
        colturi = [(d[0] * ti + n[0] * (s + sg * h), d[1] * ti + n[1] * (s + sg * h))
                   for ti, sg in ((min(t), 1), (max(t), 1), (max(t), -1), (min(t), -1))]
        p = self.addPolygon(QPolygonF([_xy(c) for c in colturi]), _creion(CULOARE_PERETE, 1), QBrush(QColor("#d1d5db")))
        p.setToolTip(f"perete {w.label} (t = {w.thickness:g} m)")
        p.setZValue(0)

    # ------------------------------------------------------------ colorare

    def coloreaza_lanturi(self, lanturi: list[Chain] | None) -> None:
        """Lanțurile continue în culori diferite, cele cu o deschidere în gri; None = tot gri."""
        for b in self.bare.values():
            b.coloreaza(CULOARE_GRINDA)
        if not lanturi:
            return
        k = 0
        for c in lanturi:
            culoare = CULOARE_GRINDA
            if len(c.spans) > 1:
                culoare = CULORI_LANTURI[k % len(CULORI_LANTURI)]
                k += 1
            for m in c.members:
                if m.frame in self.bare:
                    self.bare[m.frame].coloreaza(culoare)

    def evidentiaza(self, bare: list[str], lant: Chain | None = None) -> None:
        """Barele selectate îngroșate în albastru; reazemele lanțului marcate cu cercuri."""
        for nume in bare:
            if nume in self.bare:
                self.bare[nume].coloreaza(CULOARE_SELECTIE, GROSIME_SELECTIE)
        for item in self._marcaje:
            self.removeItem(item)
        self._marcaje = []
        if lant is None:
            return
        r = 0.18
        for s in lant.supports:
            if s.kind in ("none", "free") or s.node not in self._puncte:
                continue
            c = _xy(self._puncte[s.node])
            cerc = QGraphicsEllipseItem(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r))
            cerc.setPen(_creion(QColor("white"), 2))
            cerc.setBrush(QBrush(QColor(CULORI_REAZEM.get(s.kind, "#111827"))))
            cerc.setToolTip(f"reazem: {s.kind}, la {s.station:.2f} m")
            cerc.setZValue(4)
            self.addItem(cerc)
            self._marcaje.append(cerc)


class SchitaEtaj(QGraphicsView):
    """Vederea interactivă. Emite `clic_bara(nume)` la clic pe o grindă."""

    clic_bara = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setBackgroundBrush(QBrush(QColor("#f9fafb")))
        self.scena: ScenaEtaj | None = None

    def afiseaza(self, scena: ScenaEtaj) -> None:
        self.scena = scena
        self.setScene(scena)
        self.potriveste()

    def potriveste(self) -> None:
        if self.scena:
            self.fitInView(self.scena.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def wheelEvent(self, ev) -> None:
        f = 1.2 if ev.angleDelta().y() > 0 else 1 / 1.2
        self.scale(f, f)

    def mousePressEvent(self, ev) -> None:
        if ev.button() == Qt.MouseButton.LeftButton:
            item = next((i for i in self.items(ev.position().toPoint()) if isinstance(i, BaraSchita)), None)
            if item is not None:
                self.clic_bara.emit(item.nume)
                ev.accept()
                return
        super().mousePressEvent(ev)


def exporta_schita(
    ml: ModelLanturi, etaj: str, cale: str | Path, lanturi: list[Chain] | None = None,
    selectie: list[str] | None = None, lant: Chain | None = None, latime: int = 1800,
) -> Path:
    """Schița etajului în SVG sau PNG (după extensie), fără fereastră. Necesită o QApplication
    (sau QGuiApplication) creată; pentru rulare fără ecran: QT_QPA_PLATFORM=offscreen."""
    cale = Path(cale)
    scena = ScenaEtaj(ml, etaj)
    scena.coloreaza_lanturi(lanturi)
    if selectie or lant:
        scena.evidentiaza(selectie or [m.frame for m in lant.members], lant)
    r = scena.sceneRect()
    inaltime = max(1, int(latime * r.height() / max(r.width(), 1e-9)))
    if cale.suffix.lower() == ".svg":
        from PySide6.QtSvg import QSvgGenerator
        g = QSvgGenerator()
        g.setFileName(str(cale))
        g.setSize(QSize(latime, inaltime))
        g.setViewBox(QRectF(0, 0, latime, inaltime))
        g.setTitle(f"Etajul {etaj}")
        p = QPainter(g)
    else:
        img = QImage(latime, inaltime, QImage.Format.Format_ARGB32)
        img.fill(QColor("white"))
        p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.fillRect(QRectF(0, 0, latime, inaltime), QColor("white"))
    scena.render(p, QRectF(0, 0, latime, inaltime), r)
    p.end()
    if cale.suffix.lower() != ".svg":
        img.save(str(cale))
    return cale
