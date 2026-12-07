"""Citire offline din exportul XML «Show Tables» al ETABS."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET

from .conexiune import EtabsError

FORTE = "Element Forces - Beams"
CONECTIVITATE = {
    "Beam Object Connectivity": "Beam",
    "Column Object Connectivity": "Column",
    "Brace Object Connectivity": "Brace",
}
TABELE = {
    "Program Control", "Story Definitions", "Point Object Connectivity", "Wall Object Connectivity",
    "Frame Assignments - Summary", "Frame Assignments - End Length Offsets", "Frame Assignments - Insertion Point",
    "Frame Assignments - Releases and Partial Fixity", "Frame Assignments - Local Axes",
    "Frame Section Property Definitions - Concrete Rectangular", "Area Assignments - Section Properties",
    "Area Section Property Definitions - Summary", "Joint Assignments - Restraints", "Load Combination Definitions",
    *CONECTIVITATE,
}
UNITATI = {
    "N, mm": (0.001, 0.001), "kN, mm": (1.0, 0.001),
    "N, m": (0.001, 1.0), "kN, m": (1.0, 1.0),
}


def _nume(tag):
    return tag.replace("_x0020_", " ").rsplit("}", 1)[-1]


def _rand(element):
    return {_nume(e.tag): e.text or "" for e in element}


class ModelXml:
    def __init__(self, cale, niveluri: set[str], combinatii: set[str]):
        self.cale = Path(cale)
        self.tabele = defaultdict(list)
        self.forte = defaultdict(list)
        self.niveluri = niveluri
        try:
            with self.cale.open("rb") as flux:
                it = ET.iterparse(flux, events=("start", "end"))
                _, radacina = next(it)
                if _nume(radacina.tag) != "NewDataSet":
                    raise EtabsError("XML-ul nu este un export ETABS cu rădăcina NewDataSet.")
                adancime = 1
                for eveniment, el in it:
                    if eveniment == "start":
                        adancime += 1
                        continue
                    if adancime == 2:
                        self._citeste_rand(el, niveluri, combinatii)
                        radacina.remove(el)
                    adancime -= 1
        except ET.ParseError as exc:
            raise EtabsError(f"Export XML ETABS incomplet sau invalid: {exc}") from exc
        program = self.tabele["Program Control"]
        unitati = program[0].get("CurrUnits", "") if program else ""
        pereche = ", ".join(s.strip() for s in unitati.split(",")[:2])
        if pereche not in UNITATI:
            raise EtabsError(f"Unități XML necunoscute: {unitati!r}. Exportă Program Control în N sau kN, mm sau m.")
        self.f, self.l = UNITATI[pereche]
        self.cazuri = {r["Name"]: r["Type"] for r in self.tabele["Load Combination Definitions"] if r.get("Type")}
        self.sectiuni = {r["Name"]: r for r in self.tabele["Frame Section Property Definitions - Concrete Rectangular"]}
        self.offseturi = {r["UniqueName"]: r for r in self.tabele["Frame Assignments - End Length Offsets"]}
        self.puncte = {r["UniqueName"]: tuple(float(r[k]) * self.l for k in "XYZ")
                       for r in self.tabele["Point Object Connectivity"]}
        self.atribuiri = {r["UniqueName"]: r for r in self.tabele["Frame Assignments - Summary"]}
        self.obiecte = {r["Unique Name"]: (tip, r) for tabel, tip in CONECTIVITATE.items() for r in self.tabele[tabel]}

    def _citeste_rand(self, el, niveluri, combinatii):
        tabel = _nume(el.tag)
        if tabel in TABELE:
            self.tabele[tabel].append(_rand(el))
        elif tabel == FORTE and combinatii:
            caz = el.findtext("Output_x0020_Case")
            nivel = el.findtext("Story")
            if caz in combinatii and (not niveluri or nivel in niveluri):
                r = _rand(el)
                self.forte[r["Unique Name"], caz].append(r)

    def GetModelFilename(self):
        return str(self.cale)

    def etaje(self):
        return list(dict.fromkeys(r["Name"] for r in self.tabele["Story Definitions"]))

    def etichete_grinzi(self, etaj):
        return [(r["BeamBay"], n) for n, (tip, r) in self.obiecte.items() if tip == "Beam" and r["Story"] == etaj]

    def geometrie(self, nume):
        tip, r = self.obiecte[nume]
        try:
            s = self.atribuiri[nume]["Analysis Section"]
            return tip, r, s, self.puncte[r["UniquePtI"]], self.puncte[r["UniquePtJ"]]
        except KeyError as exc:
            raise EtabsError(f"Obiectul {nume} nu are secțiunea sau punctele necesare în XML ({exc}).") from exc

    def eforturi_frame(self, nume, combinatie):
        from .citire import RandEfort

        randuri = self.forte[nume, combinatie]
        if not randuri:
            raise EtabsError(f"XML: lipsesc rezultatele {combinatie} pentru obiectul {nume}.")
        return [
            RandEfort(float(r["Station"]) * self.l, combinatie, r.get("Step Type", ""), float(r["V2"]) * self.f,
                      float(r["M3"]) * self.f * self.l, r.get("Element", ""),
                      float(r.get("Elem Station") or 0) * self.l, nume)
            for r in randuri
        ]

    def model_geometric(self, toleranta):
        import pandas as pd

        from .continuitate.classify import classify
        from .continuitate.elements import build_walls
        from .continuitate.models import BEAM, BRACE, COLUMN, Frame, ModelData, SectionInfo

        if not self.obiecte or not self.atribuiri or not self.puncte:
            raise EtabsError("XML: lipsesc tabelele de conectivitate ale grinzilor, punctelor sau secțiunilor.")
        md = ModelData()
        rel = {r["UniqueName"]: r for r in self.tabele["Frame Assignments - Releases and Partial Fixity"]}
        card = {r["UniqueName"]: r["Cardinal Point"] for r in self.tabele["Frame Assignments - Insertion Point"]}
        unghi = {r["UniqueName"]: float(r.get("Angle") or r.get("Local Axis Angle") or 0)
                 for r in self.tabele["Frame Assignments - Local Axes"]}
        for n in self.obiecte:
            tip, r, sect, i, j = self.geometrie(n)
            if tip == "Beam" and self.niveluri and r["Story"] not in self.niveluri:
                continue
            reazem = rel.get(n, {})
            md.frames[n] = Frame(
                n, self.atribuiri[n]["Label"], r["Story"], sect, r["UniquePtI"], r["UniquePtJ"], i, j,
                angle=unghi.get(n, 0.0), orientation={"Beam": BEAM, "Column": COLUMN, "Brace": BRACE}[tip],
                release_i=any(reazem.get(k) == "Yes" for k in ("M2I", "M3I", "M2 I", "M3 I")),
                release_j=any(reazem.get(k) == "Yes" for k in ("M2J", "M3J", "M2 J", "M3 J")),
                cardinal=int(card.get(n, "8").split()[0]),
            )
        for nume, r in self.sectiuni.items():
            md.sections[nume] = SectionInfo(nume, "rect", float(r["Depth"]) * self.l, float(r["Width"]) * self.l)
        md.restrained.update(r["UniqueName"] for r in self.tabele["Joint Assignments - Restraints"]
                             if any(r.get(k) == "Yes" for k in ("UX", "UY", "UZ", "RX", "RY", "RZ")))

        tabele_pereti = {
            "Point Object Connectivity": pd.DataFrame([{"UniqueName": n, "X": p[0], "Y": p[1], "Z": p[2]}
                                                       for n, p in self.puncte.items()]),
            "Wall Object Connectivity": pd.DataFrame(self.tabele["Wall Object Connectivity"]),
            "Area Assignments - Section Properties": pd.DataFrame(self.tabele["Area Assignments - Section Properties"])
                .rename(columns={"Property Type": "PropType", "Section Property": "SectProp"}),
            "Area Section Property Definitions - Summary": pd.DataFrame([
                {"Name": r["Name"], "TotalThick": float(r["Total Thickness"]) * self.l}
                for r in self.tabele["Area Section Property Definitions - Summary"] if r.get("Total Thickness")
            ]),
        }
        md.walls = build_walls(lambda tabel: tabele_pereti.get(tabel, pd.DataFrame()), {})
        for n, w in md.walls.items():
            for p in w.point_names:
                md.node_areas.setdefault(p, []).append(n)
        for n, f in md.frames.items():
            for p in (f.p1, f.p2):
                md.node_frames.setdefault(p, []).append(n)
        classify(md, toleranta)
        return md
