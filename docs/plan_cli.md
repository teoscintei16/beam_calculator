# Plan de implementare CLI

## Rezultate și automatizare

- `calcul --json` emite rezultate și când cererea este zero. Raportul capacitate/cerere nelimitat este `null` în JSON.
- `propune --strict` verifică varianta aleasă înainte de salvare. `propune --toate` poate calcula întregul lot și face o singură salvare.
- Profilele pot declara modele exacte de bare pe rând, în ordinea priorităților. Rezultatul indică verificările deschiderii și avertizările de detaliere.

## Datele proiectului

- Deschiderile pot declara distinct lungimea ax–ax și lumina. Modelul vechi rămâne citibil, iar valoarea `L` păstrează semnificația pe care o avea în fișierele vechi fără date explicite.
- Etrierii pot fi definiți la I, în câmp și la J. Calculul, raportul și schița folosesc aceeași configurație de proiect. Setul vechi este valoarea de rezervă pentru zonele nedefinite.
- Pachetele rețin nivelurile și păstrează situațiile separate când schema sau reazemele diferă. Anveloparea reține sursa care guvernează fiecare efort.

## Sursele ETABS

- Selectarea unui proces prin PID și mesaje de conectare cu cauza disponibilă.
- Citirea offline a unui export XML de tabele ETABS, cu selecție pe etaj și combinații. Importul păstrează stațiile și proveniența maximului pozitiv din câmp.
- Studiul de redistribuire citește diagrame pe combinații statice semnate. Raportează variațiile de moment și tăiere pe deschideri, precum și corecțiile de moment la noduri. Poate compara verificările secțiunilor studiate. Aplicarea în proiectul de execuție depinde de verificările nodurilor și ale elementelor conectate.

## Raportare și publicare

- Raport compact cu schițele native, rezultatele pe secțiuni și numărul exact al schițelor generate.
- Teste de regresie pentru rezultatele JSON, loturi, fișiere vechi, geometrie, etrieri pe zone, import offline și echilibrul studiului.
- Istoricul aplicației descrie comportamentul nou și limitele. Se verifică starea live a `main`, apoi se creează o ramură de backup înainte de publicare. Publicarea folosește un push normal și verifică ulterior commitul de pe server.
