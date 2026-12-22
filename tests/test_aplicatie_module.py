"""Catalogul modulelor: profiluri, dependențe și datele din proiect ale modulelor oprite."""

from __future__ import annotations

import pytest

from beam_calculator.aplicatie import module
from beam_calculator.aplicatie.setari import Setari
from beam_calculator.proiect import GrindaProiect, Proiect, deschideri_manuale


def test_cheile_si_dependentele_sunt_valide():
    assert len(module.DUPA_CHEIE) == len(module.CATALOG)
    assert all(d in module.DUPA_CHEIE for m in module.CATALOG for d in m.depinde)


@pytest.mark.parametrize("nume", [module.SIMPLU, module.COMPLET])
def test_profilul_se_recunoaste_si_respecta_dependentele(nume):
    stare = module.profil(nume)
    assert module.nume_profil(stare) == nume
    assert all(stare[d] for m in module.CATALOG if stare[m.cheie] for d in m.depinde)


def test_stare_modificata_e_personalizata(tmp_path):
    s = Setari(tmp_path / "s.json")
    s.aplica_profil("simplu")
    s.seteaza_modul("chestionar", True)
    assert module.nume_profil(s.module()) == "personalizat"
    assert module.nume_profil(Setari(s.cale).module()) == "personalizat"


def test_oprirea_opreste_dependentele_si_pornirea_le_aduce(tmp_path):
    s = Setari(tmp_path / "s.json")
    s.seteaza_modul("propunere", False)
    assert not s.modul_activ("propunere_tot")
    s.seteaza_modul("propunere_tot", True)
    assert s.modul_activ("propunere") and s.modul_activ("propunere_tot")


def test_modulul_necunoscut():
    with pytest.raises(KeyError):
        module.cu_dependente(module.profil(module.COMPLET), "nu", True)


@pytest.mark.parametrize("cheie, intrare, valoare", [
    ("redistribuire_camp", "redistribuire_camp", {"I": 0.1}),
    ("redistribuire_reazeme", "redistribuire_reazeme", [{"de": 0}]),
    ("redistribuire_plan", "redistribuire_verticala", [{"tip": "plan"}]),
    ("redistribuire_verticala", "redistribuire_verticala", [{"tip": "verticala"}])])
def test_datele_modulului_se_gasesc_in_proiect(cheie, intrare, valoare):
    g = GrindaProiect(id="g1", titlu="B1", deschideri=deschideri_manuale(1))
    pr = Proiect(grinzi=[g])
    test = module.DUPA_CHEIE[cheie].date_in_proiect
    assert not test(pr)
    g.deschideri[0].intrari[intrare] = valoare
    assert test(pr)


def test_transferul_in_plan_nu_trece_drept_vertical():
    g = GrindaProiect(id="g1", titlu="B1", deschideri=deschideri_manuale(1))
    g.deschideri[0].intrari["redistribuire_verticala"] = [{"tip": "plan"}]
    assert not module.DUPA_CHEIE["redistribuire_verticala"].date_in_proiect(Proiect(grinzi=[g]))
