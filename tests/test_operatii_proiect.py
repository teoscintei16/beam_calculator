"""Fișierul proiectului și starea programului, prin operațiile interfeței."""

from __future__ import annotations

import json

import pytest

from beam_calculator.aplicatie import registru
from beam_calculator.aplicatie.erori import EroareAplicatie
from beam_calculator.aplicatie.sesiune import Sesiune
from beam_calculator.aplicatie.setari import Setari
from beam_calculator.proiect import GrindaProiect, Proiect, deschideri_manuale


class DialoguriSimulate:
    def __init__(self, cale):
        self.cale, self.cerut = cale, []

    def deschide(self, filtru, director=""):
        self.cerut.append(("deschide", director))
        return self.cale

    def salveaza(self, filtru, nume, director=""):
        self.cerut.append(("salveaza", nume))
        return self.cale


@pytest.fixture
def s(tmp_path):
    s = Sesiune(Setari(tmp_path / "setari.json"))
    s.inlocuieste_proiectul(Proiect(grinzi=[GrindaProiect(id="a", titlu="A", deschideri=deschideri_manuale(1))]), None)
    return s


def cheama(s, nume, **date):
    return registru.apeleaza(s, nume, date)


def test_salvare_noua_deschidere_si_recente(s, tmp_path):
    cale = tmp_path / "Bloc.grinzi"
    s.dialoguri = DialoguriSimulate(str(cale))
    assert cheama(s, "proiect.salveaza") == "Bloc.grinzi" and cale.exists()
    assert not s.modificat and [r["nume"] for r in cheama(s, "aplicatie.recente")] == ["Bloc"]
    cheama(s, "proiect.nou")
    assert s.cale is None and not s.proiect.grinzi
    stare = cheama(s, "proiect.deschide", cale=str(cale))
    assert [g["titlu"] for g in stare["grinzi"]] == ["A"] and stare["nume"] == "Bloc"


def test_salvarea_in_acelasi_fisier_nu_mai_intreaba(s, tmp_path):
    s.dialoguri = d = DialoguriSimulate(str(tmp_path / "x.grinzi"))
    cheama(s, "proiect.salveaza")
    with s.modifica("Redenumire", grinzi=["a"]):
        s.grinda("a").titlu = "B"
    assert s.modificat
    cheama(s, "proiect.salveaza")
    assert len(d.cerut) == 1 and not s.modificat
    assert Proiect.incarca(tmp_path / "x.grinzi").grinzi[0].titlu == "B"


def test_renuntarea_nu_schimba_nimic(s):
    s.dialoguri = DialoguriSimulate(None)
    assert cheama(s, "proiect.deschide") is None and cheama(s, "proiect.salveaza", ca_nou=True) is None
    assert [g.titlu for g in s.proiect.grinzi] == ["A"] and s.cale is None


def test_fisierul_stricat_lasa_proiectul_curent(s, tmp_path):
    cale = tmp_path / "stricat.grinzi"
    cale.write_text("{nu e json", encoding="utf-8")
    with pytest.raises(EroareAplicatie, match="nu a putut fi citit") as e:
        cheama(s, "proiect.deschide", cale=str(cale))
    assert e.value.cod == "proiect_necitit" and [g.titlu for g in s.proiect.grinzi] == ["A"]


def test_starea_programului_si_evenimentul_setarilor(s):
    stare = cheama(s, "aplicatie.stare")
    json.dumps(stare)
    assert stare["module"]["propunere"] is True and stare["etabs"]["conectat"] is False
    primite = []
    s.evenimente.aboneaza(lambda nume, _date: primite.append(nume))
    s.setari.schimba({"aspect.tema": "deschisa"}) if hasattr(s.setari, "schimba") else s.setari.adauga_recent("x")
    assert "setari" in primite


def test_recentul_lipsa_se_vede_si_se_poate_scoate(s, tmp_path):
    s.setari.adauga_recent(tmp_path / "disparut.grinzi")
    [r] = cheama(s, "aplicatie.recente")
    assert r["exista"] is False and r["modificat"] is None
    assert cheama(s, "aplicatie.uita_recent", cale=r["cale"]) == []


def test_fara_fereastra_dialogul_spune_de_ce(s):
    with pytest.raises(EroareAplicatie, match="fereastra programului"):
        cheama(s, "proiect.deschide")


def test_la_deschidere_rezultatele_vechi_se_refac(s, tmp_path):
    """Un „verificat” salvat de o versiune mai veche nu rămâne pe ecran."""
    from beam_calculator.calcul_grinda import calculeaza_grinzi
    p = Proiect(grinzi=[GrindaProiect(id=i, titlu=i.upper(), deschideri=deschideri_manuale(1)) for i in ("a", "b")])
    slaba, necalculata = p.grinzi
    slaba.deschideri[0].intrari["eforturi"]["I"]["M_min"] = -2000.0
    calculeaza_grinzi(p, [slaba])
    assert slaba.deschideri[0].rezultat["ok"] is False
    slaba.deschideri[0].rezultat = {"ok": True}
    cale = p.salveaza(tmp_path / "vechi.grinzi")
    stare = cheama(s, "proiect.deschide", cale=str(cale))
    assert [g["stare"] for g in stare["grinzi"]] == ["nu", "necalculata"]
    assert stare["schimbate"] == ["A"] and not s.modificat
    cheama(s, "proiect.salveaza")
    assert cheama(s, "proiect.stare")["schimbate"] == []


def test_raportul_critic_ia_si_taierea_si_redistribuirea():
    from beam_calculator.aplicatie.operatii.comune import raport_critic, raport_minim
    r = {"sectiuni": {"st": {"raport": 0.93, "redistribuire": {"ok": True, "raport_final": 1.0}}, "jos": {"raport": 1.2}},
         "etrieri_zone": {"st": {"V_etr": 200.0, "V_Rd_s": 300.0}, "dr": {"V_etr": 366.36, "V_Rd_s": 363.17}}}
    assert raport_critic(r) == (pytest.approx(0.9913, abs=1e-4), "taiere")
    r["etrieri_zone"]["dr"]["V_Rd_s"] = 500.0
    assert raport_critic(r) == (1.0, "moment") and raport_minim(None) is None
    r |= {"inclinate": True, "Asi_nec": 361.0, "Asi_eff": 308.0}
    assert raport_critic(r) == (pytest.approx(0.8532, abs=1e-4), "inclinate")


def test_anulare_refacere_si_oprire_din_interfata(s):
    with s.modifica("Redenumire", grinzi=["a"]):
        s.grinda("a").titlu = "B"
    assert cheama(s, "proiect.anuleaza") == "Redenumire" and s.grinda("a").titlu == "A"
    assert cheama(s, "proiect.refa") == "Redenumire" and s.grinda("a").titlu == "B"
    assert cheama(s, "lucrari.opreste", id="L0") is False


def test_fara_fereastra_alegerea_fisierului_da_un_mesaj(s):
    for nume in ("proiect.deschide", "proiect.salveaza"):
        with pytest.raises(EroareAplicatie) as e:
            cheama(s, nume)
        assert e.value.cod == "fara_dialog"
