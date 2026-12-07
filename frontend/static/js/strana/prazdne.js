// Nápověda v prázdných odstavcích: šedé „Název písně“, „Autor“, „Sloka“… podle role
// stylu, jen v editoru (čtečka ani PDF dekorace nemají). Prázdná strana nebo šablona
// k vyplnění tak říká, co kam patří.
//
// Bez nápovědy jsou prázdné řádky v textu: oddělovač slok (prázdný řádek mezi texty -
// má styl následující sloky, třeba Refrén) a nový řádek za textem stejné role. U refrénu
// taky ne, když už v rámečku nějaký refrén je: tam šedě nabízí jeho kopii sloky.js.

import { Plugin, PluginKey, Decoration, DecorationSet } from 'prosemirror';

export const NAPOVEDY_PRAZDNYCH = { nadpis: 'Název písně', autor: 'Autor', sloka: 'Sloka', refren: 'Refrén', normalni: 'Text' };

export const klicPrazdnych = new PluginKey('prazdne');

function dekorace(doc, role) {
  const d = [];
  doc.forEach((ramecek, offR) => {
    if (ramecek.type.name !== 'ramecek' || ramecek.attrs.presah) return;
    let predchozi = null;
    let refren = false;
    ramecek.forEach((p, offP, i) => {
      const r = role(p.attrs.styl);
      if (p.type.name === 'odstavec' && p.content.size === 0) {
        const dalsi = i + 1 < ramecek.childCount ? ramecek.child(i + 1) : null;
        const zaTextem = predchozi && predchozi.content.size > 0;
        const oddelovac = zaTextem && ((dalsi && dalsi.content.size > 0) || role(predchozi.attrs.styl) === r);
        const text = NAPOVEDY_PRAZDNYCH[r];
        if (text && !oddelovac && !(r === 'refren' && refren)) {
          // Třída a text v atributu, kreslí CSS (::before) - ne vložený prvek: ten v prázdném
          // odstavci WebKit zacyklil při práci s výběrem (zasekl se celý editor).
          const od = offR + 1 + offP;
          d.push(Decoration.node(od, od + p.nodeSize, { class: 'ps-prazdny', 'data-napoveda': text }));
        }
      }
      if (r === 'refren' && p.content.size > 0) refren = true;
      predchozi = p;
    });
  });
  return DecorationSet.create(doc, d);
}

// role(styl) -> 'nadpis' | 'autor' | 'sloka' | 'refren' | 'normalni'
export function pluginPrazdnych({ role }) {
  return new Plugin({
    key: klicPrazdnych,
    state: {
      init: (_, state) => dekorace(state.doc, role),
      apply: (tr, stare) => (tr.docChanged || tr.getMeta(klicPrazdnych) ? dekorace(tr.doc, role) : stare.map(tr.mapping, tr.doc)),
    },
    props: { decorations: (state) => klicPrazdnych.getState(state) },
  });
}
