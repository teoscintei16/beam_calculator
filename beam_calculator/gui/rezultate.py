"""Panoul de rezultate: un sumar HTML al calculului (raportul complet vine în faza 3)."""

from __future__ import annotations

from html import escape

from PySide6.QtWidgets import QTextBrowser

from ..calcul import PROCENT_CAMP, TOLERANTA_CAMP, RezultatGrinda
from ..formatare import raport as fmt_raport
from .tema import tema

NUME_SECTIUNI = {"jos": "jos (inferior)", "st": "st (reazem stânga)", "dr": "dr (reazem dreapta)"}


def _c() -> dict:
    return tema().c


def stil() -> str:
    c = _c()
    return f"""
<style>
  body {{ font-family: 'Segoe UI', sans-serif; font-size: 10pt; color: {c['text']}; }}
  h3 {{ margin: 14px 0 4px 0; }}
  table {{ border-collapse: collapse; }}
  th {{ background: {c['suprafata2']}; color: {c['text']}; padding: 4px 9px; font-weight: 600; }}
  td {{ padding: 3px 9px; border-bottom: 1px solid {c['bordura']}; }}
  td.n {{ text-align: right; }}
</style>
"""


def _stare(ok: bool, text_ok: str = "OK", text_nu: str = "NU") -> str:
    return f"<b style='color:{_c()['ok'] if ok else _c()['eroare']}'>{text_ok if ok else text_nu}</b>"


def _tabel(antet: list[str], randuri: list[list[str]]) -> str:
    cap = "".join(f"<th>{h}</th>" for h in antet)
    corp = "".join(
        "<tr>" + "".join(f"<td class='n'>{c}</td>" if i else f"<td>{c}</td>" for i, c in enumerate(r)) + "</tr>"
        for r in randuri
    )
    return f"<table cellspacing='0'><tr>{cap}</tr>{corp}</table>"


def _redistribuire(red: dict | None) -> str:
    """Celula de stare pentru o față cu redistribuire pe reazemul comun."""
    if not red:
        return ""
    c = _c()
    if not red.get("ok"):
        return f" <span style='color:{c['eroare']}'>(fără redistribuire: {escape(red.get('motiv', ''))})</span>"
    if red["rol"] == "cedeaza":
        return (f" <b style='color:{c['redistribuire']}'>⇄ redistribuit către {red['cu']}: ΔM = {red['deficit']:.1f} kNm"
                f" → 1.00</b>")
    return (f" <b style='color:{c['redistribuire']}'>⇄ preia ΔM = {red['deficit']:.1f} kNm de la {red['cu']} → "
            f"{fmt_raport(red['raport_final'])}</b>")


def html_rezultat(r: RezultatGrinda, avertizari_etabs: list[str] = (), rez: dict | None = None) -> str:
    """`rez` – rezumatul deschiderii cu marcajele redistribuirii pe reazemele comune (vezi `redistribuire.aplica`)."""
    f, cup = r.forte_taietoare, r.cuplare
    c = _c()
    sec_rez = (rez or {}).get("sectiuni") or {}
    red = {k: s.get("redistribuire") for k, s in sec_rez.items() if s.get("redistribuire")}
    atentie = list((rez or {}).get("atentionari") or [])  # avertizari.atentionari_deschidere, ca în CLI și raport
    if r.ok and atentie:
        banner = (f"<p style='font-size:13pt; color:{c['atentie']}'><b>⚠ Verificările sunt îndeplinite, cu "
                  "atenționări</b></p>")
    elif r.ok:
        banner = f"<p style='font-size:13pt; color:{c['ok']}'><b>✔ Toate verificările sunt îndeplinite</b></p>"
    elif rez and rez.get("ok"):
        banner = (f"<p style='font-size:13pt; color:{c['redistribuire']}'><b>✔ Verificările sunt îndeplinite cu "
                  "redistribuirea momentului pe reazemul comun</b></p>")
    else:
        banner = f"<p style='font-size:13pt; color:{c['eroare']}'><b>✘ Există verificări neîndeplinite</b></p>"
    if atentie:
        banner += ("<ul style='margin-top:0'>" + "".join(f"<li style='color:{c['atentie']}'>{escape(a)}</li>"
                                                         for a in atentie) + "</ul>")
    if cup.activa:
        banner += (f"<p style='color:{c['atentie']}'><b>⚠ Grindă scurtă, posibilă grindă de cuplare</b> "
                   f"(L₀/h = {cup.L_pe_h:.2f} ≤ 3, pasul 14)</p>")

    titlu = f"<h2 style='margin:0'>{escape(r.date.nume or 'Grindă')}</h2>"
    general = (
        f"<p>ρ_min = {r.rho_min * 100:.3f} %  ·  Ø_w,max = {r.Ow_max:g} mm  ·  e = {r.e:g} mm  ·  "
        f"{r.date.beton.clasa}, f_yd = {r.date.otel.fyd:g} N/mm²  ·  {r.date.clasa_ductilitate.value}, "
        f"γ_Rd = {r.date.gamma_Rd:g}</p>"
    )

    incovoiere = _tabel(
        ["Secțiune", "M_Ed [kNm]", "d [mm]", "A_s [mm²]", "A_s,nec [mm²]", "x [mm]", "M_Rd [kNm]",
         "M_Rd/M_Ed", "ρ [%]", "Stare"],
        [
            [NUME_SECTIUNI[k], f"{s.M_Ed:.2f}", f"{s.d:.1f}", f"{s.As:.0f}", f"{s.As_nec:.0f}", f"{s.x:.1f}",
             f"{s.M_Rd:.2f}", fmt_raport(s.raport_M, 3), f"{s.rho * 100:.3f}",
             (f"<b style='color:{c['redistribuire']}'>M_Rd &lt; M_Ed</b>"
              if not s.ok_moment and (red.get(k) or {}).get("ok") else _stare(s.ok_moment, text_nu="M_Rd < M_Ed"))
             + _redistribuire(red.get(k))
             + ("" if s.ok_rho_min else " " + _stare(False, text_nu="ρ < ρ_min"))]
            for k, s in r.sectiuni.items()
        ],
    )
    completare = (
        f"<p>A_s,jos ≥ {PROCENT_CAMP - TOLERANTA_CAMP:g}·max(A_s,st, A_s,dr) (50 %, toleranță "
        f"{TOLERANTA_CAMP:g}): {_stare(r.ok_completare, text_nu='completare necesară')}</p>"
    )

    capete = _tabel(
        ["", "A (stânga)", "B (dreapta)"],
        [
            ["V_1 [kN]", f"{f.V_A1:.1f}", f"{f.V_B1:.1f}"],
            ["V_2 [kN]", f"{f.V_A2:.1f}", f"{f.V_B2:.1f}"],
            ["ζ", f"{f.zeta_A:.3f}", f"{f.zeta_B:.3f}"],
            ["V_lim [kN]", f"{f.V_lim_A:.1f}", f"{f.V_lim_B:.1f}"],
            ["bare înclinate", "necesare" if f.inclinate_A else "nu", "necesare" if f.inclinate_B else "nu"],
        ],
    )
    etrieri = _tabel(
        ["", "valoare"],
        [
            ["lumina L₀ [m] (pasul 8)", f"{f.L:.3f}" + ("" if abs(f.L - r.date.L) < 1e-9 else
                                                         f"  (L ax la ax = {r.date.L:.3f})")],
            ["V_M,st / V_M,dr [kN]", f"{f.V_M_st:.1f} / {f.V_M_dr:.1f}"],
            ["d_min [mm]", f"{f.d_min:.1f}"],
            ["V_max [kN]", f"{f.V_max:.1f}"],
            ["(A_sw/s)_nec [mm²/100 mm]", f"{f.Asw_s_nec:.1f}"],
        ]
        + ([["A_si,nec [mm²/direcție]", f"{f.Asi_nec:.0f}"],
             ["bare înclinate puse", (f"{f.inclinate[0]}Ø{f.inclinate[1]:g} / direcție = {f.Asi_eff:.0f} mm²"
                                      if f.inclinate else "—") + "  " + _stare(f.ok_inclinate, text_nu="lipsă / insuficiente")]]
           if f.Asi_nec is not None else []),
    )
    zone = _tabel(
        ["Zonă", "V_etr [kN]", "V_Rd,s [kN]", "Verificare"],
        [[{"st": "Reazem stânga", "dr": "Reazem dreapta", "camp": "Câmp"}[k],
          f"{v['V_etr']:.1f}", f"{v['V_Rd_s']:.1f}", _stare(v["V_Rd_s"] + 1e-9 >= v["V_etr"])]
         for k, v in f.etrieri_zone.items()],
    )
    cuplare = (
        f"<p>L₀/h = {cup.L_pe_h:.2f} {'≤' if cup.conditie_dimensiuni else '>'} 3  →  "
        f"{_stare(not cup.activa, 'fără avertizare', 'avertizare: grindă scurtă, armare diagonală (X)')}  ·  "
        f"informativ: V_max = {cup.V_max:.1f} kN {'>' if cup.conditie_eforturi else '≤'} V_lim = {cup.V_lim:.1f} kN "
        f"(k = {cup.k:g})</p>"
    )
    mesaje = [*avertizari_etabs, *r.mesaje]
    lista = "".join(f"<li>{escape(m)}</li>" for m in mesaje)

    return (
        stil() + titlu + banner + general
        + "<h3>Încovoiere (pașii 1–7)</h3>" + incovoiere + completare
        + "<h3>Forță tăietoare la capete (pașii 8–10)</h3>" + capete
        + "<h3>Etrieri (pașii 11–13)</h3>" + zone + etrieri
        + "<h3>Grindă de cuplare (pasul 14)</h3>" + cuplare
        + (f"<h3>Mesaje</h3><ul>{lista}</ul>" if mesaje else "")
    )


def html_erori(erori: list[str]) -> str:
    lista = "".join(f"<li>{escape(e)}</li>" for e in erori)
    return f"{stil()}<p style='font-size:13pt; color:{_c()['eroare']}'><b>Datele nu pot fi calculate</b></p><ul>{lista}</ul>"


class PanouRezultate(QTextBrowser):
    """Sumarul calculului; se redesenează la schimbarea temei."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setOpenLinks(False)
        self._ultimul = ("gol", None)
        tema().schimbata.connect(self._reafiseaza)
        self.goleste()

    def _reafiseaza(self) -> None:
        tip, date = self._ultimul
        {"gol": lambda _: self.goleste(), "rez": lambda d: self.afiseaza(*d), "err": self.afiseaza_erori,
         "vechi": lambda _: self.goleste(vechi=True)}[tip](date)

    def goleste(self, vechi: bool = False) -> None:
        self._ultimul = ("vechi" if vechi else "gol", None)
        text = ("Datele s-au modificat după ultimul calcul." if vechi else "Completează datele și apasă")
        self.setHtml(f"{stil()}<p style='color:{_c()['estompat']}'>{text} <b>Calculează</b> (F5).</p>")

    def afiseaza(self, r: RezultatGrinda, avertizari_etabs: list[str] = (), rez: dict | None = None) -> None:
        self._ultimul = ("rez", (r, list(avertizari_etabs), rez))
        self.setHtml(html_rezultat(r, avertizari_etabs, rez))

    def afiseaza_erori(self, erori: list[str]) -> None:
        self._ultimul = ("err", list(erori))
        self.setHtml(html_erori(erori))
