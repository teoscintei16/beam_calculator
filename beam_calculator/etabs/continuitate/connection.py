"""Adaptor: sesiunea ETABS din etabs-beam-extract peste conexiunea acestui proiect.

Modulele copiate folosesc `session.model` (SapModel) și `session.units()`; aici le dăm
SapModel-ul obținut cu `beam_calculator.etabs.conexiune.ataseaza()`."""
from __future__ import annotations

from ..conexiune import KN_M_C, EtabsError, ok, unitati

__all__ = ["EtabsError", "EtabsSession", "KN_M_C", "ok"]


class EtabsSession:
    def __init__(self, sap):
        self.model = sap

    @property
    def filename(self) -> str:
        return self.model.GetModelFilename()

    @property
    def analyzed(self) -> bool:
        return bool(self.model.GetModelIsLocked())

    def units(self, code: int = KN_M_C):
        return unitati(self.model, code)
