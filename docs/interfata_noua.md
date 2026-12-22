# Interfața nouă – ghid de utilizare

Pornire: `python -m beam_calculator.desktop [proiect.grinzi]`. Interfața veche se mai poate deschide cu
`--clasic` (descrisă în [interfata.md](interfata.md)). Cum e construit programul: [arhitectura.md](arhitectura.md).

## Fereastra

- **Bara de sus:** ecranele, numele proiectului (un punct = modificări nesalvate), Anulează / Refă, Salvează,
  **Caută** (Ctrl+K) și conexiunea ETABS. Tragi de bară ca să muți fereastra; dublu clic o maximizează.
- **Caută (Ctrl+K):** orice grindă și orice comandă, dintr-un singur loc.
- **Subsolul:** câte grinzi are proiectul și câte sunt verificate.
- Lucrările lungi (import, propunere, export) apar sub bară, cu progres și buton **Oprește**. Oprirea lasă
  proiectul neschimbat.

Stările se recunosc după simbol și contur, nu doar după culoare: verificată, cu atenționări, nu trece,
necalculată.

## Ecrane

### Start

Proiecte recente, **Deschide proiect**, **Proiect nou** și lista instanțelor ETABS pornite. Alegi instanța la care
te conectezi; citirea nu modifică modelul.

### Etaj

Planul etajului, cu starea fiecărei grinzi, lista etajelor și detaliile grinzii alese. De aici imporți grinzile din
ETABS (una sau tot etajul), legi mai multe bare într-o grindă și ceri propunerea de armare pentru etaj; înainte de
aplicare vezi ce se schimbă.

- **Șterge din proiect** (în detaliile grinzii alese) nu întreabă: notificarea are **Anulează**. Pentru o grindă
  care nu apare pe plan (introdusă manual), deschide-o și alege din **Caută** *Șterge din proiect grinda deschisă*.
- **Recitește** ia din nou din ETABS geometria și eforturile grinzilor importate ale etajului (din **Caută**: ale
  întregului proiect). Armarea rămâne; la sfârșit vezi ce rapoarte și stări s-au schimbat.
- **Grindă nouă** (Ctrl+M) adaugă oricând o grindă introdusă manual și o deschide.
- **Mai multe → Bare ignorate** stabilește barele proiectului care nu se calculează (șabloane ca `dummy*` și
  secțiuni din model). Lista devine și cea a proiectelor noi.
- Într-o fereastră îngustă, acțiunile secundare din antet trec în **Mai multe**.

Din **Caută** mai ai: *Calculează toate grinzile*, *Propune și calculează tot proiectul* (vezi ce se schimbă
înainte de aplicare) și *Materialele grinzii deschise devin implicite* (pentru grinzile noi, importate sau introduse manual).

### Raport

- Alegi **grinda** sau **tot proiectul**; la o grindă cu mai multe deschideri poți debifa deschideri.
- Previzualizarea arată raportul cu pașii de calcul și schițele armării.
- **Exportă PDF** (sau **HTML**) salvează ce ai ales, cu progres pe fiecare grindă și buton de oprire. PDF-ul A4
  se scrie din aceeași pagină ca previzualizarea, numai în fereastra programului. Formulele sunt scrise ca MathML:
  fișierul e mic, iar HTML-ul se deschide în Edge, Chrome sau Firefox.
- **Datele lucrării** apar în antet și în cartușul cu semnături; le editezi aici sau în Setări.

### Avertizări

Toate avertizările, pe grinzi. O cauză repetată pe mai multe secțiuni apare o dată, cu numărul de apariții (×4);
săgeata din stânga le arată pe toate. Filtrezi după gravitate (blocante, atenționări, informative) și etaj. Clic pe
o avertizare deschide grinda la deschiderea ei. Cât există blocante sau atenționări, informativele stau restrânse
dedesubt, sub **Informative (n)**.

### Import și export de grinzi

Cu modulul **Import din alt proiect** pornit, din **Caută**: *Importă grinzi din alt proiect* (Ctrl+I) sau
*Exportă grinzi ca proiect nou*.

- **Import:** alegi fișierul și vezi grinzile din el; la cele care există deja în proiect (același lanț sau
  același titlu, pe același etaj) apar diferențele. Bifezi ce iei și alegi ce se întâmplă cu dublurile: se adaugă
  cu nume nou, se sar sau se înlocuiesc. Vezi dinainte ce se adaugă, se înlocuiește și se sare; proiectul se
  schimbă numai la **Importă în proiect** (cu Ctrl+Z anulezi). Cu modulul de previzualizare pornit, înlocuirea
  cere confirmare.
- **Export:** grinzile bifate se salvează într-un proiect nou, cu modelul ETABS, combinațiile, regulile și datele
  pentru raport. Grinzile legate prin transferuri se includ automat.

### Chestionarul și asistentul AI

Cu modulul **Chestionarul de preferințe** pornit, **Caută** are comenzile chestionarului (secțiune sau grinzi
continue). El se deschide în fereastra lui și cere pachetele suplimentare: `python -m pip install -e ".[chestionar]"`.

Cu modulul **Asistent AI (MCP)** pornit, **Setări → Asistent AI (MCP)** arată comanda pentru Claude Code și blocul
pentru Claude Desktop, cu căile de pe calculatorul tău, gata de copiat (vezi [mcp.md](mcp.md)).

### Setări

Secțiunile sunt în stânga, iar căutarea lucrează peste toate. Modificările au efect imediat.

| Secțiunea | Ce conține |
|---|---|
| Module | profilul și comutatoarele funcționalităților |
| Aspect | tema (închisă, deschisă, ca Windows), animațiile, densitatea |
| Desene | culorile și ce apare pe schiță |
| ETABS | geometria păstrată, combinațiile, ductilitatea, barele ignorate, peretele traversat maxim |
| Calcul | calculul automat, procesele folosite la propunere |
| Reguli de armare | parametrii motorului de propunere, profilele de relaxare, ordinea criteriilor |
| Date pentru raport | lucrarea, beneficiarul, proiectantul, semnăturile |
| Asistent AI (MCP) | configurarea clientului; numai cu modulul pornit |

Săgeata rotundă de lângă o valoare arată că e schimbată față de cea implicită și o readuce. Câmpurile de text și
numerice se trimit cu Enter sau când ieși din ele; Esc renunță.

**Regulile de armare** și **datele pentru raport** se salvează în proiect (le poți anula cu Ctrl+Z). Le poți face
implicite pentru proiectele noi. Setările celelalte țin de calculator.

**Regulile de armare** se pot **salva** într-un fișier JSON și **încărca** din el (același fișier ca în interfața
veche și în `cli.md`, comanda `reguli`). **Revino la implicite** aduce regulile tale implicite, iar **Din documente**
valorile din documentele de reguli. Schimbarea regulilor nu recalculează grinzile: atenționările se actualizează la
recalculare, cu butonul **Recalculează toate grinzile**.

**Exportă / Importă** mută setările pe alt calculator (fără lista proiectelor recente). La import, valorile greșite
se sar și sunt enumerate. Se poate importa și un fișier exportat din interfața veche; ce nu are corespondent (de
exemplu regulile de lanț ale unui model) apare în listă. **Resetează** readuce tot la valorile de la instalare, fără să atingă proiectele.

## Module și profiluri

Un modul oprit dispare din program. Profilul **Simplu** păstrează propunerea de armare (și pe tot proiectul),
avertizările, previzualizarea și raportul; **Complet** le pornește pe toate; **Personalizat** apare când le alegi
unul câte unul.

| Modulul | Ce face |
|---|---|
| Propunerea de armare | alege barele și etrierii |
| Propunere pe tot proiectul | armează și verifică toate grinzile (cere propunerea de armare) |
| Redistribuire reazem → câmp, între reazeme, în plan, pe verticală | cele patru redistribuiri |
| Lista de avertizări | ecranul Avertizări |
| Previzualizare înainte de suprascriere | arată ce se schimbă înainte de aplicare |
| Raportul de calcul | ecranul Raport |
| Import din alt proiect | ecranul de import și export de grinzi |
| Chestionarul de preferințe | învață preferințele de armare |
| Asistent AI (MCP) | serverul pentru un asistent AI |

Dacă oprești un modul ale cărui date sunt deja în proiect (de exemplu o redistribuire), programul te anunță: datele
rămân în proiect și în calcule. **Verificările din normativ nu se pot opri.**

## Scurtături

| Taste | Acțiunea | Unde |
|---|---|---|
| Ctrl+K | caută grinzi și comenzi | oriunde |
| Ctrl+1, Ctrl+2, … | ecranele din bara de sus, în ordine | oriunde |
| Alt+← | ecranul anterior | oriunde |
| Ctrl+N / Ctrl+O | proiect nou / deschide | oriunde |
| Ctrl+S / Ctrl+Shift+S | salvează / salvează ca | oriunde |
| Ctrl+Z / Ctrl+Y | anulează / refă (nu și în câmpurile de text) | oriunde |
| Ctrl+M | grindă nouă, introdusă manual | oriunde |
| Shift+F5 | calculează toate grinzile | oriunde |
| Ctrl+P / Ctrl+Shift+P | raportul grinzii deschise / al întregului proiect | modulul Raport |
| Ctrl+Shift+A | avertizările | modulul Lista de avertizări |
| Ctrl+I | importă grinzi din alt proiect | modulul Import din alt proiect |
| Ctrl+T | tema deschisă / închisă | oriunde |
| PgUp / PgDn | etajul următor / anterior | ecranul Etaj |
| `+` / `-` / `0` | mărește, micșorează, încadrează planul | planul etajului |
| Ctrl+Enter | propune armarea grinzii | ecranul Grinda |
| F9 | calculează grinda | ecranul Grinda |
| Ctrl+E | exportă schița (SVG) | ecranul Grinda |
| Alt+↑ / Alt+↓ | grinda precedentă / următoare | ecranul Grinda |

F5 și Ctrl+R nu fac nimic: în fereastra programului ar reîncărca pagina (față de interfața veche, calculul e pe F9
și propunerea pe Ctrl+Enter).
