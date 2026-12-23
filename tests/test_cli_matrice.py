"""Matricea comenzilor CLI cu `--json`: fiecare comandă (enumerată din parser, deci și cele adăugate mai târziu)
răspunde cu JSON valid și cu codul corect la fișier lipsă, fișier corupt, JSON care nu e proiect, grindă sau etaj
inexistent și ETABS închis. Fișierul proiectului nu se atinge când comanda eșuează."""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import shutil
from pathlib import Path

import pytest

from beam_calculator import cli as modul

PROIECTE = Path(__file__).resolve().parent / "proiecte"


def _frunze(p=None, cale=()):
    p = p or modul.parser()
    for a in p._actions:
        if isinstance(a, argparse._SubParsersAction):
            for n, sp in a.choices.items():
                yield from _frunze(sp, cale + (n,))
            return
    yield cale, p


COMENZI = {c: p for c, p in _frunze()}
CU_FISIER = sorted(c for c, p in COMENZI.items()  # `redistribuire` citește diagrame de studiu, nu un proiect
                   if any(a.dest == "fisier" and not a.option_strings for a in p._actions) and c != ("redistribuire",))
ETABS = sorted(c for c in COMENZI if c[0] == "etabs")


def _argumente(c: tuple, fisier: Path, tmp: Path) -> list[str]:
    """Argumentele minime ale comenzii după fișier (valorile contează doar cât să treacă de parser)."""
    dupa = {
        ("proiect", "pachet"): ["X", "P"], ("proiect", "antet"): [], ("proiect", "importa"): [str(fisier)],
        ("proiect", "exporta"): ["-o", str(tmp / "exp.grinzi")], ("grinda", "nou"): ["--titlu", "N"],
        ("grinda", "arata"): ["1"], ("grinda", "seteaza"): ["1", "b=300"], ("grinda", "sterge"): ["1"],
        ("calcul",): [], ("propune",): ["1"], ("armeaza",): [],
        ("manual", "arata"): ["1"], ("manual", "reazem"): ["1", "D1:dr"], ("manual", "delta"): ["1", "D1:dr", "5"],
        ("manual", "transfer"): ["1"], ("schita",): ["-o", str(tmp / "schite")], ("vertical",): ["1"],
        ("plan",): ["1"], ("rezolva",): ["1"], ("diagrama",): ["1", "-o", str(tmp / "d.svg")],
        ("raport",): ["-o", str(tmp / "r.html")], ("proiect", "info"): [], ("proiect", "nou"): [],
        ("proiect", "avertizari"): ["1"], ("proiect", "reazeme"): ["fata"],
        ("etabs", "importa"): ["P"], ("etabs", "reciteste"): [],
    }
    assert c in dupa, f"comanda nouă {' '.join(c)}: adaug-o în matricea testelor CLI"
    return [*c, str(fisier), *dupa[c]]


def rulez(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        cod = modul.main([*map(str, argv), "--json"])
    assert "Traceback" not in err.getvalue()
    text = out.getvalue()
    return cod, (json.loads(text) if text.strip() else None)


def test_matricea_acopera_toate_comenzile(tmp_path):
    for c in CU_FISIER:
        _argumente(c, tmp_path / "p.grinzi", tmp_path)
    assert set(ETABS) == {("etabs", n) for n in ("model", "grinda", "lanturi", "schita", "importa", "reciteste")}


@pytest.mark.parametrize("c", [c for c in CU_FISIER if c != ("proiect", "nou")], ids=" ".join)
def test_fisier_lipsa(c, tmp_path):
    p = tmp_path / "lipsa.grinzi"
    cod, d = rulez(*_argumente(c, p, tmp_path))
    assert cod == 1 and set(d) == {"eroare"} and "Nu există fișierul" in d["eroare"] and "lipsa.grinzi" in d["eroare"]
    assert not p.exists()


@pytest.mark.parametrize("continut", ["nu e json", "[]", '{"format": 999}', '{"grinzi": "x"}'],
                         ids=["text", "lista", "format", "grinzi"])
@pytest.mark.parametrize("c", CU_FISIER, ids=" ".join)
def test_fisier_care_nu_e_proiect_nu_se_modifica(c, continut, tmp_path):
    p = tmp_path / "rau.grinzi"
    p.write_text(continut, encoding="utf-8")
    cod, d = rulez(*_argumente(c, p, tmp_path))
    assert cod == 1 and set(d) == {"eroare"} and "rau.grinzi" in d["eroare"]
    assert p.read_text(encoding="utf-8") == continut
    assert not (tmp_path / "rau.grinzi.bak").exists()


@pytest.mark.parametrize("comanda,continut", [("calcul", "nu e json"), ("redistribuire", None),
                                              ("redistribuire", "nu e json"), ("redistribuire", "[]")],
                         ids=["proiect-corupt", "diagrame-lipsa", "diagrame-corupte", "diagrame-lista"])
def test_mesajele_de_eroare_ale_fisierelor_sunt_in_romana(comanda, continut, tmp_path):
    """Nu textul intern Python („Expecting value…”, „[Errno 2] No such file…”, „list indices must be integers…”)."""
    p = tmp_path / "rau.json"
    if continut is not None:
        p.write_text(continut, encoding="utf-8")
    cod, d = rulez(comanda, p, *(["--procent", "5"] if comanda == "redistribuire" else []))
    assert cod == 1
    assert not any(x in d["eroare"] for x in ("Expecting", "Errno", "No such file", "list indices"))
    asteptat = {None: "Nu există fișierul", "nu e json": "nu e un fișier JSON valid (linia 1, coloana 1)",
                "[]": "structura nu e cea așteptată"}[continut]
    assert asteptat in d["eroare"], d["eroare"]


def test_fisier_care_nu_e_text_utf8(tmp_path):
    p = tmp_path / "binar.grinzi"
    p.write_bytes(b"\xff\xfe\x00\x81")
    cod, d = rulez("calcul", p)
    assert cod == 1 and "nu e un fișier text UTF-8" in d["eroare"] and "codec" not in d["eroare"]


@pytest.fixture
def proiect(tmp_path):
    p = tmp_path / "c.grinzi"
    shutil.copy(PROIECTE / "grinda_continua.grinzi", p)
    return p


@pytest.mark.parametrize("c", [c for c in CU_FISIER if c not in (
    ("proiect", "nou"), ("proiect", "info"), ("proiect", "antet"), ("proiect", "importa"), ("proiect", "pachet"),
    ("proiect", "reazeme"), ("grinda", "nou"), ("calcul",), ("armeaza",), ("raport",), ("schita",), ("proiect", "exporta"),
    ("etabs", "importa"), ("etabs", "reciteste"))], ids=" ".join)
def test_grinda_inexistenta(c, proiect, tmp_path):
    argv = [x if x != "1" else "G99" for x in _argumente(c, proiect, tmp_path)]
    inainte = proiect.read_bytes()
    cod, d = rulez(*argv)
    assert cod == 1 and set(d) == {"eroare"} and "G99" in d["eroare"], d
    assert proiect.read_bytes() == inainte


@pytest.mark.parametrize("c", [c for c in CU_FISIER if any("--etaj" in a.option_strings for a in COMENZI[c]._actions)
                               and c != ("grinda", "nou")], ids=" ".join)
def test_etaj_inexistent(c, proiect, tmp_path):
    inainte = proiect.read_bytes()
    cod, d = rulez(*_argumente(c, proiect, tmp_path), "--etaj", "E99")
    assert cod == 1 and set(d) == {"eroare"} and d["eroare"], d
    assert proiect.read_bytes() == inainte


def test_pachet_cu_nivel_inexistent(proiect):
    inainte = proiect.read_bytes()
    cod, d = rulez("proiect", "pachet", proiect, "X", "E99")
    assert cod == 1 and "E99" in d["eroare"] and proiect.read_bytes() == inainte


@pytest.fixture
def etabs_inchis(monkeypatch):
    """Nicio instanță ETABS activă: GetActiveObject eșuează ca în Windows (MK_E_UNAVAILABLE)."""
    comtypes_client = pytest.importorskip("comtypes.client")

    def lipsa(*_a, **_k):
        raise OSError(-2147221021, "Operation unavailable")
    monkeypatch.setattr(comtypes_client, "GetActiveObject", lipsa)


@pytest.mark.parametrize("c", ETABS, ids=" ".join)
def test_etabs_inchis(c, etabs_inchis, proiect, tmp_path):
    comb = ["--seism", "S", "--grav", "G"]
    argv = {("etabs", "model"): [], ("etabs", "grinda"): ["B1", "P", *comb], ("etabs", "lanturi"): ["P"],
            ("etabs", "schita"): ["P", "-o", str(tmp_path / "s.png")],
            ("etabs", "importa"): [str(proiect), "P", *comb], ("etabs", "reciteste"): [str(proiect), *comb]}[c]
    if c == ("etabs", "reciteste"):  # o grindă venită din ETABS, ca recitirea să încerce conectarea
        x = json.loads(proiect.read_text(encoding="utf-8"))
        x["grinzi"][0]["sursa"] = "etabs"
        proiect.write_text(json.dumps(x, ensure_ascii=False), encoding="utf-8")
    inainte = proiect.read_bytes()
    cod, d = rulez(*c, *argv)
    assert cod == 1 and set(d) == {"eroare"}
    assert "Conectarea ETABS" in d["eroare"] and "0x800401E3" in d["eroare"], d
    assert proiect.read_bytes() == inainte and not (tmp_path / "s.png").exists()


@pytest.mark.parametrize("continut,asteptat", [(None, "Nu există fișierul"), ("nu e json", "nu e un fișier JSON valid"),
                                               ("[]", "Fișierul nu conține reguli de armare")],
                         ids=["lipsa", "corupt", "lista"])
def test_fisierul_de_reguli_gresit(continut, asteptat, proiect, tmp_path):
    r = tmp_path / "reguli.json"
    if continut is not None:
        r.write_text(continut, encoding="utf-8")
    inainte = proiect.read_bytes()
    cod, d = rulez("armeaza", proiect, "--reguli", r)
    assert cod == 1 and asteptat in d["eroare"] and "reguli.json" in d["eroare"], d
    assert not any(x in d["eroare"] for x in ("Expecting", "Errno", "No such file", "object has no attribute"))
    assert proiect.read_bytes() == inainte
