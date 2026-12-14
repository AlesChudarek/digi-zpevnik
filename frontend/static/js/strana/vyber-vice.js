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
//
// Kolem výběru je společný rámeček: rohy zvětší / zmenší všechno ve stejném poměru
// (protější roh drží), kolečko pod ním otočí vše kolem společného středu. Zvětšují se
// rámečky, obrázky a náplasti - písmo ne (velikost písma patří stylům odstavců, text se
// do většího rámečku jen jinak zalomí).

import { closeHistory } from 'prosemirror';
import { zNahore, zmenaZamku } from './schema.js';

const MM_NA_PX = 96 / 25.4;
const KROK_MM = 0.5;
const MIN_MM = 8;          // nejmenší rámeček a obrázek (jako ramecky.js)
const zaokrouhli = (x) => Math.round(x / KROK_MM) * KROK_MM;
const r1 = (x) => Math.round(x * 10) / 10;

// Ohraničení prvků (i otočených) v mm: { x, y, w, h }.
function ohraniceni(atributy) {
  let x1 = Infinity, y1 = Infinity, x2 = -Infinity, y2 = -Infinity;
  for (const a of atributy) {
    const u = (a.otoceni || 0) * Math.PI / 180, c = Math.abs(Math.cos(u)), s = Math.abs(Math.sin(u));
    const ex = a.w / 2 * c + a.h / 2 * s, ey = a.w / 2 * s + a.h / 2 * c;
    const cx = a.x + a.w / 2, cy = a.y + a.h / 2;
    x1 = Math.min(x1, cx - ex); x2 = Math.max(x2, cx + ex);
    y1 = Math.min(y1, cy - ey); y2 = Math.max(y2, cy + ey);
  }
  return { x: x1, y: y1, w: x2 - x1, h: y2 - y1 };
}

// Prvek otočený o `uhel` stupňů kolem bodu g (mm).
function otocKolem(a, g, uhel) {
  const u = uhel * Math.PI / 180, cos = Math.cos(u), sin = Math.sin(u);
  const dx = a.x + a.w / 2 - g[0], dy = a.y + a.h / 2 - g[1];
  const cx = g[0] + dx * cos - dy * sin, cy = g[1] + dx * sin + dy * cos;
  let o = r1(((((a.otoceni || 0) + uhel) % 360) + 540) % 360 - 180);
  if (o === -180) o = 180;
  return { ...a, x: r1(cx - a.w / 2), y: r1(cy - a.h / 2), otoceni: o };
}

// Prvek zvětšený k-krát od bodu kotva (mm); otočení zůstává.
function zvetsiOd(a, kotva, k) {
  const w = r1(a.w * k), h = r1(a.h * k);
  const cx = kotva[0] + (a.x + a.w / 2 - kotva[0]) * k, cy = kotva[1] + (a.y + a.h / 2 - kotva[1]) * k;
  return { ...a, x: r1(cx - w / 2), y: r1(cy - h / 2), w, h };
}

export class VyberVice {
  // volby: view, stranka, meritko(), rozmer() -> { sirka, vyska } v mm, presah() v mm,
  //   vrstvaUchytu() (vrstva nad stranou pro rámeček skupiny),
  //   priZmene() (po změně výběru), priTahu() (průběžně při tažení)
  constructor(volby) {
    this.v = volby;
    this.pozice = [];
    this.tah = null;
    this.skupina = null;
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
    return !!node && ['ramecek', 'obrazek', 'tvar', 'volnyAkord'].includes(node.type.name) && !node.attrs.podklad && !node.attrs.presah;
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
    if (this.aktivni) for (const p of this.prvky()) if (p.dom) p.dom.classList.add('ve-vyberu');
    this.kresliSkupinu();
  }

  // Rámeček skupiny kolem odemčených prvků výběru (b: jiné ohraničení během tahu).
  kresliSkupinu(b = null) {
    const prvky = this.aktivni ? this.pohyblive() : [];
    if (!prvky.length) { if (this.skupina) this.skupina.hidden = true; return; }
    const d = this.ramSkupiny();
    b = b || ohraniceni(prvky.map((p) => p.node.attrs));
    d.hidden = false;
    Object.assign(d.style, { left: b.x + 'mm', top: b.y + 'mm', width: b.w + 'mm', height: b.h + 'mm', transform: '' });
  }

  ramSkupiny() {
    if (this.skupina && this.skupina.isConnected) return this.skupina;
    const d = document.createElement('div');
    d.className = 'ps-uchyty ps-skupina';
    d.contentEditable = 'false';
    d.innerHTML = '<div class="ps-otoc-stopka"></div>'
      + ['nw', 'ne', 'se', 'sw'].map((u) => `<div class="ps-uchyt ps-uchyt-roh ps-uchyt-${u}" data-uchyt="${u}" title="Zvětšit nebo zmenšit vybrané (písmo zůstane)"></div>`).join('')
      + '<div class="ps-uchyt ps-uchyt-otoc" data-uchyt="otoc" title="Otočit vybrané (se Shiftem po 15°)"><svg viewBox="0 0 24 24"><path d="M20 12a8 8 0 1 1-2.34-5.66"/><path d="M20 4v5h-5"/></svg></div>';
    d.addEventListener('pointerdown', (e) => {
      const u = e.target.closest('[data-uchyt]');
      if (u && e.button === 0) this.zacniUpravu(e, u.dataset.uchyt);
    });
    this.v.vrstvaUchytu().appendChild(d);
    this.skupina = d;
    return d;
  }

  // Otočení (u = 'otoc') nebo změna velikosti za roh (nw, ne, se, sw) celé skupiny.
  zacniUpravu(e, u) {
    e.preventDefault();
    e.stopPropagation();
    const prvky = this.pohyblive();
    if (!prvky.length) return;
    const puvodni = prvky.map((p) => p.node.attrs);
    const b = ohraniceni(puvodni);
    const r = this.skupina.getBoundingClientRect();
    const k = MM_NA_PX * this.v.meritko();
    const stred = [(r.left + r.right) / 2, (r.top + r.bottom) / 2];
    const g = [b.x + b.w / 2, b.y + b.h / 2];
    // Kotva = protější roh, roh = tažený roh (mm).
    const roh = [u.includes('w') ? b.x : b.x + b.w, u.includes('n') ? b.y : b.y + b.h];
    const kotva = [u.includes('w') ? b.x + b.w : b.x, u.includes('n') ? b.y + b.h : b.y];
    // Nejmenší poměr: žádný prvek pod svou nejmenší velikost.
    const kMin = Math.max(...prvky.map((p) => {
      const m = p.node.type.name === 'tvar' ? 0.2 : MIN_MM;
      return Math.max(m / p.node.attrs.w, m / p.node.attrs.h);
    }), 0.01);
    let nove = null;
    const pohyb = (ev) => {
      if (u === 'otoc') {
        let uhel = Math.atan2(ev.clientY - stred[1], ev.clientX - stred[0]) * 180 / Math.PI - 90;
        if (ev.shiftKey) uhel = Math.round(uhel / 15) * 15;
        else if (Math.abs(uhel - Math.round(uhel / 90) * 90) < 4) uhel = Math.round(uhel / 90) * 90;
        uhel = Math.round(uhel * 10) / 10;
        nove = puvodni.map((a) => otocKolem(a, g, uhel));
        this.skupina.style.transform = `rotate(${uhel}deg)`;
      } else {
        const px = b.x + (ev.clientX - r.left) / k, py = b.y + (ev.clientY - r.top) / k;
        const dx = roh[0] - kotva[0], dy = roh[1] - kotva[1];
        const kk = Math.max(((px - kotva[0]) * dx + (py - kotva[1]) * dy) / (dx * dx + dy * dy), kMin);
        nove = puvodni.map((a) => zvetsiOd(a, kotva, kk));
        this.kresliSkupinu(ohraniceni(nove));
      }
      prvky.forEach((p, i) => p.dom.prvekView?.nastav(nove[i]));
      this.v.priTahu();
    };
    const konec = (zrusit) => {
      window.removeEventListener('pointermove', pohyb);
      window.removeEventListener('pointerup', pustit);
      window.removeEventListener('keydown', esc, true);
      if (zrusit || !nove) {
        prvky.forEach((p) => p.dom.prvekView?.nastav());
        this.kresliSkupinu();
        this.v.priTahu();
        return;
      }
      const tr = closeHistory(this.view.state.tr);
      prvky.forEach((p, i) => tr.setNodeMarkup(p.pos, null, nove[i]));
      this.view.dispatch(tr);
    };
    const pustit = () => konec(false);
    const esc = (ev) => { if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); konec(true); } };
    window.addEventListener('pointermove', pohyb);
    window.addEventListener('pointerup', pustit);
    window.addEventListener('keydown', esc, true);
  }

  // Obdélník (souřadnice obrazovky) -> pozice prvků celých uvnitř, s `dotyk` i těch,
  // které do něj zasahují aspoň zčásti.
  vObdelniku(r, dotyk = false) {
    const vysledek = [];
    this.view.state.doc.forEach((node, pos) => {
      if (!VyberVice.smi(node) || node.attrs.zamceno) return;
      const dom = this.view.nodeDOM(pos);
      if (!dom) return;
      const b = dom.getBoundingClientRect();
      const zasah = dotyk ? b.left < r.right && r.left < b.right && b.top < r.bottom && r.top < b.bottom
        : b.left >= r.left && b.right <= r.right && b.top >= r.top && b.bottom <= r.bottom;
      if (zasah) vysledek.push(pos);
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
    const b = prvky.length ? ohraniceni(prvky.map((p) => p.node.attrs)) : null;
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
      if (b) this.kresliSkupinu({ ...b, x: b.x + t.dx, y: b.y + t.dy });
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
        this.kresliSkupinu();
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
    for (const p of prvky) tr.setNodeMarkup(p.pos, null, { ...p.node.attrs, ...zmenaZamku(p.node.attrs, zamknout) });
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
