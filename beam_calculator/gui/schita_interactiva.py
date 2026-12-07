"""Tabul „Schiță interactivă”: schița armării – aceeași ca în „Schița armării” – pe care se lucrează direct.

Țintele sunt **doar textele** schiței (armătura, M_Rd / M_Ed, etrierii, barele înclinate) și săgețile:

- click pe o armătură → editorul ei: rândurile de bare și grupele (combinații, ex. 2Ø25 + 2Ø20 / 2Ø20), cu
  aplicare **pe loc**, fără Enter (calculul clasic rulează imediat, schița și M_Rd / M_Ed se actualizează);
- click pe etrieri / barele înclinate → rândurile de etrieri (Ø, pas, ramuri) și barele înclinate, tot pe loc;
- click pe M_Rd / M_Ed → valorile secțiunii; pe un reazem și δ reazem → câmp, pe loc;
- trage o săgeată din M_Rd / M_Ed (sau armătura) unui reazem:
    - spre câmpul deschiderii → δ reazem → câmp;
    - spre alt reazem al grinzii → reazemul cedează deficitul către cel cu surplus (prag MRd / MEd ≥ 0.9);
    - în vederea „Pe verticală” (aceeași grindă și deschidere pe ±2 etaje) sau „În plan” (grinzile paralele de pe
      etaj), spre reazemul altei grinzi → transferul momentului din seism (cât, în dialog);
- click / click dreapta pe o săgeată → o anulezi; click dreapta în rest → acțiunile elementului și exportul.

Schița clasică nu se schimbă; verificările complete rămân în „Rezultate” și în raport."""

from __future__ import annotations

import copy
import math
import re
from collections import namedtuple

from PySide6.QtCore import QMarginsF, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QCursor, QPainterPath, QPen
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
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
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import armare as arm
from .. import redistribuire as red
from .. import redistribuire_camp as rc
from .. import redistribuire_manuala as rm
from .. import redistribuire_plan as rp
from .. import redistribuire_verticala as rv
from ..date_intrare import SetEtrieri, etrieri_din_liste
from ..formatare import raport as fmt_raport
from ..proiect import RANDURI_MAXIM, abateri_reguli, configuratie, fata_vecina, seteaza_configuratie
from ..propunere.etrieri import etrier_text
from .armare_schita import (
    GRINDA, MARCAJ, TEXT_MIC, VedereDesen, _Desen, deseneaza_ansamblu, deseneaza_deschidere, fete_rand1_continuu,
)
from .tema import tema
from .widgeturi import DIAMETRE, numar, seteaza_diametru

Tinta = namedtuple("Tinta", "rol gid i cheie")
NUME = {"st": "reazem stânga", "dr": "reazem dreapta", "jos": "câmp (jos)"}
SENS = {"st": "I", "dr": "J"}  # reazemul cu moment negativ al sensului seismic
CHEIE = {"I": "st", "J": "dr"}
SAGETI = ("transfer", "delta", "reazem")
PRIORITATE = {"transfer": 0, "delta": 0, "reazem": 0, "factor": 1, "raport": 1, "armare": 2, "inclinate": 3,
              "etrieri": 4}
TINTA = 98  # QGraphicsItem.data(TINTA) = True: element de săgeată pe care se poate da click (vârful, textul)
GRUPE_MAXIM = 3
DIAM_BARE = [d for d in DIAMETRE if d >= 8]
INDICIU = ("Click pe un text (armătură, etrieri, M_Rd / M_Ed) ca să-l modifici – se aplică pe loc · trage din M_Rd / "
           "M_Ed al unui reazem spre câmp (δ), spre alt reazem al grinzii sau, în „Pe verticală” / „În plan”, spre "
           "reazemul altei grinzi · click pe o săgeată: anulare · rotița: zoom, tragere pe fundal: deplasare")
MODURI = {"grinda": "", "verticala": "verticala", "plan": "plan"}


def tinta(item) -> Tinta | None:
    m = item.data(MARCAJ)
    if not m:
        return None
    rol, i, cheie = m
    return Tinta(rol, item.data(GRINDA), i, cheie)


def tintibil(item) -> bool:
    """Doar textele și elementele marcate ale săgeților primesc click (nu barele, etrierii sau curbele)."""
    return isinstance(item, QGraphicsSimpleTextItem) or bool(item.data(TINTA))


def indexeaza(items) -> dict:
    out: dict = {}
    for it in items:
        t = tinta(it)
        if t is not None:
            out.setdefault(t, []).append(it)
    return out


def _text(items) -> QGraphicsSimpleTextItem | None:
    return next((t for t in items if isinstance(t, QGraphicsSimpleTextItem)), None)


def _acopera(s: QGraphicsScene, t) -> bool:
    """Textul t se suprapune peste alt text al scenei."""
    return any(o is not t and isinstance(o, QGraphicsSimpleTextItem) for o in s.items(t.sceneBoundingRect()))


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
    return " + ".join(etrier_text(e) for e in etrieri_din_liste(etrieri or []))


def _num(d: float):
    return int(d) if float(d).is_integer() else float(d)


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
        out.append([_num(d), pas, n])
    if not out:
        raise ValueError("cel puțin un rând de etrieri")
    return [e.ca_lista() for e in etrieri_din_liste(out)]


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
    return [n, _num(d)] if n > 0 else None


# ---------------------------------------------------------------- săgeți

def _capete(a: QRectF, b: QRectF) -> tuple[QPointF, QPointF, bool]:
    """Capetele săgeții dintre două etichete (pe marginile de sus / jos sau laterale) și dacă sunt pe același rând."""
    if abs(a.center().y() - b.center().y()) < max(a.height(), b.height()):
        if a.center().x() < b.center().x():
            return QPointF(a.right(), a.center().y()), QPointF(b.left(), b.center().y()), True
        return QPointF(a.left(), a.center().y()), QPointF(b.right(), b.center().y()), True
    if a.center().y() < b.center().y():
        return QPointF(a.center().x(), a.bottom()), QPointF(b.center().x(), b.top()), False
    return QPointF(a.center().x(), a.top()), QPointF(b.center().x(), b.bottom()), False


def deseneaza_sageata(s: QGraphicsScene, a: QPointF, b: QPointF, c: dict, gros: float, text: str = "",
                      curbura: float = 0.22, culoare: str = "redistribuire") -> list:
    """Săgeată curbă de la a la b (vârful la b), cu textul pe mijloc; întoarce elementele. Vârful, textul și fundalul
    lui sunt marcate ca ținte de click (curba nu: zona ei de selecție ar acoperi desenul)."""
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
    v = s.addPath(varf, pen, QBrush(QColor(c[culoare])))
    v.setData(TINTA, True)
    out.append(v)
    if text:
        m = QPointF(0.25 * a.x() + 0.5 * ctrl.x() + 0.25 * b.x(), 0.25 * a.y() + 0.5 * ctrl.y() + 0.25 * b.y())
        t = _Desen(s, c, k=gros / 9).text(text, m.x(), m.y(), culoare, TEXT_MIC, "centru", True, z=9)
        fundal = s.addRect(t.sceneBoundingRect().marginsAdded(QMarginsF(gros * 2, gros, gros * 2, gros)),
                           QPen(Qt.PenStyle.NoPen), QBrush(QColor(c["desen_fundal"])))
        fundal.setZValue(8)
        fundal.setData(TINTA, True)
        out += [t, fundal]
    for it in out:
        it.setZValue(max(it.zValue(), 7))
    return out


# ---------------------------------------------------------------- vederea

class VedereInteractiva(VedereDesen):
    """Desenul cu zoom și deplasare, plus: evidențierea textului de sub cursor, click (editare), tragere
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
        """Elementele pe care se dă click ale țintei (textele / vârful și textul săgeții)."""
        return [x for x in self._index.get(t, []) if tintibil(x)]

    def tinta_la(self, poz: QPoint) -> Tinta | None:
        gasite = [t for t in (tinta(it) for it in self.items(QRect(poz.x() - 3, poz.y() - 3, 7, 7)) if tintibil(it))
                  if t]
        return min(gasite, key=lambda t: PRIORITATE.get(t.rol, 9)) if gasite else None

    def _evidentiaza(self, t: Tinta | None) -> None:
        if self._evidentiere is not None and self._evidentiere.scene() is not None:
            self.scene().removeItem(self._evidentiere)
        self._evidentiere = None
        if t is None or self.scene() is None or not self.elemente(t):
            return
        c = tema().c
        items = self.elemente(t)
        r = _reuniune(items)
        r = r.marginsAdded(QMarginsF(*(r.height() * 0.12,) * 4))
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
                else:  # textul nu e sursă de săgeată: deplasare, ca pe fundal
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
        r = _reuniune(self.elemente(t))
        pen = QPen(QColor(tema().c["redistribuire"]), 2.5)
        pen.setCosmetic(True)
        pen.setStyle(Qt.PenStyle.DashLine)
        self._fir = self.scene().addPath(QPainterPath(r.center()), pen)
        self._fir.setZValue(30)
        self._fir.setData(99, r.center())
        self.viewport().setCursor(Qt.CursorShape.CrossCursor)

    def _muta_fir(self, p: QPoint) -> None:
        a = self._fir.data(99)
        cale = QPainterPath(a)
        cale.lineTo(self.mapToScene(p))
        self._fir.setPath(cale)
        dest = self.tinta_la(p)
        self._evidentiaza(dest if dest is not None and dest != self._apasat[0] else None)

    def _sterge_fir(self) -> None:
        if self._fir is not None and self._fir.scene() is not None:
            self.scene().removeItem(self._fir)
        self._fir = None
        self._evidentiaza(None)
        self.viewport().setCursor(Qt.CursorShape.ArrowCursor)


# ---------------------------------------------------------------- ferestrele mici de editare (aplicare pe loc)

class Popup(QFrame):
    def __init__(self, parent, titlu: str):
        super().__init__(parent, Qt.WindowType.Popup)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.l = QVBoxLayout(self)
        self.l.setContentsMargins(10, 8, 10, 10)
        self.l.addWidget(QLabel(f"<b>{titlu}</b>"))

    def eticheta(self, text: str, estompat: bool = False) -> QLabel:
        q = QLabel(text)
        q.setWordWrap(True)
        q.setTextFormat(Qt.TextFormat.RichText)
        if estompat:
            q.setProperty("rol", "estompat")
        q.setMaximumWidth(480)
        self.l.addWidget(q)
        return q

    def arata(self, poz: QPoint) -> None:
        self.adjustSize()
        self.move(poz + QPoint(10, 10))
        self.show()


def _combo_diametru(valori, d) -> QComboBox:
    cb = QComboBox()
    for x in valori:
        cb.addItem(f"Ø{x:g}", x)
    seteaza_diametru(cb, float(d))
    return cb


def _spin(minim: int, maxim: int, valoare: int, pas: int = 1, sufix: str = "") -> QSpinBox:
    sb = QSpinBox()
    sb.setRange(minim, maxim)
    sb.setSingleStep(pas)
    sb.setValue(int(valoare))
    if sufix:
        sb.setSuffix(sufix)
    sb.setKeyboardTracking(True)
    return sb


class _EditorLive(Popup):
    """Popup care aplică modificările la ~0.25 s după ultima schimbare (calculul clasic + redesenarea schiței)."""

    def __init__(self, panou: "SchitaInteractiva", titlu: str):
        super().__init__(panou, titlu)
        self.panou = panou
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self.aplica)

    def schimbat(self, *_) -> None:
        self._timer.start()

    def aplica(self) -> None:  # suprascris
        pass

    def hideEvent(self, ev) -> None:  # închis înainte de pauză: se aplică ce s-a scris
        if self._timer.isActive():
            self._timer.stop()
            self.aplica()
        super().hideEvent(ev)


class EditorArmare(_EditorLive):
    """Armătura unei secțiuni pe rânduri (cel mult 2) și grupe (cel mult 3 pe rând): n × Ø; textul echivalent se poate
    și scrie direct („2Ø25 + 2Ø20 / 2Ø20”)."""

    def __init__(self, panou: "SchitaInteractiva", i: int, cheie: str):
        g = panou.tab.g
        d = g.deschideri[i]
        super().__init__(panou, f"D{d.index} · {NUME[cheie]} – armătura")
        self.i, self.cheie = i, cheie
        self.cfg = [list(map(list, r)) for r in configuratie(d.intrari, cheie)] or [[[3, 20]]]
        self.corp = QWidget()
        self.l_corp = QVBoxLayout(self.corp)
        self.l_corp.setContentsMargins(0, 0, 0, 0)
        self.l.addWidget(self.corp)
        self.camp = QLineEdit()
        self.camp.setPlaceholderText("sau scrie: 2Ø25 + 2Ø20 / 2Ø20 (rândurile cu „/”, grupele cu „+”)")
        self.camp.setMinimumWidth(320)
        self.camp.textEdited.connect(self._text_scris)
        self.l.addWidget(self.camp)
        vecina = fata_vecina(g, i, cheie)
        if vecina and (g.armare_continua or vecina[2]):
            j, _, doar_rand1 = vecina
            text = "Rândul 1 se schimbă pe ambele fețe." if doar_rand1 else "Armătura se schimbă pe ambele fețe."
            self.eticheta(f"Reazem comun cu D{j + 1}. {text}", True)
        self.info = self.eticheta("")
        self.err = self.eticheta("")
        self.err.setStyleSheet(f"color: {tema().c['eroare']}")
        self._construieste()
        self._info()

    def _construieste(self) -> None:
        while self.l_corp.count():
            it = self.l_corp.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
            elif it.layout():
                _goleste(it.layout())
        self.widgeturi = []
        for r, rand in enumerate(self.cfg):
            w_rand = QWidget()
            lr = QHBoxLayout(w_rand)
            lr.setContentsMargins(0, 0, 0, 0)
            lr.addWidget(QLabel(f"rândul {r + 1}:"))
            grupe = []
            for k, (n, d) in enumerate(rand):
                if k:
                    lr.addWidget(QLabel("+"))
                sn = _spin(1, 12, n)
                sd = _combo_diametru(DIAM_BARE, d)
                sn.valueChanged.connect(self._din_widgeturi)
                sd.currentIndexChanged.connect(self._din_widgeturi)
                lr.addWidget(sn)
                lr.addWidget(sd)
                if len(rand) > 1:
                    b = QToolButton()
                    b.setText("×")
                    b.setToolTip("Șterge grupa")
                    b.clicked.connect(lambda _=False, r=r, k=k: self._sterge_grupa(r, k))
                    lr.addWidget(b)
                grupe.append((sn, sd))
            if len(rand) < GRUPE_MAXIM:
                b = QToolButton()
                b.setText("+ grupă")
                b.setToolTip("Adaugă o grupă de bare pe rând (combinație de diametre)")
                b.clicked.connect(lambda _=False, r=r: self._adauga_grupa(r))
                lr.addWidget(b)
            lr.addStretch(1)
            self.widgeturi.append(grupe)
            self.l_corp.addWidget(w_rand)
        rand_b = QHBoxLayout()
        if len(self.cfg) < RANDURI_MAXIM:
            b = QPushButton("+ rând")
            b.setAutoDefault(False)
            b.setToolTip("Al doilea rând de bare (spre interiorul secțiunii)")
            b.clicked.connect(self._adauga_rand)
            rand_b.addWidget(b)
        if len(self.cfg) > 1:
            b = QPushButton("− rând")
            b.setAutoDefault(False)
            b.clicked.connect(self._sterge_rand)
            rand_b.addWidget(b)
        rand_b.addStretch(1)
        self.l_corp.addLayout(rand_b)
        self.camp.setText(arm.text([tuple(map(tuple, r)) for r in self.cfg]))
        self.adjustSize()

    def _din_widgeturi(self, *_) -> None:
        self.cfg = [[[sn.value(), sd.currentData()] for sn, sd in grupe] for grupe in self.widgeturi]
        self.camp.setText(arm.text([tuple(map(tuple, r)) for r in self.cfg]))
        self.err.setText("")
        self.schimbat()

    def _text_scris(self, s: str) -> None:
        try:
            cfg = arm.parseaza(s)
        except ValueError as e:
            self.err.setText(str(e))
            return
        if len(cfg) > RANDURI_MAXIM:
            self.err.setText(f"cel mult {RANDURI_MAXIM} rânduri (regula programului)")
            return
        self.err.setText("")
        self.cfg = [list(map(list, r)) for r in cfg]
        poz = self.camp.cursorPosition()
        self._construieste()
        self.camp.setText(s)
        self.camp.setCursorPosition(poz)
        self.schimbat()

    def _adauga_grupa(self, r: int) -> None:
        n, d = self.cfg[r][-1]
        self.cfg[r].append([2, d])
        self._construieste()
        self.schimbat()

    def _sterge_grupa(self, r: int, k: int) -> None:
        del self.cfg[r][k]
        self._construieste()
        self.schimbat()

    def _adauga_rand(self) -> None:
        n, d = self.cfg[0][0]
        self.cfg.append([[2, d]])
        self._construieste()
        self.schimbat()

    def _sterge_rand(self) -> None:
        self.cfg.pop()
        self._construieste()
        self.schimbat()

    def aplica(self) -> None:
        cfg = tuple(tuple((int(n), float(d)) for n, d in r) for r in self.cfg)
        if arm.normalizeaza(cfg) != arm.normalizeaza(configuratie(self.panou.tab.g.deschideri[self.i].intrari,
                                                                   self.cheie)):
            self.panou.seteaza_armare(self.i, self.cheie, cfg)
        self._info()

    def _info(self) -> None:
        d = self.panou.tab.g.deschideri[self.i]
        txt = self.panou._text_sectiune(d, self.cheie)
        abateri = [a for a in abateri_reguli(d.intrari) if a.startswith(NUME_ABATERI[self.cheie])]
        if abateri:
            txt += "<br><span style='color:%s'>⚠ %s</span>" % (tema().c["atentie"], "<br>⚠ ".join(abateri))
        self.info.setText(txt)


NUME_ABATERI = {"st": "reazem stânga", "dr": "reazem dreapta", "jos": "câmp"}


def _goleste(layout) -> None:
    while layout.count():
        it = layout.takeAt(0)
        if it.widget():
            it.widget().deleteLater()
        elif it.layout():
            _goleste(it.layout())


class EditorEtrieri(_EditorLive):
    """Rândurile de etrieri (Ø, pas, ramuri) și barele înclinate, aplicate pe loc; „Propune” (motorul)."""

    def __init__(self, panou: "SchitaInteractiva", i: int):
        d = panou.tab.g.deschideri[i]
        super().__init__(panou, f"D{d.index} – etrieri și bare înclinate")
        self.i = i
        x = d.intrari
        self.etr = [e.ca_lista() for e in etrieri_din_liste(x.get("etrieri") or [[8, 150, 2]])]
        incl = x.get("inclinate")
        self.incl = [int(incl[0]), float(incl[1])] if incl and int(incl[0]) > 0 else [0, 16.0]
        self.corp = QWidget()
        self.l_corp = QVBoxLayout(self.corp)
        self.l_corp.setContentsMargins(0, 0, 0, 0)
        self.l.addWidget(self.corp)
        self.info = self.eticheta("")
        self.pas = self.eticheta("", True)
        rand = QHBoxLayout()
        b_prop = QPushButton("Propune (motor)")
        b_prop.setAutoDefault(False)
        b_prop.setToolTip("Motorul de etrieri: pasul din DC, barele înclinate unde ζ < −0.5 și "
                          "V_max > (2 + ζ)·b·d·fctd (P 100-1/2013, 5.3.4.1.1).")
        b_prop.clicked.connect(self.propune)
        rand.addWidget(b_prop)
        rand.addStretch(1)
        self.l.addLayout(rand)
        self._construieste()
        self._info()

    def _construieste(self) -> None:
        _goleste(self.l_corp)
        self.w_etr = []
        for k, e in enumerate(etrieri_din_liste(self.etr)):
            lr = QHBoxLayout()
            lr.addWidget(QLabel(f"Set {k + 1}"))
            sd = _combo_diametru(DIAMETRE, e.diametru)
            ss = numar(1, 1000, 2, "mm", e.pas)
            sn = _spin(2, max(2, e.ramuri), e.ramuri, 1, " ram.")
            sc = numar(0, 1000, 2, "mm", e.pas_camp or 0)
            sc.setSpecialValueText("Ca la reazem")
            for w_ in (sd, QLabel("reazem"), ss, QLabel("câmp"), sc, sn):
                lr.addWidget(w_)
            sd.currentIndexChanged.connect(self._din_widgeturi)
            ss.valueChanged.connect(self._din_widgeturi)
            sn.valueChanged.connect(self._din_widgeturi)
            sc.valueChanged.connect(self._din_widgeturi)
            if len(self.etr) > 1:
                b = QToolButton()
                b.setText("×")
                b.clicked.connect(lambda _=False, k=k: self._sterge(k))
                lr.addWidget(b)
            lr.addStretch(1)
            self.w_etr.append((sd, ss, sn, sc))
            self.l_corp.addLayout(lr)
        b = QPushButton("+ set de etrieri")
        b.setAutoDefault(False)
        b.setToolTip("Etrieri suplimentari (ex. un etrier interior pentru mai multe ramuri)")
        b.clicked.connect(self._adauga)
        lb = QHBoxLayout()
        lb.addWidget(b)
        lb.addStretch(1)
        self.l_corp.addLayout(lb)
        li = QHBoxLayout()
        li.addWidget(QLabel("bare înclinate / direcție:"))
        self.sn_i = _spin(0, 12, self.incl[0])
        self.sd_i = _combo_diametru(DIAM_BARE, self.incl[1])
        self.sn_i.valueChanged.connect(self._din_widgeturi)
        self.sd_i.currentIndexChanged.connect(self._din_widgeturi)
        li.addWidget(self.sn_i)
        li.addWidget(self.sd_i)
        li.addWidget(QLabel("(0 = fără)"))
        li.addStretch(1)
        self.l_corp.addLayout(li)
        self.adjustSize()

    def _din_widgeturi(self, *_) -> None:
        self.etr = [SetEtrieri(sd.currentData(), ss.value(), sn.value(), sc.value() or None).ca_lista()
                    for sd, ss, sn, sc in self.w_etr]
        self.incl = [self.sn_i.value(), self.sd_i.currentData()]
        self.schimbat()

    def _adauga(self) -> None:
        e = SetEtrieri.din_lista(self.etr[-1])
        self.etr.append(SetEtrieri(e.diametru, e.pas, 2, e.pas_camp).ca_lista())
        self._construieste()
        self.schimbat()

    def _sterge(self, k: int) -> None:
        del self.etr[k]
        self._construieste()
        self.schimbat()

    def aplica(self) -> None:
        x = self.panou.tab.sincronizeaza().deschideri[self.i].intrari
        etr = [e.ca_lista() for e in etrieri_din_liste(self.etr)]
        inc = [int(self.incl[0]), _num(self.incl[1])] if self.incl[0] > 0 else None
        if etr != [e.ca_lista() for e in etrieri_din_liste(x.get("etrieri") or [])] or inc != x.get("inclinate"):
            x["etrieri"], x["inclinate"] = etr, inc
            self.panou.tab.recalculeaza([self.i])
        self._info()

    def propune(self) -> None:
        self._timer.stop()
        self.panou.propune_etrierii([self.i])
        x = self.panou.tab.g.deschideri[self.i].intrari
        self.etr = [e.ca_lista() for e in etrieri_din_liste(x.get("etrieri") or [[8, 150, 2]])]
        incl = x.get("inclinate")
        self.incl = [int(incl[0]), float(incl[1])] if incl and int(incl[0]) > 0 else [0, 16.0]
        self._construieste()
        self._info()

    def _info(self) -> None:
        from ..propunere.etrieri import pas_maxim
        d = self.panou.tab.g.deschideri[self.i]
        self.info.setText(self.panou._text_etrieri(d))
        try:
            s_max, expl = pas_maxim(d.intrari, self.panou._reguli())
            self.pas.setText(f"pas maxim în zona critică: {s_max:.0f} mm ({expl})")
        except Exception:  # noqa: BLE001 – date incomplete
            self.pas.setText("")


class EditorDelta(_EditorLive):
    """Valorile secțiunii; pe un reazem și δ reazem → câmp, aplicat pe loc."""

    def __init__(self, panou: "SchitaInteractiva", i: int, cheie: str, propus: bool = False):
        g = panou.tab.g
        d = g.deschideri[i]
        super().__init__(panou, f"D{d.index} · {NUME[cheie]}")
        self.i, self.cheie = i, cheie
        self.info = self.eticheta("")
        self.sb = None
        if cheie == "jos":
            self._info()
            return
        dI, dJ = rc.factori(d.intrari)
        actual = dI if cheie == "st" else dJ
        lim = panou.limita_delta(i, cheie)
        sec = ((d.rezultat or {}).get("sectiuni") or {}).get(cheie) or {}
        r = sec.get("raport")
        necesar = None
        if r is not None and r < 1:  # MRd / (MEd·(1 − δ)) ≥ 1, cu MEd fără δ = MEd_actual / (1 − δ_actual)
            necesar = min(math.ceil((1 - r * (1 - actual)) * 100 - 1e-6) / 100, lim)
        rand = QHBoxLayout()
        rand.addWidget(QLabel("δ reazem → câmp"))
        self.sb = QDoubleSpinBox()
        self.sb.setRange(0.0, lim * 100)
        self.sb.setDecimals(0)
        self.sb.setSingleStep(1.0)
        self.sb.setSuffix(" %")
        self.sb.setValue((necesar if propus and necesar else actual) * 100)
        self.sb.valueChanged.connect(self.schimbat)
        rand.addWidget(self.sb)
        rand.addWidget(QLabel(f"(maxim {lim:.0%})"))
        rand.addStretch(1)
        self.l.addLayout(rand)
        if necesar:
            self.eticheta(f"pentru M_Rd / M_Ed ≥ 1 e nevoie de δ ≈ {necesar:.0%}"
                          + (" (limita)" if necesar >= lim - 1e-9 else ""), True)
        if g.armare_continua and ((cheie == "st" and i > 0) or (cheie == "dr" and i + 1 < len(g.deschideri))):
            self.eticheta("Reazem comun: aceeași valoare pe ambele fețe.", True)
        self.eticheta("Momentul negativ de pe reazem scade cu δ, câmpul preia (≥ 1.10 × M câmp); ductilitatea "
                      "(SR EN 1992-1-1, 5.5) se verifică în calcul.", True)
        self._info()
        if propus and necesar and abs(necesar - actual) > 1e-9:
            self.schimbat()

    def aplica(self) -> None:
        if self.sb is not None:
            dI, dJ = rc.factori(self.panou.tab.g.deschideri[self.i].intrari)
            if abs((dI if self.cheie == "st" else dJ) - self.sb.value() / 100) > 1e-9:
                self.panou.seteaza_delta(self.i, self.cheie, self.sb.value() / 100)
        self._info()

    def _info(self) -> None:
        d = self.panou.tab.g.deschideri[self.i]
        txt = f"{arm.text(configuratie(d.intrari, self.cheie))} · {self.panou._text_sectiune(d, self.cheie)}"
        if self.cheie == "jos":
            dI, dJ = rc.factori(d.intrari)
            if dI > rc.TOL or dJ > rc.TOL:
                txt += f"<br>preia din reazeme: δ stânga {dI:.0%}, δ dreapta {dJ:.0%}"
        else:
            k = rv.factor(d.intrari, SENS[self.cheie])
            if abs(k - 1) > 1e-6:
                txt += "<br>" + text_factor(d.intrari, SENS[self.cheie]).replace("\n", "<br>")
        self.info.setText(txt)


# ---------------------------------------------------------------- desenul (fără widget: tab, export, CLI)

def text_factor(intrari: dict, sens: str) -> str:
    L = [f"Factorul momentelor din seism, sensul {sens}: {rv.factor(intrari, sens):.3f}"]
    for r in rv.inregistrari(intrari):
        if r.get("sens") == sens:
            origine = "manual" if str(r.get("grup", "")).startswith(rm.PREFIX) else rv.tip(r)
            L.append(f"  {origine}: {float(r.get('dk', 0)):+.3f} ({r.get('rol', '')}, ținta {r.get('grinda', '')} "
                     f"/ {r.get('tinta', '')})")
    return "\n".join(L)


class DesenSchita:
    """Schița interactivă ca scenă: schița armării plus redistribuirile (δ reazem → câmp, „seism × k”, săgețile
    reazem → reazem cu ΔM, transferurile pe verticală / în plan). `mod`: „grinda”, „verticala”, „plan”;
    `indici`: o singură deschidere ([j]) sau toată grinda (None); `transferuri`: rezultatul `redistribuire.aplica`."""

    def __init__(self, g, pr=None, reguli=None, transferuri=None, indici: list[int] | None = None,
                 titlu_deschidere=None):
        from ..propunere import Reguli
        self.g, self.pr = g, pr
        if reguli is None:
            try:
                reguli = Reguli.din_dict(pr.reguli_armare) if pr is not None and pr.reguli_armare else Reguli()
            except (ValueError, TypeError, KeyError):
                reguli = Reguli()
        self.reguli = reguli
        self.transferuri = list(transferuri or [])
        self.indici = indici
        self.titlu_deschidere = titlu_deschidere or (
            lambda d: f"Deschiderea {d.index} · {d.eticheta}" + (f" · {g.etaj}" if g.etaj else ""))

    @property
    def _o_deschidere(self) -> bool:
        return self.indici is not None and len(self.indici) == 1

    @property
    def deschideri(self) -> list[int]:
        return list(range(len(self.g.deschideri))) if self.indici is None else list(self.indici)

    def scena(self, mod: str = "grinda", c: dict | None = None) -> QGraphicsScene:
        c = c or tema().c
        s = QGraphicsScene()
        s.setBackgroundBrush(QBrush(QColor(c["desen_fundal"])))
        if mod == "grinda":
            self._deseneaza_grinda(s, self.g, c)
        else:
            self._deseneaza_randuri(s, self.g, c, mod)
        return s

    def _deseneaza_grinda(self, s: QGraphicsScene, g, c: dict) -> None:
        if self._o_deschidere:
            i = self.indici[0]
            d = g.deschideri[i]
            deseneaza_deschidere(s, d, g.materiale, c, self.titlu_deschidere(d), d.rezultat, i=i,
                                 rand1_continuu=fete_rand1_continuu(g, i))
        else:
            deseneaza_ansamblu(s, g, c, g.titlu + (f" · etaj {g.etaj}" if g.etaj else ""))
        for it in s.items():
            it.setData(GRINDA, g.id)
        index = indexeaza(s.items())
        if not self._o_deschidere:
            self._etichete_etrieri(s, g, c, index, self.deschideri)
            index = indexeaza(s.items())
        self._suprapuneri(s, g, c, index, self.deschideri)
        self._sageti_reazeme(s, g, c, index, self.deschideri)

    def _deseneaza_rand(self, x, c: dict, titlu: str, j: int | None) -> QGraphicsScene:
        """Schița unei grinzi (sau doar a deschiderii j) pentru vederile cu mai multe grinzi."""
        tmp = QGraphicsScene()
        if j is None:
            deseneaza_ansamblu(tmp, x, c, titlu, compact=True)
        else:
            sub = copy.copy(x)
            sub.deschideri = [x.deschideri[j]]
            deseneaza_ansamblu(tmp, sub, c, titlu, compact=True)
            for it in tmp.items():
                m = it.data(MARCAJ)
                if m:
                    it.setData(MARCAJ, (m[0], j, m[2]))
        return tmp

    def _deseneaza_randuri(self, s: QGraphicsScene, g, c: dict, mod: str) -> None:
        """„Pe verticală”: aceeași grindă (doar deschiderea curentă, în tabul unei deschideri) pe ±etaje; „În plan”:
        grinda curentă și grinzile paralele de pe etaj."""
        D = _Desen(s, c)
        pr = self.pr
        if pr is None:
            D.text("Grinda nu face parte dintr-un proiect: nu există alte grinzi.", 0, 0)
            return
        reguli = self.reguli
        j = self.indici[0] if self._o_deschidere else None
        randuri: list[tuple[str, object, int | None]] = []
        if mod == "verticala":
            sv = rv.Setari.din_reguli(reguli)
            stiva = rv.stiva(pr, g, sv, raza=sv.etaje)
            titlu = (f"Pe verticală – {g.titlu}" + (f", D{j + 1}" if j is not None else "") +
                     f", ±{sv.etaje} etaje (aliniată: etichetă și poziție în plan), de sus în jos")
            for x, dz in stiva:
                if j is not None and j >= len(x.deschideri):
                    continue
                randuri.append((f"{x.etaj} · {x.titlu}" + (f" · D{j + 1}" if j is not None else "")
                                + ("  (grinda curentă)" if x is g else f"  ({dz:+d} etaje)"), x, j))
            gol = ("nicio grindă aliniată în proiect pe etajele vecine (creează pachetele de calcul pentru ele din "
                   "schița etajului)") if len(stiva) <= 1 else ""
        else:
            sp = rp.Setari.din_reguli(reguli)
            paralele = rp.paralele(pr, g, sp)
            titlu = f"În plan – {g.titlu} și grinzile paralele de pe {g.etaj or 'etaj'}"
            randuri.append((f"{g.etaj} · {g.titlu}" + (f" · D{j + 1}" if j is not None else "") + "  (grinda curentă)",
                            g, j))
            randuri += [(f"{x.etaj} · {x.titlu} · în plan" + ("  (orientată invers)" if semn < 0 else ""), x, None)
                        for x, semn in paralele]
            gol = "nicio grindă paralelă în proiect pe etaj" if not paralele else ""
        t = D.text(titlu, 0.0, 0.0, "cota", TEXT_MIC * 2.0, "stanga", True)
        y = t.sceneBoundingRect().bottom() + 500
        if gol:
            t = D.text(gol, 0.0, y, "atentie", TEXT_MIC * 1.4, "stanga")
            y = t.sceneBoundingRect().bottom() + 500
        desenate = []
        for eticheta, x, jx in randuri:
            tmp = self._deseneaza_rand(x, c, eticheta, jx)
            r = tmp.itemsBoundingRect()
            dy = y - r.top()
            dx = -r.left()
            for it in tmp.items():
                if it.parentItem() is None:
                    tmp.removeItem(it)
                    it.moveBy(dx, dy)
                    it.setData(GRINDA, x.id)
                    s.addItem(it)
            if x is g:
                fill = QColor(c["accent"])
                fill.setAlpha(18)
                fundal = s.addRect(r.translated(dx, dy).marginsAdded(QMarginsF(250, 200, 250, 200)),
                                   QPen(Qt.PenStyle.NoPen), QBrush(fill))
                fundal.setZValue(-5)
            desenate.append((x, jx))
            y += r.height() + 500
        index = indexeaza(s.items())
        for x, jx in desenate:
            ind = range(len(x.deschideri)) if jx is None else [jx]
            self._etichete_etrieri(s, x, c, index, ind)
        index = indexeaza(s.items())
        for x, jx in desenate:
            ind = range(len(x.deschideri)) if jx is None else [jx]
            self._suprapuneri(s, x, c, index, ind)
        self._sageti_transfer(s, [x for x, _ in desenate], c, index, g, {MODURI[mod]})

    def _ancora(self, index: dict, gid, i: int, cheie: str, ordine=("raport", "armare")) -> QRectF | None:
        """Dreptunghiul etichetei secțiunii: M_Rd / M_Ed, altfel eticheta armăturii (sau în `ordine`)."""
        for rol in ordine:
            t = _text(index.get(Tinta(rol, gid, i, cheie), []))
            if t is not None:
                return t.sceneBoundingRect()
        return None

    def _etichete_etrieri(self, s: QGraphicsScene, x, c: dict, index: dict, indici) -> None:
        """În ansamblu etrierii nu au text: o etichetă sub câmpul fiecărei deschideri (ținta click-ului)."""
        for i in indici:
            jos = [t for rol in ("armare", "raport", "inclinate") for t in index.get(Tinta(rol, x.id, i, None if
                   rol == "inclinate" else "jos"), []) if isinstance(t, QGraphicsSimpleTextItem)]
            if not jos:
                continue
            r = _reuniune(jos)
            ref = _text(index.get(Tinta("armare", x.id, i, "jos"), [])) or jos[0]
            D = _Desen(s, c, k=ref.sceneBoundingRect().height() / (TEXT_MIC * 1.33))
            etr = x.deschideri[i].intrari.get("etrieri") or []
            h = ref.sceneBoundingRect().height()
            t = D.text(f"etrieri {text_etrieri(etr) or '—'}", r.center().x(), r.bottom() + h * 0.6, "etrier",
                       TEXT_MIC * 0.9, "centru")
            if _acopera(s, t):  # sub câmp e cota deschiderii: lângă ultimul rând al etichetelor de jos
                ultim = max(jos, key=lambda x: x.sceneBoundingRect().bottom()).sceneBoundingRect()
                t.setPos(t.pos() + QPointF(ultim.right() + h * 0.6 - t.sceneBoundingRect().left(),
                                           ultim.center().y() - t.sceneBoundingRect().center().y()))
            t.setData(MARCAJ, ("etrieri", i, None))
            t.setData(GRINDA, x.id)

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
                    p, q, _ = _capete(a, b)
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
                        if not _acopera(s, t):
                            break
                        t.moveBy(0, -t.sceneBoundingRect().height() * 0.8)
                    t.setData(MARCAJ, ("factor", i, cheie))
                    t.setData(GRINDA, x.id)
                    t.setToolTip(text_factor(d.intrari, SENS[cheie]))

    def _transfer_reazem(self, c_: tuple[int, str]) -> red.Transfer | None:
        return next((t for t in self.transferuri if t.manual and t.cedeaza == c_), None)

    def _sageti_reazeme(self, s: QGraphicsScene, x, c: dict, index: dict, indici) -> None:
        """Săgețile reazem → reazem alese (aceeași grindă), cu ΔM din ultimul calcul."""
        for c_, p_ in red.manuale(x):
            if c_[0] not in indici and p_[0] not in indici:
                continue
            a, b = self._ancora(index, x.id, *c_), self._ancora(index, x.id, *p_)
            if a is None or b is None:
                continue
            t = self._transfer_reazem(c_)
            txt = (f"ΔM = {t.deficit:.1f} kNm" + ("" if t.ok else " ✘") if t is not None else "fără deficit")
            p, q, acelasi_rand = _capete(a, b)
            dist = math.hypot(q.x() - p.x(), q.y() - p.y()) or 1.0
            curb = min(0.25, 5 * a.height() / dist)
            curb = (-curb if p.x() < q.x() else curb) if acelasi_rand else min(0.15, 4 * a.height() / dist)
            for it in deseneaza_sageata(s, p, q, c, max(a.height() * 0.06, 4.0), txt, curb,
                                        "redistribuire" if t is None or t.ok else "eroare"):
                it.setData(MARCAJ, ("reazem", c_[0], c_[1]))
                it.setData(GRINDA, x.id)

    def _sageti_transfer(self, s: QGraphicsScene, desenate: list, c: dict, index: dict, g, tipuri: set) -> None:
        """Transferurile din seism ale grinzii `g` (cedează sau preia) cu grinzile desenate, doar de tipurile date:
        de la cea care cedează la cele care preiau. Textul pe săgeată doar la cel mult 3 săgeți."""
        ids = {x.id for x in desenate}
        locuri: dict[str, dict] = {}
        for x in desenate:
            for j, d in enumerate(x.deschideri):
                for r in rv.inregistrari(d.intrari):
                    if rv.tip(r) not in tipuri:
                        continue
                    gr = locuri.setdefault(r.get("grup", ""), {"cedeaza": {}, "preia": {}})
                    loc = (x.id, j, r.get("sens", "J"))
                    rol = "cedeaza" if r.get("rol") == "cedeaza" or float(r.get("dk", 0)) < 0 else "preia"
                    v = gr[rol].setdefault(loc, {"dk": 0.0, "manual": False})
                    v["dk"] += float(r.get("dk", 0))
                    v["manual"] |= str(r.get("grup", "")).startswith(rm.PREFIX)
        for gr, v in locuri.items():
            if not any(loc[0] == g.id for rol in ("cedeaza", "preia") for loc in v[rol]):
                continue
            cu_text = len(v["preia"]) <= 3
            for (ga, ja, sa), _ in v["cedeaza"].items():
                a = self._ancora(index, ga, ja, CHEIE.get(sa, "dr"))
                for (gb, jb, sb), w in v["preia"].items():
                    b = self._ancora(index, gb, jb, CHEIE.get(sb, "dr"))
                    if a is None or b is None or ga not in ids or gb not in ids:
                        continue
                    p, q, _ = _capete(a, b)
                    txt = (("ales " if w["manual"] else "") + f"{w['dk']:+.1%}") if cu_text else ""
                    dist = math.hypot(q.x() - p.x(), q.y() - p.y()) or 1.0
                    for it in deseneaza_sageata(s, p, q, c, max(a.height() * 0.05, 4.0), txt,
                                                min(0.12, 4 * a.height() / dist)):
                        it.setData(MARCAJ, ("transfer", gr, None))
                        it.setData(GRINDA, gb)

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

        self.butoane = {}
        grup = QButtonGroup(self)
        texte = {"grinda": "Deschiderea" if self._o_deschidere else "Grinda",
                 "verticala": "Pe verticală", "plan": "În plan"}
        sfaturi = {"grinda": "Schița armării, editabilă; săgeți reazem → câmp și reazem → reazem.",
                   "verticala": "Aceeași grindă" + (" și deschidere" if self._o_deschidere else "") + " pe etajele "
                                "vecine (aliniată: etichetă și poziție în plan): trage săgeți între reazeme pentru "
                                "transferul momentului din seism.",
                   "plan": "Grinda curentă și grinzile paralele de pe etaj: trage săgeți între reazeme pentru "
                           "transferul momentului din seism."}
        for m, t in texte.items():
            b = QToolButton()
            b.setText(t)
            b.setToolTip(sfaturi[m])
            b.setCheckable(True)
            grup.addButton(b)
            b.clicked.connect(lambda _=False, m=m: self.seteaza_mod(m))
            self.butoane[m] = b
        self.butoane["grinda"].setChecked(True)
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
        for b in self.butoane.values():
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
        self.butoane[mod].setChecked(True)
        self.actualizeaza()

    # ------------------------------------------------------------ desen

    def actualizeaza(self) -> None:
        self._invechit = False
        g = self.tab.sincronizeaza()
        s = self.desen().scena(self.mod)
        self.vedere.seteaza(s, pastreaza_vederea=self._mod_desenat == self.mod)
        self._mod_desenat = self.mod
        pr = self.proiect()
        self.btn_anuleaza.setEnabled(pr is not None and rm.are_transferuri(pr, g))

    def desen(self) -> DesenSchita:
        return DesenSchita(self.tab.g, self.proiect(), self._reguli(), getattr(self.tab, "transferuri", []),
                           self.indici, self.tab._titlu_deschidere)

    def _transfer_reazem(self, c_: tuple[int, str]) -> red.Transfer | None:
        return next((t for t in getattr(self.tab, "transferuri", []) if t.manual and t.cedeaza == c_), None)

    # ------------------------------------------------------------ texte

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
        r_ = s.get("redistribuire")
        if r_ and r_.get("ok"):
            txt += (f" · {'cedează' if r_['rol'] == 'cedeaza' else 'preia'} ΔM = {r_['deficit']:.1f} kNm "
                    f"{'către' if r_['rol'] == 'cedeaza' else 'de la'} {r_['cu']} → {fmt_raport(r_['raport_final'])} ⇄")
        elif r_:
            txt += f" · redistribuirea nu se justifică: {r_.get('motiv', '')}"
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
            return f"Transfer din seism ({t.i}) · click: anulează transferul"
        x = self._grinda(t.gid)
        if x is None or t.i is None or t.i >= len(x.deschideri):
            return INDICIU
        d = x.deschideri[t.i]
        alta = x is not self.tab.g
        pre = (f"{x.titlu} / {x.etaj} · " if alta else "") + f"D{d.index} · "
        if t.rol == "reazem":
            tr = self._transfer_reazem((t.i, t.cheie))
            return pre + (red.text(x, tr) if tr is not None else f"{NUME[t.cheie]}: redistribuire aleasă spre alt "
                          "reazem (fără deficit acum)") + " · <i>click: anulează</i>"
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
            txt += (" · <i>trage: spre altă grindă (transfer din seism)</i>" if self.mod != "grinda" else
                    " · <i>trage: spre câmp (δ) sau spre alt reazem</i>")
        if alta:
            txt += " · <i>se modifică din tabul grinzii ei</i>"
        elif t.rol in ("armare", "raport"):
            txt += " · <i>click: modifică</i>"
        return txt

    # ------------------------------------------------------------ click

    def _clic(self, t: Tinta, poz: QPoint) -> None:
        if t.rol == "transfer":
            self._info_sageata(t, poz)
            return
        x = self._grinda(t.gid)
        if x is None:
            return
        if t.rol == "reazem":
            self._info_sageata(t, poz)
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

    def _arata(self, p: Popup, poz: QPoint) -> Popup:
        if self._popup is not None:
            self._popup.close()
        self._popup = p
        p.arata(poz)
        return p

    def editeaza_armare(self, i: int, cheie: str, poz: QPoint) -> EditorArmare:
        self.tab.sincronizeaza()
        return self._arata(EditorArmare(self, i, cheie), poz)

    def editeaza_etrieri(self, i: int, poz: QPoint) -> EditorEtrieri:
        self.tab.sincronizeaza()
        return self._arata(EditorEtrieri(self, i), poz)

    def detalii(self, i: int, cheie: str, poz: QPoint, propus: bool = False) -> EditorDelta:
        """Valorile secțiunii; pe un reazem și δ reazem → câmp (`propus`: δ necesar precompletat și aplicat)."""
        self.tab.sincronizeaza()
        return self._arata(EditorDelta(self, i, cheie, propus), poz)

    def seteaza_armare(self, i: int, cheie: str, cfg) -> None:
        g = self.tab.sincronizeaza()
        seteaza_configuratie(g.deschideri[i].intrari, cheie, cfg)
        atinse = [i]
        vecina = fata_vecina(g, i, cheie)
        if vecina and (g.armare_continua or vecina[2]):
            j, fata, doar_rand1 = vecina
            intrari = g.deschideri[j].intrari
            if doar_rand1:
                cfg = arm.normalizeaza(cfg)[:1] + configuratie(intrari, fata)[1:]
            seteaza_configuratie(intrari, fata, cfg)
            atinse.append(j)
        self.tab.recalculeaza(atinse)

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
        return rc.limita_fata(self.tab.g, i, cheie, self._reguli())

    def seteaza_delta(self, i: int, cheie: str, valoare: float) -> None:
        g = self.tab.sincronizeaza()
        self.tab.recalculeaza(rc.seteaza_fata(g, i, cheie, valoare, rc.Setari.din_reguli(self._reguli())))

    # ------------------------------------------------------------ reazem → reazem (aceeași grindă)

    def seteaza_reazem(self, cedeaza: tuple[int, str], preia: tuple[int, str]) -> str:
        """Săgeata reazem → reazem: fața `cedeaza` își trece deficitul la `preia`; întoarce mesajul."""
        g = self.tab.sincronizeaza()
        if red.fete_comune(g, cedeaza, preia):
            return ("Fețele aceluiași reazem interior: redistribuirea între ele e automată (galben ⇄ pe schiță), "
                    "nu trebuie trasă.")
        try:
            red.seteaza_manual(g, cedeaza, preia)
        except ValueError as e:
            return str(e)
        self.tab.recalculeaza([cedeaza[0], preia[0]])
        t = self._transfer_reazem(cedeaza)
        if t is None:
            return (f"Săgeata D{cedeaza[0] + 1} {red.FATA[cedeaza[1]]} → D{preia[0] + 1} {red.FATA[preia[1]]} e "
                    "pusă; acum reazemul nu are deficit (M_Rd ≥ M_Ed), deci nu cedează nimic.")
        return red.text(g, t)

    def sterge_reazem(self, cedeaza: tuple[int, str]) -> None:
        g = self.tab.sincronizeaza()
        if red.sterge_manual(g, cedeaza):
            self.tab.recalculeaza([cedeaza[0]])

    # ------------------------------------------------------------ săgeți trase

    def _sageata(self, src: Tinta, dst: Tinta) -> None:
        poz = QCursor.pos()
        g = self.tab.g
        if src.cheie not in ("st", "dr"):
            return
        if dst.rol in SAGETI:
            self.lbl.setText("Trage până pe textul unei secțiuni (M_Rd / M_Ed sau armătura).")
            return
        if src.gid == dst.gid and src.i == dst.i and (dst.cheie in ("jos", None)):
            if src.gid != g.id:
                self.lbl.setText("δ reazem → câmp pe o altă grindă se pune din tabul ei.")
                return
            self.detalii(src.i, src.cheie, poz, propus=True)
            return
        if dst.cheie not in ("st", "dr"):
            self.lbl.setText("De pe un reazem se poate trage spre câmpul aceleiași deschideri (δ reazem → câmp), spre "
                             "alt reazem al grinzii sau, în „Pe verticală” / „În plan”, spre reazemul altei grinzi.")
            return
        if src.gid == dst.gid:
            if src.gid != g.id:
                self.lbl.setText("Redistribuirea între reazemele altei grinzi se alege din tabul ei.")
                return
            if (src.i, src.cheie) == (dst.i, dst.cheie):
                return
            self.lbl.setText(self.seteaza_reazem((src.i, src.cheie), (dst.i, dst.cheie)))
            return
        self.transfer(src, dst)

    def transfer(self, src: Tinta, dst: Tinta, executa: bool = True):
        """Transferul din seism de la reazemul `src` (cedează) la reazemul `dst` (preia). Transferurile manuale deja
        alese ale aceleiași ținte rămân; reducerea se alege în dialog."""
        pr = self.proiect()
        gs, gd = self._grinda(src.gid), self._grinda(dst.gid)
        if pr is None or gs is None or gd is None:
            return None
        deschise = self.tab.grinzi_deschise()
        if not {gs.id, gd.id} <= deschise:
            self.lbl.setText("Deschide taburile ambelor grinzi înainte de transfer.")
            return None
        sens, sens_d = SENS[src.cheie], SENS[dst.cheie]
        gr = rm.grup(gs, src.i, sens)
        if any(x.id not in deschise and any(r.get("grup") == gr for d in x.deschideri
                                            for r in rv.inregistrari(d.intrari)) for x in pr.grinzi):
            self.lbl.setText("Deschide și grinzile din transferul existent înainte de a-l modifica.")
            return None
        tinta_, cand = rm.candidati(pr, gs, src.i, sens, self._reguli())
        cand = [k for k in cand if k.membru.grinda.id in deschise]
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
        deschise = self.tab.grinzi_deschise()
        if gs.id not in deschise or any(c.ales and c.membru.grinda.id not in deschise for c in cand):
            self.lbl.setText("Deschide taburile grinzilor participante înainte de transfer.")
            return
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

    def _info_sageata(self, t: Tinta, poz: QPoint) -> None:
        if t.rol == "reazem":
            p = Popup(self, "Redistribuire între reazeme")
            p.eticheta(self._descrie(t).replace(" · <i>click: anulează</i>", ""))
            b = QPushButton("Anulează această săgeată")
            b.clicked.connect(lambda: (p.close(), self.sterge_reazem((t.i, t.cheie))))
        else:
            p = Popup(self, "Transfer din seism")
            p.eticheta(f"grupul {t.i}" + (" (ales manual)" if str(t.i).startswith(rm.PREFIX) else
                                          " (redistribuire automată)"), True)
            b = QPushButton("Anulează acest transfer")
            b.clicked.connect(lambda: (p.close(), self.anuleaza_grup(t.i)))
        p.l.addWidget(b)
        self._arata(p, poz)

    # ------------------------------------------------------------ meniul contextual

    def _meniu(self, t: Tinta | None, poz: QPoint) -> None:
        self.meniu_pentru(t, poz).exec(poz)

    def meniu_pentru(self, t: Tinta | None, poz: QPoint) -> QMenu:
        m = QMenu(self)
        g = self.tab.g
        if t is not None and t.rol == "transfer":
            m.addAction("Anulează acest transfer", lambda: self.anuleaza_grup(t.i))
        elif t is not None and t.rol == "reazem" and t.gid == g.id:
            m.addAction("Anulează săgeata reazem → reazem", lambda: self.sterge_reazem((t.i, t.cheie)))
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
                if any(c_ == (i, t.cheie) for c_, _ in red.manuale(g)):
                    m.addAction("Anulează săgeata reazem → reazem", lambda: self.sterge_reazem((i, t.cheie)))
            if m.actions():
                m.addSeparator()
        exp = self.tab.meniu_export(self.indici[0] if self._o_deschidere else -1, poz, executa=False)
        m._export = exp  # păstrează acțiunile în viață
        for a in exp.actions():
            m.addAction(a)
        return m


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
