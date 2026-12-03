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
from .tema import tema


def _cul(nume: str) -> QColor:
    return tema().culoare(nume)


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
    """O grindă din schiță; `nume` = numele unic ETABS. Barele ignorate (ex. „dummy”) sunt punctate."""

    def __init__(self, nume: str, eticheta: str, p1, p2, sectiune: str = "", ignorata: bool = False):
        super().__init__(p1.x(), p1.y(), p2.x(), p2.y())
        self.nume, self.eticheta, self.ignorata = nume, eticheta, ignorata
        self.setAcceptHoverEvents(True)
        self.setToolTip(f"{eticheta}  ({sectiune}, nume ETABS {nume})"
                        + ("\nbară ignorată: legătură, nu grindă de calculat" if ignorata else ""))
        self.setZValue(2)
        self.coloreaza(None)

    def coloreaza(self, culoare: QColor | None, grosime: float = GROSIME) -> None:
        """`None` = culoarea implicită (gri; barele ignorate mai șterse)."""
        if culoare is None:
            culoare = _cul("schita_ignorata" if self.ignorata else "schita_grinda")
        c = _creion(culoare, grosime if not self.ignorata else max(grosime - 1, 1.5))
        if self.ignorata:
            c.setStyle(Qt.PenStyle.DashLine)
        self.setPen(c)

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
        self._pereti, self._stalpi, self._texte = [], [], []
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
                self.bare[nume] = BaraSchita(nume, f.label, _xy(f.start), _xy(f.end), f.section, ml.ignorata(nume))
                self.addItem(self.bare[nume])
        # limitele din desen, înainte de etichete (ele ignoră zoom-ul și ar umfla dreptunghiul)
        self.setSceneRect(self.itemsBoundingRect().adjusted(-1, -1, 1, 1))
        font = QFont("Segoe UI", 8)
        for nume, bara in self.bare.items():
            f = md.frames[nume]
            text = QGraphicsSimpleTextItem(f.label)
            text.setFont(font)
            text.setData(0, bara.ignorata)
            self._texte.append(text)
            text.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
            mijloc = (_xy(f.start) + _xy(f.end)) / 2
            text.setPos(mijloc)
            text.setZValue(3)
            self.addItem(text)
        self.aplica_tema()

    def aplica_tema(self) -> None:
        self.setBackgroundBrush(QBrush(_cul("schita_fundal")))
        for t in self._texte:
            t.setBrush(QBrush(_cul("schita_ignorata" if t.data(0) else "schita_text")))
        for p in self._stalpi:
            p.setPen(_creion(_cul("schita_stalp"), 1))
            p.setBrush(QBrush(_cul("schita_stalp")))
        for p in self._pereti:
            p.setPen(_creion(_cul("schita_perete_contur"), 1))
            p.setBrush(QBrush(_cul("schita_perete")))

    def _stalp(self, f) -> None:
        sec = self.ml.model.sections.get(f.section)
        T3, T2 = (sec.depth or 0.3, sec.width or sec.depth or 0.3) if sec else (0.3, 0.3)
        a = math.radians(f.angle)
        u = (math.cos(a) * T3 / 2, math.sin(a) * T3 / 2)  # axa locală 2: adâncimea T3
        v = (-math.sin(a) * T2 / 2, math.cos(a) * T2 / 2)  # axa locală 3: lățimea T2
        x, y = f.start[0], f.start[1]
        colturi = [(x + su * u[0] + sv * v[0], y + su * u[1] + sv * v[1]) for su, sv in ((1, 1), (1, -1), (-1, -1), (-1, 1))]
        p = self.addPolygon(QPolygonF([_xy(c) for c in colturi]))
        p.setToolTip(f"stâlp {f.label} ({f.section})")
        p.setZValue(1)
        self._stalpi.append(p)

    def _perete(self, w) -> None:
        d = w.direction
        n = (-d[1], d[0])
        pts = [(p[0], p[1]) for p in w.points]
        t = [x * d[0] + y * d[1] for x, y in pts]
        s = sum(x * n[0] + y * n[1] for x, y in pts) / len(pts)
        h = w.thickness / 2
        colturi = [(d[0] * ti + n[0] * (s + sg * h), d[1] * ti + n[1] * (s + sg * h))
                   for ti, sg in ((min(t), 1), (max(t), 1), (max(t), -1), (min(t), -1))]
        p = self.addPolygon(QPolygonF([_xy(c) for c in colturi]))
        p.setToolTip(f"perete {w.label} (t = {w.thickness:g} m)")
        p.setZValue(0)
        self._pereti.append(p)

    # ------------------------------------------------------------ colorare

    def coloreaza_lanturi(self, lanturi: list[Chain] | None, reguli: set[str] = frozenset()) -> None:
        """Lanțurile continue în culori diferite, cele cu o deschidere în gri; None = tot gri.
        Lanțurile din reguli (id-urile din `reguli`) sunt desenate mai groase."""
        for b in self.bare.values():
            b.coloreaza(None)
        if not lanturi:
            return
        k = 0
        for c in lanturi:
            culoare = None
            if len(c.spans) > 1 or c.id in reguli:
                culoare = CULORI_LANTURI[k % len(CULORI_LANTURI)]
                k += 1
            for m in c.members:
                if m.frame in self.bare:
                    self.bare[m.frame].coloreaza(culoare, GROSIME + 1.5 if c.id in reguli else GROSIME)

    def evidentiaza(self, bare: list[str], lant: Chain | None = None) -> None:
        """Barele selectate îngroșate în albastru; reazemele lanțului marcate cu cercuri."""
        for nume in bare:
            if nume in self.bare:
                self.bare[nume].coloreaza(_cul("schita_selectie"), GROSIME_SELECTIE)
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
            cerc.setPen(_creion(_cul("schita_fundal"), 2))
            cerc.setBrush(QBrush(QColor(CULORI_REAZEM.get(s.kind, "#111827"))))
            cerc.setToolTip(f"reazem: {s.kind}, la {s.station:.2f} m")
            cerc.setZValue(4)
            self.addItem(cerc)
            self._marcaje.append(cerc)


class SchitaEtaj(QGraphicsView):
    """Vederea interactivă, cu cursorul obișnuit. Clic stânga pe (sau lângă) o grindă o alege și emite
    `clic_bara(nume)`; tragerea pe spațiul gol sau cu butonul din mijloc deplasează desenul; rotița face zoom."""

    clic_bara = Signal(str)
    PIXELI_CLIC = 10  # o grindă se alege și cu clic la câțiva pixeli de linie

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setMouseTracking(True)
        self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        self.scena: ScenaEtaj | None = None
        self._vederi: dict[int, object] = {}  # transformarea și poziția fiecărei scene (la revenirea pe etaj)
        self._deplasare = None

    def afiseaza(self, scena: ScenaEtaj) -> None:
        if self.scena is not None:
            self._vederi[id(self.scena)] = (self.transform(), self.horizontalScrollBar().value(),
                                            self.verticalScrollBar().value())
        self.scena = scena
        self.setScene(scena)
        vedere = self._vederi.get(id(scena))
        if vedere is None:
            self.potriveste()
        else:
            self.setTransform(vedere[0])
            self.horizontalScrollBar().setValue(vedere[1])
            self.verticalScrollBar().setValue(vedere[2])

    def potriveste(self) -> None:
        if self.scena:
            self.fitInView(self.scena.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def wheelEvent(self, ev) -> None:
        f = 1.2 if ev.angleDelta().y() > 0 else 1 / 1.2
        self.scale(f, f)

    def bara_la(self, poz) -> "BaraSchita | None":
        """Grinda cea mai apropiată de punctul din vedere, la cel mult PIXELI_CLIC pixeli."""
        if self.scena is None or not self.scena.bare:
            return None
        p = self.mapToScene(poz)
        t = self.transform()
        tol = self.PIXELI_CLIC / max(math.hypot(t.m11(), t.m12()), 1e-9)
        best, dist = None, tol
        for b in self.scena.bare.values():
            d = _distanta(p, b.line().p1(), b.line().p2())
            if d <= dist:
                best, dist = b, d
        return best

    def mousePressEvent(self, ev) -> None:
        poz = ev.position().toPoint()
        if ev.button() == Qt.MouseButton.LeftButton:
            bara = self.bara_la(poz)
            if bara is not None:
                self.clic_bara.emit(bara.nume)
                ev.accept()
                return
        if ev.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton):
            self._deplasare = (poz, self.horizontalScrollBar().value(), self.verticalScrollBar().value())
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            ev.accept()
            return
        super().mousePressEvent(ev)

    def mouseMoveEvent(self, ev) -> None:
        poz = ev.position().toPoint()
        if self._deplasare is not None:
            p0, h, v = self._deplasare
            self.horizontalScrollBar().setValue(h - (poz.x() - p0.x()))
            self.verticalScrollBar().setValue(v - (poz.y() - p0.y()))
            return
        peste = self.bara_la(poz) is not None
        self.viewport().setCursor(Qt.CursorShape.PointingHandCursor if peste else Qt.CursorShape.ArrowCursor)
        super().mouseMoveEvent(ev)

    def mouseReleaseEvent(self, ev) -> None:
        if self._deplasare is not None:
            self._deplasare = None
            self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
            return
        super().mouseReleaseEvent(ev)


def _distanta(p: QPointF, a: QPointF, b: QPointF) -> float:
    dx, dy = b.x() - a.x(), b.y() - a.y()
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, ((p.x() - a.x()) * dx + (p.y() - a.y()) * dy) / L2))
    return math.hypot(p.x() - a.x() - t * dx, p.y() - a.y() - t * dy)


def exporta_schita(
    ml: ModelLanturi, etaj: str, cale: str | Path, lanturi: list[Chain] | None = None,
    selectie: list[str] | None = None, lant: Chain | None = None, latime: int = 1800,
) -> Path:
    """Schița etajului în SVG sau PNG (după extensie), fără fereastră. Necesită o QApplication
    (sau QGuiApplication) creată; pentru rulare fără ecran: QT_QPA_PLATFORM=offscreen."""
    cale = Path(cale)
    scena = ScenaEtaj(ml, etaj)  # exportul folosește tema curentă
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
