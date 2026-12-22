"""Formulele raportului în MathML: convertorul pur și raportul scris cu el."""

import copy
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from beam_calculator.proiect import Proiect
from beam_calculator.raport import formule, raport_grinda, raport_proiect
from beam_calculator.raport.mathml import SIMBOLURI, mathml

PROIECTE = sorted((Path(__file__).parent / "proiecte").glob("*.grinzi"))
CONTINUA = Path(__file__).parent / "proiecte" / "grinda_continua.grinzi"


def _trei_deschideri() -> Proiect:
    p = Proiect.incarca(CONTINUA)
    g = p.grinzi[0]
    g.deschideri.append(copy.deepcopy(g.deschideri[0]))
    g.deschideri[-1].index = 3
    return p


def _variante():
    """Proiectele de exemplu și câteva variante care ajung la formulele rare."""
    for f in PROIECTE:
        yield Proiect.incarca(f)
    p = Proiect.incarca(CONTINUA)
    d0, d1 = (d.intrari for d in p.grinzi[0].deschideri[:2])
    d0["redistribuire_camp"] = {"I": 0.05, "J": 0.1, "suprarezistenta": 1.1, "sursa": "start"}
    d1["redistribuire_verticala"] = [{"sens": s, "dk": k, "grup": "t", "tip": "vertical"}
                                     for s, k in (("J", 0.1), ("I", -0.1))]
    yield p
    p = Proiect.incarca(CONTINUA)
    p.grinzi[0].materiale.update(forta_taietoare="maxima")
    for d in p.grinzi[0].deschideri:
        d.intrari.update(dc="DCL")
    yield p
    p = Proiect.incarca(CONTINUA)  # scurtă și puternic armată: bare înclinate și grindă de cuplare
    for d in p.grinzi[0].deschideri:
        d.intrari.update(L=2.0, L0=1.6, armare={k: [6, 25, 2, 25, 1] for k in ("jos", "st", "dr")})
        for capat in ("I", "J"):
            d.intrari["eforturi"][capat]["V_G"] = 5.0
    yield p


@pytest.fixture(scope="module")
def formule_din_rapoarte():
    """(toate sursele LaTeX din rapoarte, HTML-urile MathML)."""
    surse: list[str] = []
    original = formule.mathml

    def noteaza(tex):
        surse.append(tex)
        return original(tex)

    formule.mathml = noteaza
    try:
        pagini = [raport_proiect(p, formule="mathml") for p in _variante()]
    finally:
        formule.mathml = original
    return surse, pagini


def _text(tex: str) -> str:
    return "".join(ET.fromstring(mathml(tex)).itertext())


def _simboluri_sursa(tex: str) -> str:
    """Ce trebuie să se citească în formulă: sursa fără comenzile de așezare, acolade și spații."""
    tex = re.sub(r"\\(left|right|mathrm|frac|dfrac|sqrt)(?![a-zA-Z])", "", tex)
    tex = tex.replace("\\,", "").replace("\\ ", "")
    for comanda, (_, c) in sorted(SIMBOLURI.items(), key=lambda x: -len(x[0])):
        tex = tex.replace(comanda, c)
    tex = tex.replace(r"\sum", "∑").replace(r"\max", "max").replace(r"\min", "min").replace(r"\sin", "sin")
    return re.sub(r"[\s{}_^]", "", tex).replace("-", "−")


def test_toate_formulele_din_rapoarte_se_convertesc(formule_din_rapoarte):
    surse, pagini = formule_din_rapoarte
    assert len(surse) > 500
    for tex in set(surse):
        assert _text(tex) == _simboluri_sursa(tex), tex
    html = "".join(pagini)
    assert "<math" in html and 'class="eroare" title' not in html and '<svg class="f"' not in html
    for marca in (r"\delta_{st}", r"A_{si,nec}", r"\sin 45", r"y_2", r"0.26", r"\left|V_G(0)\right|"):
        assert any(marca in t for t in surse), marca


@pytest.mark.parametrize("tex, asteptat", [
    (r"\frac{a}{2}", "<mfrac><mi>a</mi><mn>2</mn></mfrac>"),
    (r"M_{Ed}", "<msub><mi>M</mi><mrow><mi>E</mi><mi>d</mi></mrow></msub>"),
    (r"10^{-6}", '<msup><mn>10</mn><mrow><mo form="prefix">−</mo><mn>6</mn></mrow></msup>'),
    (r"\O_i^2", '<msubsup><mi mathvariant="normal">Ø</mi><mi>i</mi><mn>2</mn></msubsup>'),
    (r"x^10", "<msup><mi>x</mi><mn>1</mn></msup><mn>0</mn>"),
    (r"\sum_j", '<munder><mo movablelimits="false">∑</mo><mi>j</mi></munder>'),
    (r"\sqrt{x}", "<msqrt><mi>x</mi></msqrt>"),
    (r"\mathrm{câmp}", "<mi>câmp</mi>"),
    (r"a - 1", "<mi>a</mi><mo>−</mo><mn>1</mn>"),
    (r"\left(x\right)", '<mrow><mo fence="true" stretchy="true">(</mo><mi>x</mi>'
                        '<mo fence="true" stretchy="true">)</mo></mrow>'),
    (r"\left|V\right|", '<mrow><mo fence="true" stretchy="true">|</mo><mi>V</mi>'
                        '<mo fence="true" stretchy="true">|</mo></mrow>'),
    (r"(a<b)", '<mo stretchy="false">(</mo><mi>a</mi><mo>&lt;</mo><mi>b</mi><mo stretchy="false">)</mo>'),
])
def test_structura(tex, asteptat):
    assert mathml(tex) == f'<math displaystyle="true">{asteptat}</math>'


@pytest.mark.parametrize("tex", [r"\text{a}", r"\int x", r"a & b", r"\frac{1}", r"{a", "a}", r"\left[x\right]",
                                 r"\left( x", r"x \right)", "x_", "a_1_2"])
def test_ce_nu_e_in_subset_ridica_eroare(tex):
    with pytest.raises(ValueError):
        mathml(tex)


def test_formula_gresita_se_vede_in_raport_fara_sa_l_opreasca():
    with formule.format_formule("mathml"):
        assert formule.formula(r"\necunoscut").startswith('<code class="eroare"')
    with pytest.raises(ValueError), formule.format_formule("latex"):
        pass


def test_formatul_implicit_ramane_svg_si_nu_se_scurge():
    pytest.importorskip("matplotlib")
    g = Proiect.incarca(PROIECTE[0]).grinzi[0]
    inainte = raport_grinda(g, deschideri={0})
    assert "<math" in raport_grinda(g, deschideri={0}, formule="mathml")
    assert raport_grinda(g, deschideri={0}) == raport_grinda(g, deschideri={0}, formule="svg") == inainte
    assert "<math" not in inainte and '<svg class="f"' in inainte
    with pytest.raises(ValueError):
        raport_grinda(g, formule="png")


def test_drumul_mathml_nu_incarca_matplotlib():
    cod = ("import sys; from beam_calculator.proiect import Proiect; "
           "from beam_calculator.raport import raport_proiect; "
           f"raport_proiect(Proiect.incarca(r'{CONTINUA}'), formule='mathml'); "
           "sys.exit('matplotlib' in sys.modules)")
    assert subprocess.run([sys.executable, "-c", cod], cwd=Path(__file__).parent.parent).returncode == 0


def test_raportul_mathml_e_rapid_si_mic():
    p = _trei_deschideri()
    mathml.cache_clear()
    start = time.perf_counter()
    html = raport_proiect(p, formule="mathml")
    assert time.perf_counter() - start < 1.0
    assert html.count("<math") > 100 and len(html) < 400_000
