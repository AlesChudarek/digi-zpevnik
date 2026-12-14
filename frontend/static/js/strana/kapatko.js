// Kapátko: nabere barvu ze strany do pole barvy (podklad akordu, náplast, text…).
//
// U každého pole barvy v liště a panelu editoru je tlačítko s kapátkem. Po zapnutí je
// u kurzoru lupa se zvětšenými pixely kolem špičky, zaměřovačem a kódem barvy; klik
// barvu nabere, Esc (nebo pravé tlačítko) kapátko zruší.
//
// Barva se čte z původního obrázku (skenu) v plném rozlišení, ne z obrazovky - na ní je
// sken zmenšený a barvy rozmazané. Nabírá se průměr 3 × 3 pixely: papír skenu je zrnitý
// a jediný pixel bývá o kus tmavší nebo světlejší než okolí. Na náplasti a podkladu
// akordu je to jejich barva, jinde na straně bílá papíru. Nad písmenem textu nebo akordu
// je to barva písma (lupa pak ukáže jen tu barvu - text se nerastruje).
//
// Prvky se hledají podle polohy (jako prvkyPodBodem v navrh.js), ne podle toho, na co
// by šlo kliknout: zamčený sken klik propouští, a právě z něj se barva bere nejčastěji.

const LUPA_BUNEK = 11;            // lichý počet - prostřední buňka je pod špičkou
const LUPA_PX = 11;               // velikost jedné buňky v lupě
const PRUMER = 1;                 // 1 = průměr 3 × 3

const IKONA = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M19.4 4.6a2.1 2.1 0 0 0-3 0l-2.3 2.3-1-1-1.4 1.4 1 1L5 16v3h3l7.7-7.7 1 1 1.4-1.4-1-1 2.3-2.3a2.1 2.1 0 0 0 0-3z"/></svg>';

const hex = ([r, g, b]) => '#' + [r, g, b].map((x) => Math.round(x).toString(16).padStart(2, '0')).join('');
const zHex = (h) => {
  const m = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(h || '');
  return m ? m.slice(1).map((x) => parseInt(x, 16)) : [255, 255, 255];
};

// Pixely obrázků: jednou na adresu (sken mívá ~2000 px, čte se celý).
const pixely = new Map();
function pixelyObrazku(img) {
  const src = img.currentSrc || img.src;
  if (pixely.has(src)) return pixely.get(src);
  let data = null;
  try {
    if (img.complete && img.naturalWidth) {
      const c = document.createElement('canvas');
      c.width = img.naturalWidth;
      c.height = img.naturalHeight;
      const g = c.getContext('2d', { willReadFrequently: true });
      g.drawImage(img, 0, 0);
      data = { w: c.width, h: c.height, d: g.getImageData(0, 0, c.width, c.height).data };
    }
  } catch (_) { data = null; /* obrázek z cizího webu - barvu z něj číst nejde */ }
  if (data) pixely.set(src, data);
  return data;
}

function pixel(p, x, y) {
  const cx = Math.min(p.w - 1, Math.max(0, x)), cy = Math.min(p.h - 1, Math.max(0, y));
  const i = (cy * p.w + cx) * 4;
  // Průhledný pixel (PNG) leží na bílém papíru.
  const a = p.d[i + 3] / 255;
  return [p.d[i] * a + 255 * (1 - a), p.d[i + 1] * a + 255 * (1 - a), p.d[i + 2] * a + 255 * (1 - a)];
}

// Bod obrazovky v osách prvku (i otočeného): [x, y] v CSS px prvku, nebo null mimo něj.
// k = měřítko strany (CSS px prvku -> px obrazovky).
// Rozměr prvku v CSS px přesně z jeho stylu v mm - offsetWidth zaokrouhluje na celé
// pixely a bod na kraji prvku by pak padl mimo (WebKit posílá celé souřadnice myši).
const MM_NA_PX = 96 / 25.4;
const rozmer = (dom) => [parseFloat(dom.style.width) * MM_NA_PX || dom.offsetWidth, parseFloat(dom.style.height) * MM_NA_PX || dom.offsetHeight];

function vPrvku(dom, x, y, k) {
  const r = dom.getBoundingClientRect();
  const [w, h] = rozmer(dom);
  if (!w || !h) return null;
  const uhel = -(parseFloat(dom.dataset.otoceni) || 0) * Math.PI / 180;
  const dx = (x - (r.left + r.right) / 2) / k, dy = (y - (r.top + r.bottom) / 2) / k;
  const lx = dx * Math.cos(uhel) - dy * Math.sin(uhel) + w / 2, ly = dx * Math.sin(uhel) + dy * Math.cos(uhel) + h / 2;
  return lx >= 0 && ly >= 0 && lx <= w && ly <= h ? [lx, ly] : null;
}

const zRgb = (c) => { const m = (c || '').match(/[\d.]+/g); return m && m.length >= 3 ? m.slice(0, 3).map(Number) : null; };

// Písmeno textu nebo akord pod bodem: jeho barva, nebo null. Rámeček textu bývá přes celou
// stranu a průhledný, proto se bere jen bod přímo na písmenu (obdélník znaku), ne prázdné
// místo v odstavci.
function pismenoPodBodem(stranka, x, y) {
  const vrstva = document.querySelector('.kapatko-vrstva');
  const pe = vrstva ? vrstva.style.pointerEvents : null;
  if (vrstva) vrstva.style.pointerEvents = 'none';
  try {
    const nahore = document.elementsFromPoint(x, y).find((e) => stranka.contains(e) && e !== stranka);
    if (!nahore) return null;
    const akord = nahore.closest('.akord');
    if (akord) return zRgb(getComputedStyle(akord).color);
    if (nahore.closest('.ps-tvar, .ps-obrazek, .ps-volny-akord') || !nahore.closest('.ps-ramecek')) return null;
    let uzel = null, off = 0;
    if (document.caretPositionFromPoint) { const c = document.caretPositionFromPoint(x, y); if (c) { uzel = c.offsetNode; off = c.offset; } }
    else if (document.caretRangeFromPoint) { const c = document.caretRangeFromPoint(x, y); if (c) { uzel = c.startContainer; off = c.startOffset; } }
    if (!uzel || uzel.nodeType !== 3 || !stranka.contains(uzel)) return null;
    const r = document.createRange();
    for (const i of [off - 1, off]) {
      if (i < 0 || i >= uzel.length || /\s/.test(uzel.data[i])) continue;
      r.setStart(uzel, i);
      r.setEnd(uzel, i + 1);
      for (const b of r.getClientRects()) {
        if (x >= b.left && x <= b.right && y >= b.top && y <= b.bottom) return zRgb(getComputedStyle(uzel.parentElement).color);
      }
    }
    return null;
  } finally {
    if (vrstva) vrstva.style.pointerEvents = pe;
  }
}

// Co je na straně pod bodem: { img, px, py } (pixel obrázku), { barva }, nebo null mimo stranu.
function podBodem(stranka, x, y, k) {
  const s = stranka.getBoundingClientRect();
  if (x < s.left || x > s.right || y < s.top || y > s.bottom) return null;
  const pismo = pismenoPodBodem(stranka, x, y);
  if (pismo) return { barva: pismo };
  const prvky = [...stranka.querySelectorAll('.stranka-obsah > .ps-obrazek, .stranka-obsah > .ps-tvar, .stranka-obsah > .ps-volny-akord.s-pozadim')];
  // Odshora dolů: vyšší z-index, při shodě později v dokumentu.
  const vrstva = (o) => parseInt(o.style.zIndex, 10) || 0;
  prvky.forEach((o, i) => { o._poradi = i; });
  prvky.sort((a, b) => vrstva(b) - vrstva(a) || b._poradi - a._poradi);
  for (const o of prvky) {
    if (o.classList.contains('ps-tvar')) {
      const poly = o.querySelector('polygon');
      const svg = poly && poly.ownerSVGElement;
      if (!svg) continue;
      const bod = svg.createSVGPoint();
      bod.x = x;
      bod.y = y;
      if (poly.isPointInFill(bod.matrixTransform(svg.getScreenCTM().inverse()))) return { barva: zHex(poly.getAttribute('fill')) };
      continue;
    }
    const l = vPrvku(o, x, y, k);
    if (!l) continue;
    if (o.classList.contains('ps-volny-akord')) return { barva: zHex(o.dataset.barva) };
    const img = o.querySelector('img');
    const p = img && pixelyObrazku(img);
    if (!p) continue;
    const [w, h] = rozmer(o);
    return { p, px: Math.floor(l[0] / w * p.w), py: Math.floor(l[1] / h * p.h) };
  }
  return { barva: [255, 255, 255] };
}

// Barva pod bodem (průměr 3 × 3 pixely obrázku) a buňky lupy.
export function vzorek(stranka, x, y, k) {
  const co = podBodem(stranka, x, y, k);
  if (!co) return null;
  const pul = (LUPA_BUNEK - 1) / 2;
  const bunky = [];
  if (co.p) {
    for (let j = -pul; j <= pul; j++) for (let i = -pul; i <= pul; i++) bunky.push(pixel(co.p, co.px + i, co.py + j));
    const soucet = [0, 0, 0];
    let n = 0;
    for (let j = -PRUMER; j <= PRUMER; j++) for (let i = -PRUMER; i <= PRUMER; i++) {
      const c = pixel(co.p, co.px + i, co.py + j);
      soucet[0] += c[0]; soucet[1] += c[1]; soucet[2] += c[2]; n += 1;
    }
    return { barva: hex(soucet.map((v) => v / n)), bunky };
  }
  for (let k = 0; k < LUPA_BUNEK * LUPA_BUNEK; k++) bunky.push(co.barva);
  return { barva: hex(co.barva), bunky };
}

class Kapatko {
  constructor(stranka, meritko) {
    this.stranka = stranka;
    this.meritko = meritko;
    this.vrstva = document.createElement('div');
    this.vrstva.className = 'kapatko-vrstva';
    this.lupa = document.createElement('div');
    this.lupa.className = 'kapatko-lupa';
    this.platno = document.createElement('canvas');
    this.platno.width = this.platno.height = LUPA_BUNEK * LUPA_PX;
    this.kod = document.createElement('span');
    this.kod.className = 'kapatko-kod';
    this.lupa.append(this.platno, this.kod);
    this.vrstva.appendChild(this.lupa);
    this.pole = null;
    this.vrstva.addEventListener('pointermove', (e) => this.pohyb(e));
    this.vrstva.addEventListener('pointerdown', (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (e.button !== 0) { this.zavri(); return; }
      const v = vzorek(this.stranka, e.clientX, e.clientY, this.meritko());
      if (!v) return;           // mimo stranu nic nenabere (klik do šedé plochy kapátko nezavře)
      this.nastav(v.barva);
    });
    this.vrstva.addEventListener('contextmenu', (e) => { e.preventDefault(); this.zavri(); });
    this._esc = (e) => { if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); this.zavri(); } };
  }

  otevri(pole, e) {
    this.pole = pole;
    document.body.appendChild(this.vrstva);
    window.addEventListener('keydown', this._esc, true);
    if (e) this.pohyb(e);
  }

  zavri() {
    this.vrstva.remove();
    window.removeEventListener('keydown', this._esc, true);
    this.pole = null;
  }

  // Do pole jako by barvu vybral uživatel: input (náhled) i change (uložení).
  nastav(barva) {
    const pole = this.pole;
    this.zavri();
    if (!pole) return;
    pole.value = barva;
    pole.dispatchEvent(new Event('input', { bubbles: true }));
    pole.dispatchEvent(new Event('change', { bubbles: true }));
  }

  pohyb(e) {
    const v = vzorek(this.stranka, e.clientX, e.clientY, this.meritko());
    const g = this.platno.getContext('2d');
    g.clearRect(0, 0, this.platno.width, this.platno.height);
    this.lupa.classList.toggle('mimo', !v);
    if (v) {
      v.bunky.forEach((c, k) => {
        g.fillStyle = `rgb(${c[0]},${c[1]},${c[2]})`;
        g.fillRect((k % LUPA_BUNEK) * LUPA_PX, Math.floor(k / LUPA_BUNEK) * LUPA_PX, LUPA_PX, LUPA_PX);
      });
      // Zaměřovač: prostřední buňka.
      const st = (LUPA_BUNEK - 1) / 2 * LUPA_PX;
      g.lineWidth = 2;
      g.strokeStyle = '#fff';
      g.strokeRect(st - 1, st - 1, LUPA_PX + 2, LUPA_PX + 2);
      g.strokeStyle = '#000';
      g.lineWidth = 1;
      g.strokeRect(st - 2.5, st - 2.5, LUPA_PX + 5, LUPA_PX + 5);
      this.kod.textContent = v.barva;
    } else this.kod.textContent = 'mimo stranu';
    // Lupa vpravo dole od kurzoru, u okraje okna na druhou stranu.
    const d = LUPA_BUNEK * LUPA_PX + 30;
    const x = e.clientX + 24 + d > window.innerWidth ? e.clientX - 24 - d : e.clientX + 24;
    const y = e.clientY + 24 + d > window.innerHeight ? e.clientY - 24 - d : e.clientY + 24;
    this.lupa.style.transform = `translate(${x}px, ${y}px)`;
  }
}

// Tlačítka kapátka k polím barvy uvnitř `kontejnery`. Barevné pole v ikoně (barva textu)
// je schované pod ikonou - tlačítko jde až za ni.
export function napojKapatka(stranka, meritko, kontejnery) {
  const kapatko = new Kapatko(stranka, meritko);
  for (const k of kontejnery) {
    for (const pole of k.querySelectorAll('input[type="color"]')) {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'kapatko';
      b.innerHTML = IKONA;
      b.setAttribute('aria-label', 'Kapátko: nabrat barvu ze strany');
      b.dataset.napoveda = 'Kapátko: nabrat barvu ze strany (i ze skenu). Esc zruší.';
      // Fokus zůstane v editoru (barva textu se použije na označený text).
      b.addEventListener('mousedown', (e) => e.preventDefault());
      b.addEventListener('click', (e) => {
        e.preventDefault();
        e.stopPropagation();
        kapatko.otevri(pole, e);
      });
      const ikona = pole.closest('label.ikona');
      (ikona || pole).after(b);
    }
  }
  return kapatko;
}
