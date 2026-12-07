"""Tema interfeței: deschisă, închisă sau automată (după Windows).

`tema()` întoarce obiectul unic; `tema().aplica(mod)` schimbă paleta Qt și foaia de stil, apoi emite
`schimbata`, ca desenele (schița etajului, schița armării) și rezultatele să se redeseneze.
Culorile se iau din `tema().c` (dicționar de nume → "#rrggbb").
"""

from __future__ import annotations

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

MODURI = {"auto": "Automată (ca Windows)", "deschisa": "Deschisă", "inchisa": "Închisă"}

CULORI = {
    "deschisa": {
        "fundal": "#eef0f3", "suprafata": "#ffffff", "suprafata2": "#f6f7f9", "bordura": "#d5d9e0",
        "text": "#111827", "estompat": "#6b7280", "accent": "#2563eb", "accent_hover": "#1d4ed8",
        "accent_text": "#ffffff", "ok": "#15803d", "eroare": "#b91c1c", "atentie": "#b45309",
        "etabs_fundal": "#dbeafe", "etabs_text": "#0f172a", "selectie": "#dbe7fe",
        # schița etajului
        "schita_fundal": "#fbfcfd", "schita_grinda": "#6b7280", "schita_ignorata": "#b8bec8",
        "schita_text": "#1f2937", "schita_stalp": "#374151", "schita_perete": "#d1d5db",
        "schita_perete_contur": "#9ca3af", "schita_selectie": "#2563eb",
        # schița armării
        "desen_fundal": "#ffffff", "beton": "#eceff3", "beton_contur": "#4b5563", "armatura": "#c81e1e",
        "etrier": "#2563eb", "cota": "#374151", "reazem": "#9ca3af", "redistribuire": "#ca8a04",
    },
    "inchisa": {
        "fundal": "#15171b", "suprafata": "#1e2127", "suprafata2": "#252932", "bordura": "#353b46",
        "text": "#e6e8eb", "estompat": "#9aa3b0", "accent": "#3b82f6", "accent_hover": "#60a5fa",
        "accent_text": "#ffffff", "ok": "#4ade80", "eroare": "#f87171", "atentie": "#fbbf24",
        "etabs_fundal": "#1e3a5f", "etabs_text": "#e0f2fe", "selectie": "#1f3354",
        "schita_fundal": "#181b20", "schita_grinda": "#9ca3af", "schita_ignorata": "#4b5260",
        "schita_text": "#e5e7eb", "schita_stalp": "#cbd5e1", "schita_perete": "#3a414d",
        "schita_perete_contur": "#6b7280", "schita_selectie": "#60a5fa",
        "desen_fundal": "#181b20", "beton": "#262b33", "beton_contur": "#aab2bf", "armatura": "#f87171",
        "etrier": "#60a5fa", "cota": "#cbd5e1", "reazem": "#5b6472", "redistribuire": "#facc15",
    },
}


def _qss(c: dict) -> str:
    return f"""
* {{ font-family: "Segoe UI"; font-size: 10pt; }}
QMainWindow, QDialog {{ background: {c['fundal']}; }}
QToolTip {{ background: {c['suprafata']}; color: {c['text']}; border: 1px solid {c['bordura']}; padding: 4px; }}
QGroupBox {{
    background: {c['suprafata']}; border: 1px solid {c['bordura']}; border-radius: 8px;
    margin-top: 16px; padding: 12px 8px 8px 8px; font-weight: 600;
}}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; color: {c['estompat']}; }}
QGroupBox QLabel {{ font-weight: normal; }}
QPushButton, QToolButton {{
    background: {c['suprafata2']}; color: {c['text']}; border: 1px solid {c['bordura']};
    border-radius: 6px; padding: 5px 12px;
}}
QToolButton {{ padding: 4px 8px; }}
QPushButton:hover, QToolButton:hover {{ border-color: {c['accent']}; }}
QPushButton:pressed, QToolButton:pressed, QToolButton:checked {{ background: {c['selectie']}; }}
QPushButton:disabled, QToolButton:disabled {{ color: {c['estompat']}; border-color: {c['bordura']}; }}
QPushButton[primar="true"] {{
    background: {c['accent']}; color: {c['accent_text']}; border: 1px solid {c['accent']}; font-weight: 600;
}}
QPushButton[primar="true"]:hover {{ background: {c['accent_hover']}; }}
QPushButton[primar="true"]:disabled {{ background: {c['bordura']}; border-color: {c['bordura']}; color: {c['estompat']}; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit {{
    background: {c['suprafata']}; color: {c['text']}; border: 1px solid {c['bordura']};
    border-radius: 5px; padding: 3px 6px; selection-background-color: {c['accent']};
}}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{ border-color: {c['accent']}; }}
QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled, QLineEdit:disabled {{ color: {c['estompat']}; background: {c['suprafata2']}; }}
QComboBox::drop-down {{ border: none; width: 18px; }}
QComboBox::down-arrow {{
    width: 0; height: 0; border-left: 4px solid transparent; border-right: 4px solid transparent;
    border-top: 5px solid {c['estompat']}; margin-right: 6px;
}}
QComboBox QAbstractItemView {{
    background: {c['suprafata']}; color: {c['text']}; border: 1px solid {c['bordura']};
    selection-background-color: {c['selectie']}; selection-color: {c['text']}; outline: 0;
}}
QTabWidget::pane {{ border: 1px solid {c['bordura']}; border-radius: 8px; background: {c['suprafata']}; top: -1px; }}
QTabBar::tab {{
    background: transparent; color: {c['estompat']}; padding: 6px 14px; margin-right: 2px;
    border: 1px solid transparent; border-top-left-radius: 7px; border-top-right-radius: 7px;
}}
QTabBar::tab:selected {{
    background: {c['suprafata']}; color: {c['text']}; border-color: {c['bordura']};
    border-bottom-color: {c['suprafata']};
}}
QTabBar::tab:hover:!selected {{ color: {c['text']}; background: {c['suprafata2']}; }}
QToolBar {{ background: {c['suprafata']}; border: none; border-bottom: 1px solid {c['bordura']}; spacing: 6px; padding: 5px 8px; }}
QToolBar QLabel {{ color: {c['estompat']}; }}
QStatusBar {{ background: {c['suprafata']}; color: {c['estompat']}; border-top: 1px solid {c['bordura']}; }}
QMenuBar {{ background: {c['suprafata']}; color: {c['text']}; }}
QMenuBar::item:selected {{ background: {c['selectie']}; }}
QMenu {{ background: {c['suprafata']}; color: {c['text']}; border: 1px solid {c['bordura']}; padding: 4px; }}
QMenu::item {{ padding: 5px 22px 5px 22px; border-radius: 4px; }}
QMenu::item:selected {{ background: {c['selectie']}; }}
QHeaderView::section {{
    background: {c['suprafata2']}; color: {c['text']}; border: none; border-bottom: 1px solid {c['bordura']};
    padding: 4px 6px; font-weight: 600;
}}
QTableWidget, QTreeWidget, QListWidget, QTextBrowser {{
    background: {c['suprafata']}; color: {c['text']}; border: 1px solid {c['bordura']}; border-radius: 6px;
    gridline-color: {c['bordura']}; selection-background-color: {c['selectie']}; selection-color: {c['text']};
}}
QTreeWidget::item {{ padding: 3px 2px; }}
QDockWidget {{ color: {c['estompat']}; }}
QDockWidget::title {{ background: {c['suprafata']}; padding: 6px 8px; border-bottom: 1px solid {c['bordura']}; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QSplitter::handle {{ background: {c['fundal']}; }}
QCheckBox, QRadioButton {{ color: {c['text']}; spacing: 6px; }}
QLabel[rol="titlu"] {{ font-size: 14pt; font-weight: 600; color: {c['text']}; }}
QLabel[rol="estompat"] {{ color: {c['estompat']}; }}
QLabel[rol="avertizare"] {{ color: {c['atentie']}; }}
QFrame[rol="card"] {{ background: {c['suprafata']}; border: 1px solid {c['bordura']}; border-radius: 8px; }}
"""


def _paleta(c: dict) -> QPalette:
    p = QPalette()
    R = QPalette.ColorRole
    for rol, nume in ((R.Window, "fundal"), (R.WindowText, "text"), (R.Base, "suprafata"),
                      (R.AlternateBase, "suprafata2"), (R.Text, "text"), (R.Button, "suprafata2"),
                      (R.ButtonText, "text"), (R.Highlight, "accent"), (R.HighlightedText, "accent_text"),
                      (R.ToolTipBase, "suprafata"), (R.ToolTipText, "text"), (R.PlaceholderText, "estompat"),
                      (R.Link, "accent"), (R.Mid, "bordura"), (R.Midlight, "suprafata2"), (R.Light, "suprafata"),
                      (R.Dark, "bordura"), (R.BrightText, "eroare")):
        p.setColor(rol, QColor(c[nume]))
    for rol in (R.WindowText, R.Text, R.ButtonText):
        p.setColor(QPalette.ColorGroup.Disabled, rol, QColor(c["estompat"]))
    return p


class Tema(QObject):
    schimbata = Signal()

    def __init__(self):
        super().__init__()
        self.mod = "auto"
        self.efectiva = "deschisa"

    @property
    def c(self) -> dict:
        return CULORI[self.efectiva]

    @property
    def inchisa(self) -> bool:
        return self.efectiva == "inchisa"

    def culoare(self, nume: str) -> QColor:
        return QColor(self.c[nume])

    def aplica(self, mod: str = "auto") -> None:
        app = QApplication.instance()
        self.mod = mod if mod in MODURI else "auto"
        self.efectiva = self.mod if self.mod != "auto" else _tema_sistem(app)
        if app is not None:
            app.setPalette(_paleta(self.c))
            app.setStyleSheet(_qss(self.c))
            _remarcheaza_etabs(app)
        self.schimbata.emit()


def _tema_sistem(app) -> str:
    try:
        return "inchisa" if app is not None and app.styleHints().colorScheme() == Qt.ColorScheme.Dark else "deschisa"
    except AttributeError:  # Qt < 6.5
        return "deschisa"


def _remarcheaza_etabs(app) -> None:
    from . import widgeturi as w
    for x in app.allWidgets():
        if w.din_etabs(x):
            w.marcheaza(x, x.toolTip())


_TEMA: Tema | None = None


def tema() -> Tema:
    global _TEMA
    if _TEMA is None:
        _TEMA = Tema()
    return _TEMA
