# Interfața nouă – ghid de utilizare

Pornire: din meniul Start, cu dublu clic pe un fișier `.grinzi` (deschis direct la etaj) sau, din cod,
`python -m beam_calculator.desktop [proiect.grinzi]`. Instalarea: [instalator.md](instalator.md). Interfața veche se mai poate deschide cu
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
- **Importă etajul** poate lua și **Toate etajele** modelului, dintr-o singură citire. Grinzile care există deja se sar.
- Pe ecranul Grinda, din **Caută**: *Recitește din ETABS grinda deschisă*; notificarea spune cum s-a schimbat raportul.
- **Grindă nouă** (Ctrl+M) adaugă oricând o grindă introdusă manual și o deschide.
- **Mai multe → Bare ignorate** stabilește barele proiectului care nu se calculează (șabloane ca `dummy*` și
  secțiuni din model). Lista devine și cea a proiectelor noi.
- Într-o fereastră îngustă, acțiunile secundare din antet trec în **Mai multe**.

Din **Caută** mai ai: *Calculează toate grinzile*, *Propune și calculează tot proiectul* (vezi ce se schimbă
înainte de aplicare) și *Materialele grinzii deschise devin implicite* (pentru grinzile noi, importate sau introduse manual).

### Grinda: lista și numele

Numele grinzii din antet deschide lista tuturor grinzilor (Ctrl+L): starea, secțiunea și raportul minim, pe etaje. Se
caută după nume, etichetă, etaj sau secțiune („b12 e3”), iar butoanele de sub căutare lasă numai grinzile care nu trec, cele cu
atenționări, necalculate sau verificate. Sus sunt cele deschise de la pornirea programului (ultimele opt). Săgețile și Enter
aleg din tastatură; săgețile din antet merg în aceeași ordine.

Creionul de lângă nume (F2) dă grinzii un **nume propriu**, de exemplu „Grinda Ax 5” în loc de „B12 + B13 + B14”, pe
etajul ei sau pe toate etajele cu aceleași etichete. Numele apare în liste, pe plan, pe schițe și în raport, unde etichetele
rămân în paranteză. Recitirea îl păstrează, iar grinda importată mai târziu de pe alt etaj îl preia.

### Grinda: armarea și eforturile

Comutarea **Armare / Eforturi** din antet schimbă ce arată schița și rămâne aleasă la trecerea între grinzi, cât e
programul deschis. **Eforturi** pune sub elevație, la aceeași abscisă, diagramele întregii grinzi sau ale deschiderii alese:

- **M**, pe fibra întinsă (negativele sus): suprafața e M_Ed, linia groasă e M_Rd pe lungimea barelor desenate.
  Lungimile sunt schematice (L₀/3 sus); dincolo de barele de sus M_Rd nu e calculat, deci nu se desenează.
- **V**: suprafața e V_etr pe zonele verificate, linia groasă e V_Rd,s, liniile subțiri sunt V_G și V_Ed = V_G + partea din
  capacitate. Unde lucrează barele înclinate, V_etr = V_Ed / 2.
- Partea hașurată e peste capacitate; în culoarea redistribuirii, dacă depășirea e acoperită prin redistribuire. Cu
  redistribuirea reazem → câmp, linia punctată e momentul dinainte.
- Cursorul arată valorile din punctul respectiv; clic pe un raport sau pe o bară deschide editorul armăturii.
- O hașură lângă un reazem cu raport verificat înseamnă că ETABS dă acolo un moment mai mare decât cel din nod, folosit
  de calcul. Setarea **ETABS → Momentul pe reazem** îl ia de la față sau pe cel mai mare dintre ele.
- Valorile de la reazeme și din câmp sunt cele din calcul. Forma dintre ele vine din stațiile ETABS; la grinzile manuale
  sau importate mai demult e o parabolă prin cele trei valori și nota de sub schiță o spune.

Previzualizarea unei variante propuse merge și aici. Modulul **Diagramele de eforturi** oprit ascunde comutarea.

### Redistribuiri între grinzi

Panoul **Redistribuiri** al grinzii:

- **Analizează** (în plan sau pe verticală) arată, înainte de aplicare, cine cedează, cine preia și cât, în cuvinte și
  pe desen: etajele vecine unul sub altul, respectiv grinzile paralele la poziția lor din plan. În panou sunt numai
  cifrele: „−3.7” cedează, „+1.1” preia, în kNm. **Detalii** are textul complet.
- **Mărește desenul** îl deschide cu zoom, cu numele grinzilor și „cedează” / „preia” în cuvinte (pe verticală și cu
  factorul momentelor din seism); clic pe altă grindă din desen o deschide pe ea.
- **Aplică și rearmează** schimbă și recalculează toate grinzile atinse; un singur Ctrl+Z anulează tot.
- **Transferă** mută moment spre grinzile alese de tine și le recalculează, dar nu schimbă armătura: propune-o din nou.
- **Caută automat** spune la ce pas a ajuns și se poate opri; proiectul rămâne atunci neschimbat.
- Ce e deja aplicat se vede pe desen („aplicat”) și la grinda care cedează, și la cele care preiau.

Când mai multe grinzi cedează deodată (cascada), calculul păstrează numai totalul; împărțirea pe săgeți e orientativă.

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

### Exportul schițelor

- **Exportă** de pe ecranul Grinda scrie vederea de pe ecran (toată grinda sau deschiderea) ca PDF, PNG sau SVG.
- **Mai multe** de pe ecranul Etaj (și Ctrl+K) exportă schițele etajului sau ale proiectului: la PDF un singur
  fișier, cu o pagină pe grindă; la PNG și SVG câte un fișier pe grindă într-un folder ales, fără să suprascrie
  nimic (un nume ocupat primește „(2)”). Exportul are progres și **Oprește**; fișierele deja scrise rămân.
- PDF-ul e A4, sau A3 când textul nu s-ar mai citi; peisaj, portret numai la desene înalte. PNG-ul are 3200 px
  lățime. Fundalul e alb. PDF și PNG se pot scrie numai din fereastra programului.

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
| Aspect | tema (închisă, deschisă, ca Windows), animațiile, densitatea, locul ferestrei ținut minte |
| Desene | culorile și ce apare pe schiță |
| ETABS | momentul pe reazem, geometria păstrată, combinațiile, ductilitatea, barele ignorate, peretele traversat maxim |
| Calcul | calculul automat, procesele folosite la propunere |
| Reguli de armare | parametrii motorului de propunere, profilele de relaxare, ordinea criteriilor |
| Date pentru raport | lucrarea, beneficiarul, proiectantul, semnăturile |
| Asistent AI (MCP) | configurarea clientului; numai cu modulul pornit |

Săgeata rotundă de lângă o valoare arată că e schimbată față de cea implicită și o readuce. Câmpurile de text și
numerice se trimit cu Enter sau când ieși din ele; Esc renunță.

**Momentul pe reazem** (din nod, de la față, maxim) schimbă pe loc proiectul deschis și recalculează grinzile atinse; se
anulează cu Ctrl+Z. Proiectele noi pornesc cu ultima alegere. Perechea lui pentru forța tăietoare, capetele separate sau maximul la
ambele, e la **Materiale** în panoul grinzii.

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
| Diagramele de eforturi | momentele și forța tăietoare lângă capacitate, pe ecranul Grinda |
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
| Ctrl+L | lista grinzilor | ecranul Grinda |
| F2 | redenumește grinda | ecranul Grinda |
| Ctrl+E | exportă schița în ultimul format ales (la început PDF) | ecranul Grinda |
| Alt+↑ / Alt+↓ | grinda precedentă / următoare | ecranul Grinda |

F5 și Ctrl+R nu fac nimic: în fereastra programului ar reîncărca pagina (față de interfața veche, calculul e pe F9
și propunerea pe Ctrl+Enter).

## Dacă vii din interfața veche

| Înainte | Acum |
|---|---|
| Schița etajului, „Creează pachetele de calcul” | ecranul **Etaj**, **Importă etajul** (sau **Toate etajele**) |
| câte un tab pentru fiecare grindă, Ctrl+W | un singur ecran **Grinda**; Alt+↑ / Alt+↓ trec la vecine, Ctrl+K la oricare |
| schița clasică și schița interactivă, separat | o singură schiță, editabilă direct |
| Propune armarea…, cu dialog de soluții | variantele se compară pe schiță, înainte de aplicare |
| vederile „Pe verticală” / „În plan”, cu săgeți între grinzi | panoul **Redistribuiri**: desenul grinzilor legate și **Transferă** |
| tabul „Diagrama Dn” | vederea **Eforturi**: diagramele M și V lângă capacitate, pentru orice grindă |
| tabul Rezultate, sumarul HTML | verificările din panoul din dreapta; clic pe un raport de pe schiță |
| fără anulare | Ctrl+Z / Ctrl+Y pentru orice modificare a proiectului |
| clic dreapta pentru export | **Exportă** din antet, **Mai multe** pe Etaj, Ctrl+K |

Fișierele `.grinzi` sunt aceleași: un proiect se poate deschide în oricare dintre interfețe.
