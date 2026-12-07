// Výběr více prvků najednou (rámečky, obrázky, náplasti): Shift+klik přidá nebo odebere
// prvek, tažení po prázdném místě vybere obdélníkem. Vybrané prvky jdou naráz posunout
// (tažením i šipkami), smazat, duplikovat a zamknout; každá akce je jeden krok Zpět.
//
// Výběr leží mimo ProseMirror (ten umí jen jeden souvislý výběr): editor je bez fokusu
// (navrh.js, zvlastniVyber = 'vice') a vybrané prvky mají třídu ve-vyberu. Pamatují se
// pozice uzlů nejvyšší úrovně, po každé transakci se přepočítají (mapuj).
//
// Zamčené prvky zůstanou při posunu na místě a smazat nejdou; obdélník je nevybere
// (jako jinde v grafických editorech), Shift+klik ano - kvůli hromadnému odemčení.

import { closeHistory } from 'prosemirror';
import { zNahore } from './schema.js';

const MM_NA_PX = 96 / 25.4;
const KROK_MM = 0.5;
const zaokrouhli = (x) => Math.round(x / KROK_MM) * KROK_MM;

export class VyberVice {
  // volby: view, stranka, meritko(), rozmer() -> { sirka, vyska } v mm, presah() v mm,
  //   priZmene() (po změně výběru), priTahu() (průběžně při tažení)
  constructor(volby) {
    this.v = volby;
    this.pozice = [];
    this.tah = null;
  }

  get view() { return this.v.view; }
  get aktivni() { return this.pozice.length > 1; }
  obsahuje(pos) { return this.pozice.includes(pos); }

  // Prvky výběru jako { pos, node, dom }.
  prvky() {
    const doc = this.view.state.doc;
    return this.pozice.map((pos) => ({ pos, node: doc.nodeAt(pos), dom: this.view.nodeDOM(pos) })).filter((p) => p.node);
  }

  // Může prvek do výběru? Podklad (sken) a kopie přes hřbet ne.
  static smi(node) {
    return !!node && ['ramecek', 'obrazek', 'tvar'].includes(node.type.name) && !node.attrs.podklad && !node.attrs.presah;
  }

  nastav(pozice) {
    this.pozice = [...new Set(pozice)].sort((a, b) => a - b);
    this.obnov();
    this.v.priZmene();
  }

  prepni(pos) {
    this.nastav(this.obsahuje(pos) ? this.pozice.filter((p) => p !== pos) : [...this.pozice, pos]);
  }

  zrus() {
    if (!this.pozice.length) return;
    this.pozice = [];
    this.obnov();
  }

  // Po transakci přepočítá pozice. Mapování pozic nestačí: změna atributů náplasti nebo
  // obrázku (atom) i její Zpět nahradí celý uzel, takže vypadá jako smazaný. Proto:
  // stejné prvky ve stejném pořadí (přesun, psaní, zámek, Zpět) -> stejné indexy;
  // přibyl nebo ubyl prvek -> mapování, smazané z výběru vypadnou.
  mapuj(tr) {
    if (!this.pozice.length || !tr.docChanged) return;
    const pred = tr.before, doc = tr.doc;
    const pozice = (d) => { const p = []; d.forEach((_, pos) => p.push(pos)); return p; };
    let nove;
    if (pred.childCount === doc.childCount && pozice(pred).every((_, i) => pred.child(i).type === doc.child(i).type)) {
      const stare = pozice(pred), ted = pozice(doc);
      nove = this.pozice.map((p) => ted[stare.indexOf(p)]);
    } else {
      nove = this.pozice.map((p) => { const r = tr.mapping.mapResult(p, 1); return r.deletedAfter ? null : r.pos; });
    }
    this.pozice = nove.filter((p) => p != null && VyberVice.smi(doc.nodeAt(p)) && doc.resolve(p).depth === 0);
    this.obnov();
  }

  obnov() {
    for (const d of this.v.stranka.querySelectorAll('.ve-vyberu')) d.classList.remove('ve-vyberu');
    if (!this.aktivni) return;
    for (const p of this.prvky()) if (p.dom) p.dom.classList.add('ve-vyberu');
  }

  // Obdélník (souřadnice obrazovky) -> pozice prvků, které do něj aspoň zčásti zasahují.
  vObdelniku(r) {
    const vysledek = [];
    this.view.state.doc.forEach((node, pos) => {
      if (!VyberVice.smi(node) || node.attrs.zamceno) return;
      const dom = this.view.nodeDOM(pos);
      if (!dom) return;
      const b = dom.getBoundingClientRect();
      if (b.left < r.right && r.left < b.right && b.top < r.bottom && r.top < b.bottom) vysledek.push(pos);
    });
    return vysledek;
  }

  // O kolik mm smí skupina: každý prvek nejdál `presah` za plátno (jako u jednoho prvku).
  omez(dx, dy, prvky) {
    const { sirka, vyska } = this.v.rozmer();
    const M = this.v.presah();
    for (const { node: { attrs: a } } of prvky) {
      dx = Math.min(Math.max(dx, -M - a.x), sirka + M - a.w - a.x);
      dy = Math.min(Math.max(dy, -M - a.y), vyska + M - a.h - a.y);
    }
    return [dx, dy];
  }

  pohyblive() {
    return this.prvky().filter((p) => !p.node.attrs.zamceno);
  }

  // Tažení celé skupiny. priKliku: co udělat, když se myš nepohnula (klik na prvek výběru).
  zacniTah(e, priKliku) {
    e.preventDefault();
    e.stopPropagation();
    const prvky = this.pohyblive();
    this.tah = { x0: e.clientX, y0: e.clientY, prvky, posunuto: false, priKliku, dx: 0, dy: 0 };
    const pohyb = (ev) => {
      const t = this.tah;
      const k = MM_NA_PX * this.v.meritko();
      const dx = (ev.clientX - t.x0) / k, dy = (ev.clientY - t.y0) / k;
      if (!t.posunuto && Math.hypot(dx, dy) * k < 3) return;
      t.posunuto = true;
      [t.dx, t.dy] = this.omez(zaokrouhli(dx), zaokrouhli(dy), t.prvky);
      for (const p of t.prvky) {
        p.dom.style.left = p.node.attrs.x + t.dx + 'mm';
        p.dom.style.top = p.node.attrs.y + t.dy + 'mm';
        p.dom.classList.add('tazeny');
      }
      this.v.priTahu();
    };
    const konec = (zrusit) => {
      window.removeEventListener('pointermove', pohyb);
      window.removeEventListener('pointerup', pustit);
      window.removeEventListener('keydown', esc, true);
      const t = this.tah;
      this.tah = null;
      for (const p of t.prvky) p.dom.classList.remove('tazeny');
      if (!t.posunuto) { if (!zrusit && t.priKliku) t.priKliku(); return; }
      if (zrusit || (!t.dx && !t.dy)) {
        for (const p of t.prvky) { p.dom.style.left = p.node.attrs.x + 'mm'; p.dom.style.top = p.node.attrs.y + 'mm'; }
        this.v.priTahu();
        return;
      }
      this.posun(t.dx, t.dy, t.prvky);
    };
    const pustit = () => konec(false);
    const esc = (ev) => { if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); konec(true); } };
    window.addEventListener('pointermove', pohyb);
    window.addEventListener('pointerup', pustit);
    window.addEventListener('keydown', esc, true);
  }

  // Posun o dx, dy mm jednou transakcí (tažení i šipky).
  posun(dx, dy, prvky = this.pohyblive()) {
    if (!prvky.length) return false;
    [dx, dy] = this.omez(dx, dy, prvky);
    if (!dx && !dy) return false;
    const tr = closeHistory(this.view.state.tr);
    for (const p of prvky) {
      const a = p.node.attrs;
      tr.setNodeMarkup(p.pos, null, { ...a, x: Math.round((a.x + dx) * 10) / 10, y: Math.round((a.y + dy) * 10) / 10 });
    }
    this.view.dispatch(tr);
    return true;
  }

  // Smaže odemčené prvky; vrátí počet zamčených, které zůstaly.
  smaz() {
    const prvky = this.prvky();
    const tr = closeHistory(this.view.state.tr);
    for (const p of [...prvky].reverse()) if (!p.node.attrs.zamceno) tr.delete(p.pos, p.pos + p.node.nodeSize);
    if (tr.docChanged) this.view.dispatch(tr);
    return prvky.filter((p) => p.node.attrs.zamceno).length;
  }

  // Zamkne všechny, nebo odemkne, když už jsou všechny zamčené.
  prepniZamek() {
    const prvky = this.prvky();
    const zamknout = !prvky.every((p) => p.node.attrs.zamceno);
    const tr = closeHistory(this.view.state.tr);
    for (const p of prvky) tr.setNodeMarkup(p.pos, null, { ...p.node.attrs, zamceno: zamknout });
    this.view.dispatch(tr);
  }

  vsechnyZamcene() {
    const prvky = this.prvky();
    return prvky.length > 0 && prvky.every((p) => p.node.attrs.zamceno);
  }

  // Kopie o 5 mm vedle, nahoře ve vrstvách ve stejném pořadí; vybrané jsou pak kopie.
  duplikuj() {
    const prvky = this.prvky().sort((a, b) => (a.node.attrs.z || 0) - (b.node.attrs.z || 0));
    if (!prvky.length) return;
    const tr = closeHistory(this.view.state.tr);
    const nove = [];
    for (const p of prvky) {
      const a = p.node.attrs;
      const kopie = p.node.type.create({ ...a, x: a.x + 5, y: a.y + 5, z: zNahore(tr.doc), zamceno: false }, p.node.content, p.node.marks);
      nove.push(tr.doc.content.size);
      tr.insert(tr.doc.content.size, kopie);
    }
    this.view.dispatch(tr);
    this.nastav(nove);
  }
}
