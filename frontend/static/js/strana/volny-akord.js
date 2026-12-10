// Volný akord: akord, který není vázaný na text a leží kdekoli na straně. Hlavní použití
// je sken písně: přes původní akord se táhne obdélník, vznikne bílý podklad (zakryje ho)
// a nad ním nový akord - ten jde transponovat a řídí se vzhledem akordů ze šablony.
//
// - Nástroj Akord: klik na písmeno v textu vloží akord k písmenu (akord-uzel.js), klik
//   nebo tažení jinde vloží volný akord. Volba „S podkladem“ a barva podkladu jsou
//   v liště nástroje a platí pro další akordy; u vybraného volného akordu mění ten.
// - Bez podkladu obdélník jen obepíná akord (po přepsání se mu přizpůsobí), s podkladem
//   má velikost z tahu a mění se úchyty.
// - Při tažení se přichytí na výšku ostatních volných akordů (Shift ne), více vybraných
//   srovná Zarovnat na výšku.
//
// Prvek sám (tažení, úchyty, zámek, otočení) je PrvekView z ramecky.js.

import { Plugin, NodeSelection, closeHistory } from 'prosemirror';
import { schema, zNahore } from './schema.js';

const MM_NA_PX = 96 / 25.4;
const KLIK_PX = 4;                // menší pohyb je klik, ne tah
const PRICHYT_PX = 6;             // přichycení na výšku jiného akordu (na obrazovce)
const r1 = (x) => Math.round(x * 10) / 10;
// Výška při přichycení a zarovnání na setiny - středy pak sedí přesně, ne jen na 0,1 mm.
const r2 = (x) => Math.round(x * 100) / 100;

const jeVolny = (n) => !!n && n.type === schema.nodes.volnyAkord;

// Rozměr akordu `n` v mm podle písma, kterým se kreslí akordy na straně (vel v %).
// Měří se plátnem, ať jde obdélník spočítat dřív, než se akord vykreslí.
const platno = document.createElement('canvas').getContext('2d');
export function rozmerAkordu(stranka, n, vel) {
  const st = getComputedStyle(stranka);
  const velikostPt = parseFloat(st.getPropertyValue('--velikost-akordu')) || 9;
  const px = velikostPt * (96 / 72) * ((vel || 100) / 100);
  const pismo = st.getPropertyValue('--pismo-akordu').trim() || 'sans-serif';
  const vaha = st.getPropertyValue('--vaha-akordu').trim() || '700';
  platno.font = `${vaha} ${px}px ${pismo}, sans-serif`;
  const sirka = platno.measureText(n || 'M').width;
  return { w: (sirka + px * 0.3) / MM_NA_PX, h: (px * 1.3) / MM_NA_PX };
}

// Obdélník bez podkladu obepíná akord: po přepsání nebo změně velikosti se přizpůsobí,
// střed zůstane.
export function obepni(stranka, a) {
  if (a.pozadi) return a;
  const { w, h } = rozmerAkordu(stranka, a.n, a.vel);
  const cx = a.x + a.w / 2, cy = a.y + a.h / 2;
  return { ...a, x: r1(cx - w / 2), y: r1(cy - h / 2), w: r1(w), h: r1(h) };
}

export class VolneAkordy {
  // volby: obal (vrstva pro pole a vodítko), stranka, meritko(), rezimAkordu(),
  // podklad() -> { pozadi, barva } pro nové akordy, poZmene()
  constructor(volby) {
    this.v = volby;
    this.view = null;
    this.upravovany = null;       // pozice akordu s otevřeným polem
    this.novy = false;

    this.pole = document.createElement('input');
    this.pole.className = 'akord-pole';
    this.pole.type = 'text';
    this.pole.hidden = true;
    this.pole.spellcheck = false;
    this.pole.autocomplete = 'off';
    this.pole.setAttribute('aria-label', 'Volný akord');
    volby.obal.appendChild(this.pole);
    this.pole.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') { e.preventDefault(); this.potvrd(); }
      else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); this.zrus(); }
    });
    this.pole.addEventListener('input', () => { this.pole.style.width = `calc(${Math.max(3, this.pole.value.length + 1)}ch + 10px)`; });
    this.pole.addEventListener('blur', () => { if (!this.pole.hidden) this.potvrd({ vratFokus: false }); });

    // Vodítko přichycení: vodorovná čára přes stranu.
    this.voditko = document.createElement('div');
    this.voditko.className = 'voditko-akordu';
    this.voditko.hidden = true;
    volby.obal.appendChild(this.voditko);

    this.nahled = document.createElement('div');
    this.nahled.className = 'nahled-volneho-akordu';
    this.nahled.hidden = true;
    volby.stranka.appendChild(this.nahled);

    // Před ostatními ovladači strany (obal je nad stranou, zachytává dřív).
    volby.obal.addEventListener('pointerdown', (e) => this.stisk(e), true);
  }

  pripoj(view) { this.view = view; }

  mm(e) {
    const r = this.v.stranka.getBoundingClientRect();
    const k = MM_NA_PX * this.v.meritko();
    return [(e.clientX - r.left) / k, (e.clientY - r.top) / k];
  }

  // Nástroj Akord mimo text: klik nebo tah vloží volný akord.
  stisk(e) {
    if (e.button !== 0 || !this.v.rezimAkordu() || !this.view) return;
    const t = e.target;
    if (!this.v.stranka.contains(t)) return;
    // Text (akord k písmenu), existující akordy, úchyty a ovládání si klik nechají.
    if (t.closest('.ps-p, .akord-kotva, .ps-volny-akord, .ps-uchyty, .ps-zamek, .ps-cislo-strany, .ps-prvek-lista')) return;
    e.preventDefault();
    e.stopPropagation();
    if (this.upravovany != null) this.potvrd({ vratFokus: false });
    const [x0, y0] = this.mm(e);
    const sx = e.clientX, sy = e.clientY;
    let tazeno = false;
    const obdelnik = (ev) => {
      const [x1, y1] = this.mm(ev);
      return { x: Math.min(x0, x1), y: Math.min(y0, y1), w: Math.abs(x1 - x0), h: Math.abs(y1 - y0) };
    };
    const pohyb = (ev) => {
      if (!tazeno && Math.hypot(ev.clientX - sx, ev.clientY - sy) < KLIK_PX) return;
      tazeno = true;
      const o = obdelnik(ev);
      Object.assign(this.nahled.style, { left: o.x + 'mm', top: o.y + 'mm', width: o.w + 'mm', height: o.h + 'mm' });
      this.nahled.hidden = false;
    };
    const konec = (ev) => {
      window.removeEventListener('pointermove', pohyb);
      window.removeEventListener('pointerup', konec);
      this.nahled.hidden = true;
      const { pozadi, barva } = this.v.podklad();
      let a;
      if (tazeno) {
        const o = obdelnik(ev);
        a = { x: r1(o.x), y: r1(o.y), w: Math.max(r1(o.w), 1), h: Math.max(r1(o.h), 1), pozadi, barva };
        // Tah bez podkladu: akord doprostřed taženého obdélníku, obdélník ho pak obepne.
      } else {
        const { w, h } = rozmerAkordu(this.v.stranka, 'Ami', null);
        a = { x: r1(x0 - w / 2), y: r1(y0 - h / 2), w: r1(w), h: r1(h), pozadi, barva };
      }
      this.vloz(a);
    };
    window.addEventListener('pointermove', pohyb);
    window.addEventListener('pointerup', konec);
  }

  // Nový akord je do pojmenování mimo historii (jako akord v textu): Zpět po vložení
  // nenechá prázdný akord, pojmenovaný je jeden krok.
  vloz(attrs) {
    const view = this.view;
    const pos = view.state.doc.content.size;
    const tr = view.state.tr.insert(pos, schema.nodes.volnyAkord.create({ ...attrs, n: '', z: zNahore(view.state.doc) }))
      .setMeta('addToHistory', false);
    tr.setSelection(NodeSelection.create(tr.doc, pos));
    view.dispatch(tr);
    this.otevri(pos, null, true);
  }

  otevri(pos, prvniZnak = null, novy = false) {
    const node = this.view.state.doc.nodeAt(pos);
    if (!jeVolny(node)) return;
    this.upravovany = pos;
    this.novy = novy;
    this.pole.value = prvniZnak != null ? prvniZnak : node.attrs.n;
    this.pole.hidden = false;
    this.umisti();
    this.pole.dispatchEvent(new Event('input'));
    this.pole.focus();
    if (prvniZnak == null) this.pole.select();
  }

  umisti() {
    if (this.upravovany == null) return;
    const dom = this.view.nodeDOM(this.upravovany);
    const akord = dom && dom.querySelector('.akord');
    if (!akord) return;
    const r = akord.getBoundingClientRect();
    const o = this.v.obal.getBoundingClientRect();
    const st = getComputedStyle(akord);
    this.pole.style.left = (r.left - o.left - 4) + 'px';
    this.pole.style.top = (r.top - o.top - 3) + 'px';
    this.pole.style.font = `${st.fontWeight} ${parseFloat(st.fontSize) * this.v.meritko()}px ${st.fontFamily}`;
    this.pole.style.color = st.color;
  }

  zavri() {
    this.upravovany = null;
    this.novy = false;
    this.pole.hidden = true;
  }

  // Zapíše pole. Prázdné pole akord smaže (nový i pojmenovaný).
  potvrd({ vratFokus = true } = {}) {
    const pos = this.upravovany;
    if (pos == null) return;
    const hodnota = this.pole.value.trim();
    const novy = this.novy;
    this.zavri();
    const view = this.view;
    const node = view.state.doc.nodeAt(pos);
    if (!jeVolny(node)) return;
    if (novy) {
      view.dispatch(view.state.tr.delete(pos, pos + node.nodeSize).setMeta('addToHistory', false));
      if (hodnota) {
        const attrs = obepni(this.v.stranka, { ...node.attrs, n: hodnota });
        const tr = closeHistory(view.state.tr).insert(pos, schema.nodes.volnyAkord.create(attrs));
        tr.setSelection(NodeSelection.create(tr.doc, pos));
        view.dispatch(tr);
      }
    } else if (!hodnota) {
      view.dispatch(closeHistory(view.state.tr).delete(pos, pos + node.nodeSize));
    } else if (hodnota !== node.attrs.n) {
      const tr = closeHistory(view.state.tr).setNodeMarkup(pos, null, obepni(this.v.stranka, { ...node.attrs, n: hodnota }));
      tr.setSelection(NodeSelection.create(tr.doc, pos));
      view.dispatch(tr);
    }
    if (vratFokus) view.focus();
    this.v.poZmene();
  }

  zrus() {
    const pos = this.upravovany;
    const novy = this.novy;
    this.zavri();
    const view = this.view;
    const node = pos != null ? view.state.doc.nodeAt(pos) : null;
    if (novy && jeVolny(node)) view.dispatch(view.state.tr.delete(pos, pos + node.nodeSize).setMeta('addToHistory', false));
    view.focus();
  }

  // Přichycení při tažení (PrvekView): střed akordu na střed jiného volného akordu, když
  // je blízko. Vrací novou y; nove = null jen schová vodítko.
  prichyt(prvekView, nove, vypnout = false) {
    if (!nove || vypnout || nove.otoceni) { this.voditko.hidden = true; return nove ? nove.y : null; }
    const k = MM_NA_PX * this.v.meritko();
    const stred = nove.y + nove.h / 2;
    const vlastni = prvekView.getPos();
    let nej = null;
    this.view.state.doc.forEach((n, pos) => {
      if (!jeVolny(n) || pos === vlastni || n.attrs.otoceni) return;
      const c = n.attrs.y + n.attrs.h / 2;
      if (Math.abs(c - stred) * k < PRICHYT_PX && (nej == null || Math.abs(c - stred) < Math.abs(nej - stred))) nej = c;
    });
    if (nej == null) { this.voditko.hidden = true; return nove.y; }
    const s = this.v.stranka.getBoundingClientRect(), o = this.v.obal.getBoundingClientRect();
    Object.assign(this.voditko.style, { left: (s.left - o.left) + 'px', width: s.width + 'px', top: (s.top - o.top + nej * k) + 'px' });
    this.voditko.hidden = false;
    return r2(nej - nove.h / 2);
  }
}

// Více vybraných volných akordů na jednu výšku: podle akordu nejvíc vlevo (začátek řádku).
// Zamčené zůstanou. Vrací počet posunutých, nebo null, když nejsou aspoň dva akordy.
export function zarovnejNaVysku(view, prvky) {
  const akordy = prvky.filter((p) => jeVolny(p.node));
  if (akordy.length < 2) return null;
  const vzor = akordy.reduce((a, b) => (b.node.attrs.x < a.node.attrs.x ? b : a));
  const stred = vzor.node.attrs.y + vzor.node.attrs.h / 2;
  let tr = closeHistory(view.state.tr), posunuto = 0;
  for (const p of akordy) {
    const a = p.node.attrs;
    if (a.zamceno || p === vzor) continue;
    const y = r2(stred - a.h / 2);
    if (y !== a.y) { tr = tr.setNodeMarkup(p.pos, null, { ...a, y }); posunuto += 1; }
  }
  if (posunuto) view.dispatch(tr);
  return posunuto;
}

export const pocetVolnych = (prvky) => prvky.filter((p) => jeVolny(p.node)).length;

// Klávesy nad vybraným volným akordem: Enter / F2 otevře pole, písmeno ho začne přepisovat
// (jinak by ho ProseMirror nahradil textem v novém rámečku).
export function pluginVolnychAkordu(akordy) {
  return new Plugin({
    props: {
      handleKeyDown(view, e) {
        const sel = view.state.selection;
        if (!(sel instanceof NodeSelection) || !jeVolny(sel.node)) return false;
        if (e.key === 'Enter' || e.key === 'F2') { akordy.otevri(sel.from); return true; }
        if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) { akordy.otevri(sel.from, e.key); return true; }
        return false;
      },
    },
    view: () => ({ update: () => akordy.umisti() }),
  });
}
