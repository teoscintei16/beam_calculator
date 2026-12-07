"""Curățenie după testele de interfață: ferestrele și dialogurile rămase deschise se distrug.

Altfel se adună de la un test la altul, iar fiecare schimbare de temă le restilizează pe toate
(setup / teardown tot mai lente)."""

import pytest


def pytest_addoption(parser):
    etabs = parser.getgroup("ETABS live")
    etabs.addoption("--etabs-live", action="store_true", help="Rulează testele COM pe modelul ETABS deschis.")
    etabs.addoption("--etabs-pid", type=int, help="PID-ul instanței ETABS de testat.")
    etabs.addoption("--etabs-caz", action="append", default=[], metavar="ETAJ:BARE",
                    help="Ex. P:B277 sau E1:B28,B48. Se poate repeta pentru mai multe cazuri.")
    etabs.addoption("--etabs-seism", help="Combinația ETABS pentru momente.")
    etabs.addoption("--etabs-grav", help="Combinația ETABS pentru forța tăietoare gravitațională.")


@pytest.fixture(autouse=True)
def _distruge_ferestrele():
    yield
    import sys
    if "PySide6.QtWidgets" not in sys.modules:
        return
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        return
    for w in QApplication.topLevelWidgets():
        w.close()
        w.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
