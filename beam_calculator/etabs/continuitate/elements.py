"""Elemente de arie (mesh) si pereti din tabelele ETABS, vectorizat (fara apeluri COM pe obiect)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .models import WallInfo
from .util import sname


def build_area_elements(table, cache: dict) -> pd.DataFrame:
    """O linie pe element de arie: Story, ObjName, ObjLabel, ObjType, J1..J4 (nume noduri), X1..4, Y1..4, Z1..4 (NaN la triunghiuri)."""
    if "area_elems" in cache:
        return cache["area_elems"]
    j = table("Objects and Elements - Joints")
    a = table("Objects and Elements - Areas")
    if j.empty or a.empty:
        cache["area_elems"] = pd.DataFrame()
        return cache["area_elems"]
    jj = j.drop_duplicates("ElmName")
    jd = jj.set_index(jj["ElmName"].astype(str))[["GlobalX", "GlobalY", "GlobalZ"]]
    out = a[["Story", "ElmName", "ObjName", "ObjLabel", "ObjType"]].copy()
    out["ObjName"] = [sname(x) for x in out["ObjName"]]
    out["Story"] = out["Story"].astype(str)
    for k in range(1, 5):
        names = a[f"ElmJt{k}"].astype(str).replace({"": np.nan, "nan": np.nan})
        out[f"J{k}"] = names
        for ax, src in zip("XYZ", ("GlobalX", "GlobalY", "GlobalZ")):
            out[f"{ax}{k}"] = names.map(jd[src]).to_numpy(dtype=float)
    cache["area_elems"] = out
    return out


def build_walls(table, cache: dict) -> dict[str, WallInfo]:
    """Peretii (arii cu proprietate de tip Wall): grosime, directie in plan, poligon dreptunghic in plan si nodurile-obiect.

    Varfurile se iau din tabelele de obiecte ("Wall Object Connectivity" + "Point Object Connectivity", ~0.3 s);
    daca lipsesc, din reteaua de elemente finite ("Objects and Elements", ~9 s pe un model mare)."""
    if "walls" in cache:
        return cache["walls"]
    sp, sec = table("Area Assignments - Section Properties"), table("Area Section Property Definitions - Summary")
    walls: dict[str, WallInfo] = {}
    cache["walls"] = walls
    if sp.empty:
        return walls
    thick = {str(r["Name"]): float(r["TotalThick"]) for _, r in sec.iterrows()} if not sec.empty else {}
    w = sp[sp["PropType"].astype(str) == "Wall"]
    meta = {sname(r["UniqueName"]): r for _, r in w.iterrows()}
    puncte = _varfuri_obiecte(table, meta) or _varfuri_retea(table, cache, meta)
    for name, (x, y, z, names) in puncte.items():
        ok = ~np.isnan(x)
        x, y, z = x[ok], y[ok], z[ok]
        if len(x) < 3:
            continue
        c = np.array([x.mean(), y.mean()])
        pts = np.stack([x, y], axis=1) - c
        if np.abs(pts).max() < 1e-9:
            continue                                         # shell orizontal / degenerat
        u, s, vt = np.linalg.svd(pts, full_matrices=False)
        d = vt[0]
        if s[0] < 1e-9:
            continue
        t = pts @ d
        tmin, tmax = float(t.min()), float(t.max())
        zmin, zmax = float(z.min()), float(z.max())
        p0 = c + d * tmin
        p1 = c + d * tmax
        poly = [(float(p0[0]), float(p0[1]), zmin), (float(p1[0]), float(p1[1]), zmin),
                (float(p1[0]), float(p1[1]), zmax), (float(p0[0]), float(p0[1]), zmax)]
        r = meta[name]
        walls[name] = WallInfo(name, thick.get(str(r["SectProp"]), 0.0), (float(d[0]), float(d[1])), poly, names, zmin, zmax,
                               str(r["Label"]), str(r["Story"]))
    return walls


def _varfuri_obiecte(table, meta) -> dict:
    """{perete: (x, y, z, nume_puncte)} din tabelele de obiecte; {} daca tabelele lipsesc."""
    wc, pc = table("Wall Object Connectivity"), table("Point Object Connectivity")
    if wc.empty or pc.empty or "UniqueName" not in wc.columns:
        return {}
    xyz = {sname(r["UniqueName"]): (float(r["X"]), float(r["Y"]), float(r["Z"])) for _, r in pc.iterrows()}
    cols = [c for c in wc.columns if str(c).startswith("UniquePt")]
    out = {}
    for _, r in wc.iterrows():
        name = sname(r["UniqueName"])
        if name not in meta:
            continue
        names = [sname(r[c]) for c in cols if str(r[c]) not in ("", "nan")]
        names = [n for n in names if n in xyz]
        if not names:
            continue
        a = np.array([xyz[n] for n in names], dtype=float)
        out[name] = (a[:, 0], a[:, 1], a[:, 2], sorted(set(names)))
    return out


def _varfuri_retea(table, cache, meta) -> dict:
    """{perete: (x, y, z, nume_noduri)} din reteaua de elemente finite (varianta lenta)."""
    e = build_area_elements(table, cache)
    if e.empty:
        return {}
    ew = e[e["ObjName"].isin(meta)]
    xs = np.stack([ew[f"X{k}"].to_numpy() for k in range(1, 5)], axis=1)
    ys = np.stack([ew[f"Y{k}"].to_numpy() for k in range(1, 5)], axis=1)
    zs = np.stack([ew[f"Z{k}"].to_numpy() for k in range(1, 5)], axis=1)
    js = ew[["J1", "J2", "J3", "J4"]].to_numpy(dtype=object)
    out = {}
    for name, rows in ew.groupby("ObjName", sort=False).indices.items():
        names = sorted({str(j) for j in js[rows].ravel() if isinstance(j, str) and j != "nan" and not j.startswith("~")})
        out[name] = (xs[rows].ravel(), ys[rows].ravel(), zs[rows].ravel(), names)
    return out
