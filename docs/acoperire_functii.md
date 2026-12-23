# Acoperirea pe funcții

Generat de `python -X utf8 tests/acoperire_functii.py` (toate testele, inclusiv cele pe instantaneele ETABS locale; fără testele live, care cer `--etabs-live`). Funcție publică = funcție de modul sau metodă a unei clase de modul, fără „_” la început. „Atinsă” = apelată măcar o dată de un test; nu spune că rezultatul ei e verificat.

Testele au ieșit cu codul 0. Funcții publice atinse: **985 / 1054** (93 %).

Rulare fără instantaneele ETABS locale: 5 funcții sunt socotite atinse după registrul anterior (`beam_calculator.etabs.continuitate.classify:classify`, `beam_calculator.etabs.continuitate.classify:is_beam`, `beam_calculator.etabs.continuitate.classify:slope`, `beam_calculator.gui.panou_deschidere:PanouDeschidere.sterge_etrier`, `beam_calculator.gui.schita_interactiva:EditorEtrieri.propune`).

| modul | atinse | total | neatinse |
|---|---:|---:|---|
| `beam_calculator.aplicatie.conexiune_etabs` | 4 | 4 | — |
| `beam_calculator.aplicatie.dialoguri` | 5 | 5 | — |
| `beam_calculator.aplicatie.evenimente` | 2 | 2 | — |
| `beam_calculator.aplicatie.fisiere` | 3 | 3 | — |
| `beam_calculator.aplicatie.lucrari` | 9 | 9 | — |
| `beam_calculator.aplicatie.module` | 3 | 3 | — |
| `beam_calculator.aplicatie.operatii.aplicatie` | 4 | 4 | — |
| `beam_calculator.aplicatie.operatii.avertizari` | 2 | 2 | — |
| `beam_calculator.aplicatie.operatii.chestionar` | 1 | 1 | — |
| `beam_calculator.aplicatie.operatii.comparare` | 4 | 4 | — |
| `beam_calculator.aplicatie.operatii.comune` | 8 | 8 | — |
| `beam_calculator.aplicatie.operatii.etabs` | 8 | 8 | — |
| `beam_calculator.aplicatie.operatii.etaj` | 6 | 6 | — |
| `beam_calculator.aplicatie.operatii.export_desen` | 3 | 3 | — |
| `beam_calculator.aplicatie.operatii.grinda` | 18 | 18 | — |
| `beam_calculator.aplicatie.operatii.grinda_date` | 2 | 2 | — |
| `beam_calculator.aplicatie.operatii.mcp` | 1 | 1 | — |
| `beam_calculator.aplicatie.operatii.proiect` | 3 | 3 | — |
| `beam_calculator.aplicatie.operatii.propunere` | 5 | 5 | — |
| `beam_calculator.aplicatie.operatii.raport` | 6 | 6 | — |
| `beam_calculator.aplicatie.operatii.redistribuiri` | 12 | 12 | — |
| `beam_calculator.aplicatie.operatii.reguli` | 7 | 7 | — |
| `beam_calculator.aplicatie.operatii.setari` | 8 | 8 | — |
| `beam_calculator.aplicatie.registru` | 4 | 4 | — |
| `beam_calculator.aplicatie.sesiune` | 7 | 7 | — |
| `beam_calculator.aplicatie.setari` | 14 | 14 | — |
| `beam_calculator.aplicatie.tipuri` | 2 | 2 | — |
| `beam_calculator.armare` | 21 | 21 | — |
| `beam_calculator.avertizari` | 8 | 8 | — |
| `beam_calculator.calcul` | 20 | 20 | — |
| `beam_calculator.calcul_grinda` | 3 | 3 | — |
| `beam_calculator.chestionar.__main__` | 0 | 1 | `main` |
| `beam_calculator.chestionar.continua` | 15 | 16 | `SolutieGrinda.mrd` |
| `beam_calculator.chestionar.gui` | 11 | 18 | `Curba.paintEvent`, `Worker.run`, `Fereastra.reantreneaza`, `Fereastra.sesiune_noua`, `Fereastra.schimba_mod_config`, `Fereastra.revizuieste`, `Fereastra.exporta` |
| `beam_calculator.chestionar.intrebari` | 7 | 7 | — |
| `beam_calculator.chestionar.jurnal` | 3 | 3 | — |
| `beam_calculator.chestionar.lexicografic` | 3 | 3 | — |
| `beam_calculator.chestionar.model` | 5 | 5 | — |
| `beam_calculator.chestionar.sectiune` | 7 | 7 | — |
| `beam_calculator.chestionar.sesiune` | 10 | 10 | — |
| `beam_calculator.chestionar.simulator` | 2 | 3 | `main` |
| `beam_calculator.chestionar.trasaturi` | 21 | 21 | — |
| `beam_calculator.cli` | 41 | 42 | `html_in_pdf` |
| `beam_calculator.date_intrare` | 11 | 11 | — |
| `beam_calculator.desen.ansamblu` | 1 | 1 | — |
| `beam_calculator.desen.armatura` | 10 | 10 | — |
| `beam_calculator.desen.asezare` | 3 | 3 | — |
| `beam_calculator.desen.curbe` | 5 | 5 | — |
| `beam_calculator.desen.deschidere` | 2 | 2 | — |
| `beam_calculator.desen.diagrame` | 1 | 1 | — |
| `beam_calculator.desen.ecran` | 2 | 2 | — |
| `beam_calculator.desen.elevatie` | 8 | 8 | — |
| `beam_calculator.desen.etichete` | 8 | 8 | — |
| `beam_calculator.desen.geometrie` | 5 | 5 | — |
| `beam_calculator.desen.legaturi` | 4 | 4 | — |
| `beam_calculator.desen.primitive` | 18 | 18 | — |
| `beam_calculator.desen.redistribuiri` | 3 | 3 | — |
| `beam_calculator.desen.sectiune` | 2 | 2 | — |
| `beam_calculator.desen.svg` | 1 | 1 | — |
| `beam_calculator.desktop.__main__` | 1 | 1 | — |
| `beam_calculator.desktop.chenar` | 5 | 5 | — |
| `beam_calculator.desktop.dezvoltare` | 2 | 2 | — |
| `beam_calculator.desktop.fereastra` | 7 | 7 | — |
| `beam_calculator.desktop.instalare` | 7 | 7 | — |
| `beam_calculator.desktop.punte` | 2 | 2 | — |
| `beam_calculator.desktop.tipar` | 2 | 2 | — |
| `beam_calculator.diferente` | 7 | 7 | — |
| `beam_calculator.eforturi_reazem` | 7 | 7 | — |
| `beam_calculator.etabs.__main__` | 0 | 2 | `main`, `afiseaza` |
| `beam_calculator.etabs.amprenta` | 1 | 1 | — |
| `beam_calculator.etabs.citire` | 16 | 16 | — |
| `beam_calculator.etabs.combinatii` | 2 | 2 | — |
| `beam_calculator.etabs.conexiune` | 3 | 3 | — |
| `beam_calculator.etabs.continuitate.api` | 2 | 4 | `list_sections`, `detect` |
| `beam_calculator.etabs.continuitate.classify` | 3 | 3 | — |
| `beam_calculator.etabs.continuitate.connection` | 1 | 3 | `EtabsSession.filename`, `EtabsSession.analyzed` |
| `beam_calculator.etabs.continuitate.continuity` | 10 | 10 | — |
| `beam_calculator.etabs.continuitate.elements` | 1 | 2 | `build_area_elements` |
| `beam_calculator.etabs.continuitate.export` | 1 | 2 | `write_json` |
| `beam_calculator.etabs.continuitate.geometry` | 1 | 1 | — |
| `beam_calculator.etabs.continuitate.models` | 3 | 3 | — |
| `beam_calculator.etabs.continuitate.reader` | 0 | 1 | `read_model` |
| `beam_calculator.etabs.continuitate.reader_fast` | 1 | 1 | — |
| `beam_calculator.etabs.continuitate.refs` | 0 | 1 | `resolve` |
| `beam_calculator.etabs.continuitate.selector` | 2 | 2 | — |
| `beam_calculator.etabs.continuitate.tables` | 1 | 1 | — |
| `beam_calculator.etabs.continuitate.util` | 3 | 3 | — |
| `beam_calculator.etabs.continuitate.walls` | 5 | 5 | — |
| `beam_calculator.etabs.eforturi` | 6 | 6 | — |
| `beam_calculator.etabs.furnizor` | 11 | 11 | — |
| `beam_calculator.etabs.instante` | 4 | 4 | — |
| `beam_calculator.etabs.lanturi` | 29 | 29 | — |
| `beam_calculator.etabs.xml` | 3 | 6 | `ModelXml.GetModelFilename`, `ModelXml.etaje`, `ModelXml.model_geometric` |
| `beam_calculator.formatare` | 1 | 1 | — |
| `beam_calculator.gui.__main__` | 0 | 1 | `main` |
| `beam_calculator.gui.armare_schita` | 13 | 19 | `VedereDesen.resizeEvent`, `VedereDesen.wheelEvent`, `VedereDesen.mousePressEvent`, `VedereDesen.mouseMoveEvent`, `VedereDesen.mouseReleaseEvent`, `VedereDesen.mouseDoubleClickEvent` |
| `beam_calculator.gui.dialog_antet` | 1 | 1 | — |
| `beam_calculator.gui.dialog_import` | 0 | 2 | `DialogAlegeGrinzi.ids`, `DialogAlegeGrinzi.dubluri` |
| `beam_calculator.gui.dialog_propunere` | 2 | 2 | — |
| `beam_calculator.gui.dialog_raport` | 5 | 7 | `DialogRaport.exporta_pdf`, `arata` |
| `beam_calculator.gui.dialog_reguli` | 2 | 2 | — |
| `beam_calculator.gui.dialog_vertical` | 1 | 1 | — |
| `beam_calculator.gui.dialoguri` | 0 | 1 | `DialogIgnorate.sabloane` |
| `beam_calculator.gui.fereastra` | 33 | 41 | `FereastraPrincipala.deschide_chestionar`, `FereastraPrincipala.alege_ignorate`, `FereastraPrincipala.grinda_manuala`, `FereastraPrincipala.sterge_grinda_curenta`, `FereastraPrincipala.calculeaza`, `FereastraPrincipala.editeaza_antet`, `FereastraPrincipala.editeaza_reguli`, `FereastraPrincipala.seteaza_materiale_implicite` |
| `beam_calculator.gui.panou_avertizari` | 4 | 4 | — |
| `beam_calculator.gui.panou_deschidere` | 13 | 13 | — |
| `beam_calculator.gui.panou_lant` | 11 | 14 | `PanouLant.goleste`, `PanouLant.deschidere_selectata`, `PanouLant.cauta` |
| `beam_calculator.gui.rezultate` | 6 | 6 | — |
| `beam_calculator.gui.schita` | 9 | 13 | `SchitaEtaj.wheelEvent`, `SchitaEtaj.mousePressEvent`, `SchitaEtaj.mouseMoveEvent`, `SchitaEtaj.mouseReleaseEvent` |
| `beam_calculator.gui.schita_interactiva` | 36 | 45 | `VedereInteractiva.tinta_la`, `VedereInteractiva.mousePressEvent`, `VedereInteractiva.mouseMoveEvent`, `VedereInteractiva.mouseReleaseEvent`, `VedereInteractiva.contextMenuEvent`, `VedereInteractiva.leaveEvent`, `SchitaInteractiva.deschideri`, `SchitaInteractiva.showEvent`, `SchitaInteractiva.anuleaza_transferurile` |
| `beam_calculator.gui.setari_program` | 8 | 8 | — |
| `beam_calculator.gui.tab_grinda` | 16 | 18 | `TabGrinda.deschidere_modificata`, `TabGrinda.calculeaza_curent` |
| `beam_calculator.gui.tema` | 5 | 5 | — |
| `beam_calculator.gui.vedere_raport` | 3 | 5 | `VedereRaport.showEvent`, `VedereRaport.in_browser` |
| `beam_calculator.gui.widgeturi` | 12 | 13 | `tema_inchisa` |
| `beam_calculator.materiale` | 3 | 4 | `Otel.din_fyk` |
| `beam_calculator.mcp_unelte` | 5 | 5 | — |
| `beam_calculator.pachete` | 2 | 2 | — |
| `beam_calculator.proiect` | 31 | 31 | — |
| `beam_calculator.propunere.candidati` | 4 | 4 | — |
| `beam_calculator.propunere.cautare` | 6 | 6 | — |
| `beam_calculator.propunere.criterii` | 5 | 5 | — |
| `beam_calculator.propunere.etrieri` | 12 | 13 | `EtrieriDeschidere.ca_lista` |
| `beam_calculator.propunere.metrici_stare` | 4 | 4 | — |
| `beam_calculator.propunere.model` | 6 | 6 | — |
| `beam_calculator.propunere.motor` | 8 | 8 | — |
| `beam_calculator.propunere.paralel` | 2 | 2 | — |
| `beam_calculator.propunere.reguli` | 9 | 10 | `Reguli.trepte` |
| `beam_calculator.propunere.zone` | 16 | 17 | `Sectiune.As_min` |
| `beam_calculator.raport.formule` | 4 | 4 | — |
| `beam_calculator.raport.mathml` | 1 | 1 | — |
| `beam_calculator.raport.raport` | 7 | 7 | — |
| `beam_calculator.redistribuire` | 21 | 21 | — |
| `beam_calculator.redistribuire_automata` | 6 | 6 | — |
| `beam_calculator.redistribuire_camp` | 13 | 13 | — |
| `beam_calculator.redistribuire_legaturi` | 5 | 5 | — |
| `beam_calculator.redistribuire_manuala` | 8 | 8 | — |
| `beam_calculator.redistribuire_plan` | 14 | 14 | — |
| `beam_calculator.redistribuire_verticala` | 40 | 40 | — |
| `beam_calculator.schite_redistribuire` | 7 | 7 | — |
| `beam_calculator.server_mcp` | 3 | 3 | — |
| `beam_calculator.studiu_redistribuire` | 1 | 1 | — |
