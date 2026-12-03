"""Câmpuri de introducere comune: numere cu punct zecimal, diametre, marcarea valorilor din ETABS."""

from __future__ import annotations

from PySide6.QtCore import QLocale, Qt
from PySide6.QtWidgets import QAbstractSpinBox, QApplication, QComboBox, QDoubleSpinBox, QSpinBox, QWidget

DIAMETRE = (6, 8, 10, 12, 14, 16, 18, 20, 22, 25, 28, 32)
# fundalul / textul valorilor citite din ETABS, pentru tema deschisă și cea închisă
CULORI_ETABS = {False: ("#dbeafe", "#0f172a"), True: ("#1e3a5f", "#e0f2fe")}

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


def intreg(minim: int, maxim: int, valoare: int = 0) -> QSpinBox:
    w = QSpinBox()
    w.setRange(minim, maxim)
    w.setValue(valoare)
    w.setAlignment(Qt.AlignmentFlag.AlignRight)
    return w


def diametru(optional: bool = False, valoare: int = 0) -> QComboBox:
    """Diametre standard; cu `optional`, primul element „—” înseamnă 0 (fără grupa a doua)."""
    w = QComboBox()
    if optional:
        w.addItem("—", 0)
    for d in DIAMETRE:
        w.addItem(f"Ø{d}", d)
    seteaza_combo(w, valoare)
    return w


def seteaza_combo(w: QComboBox, data) -> None:
    i = w.findData(data)
    if i < 0:
        i = w.findText(str(data)) if data is not None else -1
    w.setCurrentIndex(max(i, 0))


def marcheaza(w: QWidget, sursa: str | None) -> None:
    """Fundal albastru și sursa în tooltip pentru o valoare citită din ETABS; `None` = manual."""
    w.setProperty("din_etabs", bool(sursa))
    if sursa:
        fundal, text = CULORI_ETABS[tema_inchisa()]
        w.setStyleSheet(f"background: {fundal}; color: {text};")
        w.setToolTip(sursa)
    else:
        w.setStyleSheet("")
        w.setToolTip("introdus manual")


def din_etabs(w: QWidget) -> bool:
    return bool(w.property("din_etabs"))


def tema_inchisa() -> bool:
    app = QApplication.instance()
    return bool(app) and app.palette().base().color().lightness() < 128


def urmareste_editarea(w: QWidget) -> None:
    """La o modificare făcută de utilizator, valoarea nu mai e „din ETABS”.
    Încărcarea din ETABS blochează semnalele, deci nu declanșează asta."""
    semnal = w.currentIndexChanged if isinstance(w, QComboBox) else w.valueChanged
    semnal.connect(lambda *_: marcheaza(w, None))
