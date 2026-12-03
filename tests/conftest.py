"""Curățenie după testele de interfață: ferestrele și dialogurile rămase deschise se distrug.

Altfel se adună de la un test la altul, iar fiecare schimbare de temă le restilizează pe toate
(setup / teardown tot mai lente)."""

import pytest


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
