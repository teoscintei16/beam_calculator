// Generat de `python -m beam_calculator.aplicatie.tipuri`. Nu se modifică de mână.

/** Ce ar face redistribuirea în plan sau pe verticală, înainte de aplicare. */
export interface AnalizaRedistribuire {
  necesara: boolean;
  aplicabila: boolean;
  text: string;
  avertizari: string[];
}

export interface AparitieAvertizare {
  deschidere: number | null;
  eticheta: string;
  text: string;
}

export interface ArmareSectiuneGrinda {
  randuri: GrupaBare[][];
  text: string;
  arie: number;
  comuna_cu: FataGrinda | null;
  doar_rand1: boolean;
}

/** `deschidere` = null: ține de toată grinda. */
export interface AvertizareGrinda {
  deschidere: number | null;
  gravitate: 'blocant' | 'atentie' | 'info';
  text: string;
}

export interface BaraPlan {
  nume: string;
  eticheta: string;
  sectiune: string;
  a: number[];
  b: number[];
  ignorata: boolean;
}

/** Șabloanele barelor care nu se calculează și secțiunile grinzilor din model (goale fără ETABS). */
export interface BareIgnorate {
  sabloane: string[];
  sectiuni: SectiuneGrinzi[];
}

export interface CampAntet {
  cheie: string;
  eticheta: string;
  valoare: string;
  implicit: string;
}

/** O regulă din metadatele lui `Reguli`. */
export interface CampRegula {
  cheie: string;
  eticheta: string;
  ajutor: string;
  tip: 'comutator' | 'numar' | 'intreg' | 'text' | 'alegere' | 'lista_numere' | 'tabel_latime';
  minim: number | null;
  maxim: number | null;
  pas: number | null;
  variante: string[];
  implicit: unknown;
}

/** O setare din schemă; ecranul își construiește câmpul din ea. */
export interface CampSetare {
  cheie: string;
  tip: string;
  implicit: unknown;
  eticheta: string;
  sectiune: string;
  ajutor: string;
  variante: VariantaSetare[];
  minim: number | null;
  maxim: number | null;
  pas: number | null;
  modul: string | null;
}

export interface CandidatRedistribuire {
  cheie: string;
  eticheta: string;
  tip: 'plan' | 'verticala';
  rezerva: number;
}

/** Grinzile care pot prelua moment de la un reazem ales. */
export interface CandidatiRedistribuire {
  moment: number;
  factor: number;
  factor_minim: number;
  reducere_necesara: number;
  candidati: CandidatRedistribuire[];
}

/** O bară în secțiune. */
export interface CercDesen {
  tip: 'cerc';
  id: string;
  strat: 'beton' | 'reazem' | 'armare' | 'etrieri' | 'inclinate' | 'cote' | 'rapoarte' | 'redistribuire' | 'eforturi' | 'capacitate';
  rol: 'beton' | 'stalp' | 'perete' | 'grinda' | 'bara' | 'etrier' | 'inclinata' | 'cota' | 'titlu' | 'nota' | 'eticheta' | 'raport' | 'separator' | 'sageata' | 'diagrama';
  stare: 'ok' | 'nu' | 'redistribuire' | 'neutru';
  cheie: CheieDesen | null;
  ordine: number;
  x: number;
  y: number;
  raza: number;
}

/** Ce reprezintă elementul: ținta clicului și a săgeților trase. */
export interface CheieDesen {
  rol: 'armare' | 'etrieri' | 'inclinate' | 'raport' | 'delta' | 'reazem' | 'factor' | 'grinda';
  deschidere: number;
  sectiune: 'st' | 'jos' | 'dr' | null;
}

export interface ConexiuneAfisata {
  conectat: boolean;
  fisier: string;
  pid: number | null;
}

export interface ConfigurareMcp {
  claude_code: string;
  claude_desktop: string;
  sdk_instalat: boolean;
}

/** Linie de cotă orizontală, cu liniuțe la capete și textul deasupra. */
export interface CotaDesen {
  tip: 'cota';
  id: string;
  strat: 'beton' | 'reazem' | 'armare' | 'etrieri' | 'inclinate' | 'cote' | 'rapoarte' | 'redistribuire' | 'eforturi' | 'capacitate';
  rol: 'beton' | 'stalp' | 'perete' | 'grinda' | 'bara' | 'etrier' | 'inclinata' | 'cota' | 'titlu' | 'nota' | 'eticheta' | 'raport' | 'separator' | 'sageata' | 'diagrama';
  stare: 'ok' | 'nu' | 'redistribuire' | 'neutru';
  cheie: CheieDesen | null;
  ordine: number;
  x1: number;
  x2: number;
  y: number;
  text: string;
  marime: number;
}

export interface CriteriuDisponibil {
  cheie: string;
  eticheta: string;
  ajutor: string;
}

/** O linie frântă sau, cu `plin`, suprafața ei închisă. Cât timp are același id și tot atâtea puncte, interfața o */
export interface CurbaDesen {
  tip: 'curba';
  id: string;
  strat: 'beton' | 'reazem' | 'armare' | 'etrieri' | 'inclinate' | 'cote' | 'rapoarte' | 'redistribuire' | 'eforturi' | 'capacitate';
  rol: 'beton' | 'stalp' | 'perete' | 'grinda' | 'bara' | 'etrier' | 'inclinata' | 'cota' | 'titlu' | 'nota' | 'eticheta' | 'raport' | 'separator' | 'sageata' | 'diagrama';
  stare: 'ok' | 'nu' | 'redistribuire' | 'neutru';
  cheie: CheieDesen | null;
  ordine: number;
  puncte: [number, number][];
  grosime: number;
  plin: boolean;
  punctat: boolean;
}

/** Redistribuirea reazem → câmp pe o față. */
export interface DeltaReazem {
  delta: number;
  limita: number;
  necesar: number;
}

export interface DeschidereGrinda {
  index: number;
  eticheta: string;
  stare: 'necalculata' | 'ok' | 'atentie' | 'nu';
  raport: number | null;
  verificare: 'moment' | 'taiere' | 'inclinate' | null;
  b: number;
  h: number;
  L: number;
  L0: number;
  L0_impusa: number | null;
  dc: string;
  reazem_st: ReazemGrinda;
  reazem_dr: ReazemGrinda;
  eforturi: Record<string, EforturiCapat>;
  surse: Record<string, string>;
  armare: Record<string, ArmareSectiuneGrinda>;
  etrieri: EtrieriDeschidereDate;
  inclinate: GrupaBare | null;
  delta: Record<string, DeltaReazem>;
  rezultat: RezultatDeschidere | null;
  erori: string[];
}

/** Un desen complet: limitele, elementele în ordinea suprapunerii, zonele active și diagramele de citit cu */
export interface Desen {
  vedere: 'ansamblu' | 'deschidere' | 'sectiuni' | 'eforturi' | 'verticala' | 'plan';
  titlu: string;
  scara_text: number;
  limite: LimiteDesen;
  elemente: (LinieDesen | TraseuDesen | PoligonDesen | CercDesen | TextDesen | CotaDesen | SageataDesen | CurbaDesen)[];
  zone: ZonaDesen[];
  diagrame: DiagramaDesen[];
  nota: string;
}

/** Desenul unei redistribuiri între grinzi; `cheie.deschidere` din desen = indexul în `grinzi`. */
export interface DesenLegaturi {
  desen: Desen;
  aleasa: number;
  grinzi: GrindaLegata[];
  mutat: number;
}

export interface DeseneExportate {
  cale: string;
  grinzi: number;
  nedesenate: string[];
}

/** Tot ce arată ecranul unei grinzi. */
export interface DetaliiGrinda {
  rezumat: RezumatGrinda;
  revizie: number;
  materiale: MaterialeGrinda;
  clase_beton: string[];
  armare_continua: boolean;
  familie: string;
  deschideri: DeschidereGrinda[];
  avertizari: AvertizareGrinda[];
}

/** Locul unei diagrame (de la o față de reazem la cealaltă) și mărimile ei. */
export interface DiagramaDesen {
  deschidere: number;
  unitate: string;
  x1: number;
  x2: number;
  y1: number;
  y2: number;
  serii: SerieDesen[];
}

export interface EforturiCapat {
  M_max: number;
  M_min: number;
  V_G: number;
}

export interface EtrieriDeschidereDate {
  seturi: SetEtrieriDate[];
  zone: Record<string, SetEtrieriDate[]>;
  lungimi: Record<string, number>;
  text: string;
  pas_maxim: number;
  pas_maxim_explicatie: string;
}

export interface EtrieriPropusi {
  deschidere: number;
  eticheta: string;
  acum: string;
  propus: string;
  inclinate: string;
  ok: boolean;
  motiv: string;
  schimbati: boolean;
}

export interface ExportGrinzi {
  cale: string;
  grinzi: number;
}

/** Factorul momentelor din seism pe un reazem, din redistribuirile în plan și pe verticală. */
export interface FactorSeism {
  deschidere: number;
  sectiune: 'st' | 'dr';
  factor: number;
}

/** O secțiune a grinzii: deschiderea (0, 1, …) și locul din ea. */
export interface FataGrinda {
  deschidere: number;
  sectiune: 'st' | 'jos' | 'dr';
}

/** Grinzile unui alt proiect, lângă cele din proiectul deschis. */
export interface FisierComparat {
  cale: string;
  nume: string;
  amprenta: string;
  grinzi: GrindaDinFisier[];
}

export interface GrindaDinFisier {
  indice: number;
  titlu: string;
  etaj: string;
  deschideri: number;
  sectiune: string;
  existenta: string | null;
  diferente: string[];
}

/** O grindă din desenul redistribuirii. */
export interface GrindaLegata {
  id: string;
  titlu: string;
  etaj: string;
  cedat: number;
  preluat: number;
  factor_minim: number;
  factor_maxim: number;
}

export interface GrindaPropunereTot {
  id: string;
  titlu: string;
  etaj: string;
  ok: boolean;
  text: string;
  inainte: RezumatGrinda;
  dupa: RezumatGrinda;
  schimbari: string[];
}

/** O cauză la o grindă, cu toate locurile în care apare. */
export interface GrupAvertizari {
  cheie: string;
  gravitate: 'blocant' | 'atentie' | 'info';
  sursa: string;
  cauza: string;
  grinda_id: string;
  grinda: string;
  etaj: string;
  numar: number;
  aparitii: AparitieAvertizare[];
}

export interface GrupReguli {
  nume: string;
  campuri: CampRegula[];
}

/** n bare cu diametrul d (mm). */
export interface GrupaBare {
  n: number;
  d: number;
}

export interface ImportGrinzi {
  adaugate: string[];
  sarite: string[];
  avertizari: string[];
}

/** Un ETABS pornit. `fisier` e numele modelului din titlul ferestrei, fără folder. */
export interface InstantaEtabs {
  pid: number;
  versiune: string;
  titlu: string;
  fisier: string;
}

export interface Istoric {
  anulare: string | null;
  refacere: string | null;
}

export interface LantAles {
  id: string;
  etaj: string;
}

/** O grindă de calcul: simplă sau continuă. */
export interface LantPlan {
  id: string;
  titlu: string;
  bare: string[];
  a: number[];
  b: number[];
  lungime: number;
  deschideri: number;
  din_regula: boolean;
  fortat: boolean;
  avertizari: string[];
}

export interface LimiteDesen {
  x: number;
  y: number;
  latime: number;
  inaltime: number;
}

export interface LinieDesen {
  tip: 'linie';
  id: string;
  strat: 'beton' | 'reazem' | 'armare' | 'etrieri' | 'inclinate' | 'cote' | 'rapoarte' | 'redistribuire' | 'eforturi' | 'capacitate';
  rol: 'beton' | 'stalp' | 'perete' | 'grinda' | 'bara' | 'etrier' | 'inclinata' | 'cota' | 'titlu' | 'nota' | 'eticheta' | 'raport' | 'separator' | 'sageata' | 'diagrama';
  stare: 'ok' | 'nu' | 'redistribuire' | 'neutru';
  cheie: CheieDesen | null;
  ordine: number;
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  grosime: number;
}

/** Grupurile (blocante întâi) și totalurile de apariții pe gravitate. */
export interface ListaAvertizari {
  grupuri: GrupAvertizari[];
  totaluri: TotaluriAvertizari;
  etaje: string[];
}

/** Locul desenului pe ecran, în pixeli. */
export interface LocEcran {
  latime: number;
  inaltime: number;
}

export interface MaterialeGrinda {
  beton: string;
  fyk: number;
  fyd: number;
  gamma_Rd: number;
  c_inf: number;
  c_sup: number;
  e: number | null;
  forta_taietoare: string;
}

export interface MetriciPropunere {
  bare: number;
  familii: number;
  randuri: number;
  diametru_maxim: number;
  arie: number;
}

/** Numărul dintr-un text, ca interfața să îl poată anima (rapoartele se rotunjesc în jos, la 2 zecimale). */
export interface NumarDesen {
  prefix: string;
  valoare: number;
  sufix: string;
}

export interface PlanEtaj {
  etaj: string;
  etaje: string[];
  sursa: 'etabs' | 'proiect';
  limite: number[];
  pereti: number[][][];
  stalpi: number[][][];
  bare: BaraPlan[];
  lanturi: LantPlan[];
}

export interface PoligonDesen {
  tip: 'poligon';
  id: string;
  strat: 'beton' | 'reazem' | 'armare' | 'etrieri' | 'inclinate' | 'cote' | 'rapoarte' | 'redistribuire' | 'eforturi' | 'capacitate';
  rol: 'beton' | 'stalp' | 'perete' | 'grinda' | 'bara' | 'etrier' | 'inclinata' | 'cota' | 'titlu' | 'nota' | 'eticheta' | 'raport' | 'separator' | 'sageata' | 'diagrama';
  stare: 'ok' | 'nu' | 'redistribuire' | 'neutru';
  cheie: CheieDesen | null;
  ordine: number;
  puncte: [number, number][];
  raza: number;
  plin: boolean;
  grosime: number;
}

export interface PrevizualizareImport {
  adaugate: string[];
  inlocuite: string[];
  sarite: string[];
  avertizari: string[];
  confirmare: boolean;
}

export interface ProiectRecent {
  cale: string;
  nume: string;
  exista: boolean;
  modificat: string | null;
}

export interface RaportExportat {
  cale: string;
  grinzi: number;
}

export interface RaportHtml {
  html: string;
  titlu: string;
  cu_schite: boolean;
}

export interface ReazemGrinda {
  tip: string;
  zona: number;
}

export interface RedistribuireSectiune {
  rol: 'cedeaza' | 'preia';
  cu: string;
  deficit: number;
  ok: boolean;
  raport_final: number | null;
  manual: boolean;
}

/** Redistribuirile automate, în ordine: reazem → câmp, în plan, pe verticală. */
export interface RezultatAutomat {
  ok: boolean;
  folosite: string[];
  jurnal: string[];
  grinzi: RezumatGrinda[];
}

export interface RezultatDeschidere {
  ok: boolean;
  st: RezultatSectiune | null;
  jos: RezultatSectiune | null;
  dr: RezultatSectiune | null;
  taiere: RezultatTaiere;
}

/** `ids`: grinzile adăugate sau actualizate. */
export interface RezultatImport {
  adaugate: number;
  sarite: number;
  inlocuite: number;
  erori: string[];
  ids: string[];
}

/** Propunerea pe o grindă; `variante` e goală când armătura maximă nu ajunge sau datele sunt incomplete. */
export interface RezultatPropunere {
  id: string;
  stare: 'ok' | 'insuficient' | 'date';
  variante: VariantaPropunere[];
  mesaje: string[];
  diagnostic: string[];
  timp: number;
}

/** Propunerea pe mai multe grinzi, înainte de aplicare. */
export interface RezultatPropunereTot {
  revizie: number;
  total: number;
  verificate: number;
  schimbate: number;
  redistribuiri_eliminate: boolean;
  grinzi: GrindaPropunereTot[];
}

export interface RezultatRedistribuire {
  ok: boolean;
  mesaj: string;
  grinzi: RezumatGrinda[];
}

export interface RezultatSectiune {
  M_Ed: number;
  M_Rd: number;
  raport: number | null;
  As: number;
  As_nec: number | null;
  d: number;
  rho: number;
  rho_min: number;
  ok: boolean;
  redistribuire: RedistribuireSectiune | null;
}

export interface RezultatTaiere {
  ok: boolean;
  V_etr: number;
  V_Rd_s: number;
  zone: RezultatZona[];
  inclinate_necesare: boolean;
  Asi_nec: number | null;
  Asi_eff: number | null;
  ok_inclinate: boolean;
}

/** Forța tăietoare într-o zonă a deschiderii. */
export interface RezultatZona {
  zona: 'st' | 'jos' | 'dr';
  V_etr: number;
  V_Rd_s: number;
  raport: number | null;
}

export interface RezumatDeschidere {
  eticheta: string;
  stare: 'necalculata' | 'ok' | 'atentie' | 'nu';
  raport: number | null;
  verificare: 'moment' | 'taiere' | 'inclinate' | null;
}

/** O grindă în liste și pe planul etajului. */
export interface RezumatGrinda {
  id: string;
  titlu: string;
  etichete: string;
  etaj: string;
  sursa: string;
  lant_id: string;
  lungime: number;
  sectiune: string;
  stare: 'necalculata' | 'ok' | 'atentie' | 'nu';
  raport: number | null;
  verificare: 'moment' | 'taiere' | 'inclinate' | null;
  pozitie: number[][] | null;
  deschideri: RezumatDeschidere[];
  avertizari: number;
}

/** Curbă de gradul doi de la (x1, y1) la (x2, y2), prin punctul de control (cx, cy), cu vârful la capăt. */
export interface SageataDesen {
  tip: 'sageata';
  id: string;
  strat: 'beton' | 'reazem' | 'armare' | 'etrieri' | 'inclinate' | 'cote' | 'rapoarte' | 'redistribuire' | 'eforturi' | 'capacitate';
  rol: 'beton' | 'stalp' | 'perete' | 'grinda' | 'bara' | 'etrier' | 'inclinata' | 'cota' | 'titlu' | 'nota' | 'eticheta' | 'raport' | 'separator' | 'sageata' | 'diagrama';
  stare: 'ok' | 'nu' | 'redistribuire' | 'neutru';
  cheie: CheieDesen | null;
  ordine: number;
  x1: number;
  y1: number;
  cx: number;
  cy: number;
  x2: number;
  y2: number;
  text: string;
  marime: number;
  grosime: number;
}

/** O redistribuire aleasă între două reazeme ale grinzii. */
export interface SageataReazeme {
  cedeaza: FataGrinda;
  preia: FataGrinda;
  deficit: number | null;
  ok: boolean;
  text: string;
}

export interface SchemaReguli {
  grupuri: GrupReguli[];
  criterii: CriteriuDisponibil[];
}

export interface SectiuneGrinzi {
  nume: string;
  bare: number;
  ignorata: boolean;
}

/** O mărime citită cu cursorul: `puncte` = (abscisa din desen, valoarea reală), liniar între ele. */
export interface SerieDesen {
  grup: string;
  nume: string;
  puncte: [number, number][];
}

/** Etrieri cu două ramuri: diametrul, pasul la reazem și, dacă diferă, pasul din câmp (mm). */
export interface SetEtrieriDate {
  diametru: number;
  pas: number;
  pas_camp: number | null;
}

export interface StareAplicatie {
  versiune: string;
  setari: Record<string, unknown>;
  module: Record<string, boolean>;
  etabs: ConexiuneAfisata;
}

/** Modelul conectat; combinațiile sunt cele alese care există în el („” = de ales). */
export interface StareEtabs {
  conectat: boolean;
  fisier: string;
  pid: number | null;
  etaje: string[];
  combinatii: string[];
  combinatie_seismica: string;
  combinatie_gravitationala: string;
  analizat: boolean;
}

export interface StareModul {
  cheie: string;
  nume: string;
  descriere: string;
  grup: string;
  activ: boolean;
  in_simplu: boolean;
  depinde: string[];
  date_in_proiect: boolean;
}

export interface StareProiect {
  nume: string;
  cale: string | null;
  modificat: boolean;
  revizie: number;
  model_etabs: string;
  combinatie_seismica: string;
  combinatie_gravitationala: string;
  etaje: string[];
  grinzi: RezumatGrinda[];
  schimbate: string[];
  istoric: Istoric;
}

/** Redistribuirile active ale grinzii. */
export interface StareRedistribuiri {
  reazeme: SageataReazeme[];
  camp: string[];
  plan: boolean;
  verticala: boolean;
  manuala: boolean;
  factori: FactorSeism[];
}

export interface TextDesen {
  tip: 'text';
  id: string;
  strat: 'beton' | 'reazem' | 'armare' | 'etrieri' | 'inclinate' | 'cote' | 'rapoarte' | 'redistribuire' | 'eforturi' | 'capacitate';
  rol: 'beton' | 'stalp' | 'perete' | 'grinda' | 'bara' | 'etrier' | 'inclinata' | 'cota' | 'titlu' | 'nota' | 'eticheta' | 'raport' | 'separator' | 'sageata' | 'diagrama';
  stare: 'ok' | 'nu' | 'redistribuire' | 'neutru';
  cheie: CheieDesen | null;
  ordine: number;
  x: number;
  y: number;
  text: string;
  numar: NumarDesen | null;
  marime: number;
  ancora: 'stanga' | 'centru' | 'dreapta';
  aldin: boolean;
}

export interface ToateSetarile {
  schema: CampSetare[];
  valori: Record<string, unknown>;
  module: StareModul[];
  profil: 'simplu' | 'complet' | 'personalizat';
  mesaj: string | null;
}

export interface TotaluriAvertizari {
  blocant: number;
  atentie: number;
  info: number;
}

/** Una sau mai multe linii frânte cu același aspect (toți etrierii unei zone sunt un singur traseu). */
export interface TraseuDesen {
  tip: 'traseu';
  id: string;
  strat: 'beton' | 'reazem' | 'armare' | 'etrieri' | 'inclinate' | 'cote' | 'rapoarte' | 'redistribuire' | 'eforturi' | 'capacitate';
  rol: 'beton' | 'stalp' | 'perete' | 'grinda' | 'bara' | 'etrier' | 'inclinata' | 'cota' | 'titlu' | 'nota' | 'eticheta' | 'raport' | 'separator' | 'sageata' | 'diagrama';
  stare: 'ok' | 'nu' | 'redistribuire' | 'neutru';
  cheie: CheieDesen | null;
  ordine: number;
  linii: [number, number][][];
  grosime: number;
}

export interface ValoriGeometrie {
  b?: number;
  h?: number;
  L?: number;
  L0?: number | null;
  dc?: 'DCL' | 'DCM' | 'DCH';
}

export interface ValoriMateriale {
  beton?: string;
  fyk?: number;
  fyd?: number;
  gamma_Rd?: number;
  c_inf?: number;
  c_sup?: number;
  e?: number | null;
  forta_taietoare?: 'capete' | 'maxima';
  armare_continua?: boolean;
}

/** Regulile în vigoare, cele „implicite” (ale utilizatorului sau din documente) și de unde vin. */
export interface ValoriReguli {
  valori: Record<string, unknown>;
  implicite: Record<string, unknown>;
  sursa: 'proiect' | 'implicite' | 'documente';
}

export interface VariantaPropunere {
  index: number;
  profil: string;
  ok: boolean;
  rezumat: RezumatGrinda;
  zone: ZonaPropusa[];
  etrieri: EtrieriPropusi[];
  verificari: VerificarePropunere[];
  metrici: MetriciPropunere;
  diferente: string[];
}

export interface VariantaSetare {
  valoare: string;
  eticheta: string;
}

/** `lipsa`: combinațiile seismice ale modelului pe care selecția nu le cuprinde. */
export interface VerificareCombinatii {
  lipsa: string[];
  avertizari: string[];
}

export interface VerificarePropunere {
  eticheta: string;
  ok: boolean;
  probleme: string[];
  avertizari: string[];
}

/** Dreptunghiul unei secțiuni (reazem stânga / câmp / reazem dreapta): evidențierea și ținta săgeților. */
export interface ZonaDesen {
  deschidere: number;
  sectiune: 'st' | 'jos' | 'dr';
  x: number;
  y: number;
  latime: number;
  inaltime: number;
}

/** Armătura propusă într-o zonă, lângă cea de acum. */
export interface ZonaPropusa {
  eticheta: string;
  fete: FataGrinda[];
  acum: string;
  propus: string;
  As_acum: number;
  As: number;
  M_Ed: number;
  M_Rd: number;
  raport: number | null;
  schimbata: boolean;
}

export interface Operatii {
  /** Proiectele deschise sau salvate recent. */
  'aplicatie.recente': { cere: Record<string, never>; da: ProiectRecent[]; lucrare: false };
  /** Versiunea, setările, modulele și conexiunea ETABS. */
  'aplicatie.stare': { cere: Record<string, never>; da: StareAplicatie; lucrare: false };
  /** Scoate un proiect din lista celor recente; fișierul rămâne. */
  'aplicatie.uita_recent': { cere: { cale: string }; da: ProiectRecent[]; lucrare: false };
  /** Avertizările proiectului (sau ale unui etaj), grupate pe grindă și cauză. */
  'avertizari.lista': { cere: { etaj?: string | null }; da: ListaAvertizari; lucrare: false };
  /** Deschide chestionarul în fereastra lui; `continua` = varianta pentru grinzi continue. */
  'chestionar.porneste': { cere: { continua?: boolean }; da: null; lucrare: false };
  /** Grinzile din alt proiect, cu diferențele față de cele existente; fără `cale` arată dialogul. */
  'comparare.deschide': { cere: { cale?: string | null }; da: FisierComparat | null; lucrare: false };
  /** Salvează grinzile alese (și cele legate prin transferuri) într-un proiect nou; `null` = renunțare. */
  'comparare.exporta': { cere: { ids: string[]; cale?: string | null }; da: ExportGrinzi | null; lucrare: false };
  /** Copiază grinzile alese în proiect (se poate anula). */
  'comparare.importa': { cere: { cale: string; amprenta: string; alese: number[]; dubluri: 'redenumeste' | 'sari' | 'inlocuieste' }; da: ImportGrinzi; lucrare: false };
  /** Ce s-ar adăuga, înlocui sau sări la import; nu schimbă nimic. */
  'comparare.previzualizeaza': { cere: { cale: string; amprenta: string; alese: number[]; dubluri: 'redenumeste' | 'sari' | 'inlocuieste' }; da: PrevizualizareImport; lucrare: false };
  /** Salvează combinațiile în proiect. Cea seismică poate fi o listă „A; B; C”, din care se face înfășurătoarea. */
  'etabs.combinatii': { cere: { seismica: string; gravitationala: string }; da: VerificareCombinatii; lucrare: false };
  /** Se conectează la un ETABS pornit și îi citește etajele, combinațiile și geometria. */
  'etabs.conecteaza': { cere: { pid?: number | null }; da: StareEtabs; lucrare: true };
  /** Renunță la conexiune; ETABS și modelul lui rămân cum sunt. */
  'etabs.deconecteaza': { cere: Record<string, never>; da: null; lucrare: false };
  /** Citește grinzile alese (fără listă: toate, de pe toate etajele) și le adaugă în proiect. Cele existente se sar. */
  'etabs.importa': { cere: { lanturi?: LantAles[] | null; ductilitate?: string | null; inlocuieste?: boolean }; da: RezultatImport; lucrare: true };
  /** ETABS-urile pornite. Nu se conectează la ele. */
  'etabs.instante': { cere: Record<string, never>; da: InstantaEtabs[]; lucrare: false };
  /** Recitește geometria și eforturile grinzilor; armarea rămâne. Redistribuirile celor schimbate se anulează. */
  'etabs.reciteste': { cere: { ids: string[] }; da: RezultatImport; lucrare: true };
  /** Modelul la care suntem conectați, cu etajele și combinațiile lui. */
  'etabs.stare': { cere: Record<string, never>; da: StareEtabs; lucrare: false };
  /** Ce combinații seismice ale modelului nu cuprinde selecția („A” sau „A; B; C”). Nu schimbă proiectul. */
  'etabs.verifica_combinatii': { cere: { seismica: string }; da: VerificareCombinatii; lucrare: false };
  /** Lanțul format din barele alese pe plan; nu schimbă proiectul. Barele necontinue dau un lanț `fortat`. */
  'etaj.compune': { cere: { bare: string[] }; da: LantPlan; lucrare: false };
  /** Șterge regula care leagă aceste bare; detecția automată hotărăște din nou. */
  'etaj.dezleaga': { cere: { etichete: string[] }; da: string[][]; lucrare: false };
  /** Barele ignorate ale proiectului deschis. */
  'etaj.ignorate': { cere: Record<string, never>; da: BareIgnorate; lucrare: false };
  /** Barele alese devin o grindă pe toate etajele unde există aceleași etichete. Întoarce regulile proiectului. */
  'etaj.leaga': { cere: { bare: string[] }; da: string[][]; lucrare: false };
  /** Planul unui etaj; un etaj necunoscut înseamnă primul. */
  'etaj.plan': { cere: { etaj?: string }; da: PlanEtaj; lucrare: false };
  /** Schimbă barele ignorate (se poate anula); lista devine și cea a proiectelor noi. */
  'etaj.seteaza_ignorate': { cere: { sabloane: string[] }; da: BareIgnorate; lucrare: false };
  /** Adaugă o grindă introdusă manual, cu deschideri egale și materialele implicite ale utilizatorului. */
  'grinda.adauga_manuala': { cere: { titlu: string; etaj?: string; numar?: number; lungime?: number }; da: RezumatGrinda; lucrare: false };
  /** Calculează grinzile alese sau, fără listă, toate. */
  'grinda.calculeaza': { cere: { ids?: string[] | null }; da: RezumatGrinda[]; lucrare: false };
  /** Desenul armării: toată grinda, o deschidere (cu secțiunile ei) sau numai secțiunile; `eforturi`: diagramele M */
  'grinda.desen': { cere: { id: string; vedere: 'ansamblu' | 'deschidere' | 'sectiuni' | 'eforturi'; deschidere?: number | null; cu_sectiuni?: boolean; loc?: LocEcran | null }; da: Desen; lucrare: false };
  /** Tot ce arată ecranul unei grinzi: materiale, deschideri, armare, rezultate și avertizări. */
  'grinda.detalii': { cere: { id: string }; da: DetaliiGrinda; lucrare: false };
  /** Scrie schița unei grinzi; fără `format`, îl dă extensia aleasă. Întoarce numele fișierului, sau `null` dacă */
  'grinda.exporta_desen': { cere: { id: string; vedere: 'ansamblu' | 'deschidere' | 'eforturi'; deschidere?: number | null; format?: 'svg' | 'png' | 'pdf' | null; cale?: string | null }; da: string | null; lucrare: false };
  /** Schițele unui etaj (`etaj`), ale grinzilor `ids` sau ale tot proiectului. La PDF, implicit un singur fișier */
  'grinda.exporta_desene': { cere: { format?: 'svg' | 'png' | 'pdf'; vedere?: 'ansamblu' | 'eforturi'; etaj?: string | null; ids?: string[] | null; un_singur_fisier?: boolean; cale?: string | null }; da: DeseneExportate | null; lucrare: true };
  /** Dă grinzii un nume propriu; gol = etichetele din ETABS. Cu `toate_etajele`, și celor cu aceleași etichete de pe */
  'grinda.redenumeste': { cere: { id: string; nume: string; toate_etajele?: boolean }; da: number; lucrare: false };
  /** Schimbă barele unei secțiuni; întoarce secțiunile scrise (și fața vecină, când reazemul e comun). */
  'grinda.seteaza_armare': { cere: { id: string; deschidere: number; sectiune: 'st' | 'jos' | 'dr'; randuri: GrupaBare[][] }; da: FataGrinda[]; lucrare: false };
  /** Schimbă eforturile unui capăt sau din câmp (M_max, M_min, V_G); valoarea devine „introdusă”. */
  'grinda.seteaza_eforturi': { cere: { id: string; deschidere: number; capat: 'I' | 'camp' | 'J'; valori: Record<string, number> }; da: null; lucrare: false };
  /** Schimbă etrierii deschiderii sau ai unei zone; o zonă fără seturi revine la etrierii deschiderii. */
  'grinda.seteaza_etrieri': { cere: { id: string; deschidere: number; seturi: SetEtrieriDate[]; zona?: 'I' | 'camp' | 'J' | null; lungimi?: Record<string, number> | null }; da: null; lucrare: false };
  /** Schimbă datele deschiderii: b, h, L, lumina impusă, clasa de ductilitate. */
  'grinda.seteaza_geometrie': { cere: { id: string; deschidere: number; valori: ValoriGeometrie }; da: null; lucrare: false };
  /** Schimbă barele înclinate ale deschiderii (n pe direcție); null = fără. */
  'grinda.seteaza_inclinate': { cere: { id: string; deschidere: number; bare: GrupaBare | null }; da: null; lucrare: false };
  /** Schimbă materialele grinzii și continuitatea armăturii pe reazemele interioare. */
  'grinda.seteaza_materiale': { cere: { id: string; valori: ValoriMateriale }; da: null; lucrare: false };
  /** Șterge grinzi din proiect (se poate anula). */
  'grinda.sterge': { cere: { ids: string[] }; da: number; lucrare: false };
  /** Cere oprirea unei lucrări. */
  'lucrari.opreste': { cere: { id: string }; da: boolean; lucrare: false };
  /** Comanda pentru Claude Code și blocul pentru Claude Desktop. */
  'mcp.configurare': { cere: Record<string, never>; da: ConfigurareMcp; lucrare: false };
  /** Anulează ultima modificare; întoarce descrierea ei. */
  'proiect.anuleaza': { cere: Record<string, never>; da: string | null; lucrare: false };
  /** Deschide un proiect; fără `cale` arată dialogul. `null` = utilizatorul a renunțat. */
  'proiect.deschide': { cere: { cale?: string | null }; da: StareProiect | null; lucrare: false };
  /** Închide proiectul curent și începe unul gol, cu setările implicite. */
  'proiect.nou': { cere: Record<string, never>; da: StareProiect; lucrare: false };
  /** Reface modificarea anulată. */
  'proiect.refa': { cere: Record<string, never>; da: string | null; lucrare: false };
  /** Salvează; întoarce numele fișierului, sau `null` dacă utilizatorul a renunțat. */
  'proiect.salveaza': { cere: { ca_nou?: boolean; cale?: string | null }; da: string | null; lucrare: false };
  /** Proiectul deschis, cu rezumatul grinzilor. */
  'proiect.stare': { cere: Record<string, never>; da: StareProiect; lucrare: false };
  /** Scrie în proiect varianta aleasă și calculează grinda. */
  'propunere.aplica': { cere: { id: string; varianta?: number }; da: RezumatGrinda; lucrare: false };
  /** Scrie în proiect ultimul rezultat „pe tot”, dacă proiectul nu s-a schimbat între timp. */
  'propunere.aplica_tot': { cere: Record<string, never>; da: RezumatGrinda[]; lucrare: false };
  /** Desenul grinzii (sau eforturile ei) cu o variantă propusă, înainte de aplicare. */
  'propunere.desen': { cere: { id: string; varianta: number; vedere: 'ansamblu' | 'deschidere' | 'sectiuni' | 'eforturi'; deschidere?: number | null; cu_sectiuni?: boolean; loc?: LocEcran | null }; da: Desen; lucrare: false };
  /** Caută armătura grinzii; întoarce variantele, fără să schimbe proiectul. */
  'propunere.grinda': { cere: { id: string; cu_redistribuire_camp?: boolean }; da: RezultatPropunere; lucrare: true };
  /** Armează grinzile alese (fără listă: toate) pe o copie și arată ce s-ar schimba; proiectul rămâne neatins. */
  'propunere.tot': { cere: { ids?: string[] | null }; da: RezultatPropunereTot; lucrare: true };
  /** Datele lucrării pentru antetul și cartușul raportului. */
  'raport.antet': { cere: Record<string, never>; da: CampAntet[]; lucrare: false };
  /** Scrie raportul în PDF sau HTML (fără `cale` arată dialogul); `ids` lipsă = tot proiectul. */
  'raport.exporta': { cere: { cale?: string | null; ids?: string[] | null; deschideri?: number[] | null; format?: 'pdf' | 'html' }; da: RaportExportat | null; lucrare: true };
  /** HTML-ul raportului: o grindă (opțional numai unele deschideri) sau tot proiectul. */
  'raport.html': { cere: { id?: string | null; deschideri?: number[] | null }; da: RaportHtml; lucrare: false };
  /** Schimbă datele lucrării; câmpurile golite dispar din raport. */
  'raport.seteaza_antet': { cere: { valori: Record<string, unknown>; ca_implicite?: boolean }; da: CampAntet[]; lucrare: false };
  /** Ce ar prelua grinzile paralele de pe același etaj. */
  'redistribuiri.analiza_plan': { cere: { id: string }; da: AnalizaRedistribuire; lucrare: false };
  /** Ce ar prelua grinzile aliniate de pe etajele vecine. */
  'redistribuiri.analiza_verticala': { cere: { id: string }; da: AnalizaRedistribuire; lucrare: false };
  /** Șterge redistribuirile grinzii (toate sau de un singur fel), cu perechile lor din alte grinzi, și recalculează. */
  'redistribuiri.anuleaza': { cere: { id: string; fel?: 'camp' | 'reazeme' | 'plan' | 'verticala' | 'manuala' | 'toate' }; da: RezumatGrinda[]; lucrare: false };
  /** Redistribuie momentele din seism spre grinzile paralele și rearmează grinzile atinse. */
  'redistribuiri.aplica_plan': { cere: { id: string }; da: RezultatRedistribuire; lucrare: false };
  /** Redistribuie momentele din seism spre etajele vecine și rearmează grinzile atinse. */
  'redistribuiri.aplica_verticala': { cere: { id: string }; da: RezultatRedistribuire; lucrare: false };
  /** Încearcă redistribuirile în ordine (câmp, plan, verticală), numai cu modulele pornite; dacă nici așa armătura */
  'redistribuiri.automat': { cere: { id: string }; da: RezultatAutomat; lucrare: true };
  /** Mută fracțiunea δ din momentul reazemului în câmp (0 = fără); întoarce deschiderile atinse. */
  'redistribuiri.camp': { cere: { id: string; deschidere: number; fata: 'st' | 'dr'; delta: number }; da: number[]; lucrare: false };
  /** Grinzile vecine care pot prelua moment de la un reazem, cu rezerva lor. */
  'redistribuiri.candidati': { cere: { id: string; deschidere: number; fata: 'st' | 'dr' }; da: CandidatiRedistribuire; lucrare: false };
  /** Desenul redistribuirii între grinzi: cea propusă (`analiza`) sau cea aplicată deja (`proiect`). `compact`: */
  'redistribuiri.desen': { cere: { id: string; directie: 'plan' | 'verticala'; sursa: 'analiza' | 'proiect'; loc?: LocEcran | null; compact?: boolean }; da: DesenLegaturi; lucrare: false };
  /** Alege reazemul care preia deficitul altui reazem al grinzii; null = șterge săgeata. */
  'redistribuiri.reazeme': { cere: { id: string; cedeaza: FataGrinda; preia: FataGrinda | null }; da: StareRedistribuiri; lucrare: false };
  /** Redistribuirile active ale grinzii. */
  'redistribuiri.stare': { cere: { id: string }; da: StareRedistribuiri; lucrare: false };
  /** Mută moment de la un reazem spre grinzile alese (`cheie` din candidați); fără reducere: cât este necesar. */
  'redistribuiri.transfera': { cere: { id: string; deschidere: number; fata: 'st' | 'dr'; spre: string[]; reducere?: number | null }; da: RezultatRedistribuire; lucrare: false };
  /** Regulile proiectului revin la valorile din documentele de reguli. */
  'reguli.din_documente': { cere: Record<string, never>; da: ValoriReguli; lucrare: false };
  /** Ia regulile dintr-un fișier JSON (fără `cale` arată dialogul); `null` = renunțare. */
  'reguli.incarca': { cere: { cale?: string | null }; da: ValoriReguli | null; lucrare: false };
  /** Salvează regulile în vigoare într-un fișier JSON (fără `cale` arată dialogul); `null` = renunțare. */
  'reguli.salveaza': { cere: { cale?: string | null }; da: string | null; lucrare: false };
  /** Grupurile și câmpurile regulilor de armare. */
  'reguli.schema': { cere: Record<string, never>; da: SchemaReguli; lucrare: false };
  /** Schimbă regulile de armare ale proiectului; `valori` poate conține numai câmpurile schimbate. */
  'reguli.seteaza': { cere: { valori: Record<string, unknown>; ca_implicite?: boolean }; da: ValoriReguli; lucrare: false };
  /** Regulile proiectului sau, dacă proiectul nu are, cele implicite. */
  'reguli.valori': { cere: Record<string, never>; da: ValoriReguli; lucrare: false };
  /** Salvează setările într-un fișier JSON (fără `cale` arată dialogul); `null` = renunțare. */
  'setari.exporta': { cere: { cale?: string | null }; da: string | null; lucrare: false };
  /** Aplică setările dintr-un fișier; întoarce problemele (ce s-a sărit), `null` = renunțare. */
  'setari.importa': { cere: { cale?: string | null }; da: string[] | null; lucrare: false };
  /** Materialele grinzii devin implicite pentru grinzile noi; întoarce un rezumat al lor. */
  'setari.materiale_implicite': { cere: { id: string }; da: string; lucrare: false };
  /** Pornește sau oprește un modul, cu dependențele lui. */
  'setari.modul': { cere: { cheie: string; activ: boolean }; da: ToateSetarile; lucrare: false };
  /** Aplică profilul „simplu” sau „complet”. */
  'setari.profil': { cere: { nume: string }; da: ToateSetarile; lucrare: false };
  /** Setările și modulele revin la valorile implicite. */
  'setari.reseteaza': { cere: Record<string, never>; da: ToateSetarile; lucrare: false };
  /** Schimbă o setare. */
  'setari.seteaza': { cere: { cheie: string; valoare: unknown }; da: ToateSetarile; lucrare: false };
  /** Schema setărilor, valorile, modulele și profilul curent. */
  'setari.toate': { cere: Record<string, never>; da: ToateSetarile; lucrare: false };
}
