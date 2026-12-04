"""Tabul „Schiță interactivă”: schița armării – aceeași ca în „Schița armării” – pe care se lucrează direct.

- click pe o armătură (eticheta sau barele) → o modifici pe loc („3Ø20 / 2Ø16”, Enter);
- click pe etrieri / barele înclinate → le modifici sau „Propune” (motorul de etrieri);
- click pe M_Rd / M_Ed → valorile secțiunii; pe un reazem și δ reazem → câmp;
- trage din M_Rd / M_Ed (sau din armătura) unui reazem:
    - spre câmpul aceleiași deschideri → δ reazem → câmp (săgeata „δ = 8 %”);
    - în vederea „Etaje și plan”, spre reazemul grinzii de pe alt etaj sau al unei grinzi paralele → transferul
      momentului din seism, de unde → unde (cât, în dialog);
- click dreapta pe o săgeată → o anulezi; în rest, acțiunile elementului și exportul.

După fiecare modificare deschiderile atinse se recalculează imediat (calculul clasic) și schița se redesenează cu
noile M_Rd / M_Ed; verificările complete rămân în „Rezultate” și în raport. Schița clasică nu se schimbă."""

from __future__ import annotations

import math
import re
from collections import namedtuple

from PySide6.QtCore import QMarginsF, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QCursor, QPainterPath, QPen
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFrame,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import armare as arm
from .. import redistribuire_camp as rc
from .. import redistribuire_manuala as rm
from .. import redistribuire_plan as rp
from .. import redistribuire_verticala as rv
from ..formatare import raport as fmt_raport
from ..proiect import configuratie, seteaza_configuratie
from .armare_schita import GRINDA, MARCAJ, TEXT_MIC, VedereDesen, _Desen, deseneaza_ansamblu, deseneaza_deschidere
from .tema import tema
from .widgeturi import DIAMETRE

Tinta = namedtuple("Tinta", "rol gid i cheie")
NUME = {"st": "reazem stânga", "dr": "reazem dreapta", "jos": "câmp (jos)"}
SENS = {"st": "I", "dr": "J"}  # reazemul cu moment negativ al sensului seismic
CHEIE = {"I": "st", "J": "dr"}
PRIORITATE = {"transfer": 0, "delta": 0, "factor": 1, "raport": 1, "armare": 2, "inclinate": 3, "etrieri": 4}
INDICIU = ("Click pe o armătură, pe etrieri sau pe M_Rd / M_Ed ca să le modifici · trage din M_Rd / M_Ed al unui "
           "reazem spre câmpul deschiderii (δ reazem → câmp) sau, în „Etaje și plan”, spre reazemul altei grinzi "
           "(transfer din seism) · click dreapta: acțiuni și export · rotița: zoom, tragere pe fundal: deplasare")


def tinta(item) -> Tinta | None:
    m = item.data(MARCAJ)
    if not m:
        return None
    rol, i, cheie = m
    return Tinta(rol, item.data(GRINDA), i, cheie)


def indexeaza(items) -> dict:
    out: dict = {}
    for it in items:
        t = tinta(it)
        if t is not None:
            out.setdefault(t, []).append(it)
    return out


def _text(items) -> QGraphicsSimpleTextItem | None:
    return next((t for t in items if isinstance(t, QGraphicsSimpleTextItem)), None)


def _reuniune(items) -> QRectF:
    r = QRectF()
    for t in items:
        r = r.united(t.sceneBoundingRect())
    return r


# ---------------------------------------------------------------- etrieri: text ↔ listă

_ETRIER = re.compile(r"^\s*(?:Ø|Φ|φ|ø|fi)?\s*(\d+(?:[.,]\d+)?)\s*/\s*(\d+(?:[.,]\d+)?)\s*"
                     r"(?:\(\s*(\d+)\s*ram\.?\s*\)|[x×]\s*(\d+))?\s*$", re.IGNORECASE)
_GRUPA = re.compile(r"^\s*(\d+)\s*(?:Ø|Φ|φ|ø|fi)\s*(\d+(?:[.,]\d+)?)\s*$", re.IGNORECASE)


def text_etrieri(etrieri) -> str:
    return " + ".join(f"Ø{float(d):g}/{float(s):g} ({int(n)} ram.)" for d, s, n in etrieri or [])


def parseaza_etrieri(s: str) -> list[list]:
    """„Ø8/150 (2 ram.)”, „8/100 x4”, „Ø8/150 + Ø8/150 (2 ram.)” → [[Ø, pas, ramuri], …]. Ridică ValueError."""
    out = []
    for parte in (s or "").split("+"):
        m = _ETRIER.match(parte)
        if not m:
            raise ValueError(f"„{parte.strip()}” nu e de forma Ø8/150 (2 ram.)")
        d, pas = float(m.group(1).replace(",", ".")), float(m.group(2).replace(",", "."))
        n = int(m.group(3) or m.group(4) or 2)
        if d not in DIAMETRE:
            raise ValueError(f"Ø{d:g} nu e un diametru disponibil ({', '.join(f'{x:g}' for x in DIAMETRE)})")
        if not 30 <= pas <= 600 or not 2 <= n <= 8:
            raise ValueError("pasul trebuie să fie între 30 și 600 mm, ramurile între 2 și 8")
        out.append([int(d) if d.is_integer() else d, pas, n])
    if not out:
        raise ValueError("cel puțin un rând de etrieri")
    return out


def parseaza_inclinate(s: str):
    """„2Ø16” → [2, 16]; gol sau „0” → None. Ridică ValueError."""
    s = (s or "").strip()
    if not s or s in ("0", "-", "—"):
        return None
    m = _GRUPA.match(s)
    if not m:
        raise ValueError(f"„{s}” nu e de forma 2Ø16")
    n, d = int(m.group(1)), float(m.group(2).replace(",", "."))
    if d not in DIAMETRE:
        raise ValueError(f"Ø{d:g} nu e un diametru disponibil")
    return [n, int(d) if d.is_integer() else d] if n > 0 else None


# ---------------------------------------------------------------- săgeți

def _capete(a: QRectF, b: QRectF) -> tuple[QPointF, QPointF]:
    """Capetele săgeții dintre două etichete: pe marginile de sus / jos (sau laterale, pe același rând)."""
    if abs(a.center().y() - b.center().y()) < max(a.height(), b.height()):
        if a.center().x() < b.center().x():
            return QPointF(a.right(), a.center().y()), QPointF(b.left(), b.center().y())
        return QPointF(a.left(), a.center().y()), QPointF(b.right(), b.center().y())
    if a.center().y() < b.center().y():
        return QPointF(a.center().x(), a.bottom()), QPointF(b.center().x(), b.top())
    return QPointF(a.center().x(), a.top()), QPointF(b.center().x(), b.bottom())


def deseneaza_sageata(s: QGraphicsScene, a: QPointF, b: QPointF, c: dict, gros: float, text: str = "",
                      curbura: float = 0.22, culoare: str = "redistribuire") -> list:
    """Săgeată curbă de la a la b (vârful la b), cu textul pe mijloc; întoarce elementele."""
    dx, dy = b.x() - a.x(), b.y() - a.y()
    L = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / L, dx / L
    ctrl = QPointF((a.x() + b.x()) / 2 + nx * L * curbura, (a.y() + b.y()) / 2 + ny * L * curbura)
    pen = QPen(QColor(c[culoare]), gros)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p = QPainterPath(a)
    p.quadTo(ctrl, b)
    out = [s.addPath(p, pen)]
    ux, uy = b.x() - ctrl.x(), b.y() - ctrl.y()
    Lu = math.hypot(ux, uy) or 1.0
    ux, uy = ux / Lu, uy / Lu
    h = gros * 6
    varf = QPainterPath(b)
    varf.lineTo(QPointF(b.x() - h * ux - 0.5 * h * uy, b.y() - h * uy + 0.5 * h * ux))
    varf.lineTo(QPointF(b.x() - h * ux + 0.5 * h * uy, b.y() - h * uy - 0.5 * h * ux))
    varf.closeSubpath()
    out.append(s.addPath(varf, pen, QBrush(QColor(c[culoare]))))
    if text:
        m = QPointF(0.25 * a.x() + 0.5 * ctrl.x() + 0.25 * b.x(), 0.25 * a.y() + 0.5 * ctrl.y() + 0.25 * b.y())
        t = _Desen(s, c, k=gros / 9).text(text, m.x(), m.y(), culoare, TEXT_MIC, "centru", True, z=9)
        fundal = s.addRect(t.sceneBoundingRect().marginsAdded(QMarginsF(gros * 2, gros, gros * 2, gros)),
                           QPen(Qt.PenStyle.NoPen), QBrush(QColor(c["desen_fundal"])))
        fundal.setZValue(8)
        out += [t, fundal]
    for it in out:
        it.setZValue(max(it.zValue(), 7))
    return out


# ---------------------------------------------------------------- vederea

class VedereInteractiva(VedereDesen):
    """Desenul cu zoom și deplasare, plus: evidențierea elementului de sub cursor, click (editare), tragere
    (săgeată de redistribuire) și meniul contextual al elementului."""

    clic = Signal(object, QPoint)  # Tinta, poziția globală
    sageata = Signal(object, object)  # Tinta sursă, Tinta destinație
    meniu = Signal(object, QPoint)  # Tinta sau None, poziția globală
    survol = Signal(object)  # Tinta sau None

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self._index: dict = {}
        self._evidentiere = None
        self._apasat = None  # (Tinta, poziția în viewport)
        self._fir = None  # săgeata temporară
        self._sub = None
        self.trasabil = lambda t: False  # elementele din care pornește o săgeată

    def seteaza(self, scena: QGraphicsScene, pastreaza_vederea: bool = False) -> None:
        self._evidentiere = self._fir = self._sub = None
        super().seteaza(scena, pastreaza_vederea)
        self._index = indexeaza(scena.items())

    def elemente(self, t: Tinta) -> list:
        return self._index.get(t, [])

    def tinta_la(self, poz: QPoint) -> Tinta | None:
        gasite = [t for t in (tinta(it) for it in self.items(QRect(poz.x() - 4, poz.y() - 4, 9, 9))) if t]
        return min(gasite, key=lambda t: PRIORITATE.get(t.rol, 9)) if gasite else None

    def _evidentiaza(self, t: Tinta | None) -> None:
        if self._evidentiere is not None and self._evidentiere.scene() is not None:
            self.scene().removeItem(self._evidentiere)
        self._evidentiere = None
        if t is None or self.scene() is None or not self.elemente(t):
            return
        c = tema().c
        r = _reuniune(self.elemente(t))
        r = r.marginsAdded(QMarginsF(*(max(r.height(), r.width()) * 0.02 + 20,) * 4))
        fill = QColor(c["accent"])
        fill.setAlpha(38)
        pen = QPen(QColor(c["accent"]), 1.5)
        pen.setCosmetic(True)
        self._evidentiere = self.scene().addRect(r, pen, QBrush(fill))
        self._evidentiere.setZValue(20)
        self._evidentiere.setAcceptedMouseButtons(Qt.MouseButton.NoButton)

    def _seteaza_sub(self, t: Tinta | None) -> None:
        if t == self._sub:
            return
        self._sub = t
        self._evidentiaza(t)
        self.viewport().setCursor(Qt.CursorShape.PointingHandCursor if t else Qt.CursorShape.ArrowCursor)
        self.survol.emit(t)

    def mousePressEvent(self, ev) -> None:
        if ev.button() == Qt.MouseButton.LeftButton:
            t = self.tinta_la(ev.position().toPoint())
            if t is not None:
                self._apasat = (t, ev.position().toPoint())
                return
        super().mousePressEvent(ev)

    def mouseMoveEvent(self, ev) -> None:
        p = ev.position().toPoint()
        if self._apasat is not None:
            t, p0 = self._apasat
            if self._fir is None and (p - p0).manhattanLength() > 8:
                if self.trasabil(t):
                    self._incepe_fir(t)
                else:  # elementul nu e sursă de săgeată: deplasare, ca pe fundal
                    self._apasat = None
                    self._deplasare = (p0, self.horizontalScrollBar().value(), self.verticalScrollBar().value())
                    self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            if self._fir is not None:
                self._muta_fir(p)
                return
            if self._apasat is not None:
                return
        if self._deplasare is None:
            self._seteaza_sub(self.tinta_la(p))
        super().mouseMoveEvent(ev)

    def mouseReleaseEvent(self, ev) -> None:
        if self._apasat is not None and ev.button() == Qt.MouseButton.LeftButton:
            t, _ = self._apasat
            self._apasat = None
            p = ev.position().toPoint()
            if self._fir is not None:
                dest = self.tinta_la(p)
                self._sterge_fir()
                if dest is not None and dest != t:
                    self.sageata.emit(t, dest)
            else:
                self.clic.emit(t, self.viewport().mapToGlobal(p))
            return
        super().mouseReleaseEvent(ev)

    def contextMenuEvent(self, ev) -> None:
        self.meniu.emit(self.tinta_la(ev.pos()), ev.globalPos())

    def leaveEvent(self, ev) -> None:
        self._seteaza_sub(None)
        super().leaveEvent(ev)

    # săgeata trasă
    def _incepe_fir(self, t: Tinta) -> None:
        r = _reuniune([x for x in self.elemente(t) if isinstance(x, QGraphicsSimpleTextItem)] or self.elemente(t))
        pen = QPen(QColor(tema().c["redistribuire"]), 2.5)
        pen.setCosmetic(True)
        pen.setStyle(Qt.PenStyle.DashLine)
        self._fir = self.scene().addPath(QPainterPath(r.center()), pen)
        self._fir.setZValue(30)
        self._fir.setData(99, r.center())
        self.viewport().setCursor(Qt.CursorShape.CrossCursor)

    def _muta_fir(self, p: QPoint) -> None:
        a = self._fir.data(99)
        b = self.mapToScene(p)
        cale = QPainterPath(a)
        cale.lineTo(b)
        self._fir.setPath(cale)
        dest = self.tinta_la(p)
        self._evidentiaza(dest if dest is not None and dest != self._apasat[0] else None)

    def _sterge_fir(self) -> None:
        if self._fir is not None and self._fir.scene() is not None:
            self.scene().removeItem(self._fir)
        self._fir = None
        self._evidentiaza(None)
        self.viewport().setCursor(Qt.CursorShape.ArrowCursor)


# ---------------------------------------------------------------- fereastra mică de editare

class Popup(QFrame):
    def __init__(self, parent, titlu: str):
        super().__init__(parent, Qt.WindowType.Popup)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.l = QVBoxLayout(self)
        self.l.setContentsMargins(10, 8, 10, 10)
        t = QLabel(f"<b>{titlu}</b>")
        self.l.addWidget(t)

    def eticheta(self, text: str, estompat: bool = False) -> QLabel:
        q = QLabel(text)
        q.setWordWrap(True)
        q.setTextFormat(Qt.TextFormat.RichText)
        if estompat:
            q.setProperty("rol", "estompat")
        q.setMaximumWidth(460)
        self.l.addWidget(q)
        return q

    def arata(self, poz: QPoint) -> None:
        self.adjustSize()
        self.move(poz + QPoint(10, 10))
        self.show()


# ---------------------------------------------------------------- tabul

class SchitaInteractiva(QWidget):
    """`tab`: TabGrinda; `indici`: deschiderile (None = toată grinda)."""

    def __init__(self, tab, indici: list[int] | None = None, parent=None):
        super().__init__(parent)
        self.tab = tab
        self.indici = indici
        self.mod = "grinda"
        self._invechit = True
        self._mod_desenat = None
        self._popup = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(60)
        self._timer.timeout.connect(self.actualizeaza)

        self.vedere = VedereInteractiva()
        self.vedere.trasabil = lambda t: t.rol in ("raport", "armare", "factor") and t.cheie in ("st", "dr")
        self.vedere.clic.connect(self._clic)
        self.vedere.sageata.connect(self._sageata)
        self.vedere.meniu.connect(self._meniu)
        self.vedere.survol.connect(lambda t: self.lbl.setText(self._descrie(t)))

        self.btn_grinda = QToolButton()
        self.btn_grinda.setText("Deschiderea" if self._o_deschidere else "Grinda")
        self.btn_etaje = QToolButton()
        self.btn_etaje.setText("Etaje și plan")
        self.btn_etaje.setToolTip("Aceeași grindă pe etajele vecine (aliniată) și grinzile paralele de pe etaj, una sub "
                                  "alta: trage săgeți între reazemele lor pentru transferul momentului din seism.")
        grup = QButtonGroup(self)
        for b, m in ((self.btn_grinda, "grinda"), (self.btn_etaje, "etaje")):
            b.setCheckable(True)
            b.setAutoRaise(False)
            grup.addButton(b)
            b.clicked.connect(lambda _=False, m=m: self.seteaza_mod(m))
        self.btn_grinda.setChecked(True)
        self.btn_etrieri = QPushButton("Propune etrierii")
        self.btn_etrieri.setToolTip("Motorul de etrieri pentru deschiderile din schiță (pasul din DC, barele înclinate "
                                    "unde ζ < −0.5 și V_max > (2 + ζ)·b·d·fctd – P 100-1/2013, 5.3.4.1.1).")
        self.btn_etrieri.clicked.connect(lambda: self.propune_etrierii(self.deschideri))
        self.btn_anuleaza = QPushButton("Anulează transferurile manuale")
        self.btn_anuleaza.clicked.connect(self.anuleaza_transferurile)
        self.btn_potriveste = QPushButton("Potrivește")
        self.btn_potriveste.clicked.connect(self.vedere.potriveste)
        self.lbl = QLabel(INDICIU)
        self.lbl.setWordWrap(True)
        self.lbl.setProperty("rol", "estompat")
        self.lbl.setTextFormat(Qt.TextFormat.RichText)
        self.lbl.setMinimumHeight(36)

        sus = QHBoxLayout()
        for b in (self.btn_grinda, self.btn_etaje):
            sus.addWidget(b)
        sus.addStretch(1)
        for b in (self.btn_etrieri, self.btn_anuleaza, self.btn_potriveste):
            sus.addWidget(b)
        l = QVBoxLayout(self)
        l.setContentsMargins(0, 4, 0, 0)
        l.addLayout(sus)
        l.addWidget(self.lbl)
        l.addWidget(self.vedere, 1)
        tema().schimbata.connect(self.programeaza)

    # ------------------------------------------------------------ date

    @property
    def _o_deschidere(self) -> bool:
        return self.indici is not None and len(self.indici) == 1

    @property
    def deschideri(self) -> list[int]:
        return list(range(len(self.tab.g.deschideri))) if self.indici is None else list(self.indici)

    def proiect(self):
        f = getattr(self.tab, "proiect", None)
        return f() if callable(f) else None

    def _reguli(self):
        from ..propunere import Reguli
        pr = self.proiect()
        try:
            return Reguli.din_dict(pr.reguli_armare) if pr is not None and pr.reguli_armare else Reguli()
        except (ValueError, TypeError, KeyError):
            return Reguli()

    def _grinda(self, gid):
        if gid is None or gid == self.tab.g.id:
            return self.tab.g
        pr = self.proiect()
        return next((x for x in (pr.grinzi if pr else []) if x.id == gid), None)

    def programeaza(self) -> None:
        """Calcul nou sau date modificate: redesenarea (imediat dacă tabul e vizibil, altfel la afișare)."""
        self._invechit = True
        if self.isVisible():
            self._timer.start()

    def showEvent(self, ev) -> None:
        super().showEvent(ev)
        if self._invechit:
            self.actualizeaza()

    def seteaza_mod(self, mod: str) -> None:
        self.mod = mod
        (self.btn_etaje if mod == "etaje" else self.btn_grinda).setChecked(True)
        self.actualizeaza()

    # ------------------------------------------------------------ desen

    def actualizeaza(self) -> None:
        self._invechit = False
        g = self.tab.sincronizeaza()
        c = tema().c
        s = QGraphicsScene()
        s.setBackgroundBrush(QBrush(QColor(c["desen_fundal"])))
        if self.mod == "etaje":
            self._deseneaza_etaje(s, g, c)
        else:
            self._deseneaza_grinda(s, g, c)
        self.vedere.seteaza(s, pastreaza_vederea=self._mod_desenat == self.mod)
        self._mod_desenat = self.mod
        pr = self.proiect()
        self.btn_anuleaza.setEnabled(pr is not None and rm.are_transferuri(pr, g))

    def _deseneaza_grinda(self, s: QGraphicsScene, g, c: dict) -> None:
        if self._o_deschidere:
            i = self.indici[0]
            d = g.deschideri[i]
            deseneaza_deschidere(s, d, g.materiale, c, self.tab._titlu_deschidere(d), d.rezultat, i=i)
        else:
            deseneaza_ansamblu(s, g, c, g.titlu + (f" · etaj {g.etaj}" if g.etaj else ""))
        for it in s.items():
            it.setData(GRINDA, g.id)
        index = indexeaza(s.items())
        self._suprapuneri(s, g, c, index, self.deschideri)

    def _deseneaza_etaje(self, s: QGraphicsScene, g, c: dict) -> None:
        D = _Desen(s, c)
        pr = self.proiect()
        if pr is None:
            D.text("Grinda nu face parte dintr-un proiect: nu există etaje vecine.", 0, 0)
            return
        reguli = self._reguli()
        sv, sp = rv.Setari.din_reguli(reguli), rp.Setari.din_reguli(reguli)
        vert = rv.stiva(pr, g, sv, raza=sv.etaje)
        plan = rp.paralele(pr, g, sp)
        randuri = [("Pe verticală – aceeași grindă, aliniată (etichetă și poziție în plan), "
                    f"±{sv.etaje} etaje, de sus în jos", None)]
        randuri += [(f"{x.etaj} · {x.titlu}" + ("  (grinda curentă)" if x is g else f"  ({dz:+d} etaje)"), x)
                    for x, dz in vert]
        if len(vert) <= 1:
            randuri.append(("nicio grindă aliniată în proiect pe etajele vecine (creează pachetele de calcul pentru "
                            "ele din schița etajului)", None))
        randuri.append((f"În plan – grinzile paralele de pe {g.etaj or 'etaj'}", None))
        randuri += [(f"{x.etaj} · {x.titlu} · în plan" + ("  (orientată invers)" if semn < 0 else ""), x)
                    for x, semn in plan]
        if not plan:
            randuri.append(("nicio grindă paralelă în proiect pe etaj", None))
        y, stanga, desenate = 0.0, None, []
        for titlu, x in randuri:
            if x is None:  # titlu de grup / mesaj
                mesaj = titlu.startswith("nicio")
                t = D.text(titlu, stanga or 0.0, y, "cota", TEXT_MIC * (1.4 if mesaj else 2.0), "stanga", not mesaj)
                y = t.sceneBoundingRect().bottom() + 500
                continue
            tmp = QGraphicsScene()
            deseneaza_ansamblu(tmp, x, c, titlu, compact=True)
            r = tmp.itemsBoundingRect()
            dy = y - r.top()
            stanga = r.left() if stanga is None else stanga
            for it in tmp.items():
                if it.parentItem() is None:
                    tmp.removeItem(it)
                    it.moveBy(0, dy)
                    it.setData(GRINDA, x.id)
                    s.addItem(it)
            if x is g:
                fill = QColor(c["accent"])
                fill.setAlpha(18)
                fundal = s.addRect(r.translated(0, dy).marginsAdded(QMarginsF(250, 200, 250, 200)),
                                   QPen(Qt.PenStyle.NoPen), QBrush(fill))
                fundal.setZValue(-5)
            desenate.append(x)
            y += r.height() + 500
        index = indexeaza(s.items())
        for x in desenate:
            self._suprapuneri(s, x, c, index, range(len(x.deschideri)))
        self._sageti_transfer(s, desenate, c, index, g)

    def _ancora(self, index: dict, gid, i: int, cheie: str, ordine=("raport", "armare")) -> QRectF | None:
        """Dreptunghiul etichetei secțiunii: M_Rd / M_Ed, altfel eticheta armăturii (sau în `ordine`)."""
        for rol in ordine:
            t = _text(index.get(Tinta(rol, gid, i, cheie), []))
            if t is not None:
                return t.sceneBoundingRect()
        return None

    def _suprapuneri(self, s: QGraphicsScene, x, c: dict, index: dict, indici) -> None:
        """Săgețile δ reazem → câmp și factorii din seism, peste schița grinzii x."""
        for i in indici:
            d = x.deschideri[i]
            dI, dJ = rc.factori(d.intrari)
            for cheie, delta in (("st", dI), ("dr", dJ)):
                # săgeata δ: de la armătura reazemului la armătura de jos (cele mai apropiate de grindă)
                a = self._ancora(index, x.id, i, cheie, ("armare", "raport"))
                b = self._ancora(index, x.id, i, "jos", ("armare", "raport"))
                if delta > rc.TOL and a is not None and b is not None:
                    p, q = _capete(a, b)
                    gros = max(a.height() * 0.07, 5.0)
                    for it in deseneaza_sageata(s, p, q, c, gros, f"δ = {delta:.0%}",
                                                0.18 if cheie == "st" else -0.18):
                        it.setData(MARCAJ, ("delta", i, cheie))
                        it.setData(GRINDA, x.id)
                k = rv.factor(d.intrari, SENS[cheie])
                a = self._ancora(index, x.id, i, cheie)
                if abs(k - 1) > 1e-6 and a is not None:
                    D = _Desen(s, c, k=a.height() / (TEXT_MIC * 1.33))
                    t = D.text(f"seism × {k:.3f}", a.center().x(), a.top() - a.height() * 0.75, "redistribuire",
                               TEXT_MIC * 0.85, "centru", True, z=9)
                    for _ in range(8):  # urcă până nu mai acoperă alt text (numele deschiderii, ΔM)
                        r = t.sceneBoundingRect()
                        if not any(o is not t and isinstance(o, QGraphicsSimpleTextItem) for o in s.items(r)):
                            break
                        t.moveBy(0, -r.height() * 0.8)
                    t.setData(MARCAJ, ("factor", i, cheie))
                    t.setData(GRINDA, x.id)
                    t.setToolTip(self._text_factor(d.intrari, SENS[cheie]))

    def _sageti_transfer(self, s: QGraphicsScene, desenate: list, c: dict, index: dict, g) -> None:
        """Transferurile din seism ale grinzii `g` (cedează sau preia) cu grinzile desenate: de la cea care cedează la
        cele care preiau. Valorile stau lângă reazeme („seism × k”); textul pe săgeată doar la cel mult 3 săgeți."""
        locuri: dict[str, dict] = {}
        for x in desenate:
            for j, d in enumerate(x.deschideri):
                for r in rv.inregistrari(d.intrari):
                    gr = locuri.setdefault(r.get("grup", ""), {"cedeaza": {}, "preia": {}})
                    loc = (x.id, j, r.get("sens", "J"))
                    rol = "cedeaza" if r.get("rol") == "cedeaza" or float(r.get("dk", 0)) < 0 else "preia"
                    v = gr[rol].setdefault(loc, {"dk": 0.0, "tip": set()})
                    v["dk"] += float(r.get("dk", 0))
                    v["tip"].add("manual" if r.get("grup", "").startswith(rm.PREFIX) else rv.tip(r))
        for gr, v in locuri.items():
            if not any(loc[0] == g.id for rol in ("cedeaza", "preia") for loc in v[rol]):
                continue
            cu_text = len(v["preia"]) <= 3
            for (ga, ja, sa), _ in v["cedeaza"].items():
                a = self._ancora(index, ga, ja, CHEIE.get(sa, "dr"))
                for (gb, jb, sb), w in v["preia"].items():
                    b = self._ancora(index, gb, jb, CHEIE.get(sb, "dr"))
                    if a is None or b is None:
                        continue
                    p, q = _capete(a, b)
                    tip = {"verticala": "verticală", "plan": "în plan"}
                    txt = f"{' / '.join(sorted(tip.get(t_, t_) for t_ in w['tip']))} {w['dk']:+.1%}" if cu_text else ""
                    dist = math.hypot(q.x() - p.x(), q.y() - p.y()) or 1.0
                    for it in deseneaza_sageata(s, p, q, c, max(a.height() * 0.05, 4.0), txt,
                                                min(0.12, 4 * a.height() / dist)):
                        it.setData(MARCAJ, ("transfer", gr, None))
                        it.setData(GRINDA, gb)

    # ------------------------------------------------------------ texte

    def _text_factor(self, intrari: dict, sens: str) -> str:
        L = [f"Factorul momentelor din seism, sensul {sens}: {rv.factor(intrari, sens):.3f}"]
        for r in rv.inregistrari(intrari):
            if r.get("sens") == sens:
                origine = "manual" if str(r.get("grup", "")).startswith(rm.PREFIX) else rv.tip(r)
                L.append(f"  {origine}: {float(r.get('dk', 0)):+.3f} ({r.get('rol', '')}, ținta {r.get('grinda', '')} "
                         f"/ {r.get('tinta', '')})")
        return "\n".join(L)

    def _text_sectiune(self, d, cheie: str) -> str:
        s = ((d.rezultat or {}).get("sectiuni") or {}).get(cheie)
        if not s or s.get("M_Ed") is None:
            return "necalculată"
        r = s.get("raport")
        ok = bool(s.get("ok"))
        culoare = tema().c["ok" if ok else "eroare"]
        txt = (f"M_Ed = {abs(s['M_Ed']):.1f} kNm, M_Rd = {abs(s['M_Rd']):.1f} kNm → "
               f"<b style='color:{culoare}'>{'∞' if r is None else fmt_raport(r)} {'✔' if ok else '✘'}</b>")
        if s.get("As") is not None:
            txt += f" · As = {s['As']:.0f} mm² (necesar {s.get('As_nec') or 0:.0f})"
        red = s.get("redistribuire")
        if red and red.get("ok"):
            txt += f" · reazem comun: {fmt_raport(red['raport_final'])} ⇄"
        return txt

    def _text_etrieri(self, d) -> str:
        r = d.rezultat or {}
        txt = f"etrieri {text_etrieri(d.intrari.get('etrieri')) or '—'}"
        if r.get("V_etr"):
            v = r["V_Rd_s"] / r["V_etr"]
            ok = bool(r.get("ok_etrieri"))
            txt += (f" · V_Rd,s / V_Ed = <b style='color:{tema().c['ok' if ok else 'eroare']}'>{fmt_raport(v)} "
                    f"{'✔' if ok else '✘'}</b>")
        if r.get("inclinate"):
            ok = bool(r.get("ok_inclinate"))
            txt += (f" · bare înclinate necesare: Asi {r.get('Asi_eff') or 0:.0f} / {r.get('Asi_nec') or 0:.0f} mm² "
                    f"{'✔' if ok else '✘'}")
        return txt

    def _descrie(self, t: Tinta | None) -> str:
        if t is None:
            return INDICIU
        if t.rol == "transfer":
            return f"Transfer din seism ({t.i}) · click dreapta: anulează transferul"
        x = self._grinda(t.gid)
        if x is None or t.i >= len(x.deschideri):
            return INDICIU
        d = x.deschideri[t.i]
        alta = x is not self.tab.g
        pre = (f"{x.titlu} / {x.etaj} · " if alta else "") + f"D{d.index} · "
        if t.rol in ("etrieri", "inclinate"):
            return pre + self._text_etrieri(d) + ("" if alta else " · <i>click: modifică</i>")
        cheie = t.cheie or "jos"
        txt = pre + f"{NUME[cheie]}: "
        if t.rol == "armare":
            txt += arm.text(configuratie(d.intrari, cheie)) + " · "
        txt += self._text_sectiune(d, cheie)
        if cheie in ("st", "dr"):
            dI, dJ = rc.factori(d.intrari)
            delta = dI if cheie == "st" else dJ
            k = rv.factor(d.intrari, SENS[cheie])
            if delta > rc.TOL:
                txt += f" · δ = {delta:.0%}"
            if abs(k - 1) > 1e-6:
                txt += f" · seism × {k:.3f}"
            txt += " · <i>trage: spre câmp (δ)" + (" sau spre altă grindă (transfer)" if self.mod == "etaje" else "")
            txt += "</i>"
        if alta:
            txt += " · <i>se modifică din tabul grinzii ei</i>"
        elif t.rol == "armare":
            txt += " · <i>click: modifică</i>"
        return txt

    # ------------------------------------------------------------ click

    def _clic(self, t: Tinta, poz: QPoint) -> None:
        x = self._grinda(t.gid)
        if t.rol == "transfer":
            self._info_transfer(t, poz)
            return
        if x is None:
            return
        if x is not self.tab.g:
            p = Popup(self, f"{x.titlu} / {x.etaj} · D{t.i + 1}")
            p.eticheta(self._descrie(t))
            p.eticheta("Grinda e pe alt etaj sau paralelă: armarea ei se modifică din tabul ei (dublu click în lista "
                       "proiectului). Aici poți trage săgeți de transfer spre / dinspre ea.", True)
            self._arata(p, poz)
            return
        if t.rol == "armare":
            self.editeaza_armare(t.i, t.cheie, poz)
        elif t.rol in ("etrieri", "inclinate"):
            self.editeaza_etrieri(t.i, poz)
        else:
            self.detalii(t.i, t.cheie or "jos", poz)

    def _arata(self, p: Popup, poz: QPoint) -> None:
        if self._popup is not None:
            self._popup.close()
        self._popup = p
        p.arata(poz)

    def editeaza_armare(self, i: int, cheie: str, poz: QPoint) -> Popup:
        g = self.tab.sincronizeaza()
        d = g.deschideri[i]
        p = Popup(self, f"D{d.index} · {NUME[cheie]} – armătura")
        camp = QLineEdit(arm.text(configuratie(d.intrari, cheie)))
        camp.setPlaceholderText("ex. 3Ø20 / 2Ø16 (rândurile cu „/”, grupele cu „+”)")
        camp.setMinimumWidth(260)
        p.l.addWidget(camp)
        rand = QHBoxLayout()
        for text, f in (("− bară", lambda c: _schimba(c, dn=-1)), ("+ bară", lambda c: _schimba(c, dn=+1)),
                        ("Ø −", lambda c: _schimba(c, dd=-1)), ("Ø +", lambda c: _schimba(c, dd=+1))):
            b = QPushButton(text)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _=False, f=f: _modifica(camp, err, f))
            rand.addWidget(b)
        p.l.addLayout(rand)
        p.eticheta(self._text_sectiune(d, cheie))
        comun = [j for j, c_ in ((i - 1, "st"), (i + 1, "dr")) if c_ == cheie and 0 <= j < len(g.deschideri)]
        if comun and g.armare_continua:
            p.eticheta(f"Reazem comun cu D{comun[0] + 1}: armătura se schimbă pe ambele fețe.", True)
        err = p.eticheta("", False)
        err.setStyleSheet(f"color: {tema().c['eroare']}")
        b_ok = QPushButton("Aplică (Enter)")
        b_ok.setProperty("primar", True)
        p.l.addWidget(b_ok)

        def aplica():
            try:
                cfg = arm.parseaza(camp.text())
            except ValueError as e:
                err.setText(str(e))
                return
            p.close()
            self.seteaza_armare(i, cheie, cfg)

        camp.returnPressed.connect(aplica)
        b_ok.clicked.connect(aplica)
        self._arata(p, poz)
        camp.setFocus()
        camp.selectAll()
        return p

    def seteaza_armare(self, i: int, cheie: str, cfg) -> None:
        g = self.tab.sincronizeaza()
        seteaza_configuratie(g.deschideri[i].intrari, cheie, cfg)
        atinse = [i]
        if g.armare_continua:
            if cheie == "st" and i > 0:
                seteaza_configuratie(g.deschideri[i - 1].intrari, "dr", cfg)
                atinse.append(i - 1)
            elif cheie == "dr" and i + 1 < len(g.deschideri):
                seteaza_configuratie(g.deschideri[i + 1].intrari, "st", cfg)
                atinse.append(i + 1)
        self.tab.recalculeaza(atinse)

    def editeaza_etrieri(self, i: int, poz: QPoint) -> Popup:
        from ..propunere.etrieri import pas_maxim
        g = self.tab.sincronizeaza()
        d = g.deschideri[i]
        p = Popup(self, f"D{d.index} – etrieri și bare înclinate")
        p.eticheta("Etrieri (ex. Ø8/150 (2 ram.); mai multe rânduri cu „+”)", True)
        c_etr = QLineEdit(text_etrieri(d.intrari.get("etrieri")))
        c_etr.setMinimumWidth(260)
        p.l.addWidget(c_etr)
        p.eticheta("Bare înclinate pe direcție (ex. 2Ø16; gol = fără)", True)
        incl = d.intrari.get("inclinate")
        c_incl = QLineEdit(f"{int(incl[0])}Ø{float(incl[1]):g}" if incl and int(incl[0]) > 0 else "")
        p.l.addWidget(c_incl)
        p.eticheta(self._text_etrieri(d))
        try:
            s_max, expl = pas_maxim(d.intrari, self._reguli())
            p.eticheta(f"pas maxim în zona critică: {s_max:.0f} mm ({expl})", True)
        except Exception:  # noqa: BLE001 – date incomplete
            pass
        err = p.eticheta("")
        err.setStyleSheet(f"color: {tema().c['eroare']}")
        rand = QHBoxLayout()
        b_prop = QPushButton("Propune (motor)")
        b_prop.setAutoDefault(False)
        b_ok = QPushButton("Aplică (Enter)")
        b_ok.setProperty("primar", True)
        rand.addWidget(b_prop)
        rand.addStretch(1)
        rand.addWidget(b_ok)
        p.l.addLayout(rand)

        def aplica():
            try:
                etr, inc = parseaza_etrieri(c_etr.text()), parseaza_inclinate(c_incl.text())
            except ValueError as e:
                err.setText(str(e))
                return
            p.close()
            x = self.tab.sincronizeaza().deschideri[i].intrari
            x["etrieri"], x["inclinate"] = etr, inc
            self.tab.recalculeaza([i])

        def propune():
            p.close()
            self.propune_etrierii([i])

        for c_ in (c_etr, c_incl):
            c_.returnPressed.connect(aplica)
        b_ok.clicked.connect(aplica)
        b_prop.clicked.connect(propune)
        self._arata(p, poz)
        c_etr.setFocus()
        return p

    def propune_etrierii(self, indici) -> list:
        from ..propunere.etrieri import aplica_etrieri, propune_deschidere
        g = self.tab.sincronizeaza()
        reguli = self._reguli()
        rezultate = [propune_deschidere(g.deschideri[i].intrari, g.materiale, g.deschideri[i].eticheta or f"D{i + 1}",
                                        reguli, i, L0=g.deschideri[i].lumina()) for i in indici]
        aplica_etrieri(g, rezultate)
        self.tab.recalculeaza(list(indici))
        self.lbl.setText(" · ".join(f"D{e.deschidere + 1}: {e.text}" + (f", {e.text_inclinate}" if e.text_inclinate
                                                                         else "") + ("" if e.ok else f" – ✘ {e.motiv}")
                                    for e in rezultate))
        return rezultate

    # ------------------------------------------------------------ δ reazem → câmp

    def limita_delta(self, i: int, cheie: str) -> float:
        reguli = self._reguli()
        s = rc.Setari.din_reguli(reguli)
        red = float(getattr(reguli, "redistribuire_reducere_maxima", rv.REDUCERE_MAXIMA))
        return rc._limita_fata(self.tab.g.deschideri[i].intrari, SENS[cheie], s, red)

    def detalii(self, i: int, cheie: str, poz: QPoint, propus: bool = False) -> Popup:
        """Valorile secțiunii; pe un reazem și δ reazem → câmp (`propus`: δ necesar precompletat)."""
        g = self.tab.sincronizeaza()
        d = g.deschideri[i]
        p = Popup(self, f"D{d.index} · {NUME[cheie]}")
        p.eticheta(f"{arm.text(configuratie(d.intrari, cheie))} · {self._text_sectiune(d, cheie)}")
        if cheie == "jos":
            dI, dJ = rc.factori(d.intrari)
            if dI > rc.TOL or dJ > rc.TOL:
                p.eticheta(f"preia din reazeme: δ stânga {dI:.0%}, δ dreapta {dJ:.0%}", True)
            self._arata(p, poz)
            return p
        k = rv.factor(d.intrari, SENS[cheie])
        if abs(k - 1) > 1e-6:
            p.eticheta(self._text_factor(d.intrari, SENS[cheie]).replace("\n", "<br>"), True)
        dI, dJ = rc.factori(d.intrari)
        actual = dI if cheie == "st" else dJ
        lim = self.limita_delta(i, cheie)
        sec = ((d.rezultat or {}).get("sectiuni") or {}).get(cheie) or {}
        r = sec.get("raport")
        necesar = None
        if r is not None and r < 1:
            necesar = min(math.ceil((1 - r * (1 - actual)) * 100 - 1e-6) / 100, lim) if actual else \
                min(math.ceil((1 - r) * 100 - 1e-6) / 100, lim)
        rand = QHBoxLayout()
        rand.addWidget(QLabel("δ reazem → câmp"))
        sb = QDoubleSpinBox()
        sb.setRange(0.0, lim * 100)
        sb.setDecimals(0)
        sb.setSingleStep(1.0)
        sb.setSuffix(" %")
        sb.setValue((necesar if propus and necesar else actual) * 100)
        rand.addWidget(sb)
        rand.addWidget(QLabel(f"(maxim {lim:.0%})"))
        rand.addStretch(1)
        p.l.addLayout(rand)
        if necesar:
            p.eticheta(f"pentru M_Rd / M_Ed ≥ 1 e nevoie de δ ≈ {necesar:.0%}"
                       + (" (limita)" if necesar >= lim - 1e-9 else ""), True)
        if g.armare_continua and ((cheie == "st" and i > 0) or (cheie == "dr" and i + 1 < len(g.deschideri))):
            p.eticheta("Reazem comun: aceeași valoare pe ambele fețe.", True)
        p.eticheta("Momentul negativ de pe reazem scade cu δ, câmpul preia (≥ 1.10 × M câmp); ductilitatea "
                   "(SR EN 1992-1-1, 5.5) se verifică în calcul.", True)
        b_ok = QPushButton("Aplică (Enter)")
        b_ok.setProperty("primar", True)
        p.l.addWidget(b_ok)

        def aplica():
            p.close()
            self.seteaza_delta(i, cheie, sb.value() / 100)

        b_ok.clicked.connect(aplica)
        sb.lineEdit().returnPressed.connect(aplica)
        self._arata(p, poz)
        sb.setFocus()
        sb.selectAll()
        return p

    def seteaza_delta(self, i: int, cheie: str, valoare: float) -> None:
        g = self.tab.sincronizeaza()
        s = rc.Setari.din_reguli(self._reguli())

        def scrie(j: int, cap: str) -> None:
            x = g.deschideri[j].intrari
            w = dict(rc.citeste(x) or {"I": 0.0, "J": 0.0, "suprarezistenta": s.suprarezistenta})
            w[cap] = round(max(valoare, 0.0), 4)
            w["sursa"] = "manual"
            x["redistribuire_camp"] = w if (w["I"] > rc.TOL or w["J"] > rc.TOL) else None

        scrie(i, SENS[cheie])
        atinse = [i]
        if g.armare_continua:
            if cheie == "dr" and i + 1 < len(g.deschideri):
                scrie(i + 1, "I")
                atinse.append(i + 1)
            elif cheie == "st" and i > 0:
                scrie(i - 1, "J")
                atinse.append(i - 1)
        self.tab.recalculeaza(atinse)

    # ------------------------------------------------------------ săgeți trase

    def _sageata(self, src: Tinta, dst: Tinta) -> None:
        poz = QCursor.pos()
        g = self.tab.g
        if src.cheie not in ("st", "dr"):
            return
        if dst.rol == "transfer" or dst.rol == "delta":
            self.lbl.setText("Trage până pe eticheta unei secțiuni (M_Rd / M_Ed sau armătura).")
            return
        if src.gid == dst.gid and src.i == dst.i and dst.cheie in ("jos", None) and dst.rol in ("raport", "armare",
                                                                                                 "etrieri", "inclinate"):
            if src.gid != g.id:
                self.lbl.setText("δ reazem → câmp pe o altă grindă se pune din tabul ei.")
                return
            self.detalii(src.i, src.cheie, poz, propus=True)
            return
        if dst.cheie not in ("st", "dr"):
            self.lbl.setText("De pe un reazem se poate trage spre câmpul aceleiași deschideri (δ reazem → câmp) sau, "
                             "în „Etaje și plan”, spre reazemul altei grinzi (transfer din seism).")
            return
        if src.gid == dst.gid:
            self.lbl.setText("Între reazemele aceleiași grinzi nu se trage: momentele negative de la capete vin din "
                             "sensuri seismice opuse; pe un reazem comun redistribuirea între fețe e automată "
                             "(galben ⇄ în schiță).")
            return
        self.transfer(src, dst)

    def transfer(self, src: Tinta, dst: Tinta, executa: bool = True):
        """Transferul din seism de la reazemul `src` (cedează) la reazemul `dst` (preia). Transferurile manuale deja
        alese ale aceleiași ținte rămân; reducerea se alege în dialog."""
        pr = self.proiect()
        gs, gd = self._grinda(src.gid), self._grinda(dst.gid)
        if pr is None or gs is None or gd is None:
            return None
        sens, sens_d = SENS[src.cheie], SENS[dst.cheie]
        tinta_, cand = rm.candidati(pr, gs, src.i, sens, self._reguli())
        c = next((k for k in cand if k.membru.grinda is gd and k.membru.j == dst.i and k.membru.sens == sens_d), None)
        if c is None:
            alte = [k for k in cand if k.membru.grinda is gd]
            if not alte:
                msg = (f"{gd.titlu} / {gd.etaj} nu e aliniată (aceeași etichetă și poziție, ±etaje) și nici paralelă "
                       f"pe etaj cu {gs.titlu} / {gs.etaj}: nu poate prelua.")
            elif any(k.membru.j == dst.i for k in alte):
                msg = ("Sensul seismic nu corespunde (grinda e orientată invers sau reazemul e celălalt): trage spre "
                       f"reazemul {'stâng' if sens_d == 'J' else 'drept'} al deschiderii.")
            else:
                msg = f"Pe verticală preia doar aceeași deschidere: D{src.i + 1}."
            self.lbl.setText(msg)
            return None
        gr = rm.grup(gs, src.i, sens)
        deja, reducere = set(), 0.0
        for x in pr.grinzi:
            for j, d in enumerate(x.deschideri):
                for r in rv.inregistrari(d.intrari):
                    if r.get("grup") == gr:
                        if r.get("rol") == "preia":
                            deja.add((x.id, j))
                        elif x is gs and j == src.i:
                            reducere -= float(r.get("dk", 0))
        for k in cand:
            k.ales = (k.membru.grinda.id, k.membru.j) in deja
        c.ales = True
        if reducere <= 1e-9:
            reducere = (tinta_.k0 - tinta_.k_tinta) if tinta_.deficitar else 0.05
            reducere = max(min(reducere, tinta_.k0 - tinta_.k_jos), 0.0)
        dlg = DialogTransfer(gs, src.i, sens, tinta_, cand, reducere, self)
        if not executa:
            return dlg
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.aplica_transfer(gs, src.i, sens, tinta_, cand)
        return dlg

    def aplica_transfer(self, gs, j: int, sens: str, tinta_, cand) -> None:
        atinse = rm.aplica(self.proiect(), gs, j, sens, tinta_, cand)
        self.tab.dupa_redistribuire(atinse)
        self.lbl.setText(f"Transfer aplicat: {len(atinse)} grinzi modificate și recalculate.")
        self.programeaza()

    def anuleaza_grup(self, grup_: str) -> None:
        pr = self.proiect()
        if pr is None:
            return
        atinse = {}
        for x in pr.grinzi:
            for d in x.deschideri:
                v = rv.inregistrari(d.intrari)
                rest = [r for r in v if r.get("grup") != grup_]
                if len(rest) != len(v):
                    d.intrari["redistribuire_verticala"] = rest or None
                    atinse[x.id] = x
        if atinse:
            self.tab.dupa_redistribuire(list(atinse.values()))
        self.programeaza()

    def anuleaza_transferurile(self) -> None:
        pr = self.proiect()
        if pr is None:
            return
        atinse = rm.anuleaza(pr, self.tab.g)
        self.tab.dupa_redistribuire(atinse)
        self.lbl.setText(f"Transferurile manuale anulate ({len(atinse)} grinzi recalculate).")
        self.programeaza()

    def _info_transfer(self, t: Tinta, poz: QPoint) -> None:
        p = Popup(self, "Transfer din seism")
        p.eticheta(f"grupul {t.i}" + (" (ales manual)" if str(t.i).startswith(rm.PREFIX) else
                                      " (redistribuire automată)"), True)
        b = QPushButton("Anulează acest transfer")
        b.clicked.connect(lambda: (p.close(), self.anuleaza_grup(t.i)))
        p.l.addWidget(b)
        self._arata(p, poz)

    # ------------------------------------------------------------ meniul contextual

    def _meniu(self, t: Tinta | None, poz: QPoint) -> None:
        m = self.meniu_pentru(t, poz)
        m.exec(poz)

    def meniu_pentru(self, t: Tinta | None, poz: QPoint) -> QMenu:
        m = QMenu(self)
        g = self.tab.g
        if t is not None and t.rol == "transfer":
            m.addAction("Anulează acest transfer", lambda: self.anuleaza_grup(t.i))
        elif t is not None and t.gid == g.id and t.i is not None and t.i < len(g.deschideri):
            i = t.i
            if t.rol == "armare":
                m.addAction("Modifică armătura…", lambda: self.editeaza_armare(i, t.cheie, poz))
            if t.rol in ("etrieri", "inclinate"):
                m.addAction("Modifică etrierii…", lambda: self.editeaza_etrieri(i, poz))
                m.addAction("Propune etrierii (motor)", lambda: self.propune_etrierii([i]))
            if t.cheie in ("st", "dr"):
                m.addAction("δ reazem → câmp…", lambda: self.detalii(i, t.cheie, poz, propus=True))
                dI, dJ = rc.factori(g.deschideri[i].intrari)
                if (dI if t.cheie == "st" else dJ) > rc.TOL:
                    m.addAction("Elimină δ", lambda: self.seteaza_delta(i, t.cheie, 0.0))
            if m.actions():
                m.addSeparator()
        exp = self.tab.meniu_export(self.indici[0] if self._o_deschidere else -1, poz, executa=False)
        m._export = exp  # păstrează acțiunile în viață
        for a in exp.actions():
            m.addAction(a)
        return m


def _schimba(cfg, dn: int = 0, dd: int = 0):
    """Primul grup al rândului 1: ±1 bară sau diametrul următor / anterior."""
    rand = [list(x) for x in cfg[0]]
    n, d = rand[0]
    if dn:
        n = max(1, n + dn)
    if dd:
        lista = [x for x in DIAMETRE if x >= 8]
        k = min(range(len(lista)), key=lambda j: abs(lista[j] - d))
        d = lista[min(max(k + dd, 0), len(lista) - 1)]
    rand[0] = [n, d]
    return [tuple(tuple(x) for x in rand)] + list(cfg[1:])


def _modifica(camp: QLineEdit, err: QLabel, f) -> None:
    try:
        cfg = arm.parseaza(camp.text())
        if not cfg:
            cfg = ((2, 16),),
        camp.setText(arm.text(f(cfg)))
        err.setText("")
    except ValueError as e:
        err.setText(str(e))


class DialogTransfer(QDialog):
    """Transferul din seism ales prin săgeată: reducerea țintei și grinzile care preiau (cele deja alese și cea nouă)."""

    def __init__(self, gs, j: int, sens: str, tinta_, cand, reducere: float, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Transfer din seism")
        self.tinta, self.cand = tinta_, cand
        l = QVBoxLayout(self)
        l.addWidget(QLabel(f"<b>De unde:</b> {gs.titlu} / {gs.etaj} · D{j + 1} · {NUME[CHEIE[sens]]} (sensul {sens}) "
                           f"– S = {tinta_.S:.0f} kNm, MRd,max / MEd = {tinta_.cap_max:.2f}"))
        rand = QHBoxLayout()
        rand.addWidget(QLabel("Reducere"))
        self.sb = QDoubleSpinBox()
        self.sb.setRange(0.0, max((tinta_.k0 - tinta_.k_jos) * 100, 0.0))
        self.sb.setDecimals(1)
        self.sb.setSingleStep(0.5)
        self.sb.setSuffix(" %")
        self.sb.setValue(reducere * 100)
        rand.addWidget(self.sb)
        rand.addWidget(QLabel(f"(maxim {max(tinta_.k0 - tinta_.k_jos, 0):.1%}: limitele din reguli)"))
        rand.addStretch(1)
        l.addLayout(rand)
        l.addWidget(QLabel("<b>Unde</b> (preiau proporțional cu rezerva):"))
        self.bife = []
        for c in cand:
            if not c.ales:
                continue
            cb = QCheckBox()
            cb.setChecked(True)
            cb.toggled.connect(lambda v, c=c: (setattr(c, "ales", v), self._actualizeaza()))
            self.bife.append((cb, c))
            l.addWidget(cb)
        self.lbl = QLabel()
        self.lbl.setWordWrap(True)
        l.addWidget(self.lbl)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Aplică transferul")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("Renunță")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        self.btn_ok = bb.button(QDialogButtonBox.StandardButton.Ok)
        l.addWidget(bb)
        self.sb.valueChanged.connect(lambda _: self._actualizeaza())
        self._actualizeaza()

    def _actualizeaza(self) -> None:
        ok, mesaj = rm.distribuie(self.tinta, self.cand, self.sb.value() / 100)
        for cb, c in self.bife:
            m = c.membru
            tip = "verticală" if c.tip == "verticala" else "în plan"
            cb.setText(f"{c.eticheta} ({tip}) – rezervă {c.rezerva:.0f} kNm, factor {m.k0:.3f} → {m.k:.3f}")
        t = self.tinta
        cul = tema().c["ok" if ok else "atentie"]
        self.lbl.setText(f"Ținta: factor {t.k0:.3f} → {t.k:.3f} (minim admis {t.k_jos:.3f}). "
                         f"<span style='color:{cul}'>{mesaj}</span>")
        self.btn_ok.setEnabled(abs(t.dk) > 1e-9)
