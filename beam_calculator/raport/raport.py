"""Raportul de calcul: HTML cu formulele algoritmului (pașii 1–14), scrise simbolic, cu valorile
înlocuite și cu rezultatul, pentru fiecare deschidere a fiecărei grinzi.

    raport_proiect(proiect, grinzi=None, schite=None) -> str     # document HTML complet
    raport_grinda(g, schite=None) -> str                          # secțiunea unei grinzi

Calculul se refăce aici cu nucleul (`calculeaza`), deci raportul arată exact ce verifică programul.
`schite` – opțional, schița armării fiecărei deschideri ca SVG: {(id grindă, index deschidere): svg}.
"""

from __future__ import annotations

import base64
import datetime as _dt
import html
import math

from .. import armare as arm
from ..calcul import ETA, LAMBDA, L_PE_H_CUPLARE, ZETA_LIMITA, RezultatGrinda, calculeaza
from ..date_intrare import C_MIN, ClasaDuctilitate, DateInvalide
from ..proiect import GrindaProiect, Proiect, date_grinda
from .formule import formula as F
from .formule import num

NUME = {"jos": "câmp – armătura inferioară", "st": "reazem stânga – armătura superioară",
        "dr": "reazem dreapta – armătura superioară"}
SECTIUNI = ("jos", "st", "dr")

CSS = """
@page { size: A4; margin: 16mm 14mm 16mm 14mm; }
* { box-sizing: border-box; }
body { font-family: "Segoe UI", Arial, sans-serif; font-size: 10pt; color: #111827; background: #fff;
       margin: 0 auto; max-width: 190mm; line-height: 1.45; }
h1 { font-size: 18pt; margin: 0 0 4px 0; }
h2 { font-size: 14pt; margin: 22px 0 6px 0; padding-bottom: 3px; border-bottom: 2px solid #2563eb; }
h3 { font-size: 11.5pt; margin: 16px 0 4px 0; color: #1e3a8a; }
h4 { font-size: 10pt; margin: 10px 0 2px 0; color: #374151; }
.sub { color: #6b7280; }
table { border-collapse: collapse; margin: 6px 0 10px 0; font-size: 9.5pt; }
th, td { border: 1px solid #d5d9e0; padding: 3px 8px; text-align: right; }
th { background: #f3f4f6; font-weight: 600; }
td.t, th.t { text-align: left; }
.eq { margin: 3px 0 3px 14px; }
.f { vertical-align: middle; }
.ok { color: #15803d; font-weight: 600; }
.nu { color: #b91c1c; font-weight: 600; }
.atentie { color: #b45309; font-weight: 600; }
.nota { color: #6b7280; font-size: 9pt; margin: 2px 0 6px 14px; }
.deschidere { page-break-before: always; }
.grinda { page-break-before: always; }
.prima { page-break-before: avoid; }
.schita { text-align: center; margin: 8px 0; }
.schita img { max-width: 100%; max-height: 120mm; border: 1px solid #e5e7eb; }
.mesaj { background: #fffbeb; border-left: 3px solid #b45309; padding: 4px 8px; margin: 6px 0; }
.eroare { background: #fef2f2; border-left: 3px solid #b91c1c; padding: 4px 8px; margin: 6px 0; }
"""


def _e(text) -> str:
    return html.escape(str(text))


def eq(*parti: str, u: str | None = None, nota: str = "", rezultat: bool | None = None) -> str:
    """Un rând de calcul: părțile legate prin „=”, unitatea la final, opțional OK / NU."""
    tex = " = ".join(parti) + (rf"\ \mathrm{{{u}}}" if u else "")
    mark = "" if rezultat is None else (' <span class="ok">✔ OK</span>' if rezultat else ' <span class="nu">✘ NU</span>')
    return f'<div class="eq">{F(tex)}{mark}</div>' + (f'<div class="nota">{nota}</div>' if nota else "")


def rel(stanga: str, op: str, dreapta: str, ok: bool, nota: str = "") -> str:
    return eq(f"{stanga} {op} {dreapta}", rezultat=ok, nota=nota)


# ---------------------------------------------------------------- o deschidere


def _date_intrare(r: RezultatGrinda) -> str:
    d = r.date
    ef = d.eforturi
    h = ["<h3>Date de intrare</h3>",
         "<table><tr><th class='t'>Geometrie</th><th>b</th><th>h</th><th>L</th><th>DC</th><th>γ<sub>Rd</sub></th></tr>",
         f"<tr><td class='t'></td><td>{d.b:.0f} mm</td><td>{d.h:.0f} mm</td><td>{d.L:.3f} m</td>"
         f"<td>{d.clasa_ductilitate.value}</td><td>{d.gamma_Rd:g}</td></tr></table>",
         "<table><tr><th class='t'>Eforturi</th><th>capăt stâng (0)</th><th>câmp</th><th>capăt drept (L)</th></tr>",
         f"<tr><td class='t'>M<sub>max</sub> [kNm]</td><td>{ef.M_max_0:.2f}</td><td>{ef.M_max_camp:.2f}</td>"
         f"<td>{ef.M_max_L:.2f}</td></tr>",
         f"<tr><td class='t'>M<sub>min</sub> [kNm]</td><td>{ef.M_min_0:.2f}</td><td>—</td><td>{ef.M_min_L:.2f}</td></tr>",
         f"<tr><td class='t'>V<sub>G</sub> [kN]</td><td>{ef.V_G_0:.2f}</td><td>—</td><td>{ef.V_G_L:.2f}</td></tr></table>",
         "<table><tr><th class='t'>Armare longitudinală</th><th class='t'>bare (rândurile de la margine spre interior)</th></tr>"]
    for k in SECTIUNI:
        h.append(f"<tr><td class='t'>{NUME[k]}</td><td class='t'><b>{_e(arm.text(d.armare(k).configuratie()))}</b></td></tr>")
    h.append("</table>")
    etr = ", ".join(f"Ø{s.diametru:g}/{s.pas:g} ({s.ramuri} ramuri)" for s in d.etrieri)
    h.append(f"<p>Etrieri: <b>{_e(etr)}</b> &nbsp;·&nbsp; c<sub>inf</sub> = {d.c_inf:g} mm, c<sub>sup</sub> = "
             f"{d.c_sup:g} mm, e = {r.e:g} mm{' (implicit)' if d.e is None else ''}</p>")
    return "".join(h)


def _pas_1(r: RezultatGrinda) -> str:
    ef = r.date.eforturi
    s = r.sectiuni
    return "".join([
        "<h3>Pasul 1 – Momente de calcul</h3>",
        eq(r"M_{Ed,jos} = \max\left(\left|M_{max,0}\right|,\ \left|M_{max,L}\right|,\ \left|M_{max,\mathrm{câmp}}\right|\right)",
           rf"\max\left(\left|{num(ef.M_max_0)}\right|,\ \left|{num(ef.M_max_L)}\right|,\ \left|{num(ef.M_max_camp)}\right|\right)",
           num(s["jos"].M_Ed), u="kNm"),
        eq(r"M_{Ed,st} = \left|M_{min,0}\right|", rf"\left|{num(ef.M_min_0)}\right|", num(s["st"].M_Ed), u="kNm"),
        eq(r"M_{Ed,dr} = \left|M_{min,L}\right|", rf"\left|{num(ef.M_min_L)}\right|", num(s["dr"].M_Ed), u="kNm"),
    ])


def _pas_2(r: RezultatGrinda) -> str:
    d = r.date
    h = ["<h3>Pasul 2 – Înălțimea utilă</h3>",
         eq(r"c_{jos} = \max(c_{inf},\ 20)", rf"\max({num(d.c_inf, 0)},\ {C_MIN:g})", num(r.sectiuni['jos'].c, 0), u="mm"),
         eq(r"c_{st} = c_{dr} = \max(c_{sup},\ 20)", rf"\max({num(d.c_sup, 0)},\ {C_MIN:g})", num(r.sectiuni['st'].c, 0),
            u="mm"),
         eq(r"\O_{w,max} = \max_j \O_{w,j}", rf"\max({', '.join(f'{s.diametru:g}' for s in d.etrieri)})",
            f"{r.Ow_max:g}", u="mm")]
    for k in SECTIUNI:
        s = r.sectiuni[k]
        cfg = d.armare(k).configuratie()
        h.append(f"<h4>Secțiunea {k}: {_e(arm.text(cfg))}</h4>")
        if len(cfg) <= 1:
            dm = arm.diametru_max(cfg)
            h.append(eq(rf"d_{{{k}}} = h - c_{{{k}}} - \O_{{w,max}} - \frac{{\O_{{max}}}}{{2}}",
                        rf"{num(d.h, 0)} - {num(s.c, 0)} - {r.Ow_max:g} - \frac{{{dm:g}}}{{2}}", num(s.d, 1), u="mm"))
            continue
        ys = arm.y_randuri(cfg, s.c, r.Ow_max, r.e)
        arii = [arm.arie_rand(x) for x in cfg]
        for i, (rand, y) in enumerate(zip(cfg, ys), start=1):
            di = arm.diametru_max_rand(rand)
            if i == 1:
                h.append(eq(r"y_1 = c + \O_{w,max} + \frac{\O_1}{2}",
                            rf"{num(s.c, 0)} + {r.Ow_max:g} + \frac{{{di:g}}}{{2}}", num(y, 1), u="mm"))
            else:
                dp = arm.diametru_max_rand(cfg[i - 2])
                h.append(eq(rf"y_{i} = y_{i - 1} + \frac{{\O_{i - 1}}}{{2}} + e + \frac{{\O_{i}}}{{2}}",
                            rf"{num(ys[i - 2], 1)} + \frac{{{dp:g}}}{{2}} + {r.e:g} + \frac{{{di:g}}}{{2}}", num(y, 1), u="mm"))
            h.append(eq(rf"A_{i}", arm.text_rand(rand).replace("Ø", r"\O ").replace(" + ", "+"),
                        num(arii[i - 1], 1), u="mm^2"))
        sim = " + ".join(f"A_{i} y_{i}" for i in range(1, len(cfg) + 1))
        val = " + ".join(f"{num(a, 1)} \\cdot {num(y, 1)}" for a, y in zip(arii, ys))
        h.append(eq(rf"d_{{{k}}} = h - \frac{{{sim}}}{{\sum A_i}}",
                    rf"{num(d.h, 0)} - \frac{{{val}}}{{{num(sum(arii), 1)}}}", num(s.d, 1), u="mm"))
    dmin = min(x.d for x in r.sectiuni.values())
    h.append(eq(r"d_{min} = \min(d_{jos},\ d_{st},\ d_{dr})",
                rf"\min({num(r.sectiuni['jos'].d, 1)},\ {num(r.sectiuni['st'].d, 1)},\ {num(r.sectiuni['dr'].d, 1)})",
                num(dmin, 1), u="mm"))
    return "".join(h)


def _pas_3_6(r: RezultatGrinda) -> str:
    d = r.date
    fctm, fyk, fyd, fcd = d.beton.fctm, d.otel.fyk, d.otel.fyd, d.beton.fcd
    h = ["<h3>Pasul 3 – Coeficientul minim de armare</h3>"]
    if d.clasa_ductilitate is ClasaDuctilitate.DCL:
        h.append(eq(r"\rho_{min} = \max\left(0.26\,\frac{f_{ctm}}{f_{yk}},\ 0.0013\right)",
                    rf"\max\left(0.26 \cdot \frac{{{fctm:g}}}{{{fyk:g}}},\ 0.0013\right)", num(r.rho_min, 5),
                    nota="DCL: EN 1992-1-1, 9.2.1.1(1), ec. (9.1N)"))
    else:
        h.append(eq(r"\rho_{min} = 0.5\,\frac{f_{ctm}}{f_{yk}}", rf"0.5 \cdot \frac{{{fctm:g}}}{{{fyk:g}}}",
                    num(r.rho_min, 5), nota=f"{d.clasa_ductilitate.value}: EN 1998-1, 5.4.3.1.2(5)P, ec. (5.12)"))

    h.append("<h3>Pasul 4 – Armarea necesară (orientativă)</h3>")
    for k in SECTIUNI:
        s = r.sectiuni[k]
        h.append(eq(rf"A_{{s,nec,{k}}} = \max\left(\frac{{M_{{Ed,{k}}} \cdot 10^6}}{{f_{{yd}}\,d_{{{k}}}}},\ \rho_{{min}}\,b\,d_{{{k}}}\right)",
                    rf"\max\left(\frac{{{num(s.M_Ed)} \cdot 10^6}}{{{fyd:g} \cdot {num(s.d, 1)}}},\ "
                    rf"{num(r.rho_min, 5)} \cdot {d.b:g} \cdot {num(s.d, 1)}\right)", num(s.As_nec, 1), u="mm^2"))

    h.append("<h3>Pasul 5 – Armarea efectivă</h3>")
    for k in SECTIUNI:
        s = r.sectiuni[k]
        cfg = d.armare(k).configuratie()
        grupe = [g for x in cfg for g in x]
        val = " + ".join(rf"{n} \cdot \frac{{\pi \cdot {dd:g}^2}}{{4}}" for n, dd in grupe)
        h.append(eq(rf"A_{{s,{k}}} = \sum n_i \frac{{\pi\,\O_i^2}}{{4}}", val, num(s.As, 1), u="mm^2"))

    h.append("<h3>Pasul 6 – Momentul capabil</h3>")
    h.append(f'<div class="nota">λ = {LAMBDA:g}, η = {ETA:g}; f<sub>cd</sub> = {fcd:.2f} N/mm² '
             f"({_e(d.beton.clasa)}), f<sub>yd</sub> = {fyd:g} N/mm²</div>")
    for k in SECTIUNI:
        s = r.sectiuni[k]
        h.append(f"<h4>Secțiunea {k}</h4>")
        h.append(eq(rf"x_{{{k}}} = \frac{{A_{{s,{k}}}\,f_{{yd}}}}{{\lambda\,\eta\,b\,f_{{cd}}}}",
                    rf"\frac{{{num(s.As, 1)} \cdot {fyd:g}}}{{{LAMBDA:g} \cdot {ETA:g} \cdot {d.b:g} \cdot {num(fcd)}}}",
                    num(s.x, 1), u="mm"))
        h.append(eq(rf"z_{{{k}}} = d_{{{k}}} - \frac{{\lambda\,x_{{{k}}}}}{{2}}",
                    rf"{num(s.d, 1)} - \frac{{{LAMBDA:g} \cdot {num(s.x, 1)}}}{{2}}", num(s.z, 1), u="mm"))
        h.append(eq(rf"M_{{Rd,{k}}} = A_{{s,{k}}}\,f_{{yd}}\,z_{{{k}}} \cdot 10^{{-6}}",
                    rf"{num(s.As, 1)} \cdot {fyd:g} \cdot {num(s.z, 1)} \cdot 10^{{-6}}", num(s.M_Rd), u="kNm"))
    return "".join(h)


def _pas_7(r: RezultatGrinda) -> str:
    d = r.date
    h = ["<h3>Pasul 7 – Verificări la încovoiere</h3>",
         "<table><tr><th class='t'>Secțiunea</th><th>M<sub>Ed</sub> [kNm]</th><th>M<sub>Rd</sub> [kNm]</th>"
         "<th>M<sub>Rd</sub>/M<sub>Ed</sub></th><th>7.1</th><th>ρ</th><th>ρ<sub>min</sub></th><th>7.2</th></tr>"]
    for k in SECTIUNI:
        s = r.sectiuni[k]
        rap = "∞" if not math.isfinite(s.raport_M) else f"{s.raport_M:.3f}"
        h.append(f"<tr><td class='t'>{NUME[k]}</td><td>{s.M_Ed:.2f}</td><td>{s.M_Rd:.2f}</td><td>{rap}</td>"
                 f"<td>{_ok(s.ok_moment)}</td><td>{s.rho * 100:.3f} %</td><td>{s.rho_min * 100:.3f} %</td>"
                 f"<td>{_ok(s.ok_rho_min)}</td></tr>")
    h.append("</table>")
    for k in SECTIUNI:
        s = r.sectiuni[k]
        h.append(rel(rf"M_{{Rd,{k}}} = {num(s.M_Rd)}", r"\geq" if s.ok_moment else "<",
                     rf"M_{{Ed,{k}}} = {num(s.M_Ed)}\ \mathrm{{kNm}}", s.ok_moment))
        h.append(rel(rf"\rho_{{{k}}} = \frac{{A_{{s,{k}}}}}{{b\,d_{{{k}}}}} = \frac{{{num(s.As, 1)}}}{{{d.b:g} \cdot {num(s.d, 1)}}} = {num(s.rho, 5)}",
                     r"\geq" if s.ok_rho_min else "<", rf"\rho_{{min}} = {num(s.rho_min, 5)}", s.ok_rho_min))
    s = r.sectiuni
    prag = 0.5 * max(s["st"].As, s["dr"].As)
    h.append(rel(rf"A_{{s,jos}} = {num(s['jos'].As, 1)}", ">" if r.ok_completare else r"\leq",
                 rf"0.5\,\max(A_{{s,st}},\ A_{{s,dr}}) = 0.5 \cdot \max({num(s['st'].As, 1)},\ {num(s['dr'].As, 1)}) = "
                 rf"{num(prag, 1)}\ \mathrm{{mm^2}}", r.ok_completare, nota="7.3 – altfel „completare”"))
    return "".join(h)


def _tabel_etrieri(r: RezultatGrinda) -> str:
    if not r.forte_taietoare.zone:
        return ""
    d = r.date
    h = ["<table><tr><th>Zona</th><th>L [m]</th><th>Etrieri Ø/pas [mm]</th>"
         "<th>V<sub>etr</sub> [kN]</th><th>V<sub>Rd,s</sub> [kN]</th><th>Stare</th></tr>"]
    for z, v in r.forte_taietoare.zone.items():
        seturi = " + ".join(f"{e.diametru:g}/{e.pas:g} ({e.ramuri} ram.)" for e in d.etrieri_zone.get(z, d.etrieri))
        h.append(f"<tr><td>{z}</td><td>{v.lungime:.3f}</td><td>{seturi}</td>"
                 f"<td>{v.V_etr:.2f}</td><td>{v.V_Rd_s:.2f}</td><td>{_ok(v.ok)}</td></tr>")
    return "".join(h) + "</table><p>În câmp s-a folosit maximul cererilor calculate la capete.</p>"


def _pas_8_14(r: RezultatGrinda) -> str:
    d = r.date
    f = r.forte_taietoare
    s = r.sectiuni
    ef = d.eforturi
    fctd, fyd = d.beton.fctd, d.otel.fyd
    h = ["<h3>Pasul 8 – Forțe tăietoare din capacitate</h3>",
         eq(r"V_{M,dr} = \gamma_{Rd}\,\frac{M_{Rd,dr} + M_{Rd,jos}}{L}",
            rf"{d.gamma_Rd:g} \cdot \frac{{{num(s['dr'].M_Rd)} + {num(s['jos'].M_Rd)}}}{{{d.L:g}}}", num(f.V_M_dr), u="kN"),
         eq(r"V_{M,st} = \gamma_{Rd}\,\frac{M_{Rd,st} + M_{Rd,jos}}{L}",
            rf"{d.gamma_Rd:g} \cdot \frac{{{num(s['st'].M_Rd)} + {num(s['jos'].M_Rd)}}}{{{d.L:g}}}", num(f.V_M_st), u="kN"),
         "<h3>Pasul 9 – Forțe tăietoare la capete</h3>",
         eq(r"V_{A,1} = \left|V_G(0)\right| + V_{M,dr}", rf"\left|{num(ef.V_G_0)}\right| + {num(f.V_M_dr)}", num(f.V_A1), u="kN"),
         eq(r"V_{B,1} = -\left(\left|V_G(L)\right| - V_{M,dr}\right)", rf"-\left(\left|{num(ef.V_G_L)}\right| - {num(f.V_M_dr)}\right)",
            num(f.V_B1), u="kN"),
         eq(r"V_{A,2} = \left|V_G(0)\right| - V_{M,st}", rf"\left|{num(ef.V_G_0)}\right| - {num(f.V_M_st)}", num(f.V_A2), u="kN"),
         eq(r"V_{B,2} = -\left(\left|V_G(L)\right| + V_{M,st}\right)", rf"-\left(\left|{num(ef.V_G_L)}\right| + {num(f.V_M_st)}\right)",
            num(f.V_B2), u="kN"),
         "<h3>Pasul 10 – Necesitatea armăturilor înclinate</h3>",
         eq(r"\zeta_A = \frac{V_{A,2}}{V_{A,1}}", rf"\frac{{{num(f.V_A2)}}}{{{num(f.V_A1)}}}", num(f.zeta_A, 3)),
         eq(r"\zeta_B = \frac{V_{B,1}}{V_{B,2}}", rf"\frac{{{num(f.V_B1)}}}{{{num(f.V_B2)}}}", num(f.zeta_B, 3))]
    for cap, z, v1, v2, vlim, incl in (("A", f.zeta_A, f.V_A1, f.V_A2, f.V_lim_A, f.inclinate_A),
                                       ("B", f.zeta_B, f.V_B1, f.V_B2, f.V_lim_B, f.inclinate_B)):
        h.append(eq(rf"V_{{lim,{cap}}} = (2 + \zeta_{cap})\,b\,d_{{min}}\,f_{{ctd}} \cdot 10^{{-3}}",
                    rf"(2 + ({num(z, 3)})) \cdot {d.b:g} \cdot {num(f.d_min, 1)} \cdot {num(fctd, 3)} \cdot 10^{{-3}}",
                    num(vlim), u="kN"))
        h.append(f'<div class="nota">Capătul {cap}: ζ = {z:.3f} {"<" if z < ZETA_LIMITA else "≥"} {ZETA_LIMITA:g}, '
                 f"max(|V<sub>{cap},1</sub>|, |V<sub>{cap},2</sub>|) = {max(abs(v1), abs(v2)):.2f} kN "
                 f"{'>' if max(abs(v1), abs(v2)) > vlim else '≤'} {vlim:.2f} kN → "
                 + ('<span class="atentie">armături înclinate necesare</span>' if incl else "nu sunt necesare armături înclinate")
                 + "</div>")
    h.append("<h3>Pasul 11 – Forța tăietoare pentru etrieri</h3>")
    h.append(eq(r"V_{max} = \max\left(\left|V_{A,1}\right|,\ \left|V_{B,1}\right|,\ \left|V_{A,2}\right|,\ \left|V_{B,2}\right|\right)",
                num(f.V_max), u="kN"))
    if f.zone:
        h.append("<h3>Pasul 12 - Verificarea etrierilor pe zone</h3>")
        h.append(_tabel_etrieri(r))
    elif f.inclinate_necesare:
        h.append(eq(r"V_{etr} = \frac{V_{max}}{2}", rf"\frac{{{num(f.V_max)}}}{{2}}", num(f.V_etr), u="kN",
                    nota="jumătate preiau armăturile înclinate"))
    else:
        h.append(eq(r"V_{etr} = V_{max}", num(f.V_etr), u="kN"))
    if not f.zone:
        h.append("<h3>Pasul 12 - Verificarea etrierilor</h3>")
        termeni = " + ".join(rf"\frac{{{e.ramuri} \cdot \pi \cdot {e.diametru:g}^2/4}}{{{e.pas:g}}}" for e in d.etrieri)
        h.append(eq(r"V_{Rd,s} = \sum_j \frac{n_{r,j}\,\pi\,\O_{w,j}^2/4}{s_j} \cdot 0.9\,d_{min}\,f_{yd} \cdot 10^{-3}",
                    rf"\left({termeni}\right) \cdot 0.9 \cdot {num(f.d_min, 1)} \cdot {fyd:g} \cdot 10^{{-3}}", num(f.V_Rd_s),
                    u="kN"))
        h.append(rel(rf"V_{{Rd,s}} = {num(f.V_Rd_s)}", r"\geq" if f.ok_etrieri else "<",
                     rf"V_{{etr}} = {num(f.V_etr)}\ \mathrm{{kN}}", f.ok_etrieri))
    h.append(eq(r"\left(\frac{A_{sw}}{s}\right)_{nec} = \frac{V_{etr} \cdot 10^5}{0.9\,d_{min}\,f_{yd}}",
                rf"\frac{{{num(f.V_etr)} \cdot 10^5}}{{0.9 \cdot {num(f.d_min, 1)} \cdot {fyd:g}}}", num(f.Asw_s_nec, 1),
                u="mm^2/100\\ mm", nota="orientativ, pentru toate ramurile"))
    h.append("<h3>Pasul 13 – Armături înclinate</h3>")
    if f.Asi_nec is not None:
        h.append(eq(r"A_{si,nec} = \frac{V_{max}/2 \cdot 10^3}{2\,f_{yd}\,\sin 45^\circ}",
                    rf"\frac{{{num(f.V_max)}/2 \cdot 10^3}}{{2 \cdot {fyd:g} \cdot {num(math.sin(math.radians(45)), 4)}}}",
                    num(f.Asi_nec, 1), u="mm^2", nota="pe fiecare direcție"))
    else:
        h.append('<div class="nota">Nu sunt necesare (pasul 10).</div>')
    c = r.cuplare
    h.append("<h3>Pasul 14 – Avertizare „posibilă grindă de cuplare”</h3>")
    h.append(rel(rf"\frac{{L}}{{h}} = \frac{{{d.L:g} \cdot 1000}}{{{d.h:g}}} = {num(c.L_pe_h)}",
                 r"\leq" if c.conditie_dimensiuni else ">", f"{L_PE_H_CUPLARE:g}", not c.conditie_dimensiuni,
                 nota="condiția 1 – dimensiuni (CR 2-1-1.1/2022, 1.3); ✔ = condiția nu e îndeplinită"))
    h.append(eq(r"V_{lim} = k\,b\,d_{min}\,f_{ctd} \cdot 10^{-3}",
                rf"{c.k:g} \cdot {d.b:g} \cdot {num(f.d_min, 1)} \cdot {num(fctd, 3)} \cdot 10^{{-3}}", num(c.V_lim), u="kN",
                nota=f"k = {c.k:g} ({'DCH' if c.k == 1.0 else 'DCL / DCM'})"))
    h.append(rel(rf"V_{{max}} = {num(c.V_max)}", ">" if c.conditie_eforturi else r"\leq", rf"V_{{lim}} = {num(c.V_lim)}",
                 not c.conditie_eforturi, nota="condiția 2 – eforturi (CR 2-1-1.1/2022, rel. (5.15), (5.16))"))
    avert = '<span class="atentie">⚠ Avertizare activă: posibilă grindă de cuplare</span>' if c.activa else "Fără avertizare."
    h.append(f"<p>{avert}</p>")
    return "".join(h)


def _ok(v: bool) -> str:
    return '<span class="ok">✔ OK</span>' if v else '<span class="nu">✘ NU</span>'


def _schita(svg: str) -> str:
    b64 = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f'<div class="schita"><img src="data:image/svg+xml;base64,{b64}" alt="schița armării"></div>'


def raport_deschidere(r: RezultatGrinda, titlu: str, schita_svg: str | None = None, *, compact: bool = False) -> str:
    h = [f"<h3 style='margin-top:6px'>{_e(titlu)}</h3>" if titlu else "", _date_intrare(r)]
    if schita_svg:
        h.append(_schita(schita_svg))
    for m in r.mesaje:
        h.append(f'<div class="mesaj">{_e(m)}</div>')
    if compact:
        h.append(_tabel_etrieri(r))
        if r.forte_taietoare.inclinate_necesare:
            h.append('<p class="atentie">Armături înclinate necesare.</p>')
        if r.cuplare.activa:
            h.append('<p class="atentie">Posibilă grindă de cuplare.</p>')
    else:
        h += [_pas_1(r), _pas_2(r), _pas_3_6(r), _pas_7(r), _pas_8_14(r)]
    stare = ('<span class="ok">✔ Toate verificările sunt îndeplinite.</span>' if r.ok
             else '<span class="nu">✘ Există verificări neîndeplinite.</span>')
    h.append(f"<p><b>Concluzie:</b> {stare}</p>")
    return "".join(h)


# ---------------------------------------------------------------- grinda și proiectul


def raport_grinda(g: GrindaProiect, schite: dict | None = None, prima: bool = False, *, compact: bool = False) -> str:
    """Secțiunea unei grinzi: materialele, rezumatul pe deschideri, apoi fiecare deschidere."""
    titlu = g.titlu + (f" · etaj {g.etaj}" if g.etaj else "")
    m = g.materiale
    h = [f'<section class="grinda{" prima" if prima else ""}"><h2>Grinda {_e(titlu)}</h2>',
         f"<p class='sub'>{len(g.deschideri)} {'deschidere' if len(g.deschideri) == 1 else 'deschideri'}, "
         f"L total {g.lungime:.2f} m · {'din ETABS' if g.sursa == 'etabs' else 'introdusă manual'}"
         + (f" · bare: {_e(' + '.join(g.membri))}" if g.membri else "")
         + (" · armătură comună pe reazemele interioare" if g.armare_continua and len(g.deschideri) > 1 else "") + "</p>"]
    for a in g.avertizari:
        h.append(f'<div class="mesaj">{_e(a)}</div>')
    rezultate: list[tuple[int, RezultatGrinda | None, list[str]]] = []
    for i, d in enumerate(g.deschideri):
        try:
            rezultate.append((i, calculeaza(date_grinda(d.intrari, m, d.eticheta)), []))
        except DateInvalide as e:
            rezultate.append((i, None, list(e.erori)))
    ok_r = next((r for _, r, _ in rezultate if r is not None), None)
    if ok_r is not None:
        b, o = ok_r.date.beton, ok_r.date.otel
        h.append("<h3>Materiale</h3><table><tr><th class='t'>Beton</th><th>f<sub>ck</sub></th><th>f<sub>cd</sub></th>"
                 "<th>f<sub>ctm</sub></th><th>f<sub>ctk,0.05</sub></th><th>f<sub>ctd</sub></th><th class='t'>Oțel</th>"
                 "<th>f<sub>yk</sub></th><th>f<sub>yd</sub></th></tr>"
                 f"<tr><td class='t'>{_e(b.clasa)}</td><td>{b.fck:g}</td><td>{b.fcd:.2f}</td><td>{b.fctm:g}</td>"
                 f"<td>{b.fctk_005:g}</td><td>{b.fctd:.3f}</td><td class='t'>B{o.fyk:g}</td><td>{o.fyk:g}</td>"
                 f"<td>{o.fyd:g}</td></tr></table><div class='nota'>N/mm²; γ<sub>c</sub> = 1.5, γ<sub>s</sub> = 1.15, "
                 f"α<sub>cc</sub> = α<sub>ct</sub> = 1.0</div>")
    h.append("<h3>Rezumat</h3><table><tr><th class='t'>Deschiderea</th><th class='t'>jos</th><th class='t'>st</th>"
             "<th class='t'>dr</th><th>M<sub>Rd</sub>/M<sub>Ed</sub> st</th><th>câmp</th><th>dr</th>"
             "<th>V<sub>Rd,s</sub>/V<sub>etr</sub></th><th class='t'>Stare</th></tr>")
    for i, r, err in rezultate:
        d = g.deschideri[i]
        if r is None:
            h.append(f"<tr><td class='t'>D{d.index} · {_e(d.eticheta)}</td><td class='t' colspan='7'>date incomplete</td>"
                     f"<td class='t'>{_ok(False)}</td></tr>")
            continue
        rap = [("∞" if not math.isfinite(r.sectiuni[k].raport_M) else f"{r.sectiuni[k].raport_M:.2f}")
               for k in ("st", "jos", "dr")]
        rv = r.forte_taietoare.raport_V
        arm_t = [_e(arm.text(r.date.armare(k).configuratie())) for k in SECTIUNI]
        h.append(f"<tr><td class='t'>D{d.index} · {_e(d.eticheta)}</td><td class='t'>{arm_t[0]}</td>"
                 f"<td class='t'>{arm_t[1]}</td><td class='t'>{arm_t[2]}</td><td>{rap[0]}</td><td>{rap[1]}</td>"
                 f"<td>{rap[2]}</td><td>{'∞' if not math.isfinite(rv) else f'{rv:.2f}'}</td><td class='t'>{_ok(r.ok)}</td></tr>")
    h.append("</table>")
    for i, r, err in rezultate:
        d = g.deschideri[i]
        h.append('<div class="deschidere">')
        h.append(f"<h2>{_e(titlu)} – deschiderea {d.index} · {_e(d.eticheta)}</h2>")
        svg = (schite or {}).get((g.id, i))
        if r is None:
            h.append("".join(f'<div class="eroare">{_e(e)}</div>' for e in err))
            if svg:
                h.append(_schita(svg))
        else:
            h.append(raport_deschidere(r, "", svg, compact=compact))
        h.append("</div>")
    h.append("</section>")
    return "".join(h)


def document(corp: str, titlu: str, subtitlu: str = "") -> str:
    data = _dt.datetime.now().strftime("%d.%m.%Y %H:%M")
    return ("<!DOCTYPE html><html lang='ro'><head><meta charset='utf-8'>"
            f"<title>{_e(titlu)}</title><style>{CSS}</style></head><body>"
            f"<h1>{_e(titlu)}</h1><p class='sub'>{_e(subtitlu)}{' · ' if subtitlu else ''}generat {data} · "
            "algoritm: Algoritm_grinzi_simple.md (pașii 1–14)</p>" + corp + "</body></html>")


def raport_proiect(proiect: Proiect, grinzi: list[GrindaProiect] | None = None, schite: dict | None = None,
                   titlu: str = "Raport de calcul – grinzi din beton armat", *, compact: bool = False) -> str:
    grinzi = proiect.grinzi if grinzi is None else grinzi
    sub = []
    if proiect.model_etabs:
        sub.append(f"model {proiect.model_etabs}")
    if proiect.combinatie_seismica:
        sub.append(f"ENVE: {proiect.combinatie_seismica}, GS: {proiect.combinatie_gravitationala}")
    corp = "".join(raport_grinda(g, schite, prima=(k == 0), compact=compact) for k, g in enumerate(grinzi))
    if not grinzi:
        corp = "<p>Proiectul nu are grinzi.</p>"
    return document(corp, titlu, " · ".join(sub))
