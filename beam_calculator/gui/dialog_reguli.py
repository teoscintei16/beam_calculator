"""Editorul regulilor de armare (motorul de propunere).

Taburile cu parametri se construiesc din metadatele câmpurilor `Reguli` (etichetă, grup, ajutor, limite),
deci un parametru nou din `reguli.py` apare aici fără cod în plus. Profilele și ordinea criteriilor au
taburi proprii, cu tabele editabile.
"""

from __future__ import annotations

from copy import deepcopy

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..propunere.criterii import CRITERII
from ..propunere.reguli import Criteriu, Profil, Reguli, campuri_editabile
from .widgeturi import LOCALE

COLOANE_PROFIL = (("nume", "Nume"), ("max_randuri", "Rânduri max"), ("max_diametru", "Φ max"),
                  ("max_bare_rand1", "Bare rând 1"), ("max_bare_rand2", "Bare rând 2"),
                  ("max_bare_rand3", "Bare rând 3"), ("permite_mix", "Rând mixt"), ("rezerva", "Rezervă"),
                  ("descriere", "Descriere"))


def _numere(text: str) -> list[float]:
    out = []
    for p in text.replace(";", ",").split(","):
        p = p.strip().replace("Ø", "").replace("Φ", "")
        if p:
            out.append(float(p))
    return out


class _Editor:
    """Un câmp simplu din `Reguli` și widgetul lui."""

    def __init__(self, f, valoare):
        self.f, m = f, f.metadata
        self.tip = m.get("tip")
        if self.tip in ("lista_numere", "lista_ordonata"):
            self.w = QLineEdit(", ".join(f"{x:g}" for x in valoare))
            self.w.setPlaceholderText("ex. 100, 150, 200" if self.tip == "lista_ordonata" else "ex. 14, 16, 18, 20")
        elif self.tip == "tabel_latime":
            self.w = QLineEdit(", ".join(f"{b:g}:{n}" for b, n in valoare))
            self.w.setPlaceholderText("b max [mm] : bare, ex. 250:3, 350:4, 500:5, 100000:6")
        elif "variante" in m:
            self.w = QComboBox()
            self.w.addItems(m["variante"])
            self.w.setCurrentText(str(valoare))
        elif isinstance(valoare, str):
            self.w = QLineEdit(valoare)
        elif isinstance(valoare, bool):
            self.w = QCheckBox()
            self.w.setChecked(valoare)
        elif isinstance(valoare, int):
            self.w = QSpinBox()
            self.w.setRange(int(m.get("min", 0)), int(m.get("max", 10 ** 6)))
            self.w.setValue(valoare)
        else:
            self.w = QDoubleSpinBox()
            self.w.setLocale(LOCALE)
            pas = float(m.get("pas", 1))
            self.w.setDecimals(len(str(pas).rstrip("0").partition(".")[2]) if pas < 1 else 1)
            self.w.setSingleStep(pas)
            self.w.setRange(float(m.get("min", 0)), float(m.get("max", 10 ** 6)))
            self.w.setValue(float(valoare))
        if m.get("ajutor"):
            self.w.setToolTip(m["ajutor"])

    def seteaza(self, v) -> None:
        if self.tip in ("lista_numere", "lista_ordonata"):
            self.w.setText(", ".join(f"{x:g}" for x in v))
        elif self.tip == "tabel_latime":
            self.w.setText(", ".join(f"{b:g}:{n}" for b, n in v))
        elif isinstance(self.w, QComboBox):
            self.w.setCurrentText(str(v))
        elif isinstance(self.w, QCheckBox):
            self.w.setChecked(bool(v))
        elif isinstance(self.w, QLineEdit):
            self.w.setText(str(v))
        else:
            self.w.setValue(int(v) if isinstance(self.w, QSpinBox) else float(v))

    def valoare(self):
        if self.tip in ("lista_numere", "lista_ordonata"):
            v = _numere(self.w.text())
            if not v:
                raise ValueError(f"{self.f.metadata['eticheta']}: lista e goală")
            return sorted(set(v)) if self.tip == "lista_numere" else v
        if self.tip == "tabel_latime":
            out = []
            for p in self.w.text().split(","):
                if p.strip():
                    b, n = p.split(":")
                    out.append([float(b), int(n)])
            return sorted(out)
        if isinstance(self.w, QComboBox):
            return self.w.currentText()
        if isinstance(self.w, QCheckBox):
            return self.w.isChecked()
        if isinstance(self.w, QLineEdit):
            return self.w.text().strip()
        return self.w.value()


class DialogReguli(QDialog):
    def __init__(self, reguli: Reguli, implicite: Reguli | None = None, parent=None):
        """`implicite` – regulile salvate ca implicite (butonul „Implicite”); None = cele din documente."""
        super().__init__(parent)
        self.setWindowTitle("Reguli de armare – motorul de propunere")
        self.setMinimumSize(960, 660)
        self.implicite = implicite
        self.salveaza_implicite = False
        self.editori: dict[str, _Editor] = {}

        # secțiunile: o listă în stânga, paginile în dreapta (sunt prea multe pentru taburi)
        self.sectiuni = QListWidget()
        self.sectiuni.setFixedWidth(200)
        self.pagini = QStackedWidget()
        self.sectiuni.currentRowChanged.connect(self.pagini.setCurrentIndex)

        pagina_criterii = QWidget()
        lc = QVBoxLayout(pagina_criterii)
        grupuri: dict[str, QVBoxLayout] = {"Criterii": lc}
        for f in campuri_editabile():
            g = f.metadata["grup"]
            if g not in grupuri:
                pagina = QWidget()
                grupuri[g] = QVBoxLayout(pagina)
                scroll = QScrollArea()
                scroll.setWidget(pagina)
                scroll.setWidgetResizable(True)
                self._adauga_pagina(g, scroll)
            ed = _Editor(f, getattr(reguli, f.name))
            self.editori[f.name] = ed
            grupuri[g].addWidget(_rand_camp(f.metadata, ed.w))
        for g, l in grupuri.items():
            if g != "Criterii":
                l.addStretch(1)

        self._adauga_pagina("Profile", self._pagina_profile())
        self.tab_simpla = _TabelCriterii()
        self.tab_continua = _TabelCriterii()
        pag = QWidget()
        lp = QHBoxLayout(pag)
        lp.setContentsMargins(0, 0, 0, 0)
        for titlu, t in (("Grinzi cu o deschidere", self.tab_simpla), ("Grinzi continue", self.tab_continua)):
            col = QVBoxLayout()
            lbl = QLabel(titlu)
            lbl.setProperty("rol", "titlu")
            col.addWidget(lbl)
            col.addWidget(t, 1)
            lp.addLayout(col)
        info = QLabel("Criteriile se aplică în ordine, de sus în jos: primul care deosebește două soluții decide. "
                      "Debifează un criteriu ca să-l ignori. La „Diametrul maxim”: prag = diferența de bare admisă, "
                      "trepte = diferența minimă de diametru (vezi exemplele din reguli: 2Φ18 bate 3Φ16, 3Φ14 bate 2Φ18).")
        info.setWordWrap(True)
        info.setProperty("rol", "estompat")
        lc.insertWidget(0, info)
        lc.addWidget(pag, 1)
        self._adauga_pagina("Ordinea criteriilor", pagina_criterii)
        self.sectiuni.setCurrentRow(0)

        b_implicit = QPushButton("Implicite")
        b_implicit.setToolTip("Regulile implicite (cele salvate ca implicite sau, dacă nu există, cele din documente).")
        b_documente = QPushButton("Din documente")
        b_documente.setToolTip("Valorile din documentele de reguli (docs/reguli_armare).")
        b_incarca = QPushButton("Încarcă…")
        b_salveaza = QPushButton("Salvează…")
        self.cb_implicite = QCheckBox("Folosește și ca implicite pentru proiectele noi")
        b_implicit.clicked.connect(lambda: self.seteaza(deepcopy(self.implicite) if self.implicite else Reguli()))
        b_documente.clicked.connect(lambda: self.seteaza(Reguli()))
        b_incarca.clicked.connect(self._incarca)
        b_salveaza.clicked.connect(self._salveaza)
        butoane = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        butoane.accepted.connect(self._ok)
        butoane.rejected.connect(self.reject)
        jos = QHBoxLayout()
        for b in (b_implicit, b_documente, b_incarca, b_salveaza):
            jos.addWidget(b)
        jos.addWidget(self.cb_implicite)
        jos.addStretch(1)
        jos.addWidget(butoane)

        centru = QHBoxLayout()
        centru.addWidget(self.sectiuni)
        centru.addWidget(self.pagini, 1)
        l = QVBoxLayout(self)
        l.addLayout(centru, 1)
        l.addLayout(jos)
        self.seteaza(reguli)

    def _adauga_pagina(self, titlu: str, w: QWidget) -> None:
        self.sectiuni.addItem(titlu)
        self.pagini.addWidget(w)

    # ------------------------------------------------------------ profile

    def _pagina_profile(self) -> QWidget:
        self.profile = QTableWidget(0, len(COLOANE_PROFIL))
        self.profile.setHorizontalHeaderLabels([t for _, t in COLOANE_PROFIL])
        self.profile.verticalHeader().setVisible(False)
        self.profile.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        hh = self.profile.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        hh.setStretchLastSection(True)
        info = QLabel("Motorul compară soluțiile profilelor obișnuite (sau se oprește la primul cu soluții, vezi "
                      "Căutare); profilele „Rezervă” se încearcă doar dacă celelalte nu dau nimic. "
                      "„Bare rând 1”: auto = după lățime (tabul Rânduri), un număr, sau gol = doar geometria. "
                      "„Bare rând 2/3” = 0 interzice rândul.")
        info.setWordWrap(True)
        info.setProperty("rol", "estompat")
        bara = QHBoxLayout()
        for text, f in (("Adaugă", self._adauga_profil), ("Șterge", self._sterge_profil),
                        ("Sus", lambda: _muta(self.profile, -1)), ("Jos", lambda: _muta(self.profile, 1))):
            b = QPushButton(text)
            b.clicked.connect(f)
            bara.addWidget(b)
        bara.addStretch(1)
        w = QWidget()
        l = QVBoxLayout(w)
        l.addWidget(info)
        l.addWidget(self.profile, 1)
        l.addLayout(bara)
        return w

    def _rand_profil(self, p: Profil, rand: int | None = None) -> None:
        t = self.profile
        r = t.rowCount() if rand is None else rand
        t.insertRow(r)
        for j, (cheie, _) in enumerate(COLOANE_PROFIL):
            v = getattr(p, cheie)
            if cheie in ("permite_mix", "rezerva"):
                it = QTableWidgetItem()
                it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                it.setCheckState(Qt.CheckState.Checked if v else Qt.CheckState.Unchecked)
            else:
                it = QTableWidgetItem(f"{v:g}" if isinstance(v, float) else str(v))
            t.setItem(r, j, it)

    def _adauga_profil(self) -> None:
        n = self.profile.rowCount()
        self._rand_profil(Profil(f"{n} – nou", 2, 25.0, "auto", 2, 0, True, ""))

    def _sterge_profil(self) -> None:
        r = self.profile.currentRow()
        if r >= 0 and self.profile.rowCount() > 1:
            self.profile.removeRow(r)

    def _profile(self) -> list[Profil]:
        out = []
        t = self.profile
        for r in range(t.rowCount()):
            v = {}
            for j, (cheie, _) in enumerate(COLOANE_PROFIL):
                it = t.item(r, j)
                if cheie in ("permite_mix", "rezerva"):
                    v[cheie] = it.checkState() == Qt.CheckState.Checked
                    continue
                text = it.text().strip() if it else ""
                try:
                    if cheie in ("max_randuri", "max_bare_rand2", "max_bare_rand3"):
                        v[cheie] = int(float(text or 0))
                    elif cheie == "max_diametru":
                        v[cheie] = float(text)
                    elif cheie == "max_bare_rand1":
                        if text.lower() not in ("", "auto"):
                            int(float(text))
                        v[cheie] = text
                    else:
                        v[cheie] = text
                except ValueError:
                    raise ValueError(f"Profilul {r + 1}, coloana „{dict(COLOANE_PROFIL)[cheie]}”: „{text}” nu e valid")
            if not 1 <= v["max_randuri"] <= 3:
                raise ValueError(f"Profilul {r + 1}: rânduri max trebuie să fie 1, 2 sau 3")
            out.append(Profil(**v))
        if not out:
            raise ValueError("Trebuie cel puțin un profil")
        return out

    # ------------------------------------------------------------ date

    def seteaza(self, r: Reguli) -> None:
        for nume, ed in self.editori.items():
            ed.seteaza(getattr(r, nume))
        self.profile.setRowCount(0)
        for p in r.profile:
            self._rand_profil(p)
        self.tab_simpla.seteaza(r.criterii_simpla)
        self.tab_continua.seteaza(r.criterii_continua)

    def reguli(self) -> Reguli:
        """Ridică ValueError cu un mesaj pentru utilizator dacă o valoare nu e validă."""
        r = Reguli()
        for nume, ed in self.editori.items():
            setattr(r, nume, ed.valoare())
        r.profile = self._profile()
        r.criterii_simpla = self.tab_simpla.criterii()
        r.criterii_continua = self.tab_continua.criterii()
        r.valideaza_pasi_etrieri()
        return r

    def _ok(self) -> None:
        try:
            self.rezultat = self.reguli()
        except ValueError as e:
            QMessageBox.warning(self, "Reguli", str(e))
            return
        self.salveaza_implicite = self.cb_implicite.isChecked()
        self.accept()

    def _incarca(self) -> None:
        cale, _ = QFileDialog.getOpenFileName(self, "Încarcă regulile", "", "Reguli (*.json);;Toate (*)")
        if not cale:
            return
        try:
            self.seteaza(Reguli.incarca(cale))
        except (OSError, ValueError, TypeError, KeyError) as e:
            QMessageBox.warning(self, "Reguli", f"Fișierul nu a putut fi citit:\n\n{e}")

    def _salveaza(self) -> None:
        try:
            r = self.reguli()
        except ValueError as e:
            QMessageBox.warning(self, "Reguli", str(e))
            return
        cale, _ = QFileDialog.getSaveFileName(self, "Salvează regulile", "reguli_armare.json", "Reguli (*.json)")
        if cale:
            r.salveaza(cale)


def _rand_camp(meta: dict, editor: QWidget) -> QWidget:
    """Un parametru: eticheta și editorul pe un rând, explicația dedesubt, pe toată lățimea."""
    w = QFrame()
    w.setProperty("rol", "card")
    g = QGridLayout(w)
    g.setContentsMargins(10, 8, 10, 8)
    et = QLabel(meta["eticheta"])
    f = et.font()
    f.setBold(True)
    et.setFont(f)
    g.addWidget(et, 0, 0)
    if isinstance(editor, QLineEdit):
        editor.setMinimumWidth(320)
    g.addWidget(editor, 0, 1, Qt.AlignmentFlag.AlignRight)
    g.setColumnStretch(0, 1)
    if meta.get("ajutor"):
        info = QLabel(meta["ajutor"])
        info.setWordWrap(True)
        info.setProperty("rol", "estompat")
        g.addWidget(info, 1, 0, 1, 2)
    return w


class _TabelCriterii(QWidget):
    """Lista ordonată a criteriilor: activ, nume, prag, trepte; butoane Sus / Jos."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.t = QTableWidget(0, 3)
        self.t.setHorizontalHeaderLabels(["Criteriu", "Prag", "Trepte"])
        self.t.verticalHeader().setVisible(False)
        self.t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        hh = self.t.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for j in (1, 2):
            hh.setSectionResizeMode(j, QHeaderView.ResizeMode.Fixed)
            self.t.setColumnWidth(j, 56)
        bara = QHBoxLayout()
        for text, d in (("Sus", -1), ("Jos", 1)):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, d=d: _muta(self.t, d))
            bara.addWidget(b)
        self.b_adauga = QComboBox()
        self.b_adauga.addItem("Adaugă un criteriu…", None)
        for k, (et, _) in CRITERII.items():
            self.b_adauga.addItem(et, k)
        self.b_adauga.activated.connect(self._adauga)
        bara.addWidget(self.b_adauga)
        bara.addStretch(1)
        l = QVBoxLayout(self)
        l.setContentsMargins(0, 0, 0, 0)
        l.addWidget(self.t, 1)
        l.addLayout(bara)

    def _rand(self, c: Criteriu) -> None:
        r = self.t.rowCount()
        self.t.insertRow(r)
        et, ajutor = CRITERII.get(c.cheie, (c.cheie, ""))
        it = QTableWidgetItem(et)
        it.setData(Qt.ItemDataRole.UserRole, c.cheie)
        it.setToolTip(ajutor)
        it.setFlags((it.flags() | Qt.ItemFlag.ItemIsUserCheckable) & ~Qt.ItemFlag.ItemIsEditable)
        it.setCheckState(Qt.CheckState.Checked if c.activ else Qt.CheckState.Unchecked)
        self.t.setItem(r, 0, it)
        for j, v in ((1, c.prag), (2, c.trepte)):
            x = QTableWidgetItem("" if v is None else f"{v:g}")
            if c.cheie != "diametru_max":
                x.setFlags(x.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.t.setItem(r, j, x)

    def _adauga(self, i: int) -> None:
        k = self.b_adauga.itemData(i)
        self.b_adauga.setCurrentIndex(0)
        if k and k not in [c.cheie for c in self.criterii()]:
            self._rand(Criteriu(k))

    def seteaza(self, criterii: list[Criteriu]) -> None:
        self.t.setRowCount(0)
        for c in criterii:
            self._rand(c)

    def criterii(self) -> list[Criteriu]:
        out = []
        for r in range(self.t.rowCount()):
            it = self.t.item(r, 0)

            def num(j, tip):
                x = self.t.item(r, j)
                s = x.text().strip() if x else ""
                return tip(float(s)) if s else None

            try:
                prag, trepte = num(1, float), num(2, int)
            except ValueError:
                raise ValueError(f"Criteriul „{it.text()}”: pragul și treptele trebuie să fie numere")
            out.append(Criteriu(it.data(Qt.ItemDataRole.UserRole), it.checkState() == Qt.CheckState.Checked,
                                prag, trepte))
        return out


def _muta(t: QTableWidget, d: int) -> None:
    r = t.currentRow()
    n = r + d
    if r < 0 or not 0 <= n < t.rowCount():
        return
    for j in range(t.columnCount()):
        a, b = t.takeItem(r, j), t.takeItem(n, j)
        t.setItem(r, j, b)
        t.setItem(n, j, a)
    t.setCurrentCell(n, t.currentColumn())
