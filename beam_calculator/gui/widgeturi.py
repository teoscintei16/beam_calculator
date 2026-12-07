"""Câmpuri de introducere comune: numere cu punct zecimal, diametre, marcarea valorilor din ETABS."""

from __future__ import annotations

from PySide6.QtCore import QCoreApplication, QEvent, QLocale, QObject, Qt
from PySide6.QtWidgets import QAbstractSpinBox, QComboBox, QDoubleSpinBox, QSpinBox, QWidget

DIAMETRE = (6, 8, 10, 12, 14, 16, 18, 20, 22, 25, 28, 32)

LOCALE = QLocale(QLocale.Language.English, QLocale.Country.UnitedStates)  # punct zecimal, ca în ETABS
LOCALE.setNumberOptions(QLocale.NumberOption.OmitGroupSeparator)


def numar(minim: float, maxim: float, zecimale: int, sufix: str = "", valoare: float = 0.0) -> QDoubleSpinBox:
    w = QDoubleSpinBox()
    w.setLocale(LOCALE)
    w.setRange(minim, maxim)
    w.setDecimals(zecimale)
    if sufix:
        w.setSuffix(f" {sufix}")
    w.setValue(valoare)
    w.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
    w.setAlignment(Qt.AlignmentFlag.AlignRight)
    w.setMinimumWidth(80)
    return w


def valoare(camp: QDoubleSpinBox, vechi):
    """Valoarea câmpului; dacă el arată tocmai `vechi` rotunjit la zecimalele lui, întoarce `vechi` neschimbat.

    Formularul afișează eforturile ETABS cu 2 zecimale și lungimile la 1 mm: fără asta, o simplă salvare ar
    rescrie valorile citite din model rotunjite, deși utilizatorul nu le-a atins."""
    v = camp.value()
    if isinstance(vechi, bool) or not isinstance(vechi, (int, float)):
        return v
    zec = camp.decimals()
    return vechi if round(float(vechi), zec) == round(v, zec) else v


def intreg(minim: int, maxim: int, valoare: int = 0) -> QSpinBox:
    w = QSpinBox()
    w.setRange(minim, maxim)
    w.setValue(valoare)
    w.setAlignment(Qt.AlignmentFlag.AlignRight)
    return w


def diametru(optional: bool = False, valoare: float = 0) -> QComboBox:
    """Diametre standard; cu `optional`, primul element „—” înseamnă 0 (fără grupa a doua)."""
    w = QComboBox()
    if optional:
        w.addItem("—", 0)
    for d in DIAMETRE:
        w.addItem(f"Ø{d}", d)
    seteaza_diametru(w, valoare)
    return w


def seteaza_diametru(w: QComboBox, valoare: float) -> None:
    if valoare > 0 and w.findData(valoare) < 0:
        w.addItem(f"Ø{valoare:g}", valoare)
    seteaza_combo(w, valoare)


def seteaza_combo(w: QComboBox, data) -> None:
    i = w.findData(data)
    if i < 0:
        i = w.findText(str(data)) if data is not None else -1
    w.setCurrentIndex(max(i, 0))


def marcheaza(w: QWidget, sursa: str | None) -> None:
    """Fundal albastru și sursa în tooltip pentru o valoare citită din ETABS; `None` = manual."""
    w.setProperty("din_etabs", bool(sursa))
    if sursa:
        from .tema import tema
        c = tema().c
        w.setStyleSheet(f"background: {c['etabs_fundal']}; color: {c['etabs_text']};")
        w.setToolTip(sursa)
    else:
        w.setStyleSheet("")
        w.setToolTip("introdus manual")


def din_etabs(w: QWidget) -> bool:
    return bool(w.property("din_etabs"))


def tema_inchisa() -> bool:
    from .tema import tema
    return tema().inchisa


def urmareste_editarea(w: QWidget) -> None:
    """La o modificare făcută de utilizator, valoarea nu mai e „din ETABS”.
    Încărcarea din ETABS blochează semnalele, deci nu declanșează asta."""
    semnal = w.currentIndexChanged if isinstance(w, QComboBox) else w.valueChanged
    semnal.connect(lambda *_: marcheaza(w, None))


class FaraRotita(QObject):
    """Filtru pe aplicație: rotița mouse-ului nu mai schimbă valorile câmpurilor numerice și ale listelor
    (o derulare a formularului peste un câmp modifica din greșeală valoarea); derularea merge mai departe la
    părinte, deci formularul se derulează în continuare."""

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.Wheel and isinstance(obj, (QAbstractSpinBox, QComboBox)):
            parinte = obj.parentWidget()
            if parinte is not None:
                QCoreApplication.sendEvent(parinte, ev)
            ev.accept()
            return True
        return False


_FILTRU: FaraRotita | None = None


def blocheaza_rotita() -> None:
    """Instalează (o singură dată) filtrul `FaraRotita` pe aplicația Qt curentă."""
    global _FILTRU
    app = QCoreApplication.instance()
    if app is None or _FILTRU is not None:
        return
    _FILTRU = FaraRotita(app)
    app.installEventFilter(_FILTRU)


def widget_svg(svg: str):
    """Un SVG (text) afișat cu proporțiile păstrate (schițele redistribuirilor)."""
    from PySide6.QtCore import QByteArray, Qt
    from PySide6.QtSvgWidgets import QSvgWidget
    w = QSvgWidget()
    w.load(QByteArray(svg.encode("utf-8")))
    w.renderer().setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
    w.setMinimumHeight(220)
    return w
