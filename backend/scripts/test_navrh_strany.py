#!/usr/bin/env python3
"""Přejímací test editoru navržené strany (TODO bod 11, krok 1): akordy ukotvené ke znaku.

Měří v Chromiu, Firefoxu i WebKitu (Safari) - o tom, jestli se akord drží svého znaku,
rozhoduje rozložení v prohlížeči, ne kód. Server běží v procesu nad kopií databáze
a klonem obrázků - editor nahrává obrázky stran na server.

    python backend/scripts/test_navrh_strany.py [chromium firefox webkit]
"""

import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_napovedy as T  # noqa: E402
from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout  # noqa: E402

T.PORT = 5588           # vlastní port, ať běží souběžně s ostatními testy
PROJECT_ROOT = Path(__file__).resolve().parents[2]
MOD = 'Meta' if sys.platform == 'darwin' else 'Control'

selhani = []


def ok(popis, podminka, detail=''):
    print(f"  {'✅' if podminka else '❌'} {popis}{('  ' + str(detail)) if detail else ''}")
    if not podminka:
        selhani.append(popis)


POMOCNE = """
window.T = {
  // Obdélník i-tého znaku textu v r-tém řádku písně (bez textu akordů).
  znak(r, i) {
    const radek = document.querySelectorAll('.ps-p')[r];
    const w = document.createTreeWalker(radek, NodeFilter.SHOW_TEXT); let n, k = i;
    while ((n = w.nextNode())) {
      if (n.parentElement.closest('.akord-kotva')) continue;
      if (k < n.length) { const g = document.createRange(); g.setStart(n, k); g.setEnd(n, k + 1);
        return g.getBoundingClientRect().toJSON(); }
      k -= n.length;
    }
    return null;
  },
  pozice(r, i) {
    const v = navrhStrany.view, radek = document.querySelectorAll('.ps-p')[r];
    const w = document.createTreeWalker(radek, NodeFilter.SHOW_TEXT); let n, k = i;
    while ((n = w.nextNode())) { if (k < n.length) return v.posAtDOM(n, k); k -= n.length; }
    return null;
  },
  akord(i) { return document.querySelectorAll('.akord')[i].getBoundingClientRect().toJSON(); },
  // Akordy v dokumentu: název, posun a znak, ke kterému patří.
  akordy() {
    const v = navrhStrany.view, doc = v.state.doc, out = [];
    doc.descendants((n, p) => {
      if (n.type.name !== 'akord') return;
      let q = p + 1;
      while (doc.nodeAt(q) && doc.nodeAt(q).type.name === 'akord') q++;
      const za = doc.nodeAt(q);
      out.push({ n: n.attrs.n, dx: n.attrs.dx, dy: n.attrs.dy, pos: p,
                 znak: za && za.isText ? za.text[0] : '' });
    });
    return out;
  },
  // Obdélník znaku, ke kterému patří i-tý akord (kotevní znak).
  kotvaZnak(i) {
    const k = document.querySelectorAll('.akord-kotva')[i];
    const w = document.createTreeWalker(k.closest('.ps-p'), NodeFilter.SHOW_TEXT);
    let n;
    while ((n = w.nextNode())) {
      if (n.parentElement.closest('.akord-kotva') || !(k.compareDocumentPosition(n) & Node.DOCUMENT_POSITION_FOLLOWING)) continue;
      if (!n.length) continue;
      const g = document.createRange(); g.setStart(n, 0); g.setEnd(n, 1);
      return g.getBoundingClientRect().toJSON();
    }
    return null;
  },
  // Pozice uvnitř odstavce, který obsahuje daný text (na jeho začátku + posun).
  vOdstavci(text, posun = 0) {
    const v = navrhStrany.view; let vysledek = null;
    v.state.doc.descendants((n, p) => { if (vysledek == null && n.type.name === 'odstavec' && n.textContent.includes(text)) vysledek = p + 1 + posun; });
    return vysledek;
  },
  kurzor(pos) {
    const v = navrhStrany.view;
    v.dispatch(v.state.tr.setSelection(navrhStrany.TextSelection.create(v.state.doc, pos))); v.focus();
  },
};
null
"""


def ukaz(page, selektor):
    """Přepne panel na záložku, ve které prvek je (ostatní záložky jsou skryté)."""
    page.evaluate("""(s) => { const e = document.querySelector(s); const p = e && e.closest('[data-panel]');
      if (p && p.hidden) document.querySelector('[data-zalozka="' + p.dataset.panel + '"]').click(); }""", selektor)


def zije(page):
    """Stránka odpovídá (WebKit se dřív zasekl v nekonečné smyčce)."""
    try:
        page.wait_for_function('true', timeout=5000)
        return True
    except PWTimeout:
        return False


def otevri_editor(page, base):
    """Editor nad stranou nového zpěvníku (číslo první strany 7, jedna prázdná strana) -
    každý prohlížeč má svůj, ať si rozdělané strany nepřekážejí."""
    page.goto(base + '/my-songbooks')
    id_strany = page.evaluate("""async () => {
      const fd = new FormData();
      fd.append('nazev', 'Test editoru stran'); fd.append('prvni_cislo', '7');
      fd.append('strany', JSON.stringify([{ id: null, typ: 'prazdna', image_id: null, navrzena_id: null, popisek: '', pisne: [] }]));
      const z = await (await fetch('/api/zpevnik', { method: 'POST', body: fd })).json();
      const d = await (await fetch('/api/zpevnik/' + encodeURIComponent(z.id))).json();
      return d.zpevnik.strany[0].id; }""")
    page.evaluate("localStorage.clear(); localStorage.setItem('navrh-rezim-stran', 'jedna')")
    page.goto(f'{base}/editor-strany/{id_strany}')
    page.wait_for_function('window.navrhStrany && document.fonts.status === "loaded"', timeout=15000)
    # Knihovna stylů je u účtu na serveru a prohlížeče se v testu střídají na jednom
    # účtu - každý začne s výchozími styly.
    page.evaluate("""fetch('/api/navrh/styly', { method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ styly: {} }) })""")
    page.reload()
    page.wait_for_function('window.navrhStrany && document.fonts.status === "loaded"', timeout=15000)
    # Prázdná strana je prázdná - testy pracují s ukázkovou písní (jako „Přidat stranu
    # s ukázkovou písní“).
    page.evaluate("""async () => { const { UKAZKA } = await import('/static/js/strana/schema.js');
      navrhStrany.nahradTextem('U ohně', 'ukázková píseň', UKAZKA); }""")
    page.evaluate(POMOCNE)


# Výchozí text testu (ukázková píseň nové strany má akordy už v sobě).
TEXT_TESTU = 'Sem napiš první řádek\\na druhý řádek sloky\\n\\nR:\\nTady začíná refrén'


def zacni_testovacim_textem(page):
    page.evaluate(f"navrhStrany.nahradTextem('Název písně', 'Autor', '{TEXT_TESTU}')")
    page.wait_for_timeout(100)


def test_rozlozeni(page):
    """Rozložení editoru (24. 11.): hlavička, nástroje vlevo, kontextová lišta podle výběru,
    panel s nastavením strany, stavový řádek."""
    J = page.evaluate
    RADKY = """new Set([...document.querySelectorAll('.navrh-kontext .skupina')].filter(e => !e.hidden && e.offsetParent)
      .map(s => Math.round(s.getBoundingClientRect().top))).size"""
    PREKRYV = """(() => { const r = [...document.querySelectorAll('.navrh-hlava > *, .navrh-kontext .skupina, .kontext-stitek')]
      .filter(e => !e.hidden && e.offsetParent).map(e => e.getBoundingClientRect());
      return r.some((a, i) => r.some((b, j) => j > i && a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1)); })()"""
    J("navrhStrany.view.focus()")
    for sirka in (1280, 1400, 1920):
        page.set_viewport_size({'width': sirka, 'height': 1000})
        page.wait_for_timeout(200)
        ok(f'{sirka} px: úpravy textu na jednom řádku, nic se nepřekrývá, stránka se nerozjede do šířky',
           J(RADKY) == 1 and not J(PREKRYV) and J("document.documentElement.scrollWidth <= innerWidth"),
           (J(RADKY), J(PREKRYV), J("[document.documentElement.scrollWidth, innerWidth]")))
    page.set_viewport_size({'width': 1400, 'height': 1000})
    page.wait_for_timeout(200)
    ok('ikony ovládání jsou vidět', all(w >= 16 for w in J("""[...document.querySelectorAll('.navrh-hlava svg, .navrh-nastroje svg, .navrh-kontext svg')]
       .filter(s => !s.closest('[hidden]') && s.closest('button, label, a, .kontext-stitek').offsetParent).map(s => s.getBoundingClientRect().width)""")))
    ok('panel má záložky Styly, Akordy a Píseň (vlastnosti strany jsou v liště, když není nic vybrané)',
       J("[...document.querySelectorAll('[data-zalozka]')].map(b => b.textContent.trim())") == ['Styly', 'Akordy', 'Píseň'])
    ok('na záložce Styly jsou styly odstavců',
       J("document.querySelector('[data-panel=\"text\"] > section:not([hidden])').textContent.includes('Styly odstavců')"))
    STAV = """(() => ({ vyber: document.getElementById('navrh').dataset.vyber, nastroj: document.getElementById('navrh').dataset.nastroj,
      stitek: document.getElementById('kontext-stitek').textContent.trim(), popis: document.getElementById('navrh-popis').textContent,
      aktivni: [...document.querySelectorAll('.navrh-nastroje .nastroj.aktivni')].map(b => b.dataset.prikaz),
      rezim: !document.getElementById('navrh-rezim').hidden,
      text: !document.querySelector('.navrh-kontext [data-pro="text"]').hidden }))()"""
    st = J(STAV)
    ok('kurzor v textu: Výběr zapnutý, štítek Text, lišta s formátováním, popis se stylem',
       st['vyber'] == 'text' and st['aktivni'] == ['vybrat'] and st['stitek'] == 'Text' and st['text']
       and 'styl ' in st['popis'] and not st['rezim'], st)
    strana = "(() => { const r = document.getElementById('stranka').getBoundingClientRect(); return [Math.round(r.left), Math.round(r.top)]; })()"
    pred = J(strana)
    page.click('[data-prikaz="akordy"]')
    st = J(STAV)
    ok('zapnutý nástroj stranou nepohne (štítek leží nad plochou)', J(strana) == pred, (pred, J(strana)))
    ok('nástroj Akord: zapnutý v liště, štítek nad stranou, popis jak s ním pracovat, transpozice v liště',
       st['aktivni'] == ['akordy'] and st['rezim'] and st['nastroj'] == 'akord' and 'Esc' in st['popis']
       and J("!document.querySelector('.navrh-kontext [data-pro=\"akordy\"]').hidden"), st)
    page.click('[data-prikaz="naplast"]')
    st = J(STAV)
    ok('nástroj Náplast vypne Akord, lišta ukáže druh a barvu nových náplastí, formátování textu ne',
       st['aktivni'] == ['naplast'] and st['stitek'] == 'Nová náplast' and not st['text']
       and J("!document.getElementById('tvar-druh').hidden && !document.getElementById('vybrany-tvar').hidden"), st)
    # Tvary náplasti: elipsa tažením (se Shiftem kruh), trojúhelník.
    page.click('[data-prikaz="naplast-elipsa"]')
    ok('druh Elipsa: štítek nástroje to říká', 'elipsa' in J("document.querySelector('#navrh-rezim .rezim-text').textContent"))
    sr = J("document.getElementById('stranka').getBoundingClientRect().toJSON()")
    x0, y0 = sr['x'] + sr['width'] * 0.3, sr['y'] + sr['height'] * 0.85
    pocet = "(() => { let n = 0; navrhStrany.view.state.doc.forEach(u => { if (u.type.name === 'tvar') n++; }); return n; })()"
    pred = J(pocet)
    page.keyboard.down('Shift')
    page.mouse.move(x0, y0); page.mouse.down(); page.mouse.move(x0 + 60, y0 + 25, steps=5); page.mouse.up()
    page.keyboard.up('Shift')
    a = J("navrhStrany.view.state.doc.lastChild.attrs")
    ok('elipsa se Shiftem = kruh (stejná šířka a výška), mnohoúhelník z 36 bodů', J(pocet) == pred + 1
       and abs(a['w'] - a['h']) < 0.2 and len(a['body'].split(' ')) == 36, a)
    page.click('[data-prikaz="naplast-trojuhelnik"]')
    page.mouse.click(x0 + 80, y0)      # elipsa je vybraná: první klik vedle jen zruší výběr
    ok('klik vedle vybrané náplasti nic nenakreslí', J(pocet) == pred + 1, J(pocet))
    page.mouse.move(x0 + 80, y0); page.mouse.down(); page.mouse.move(x0 + 120, y0 + 30, steps=5); page.mouse.up()
    ok('trojúhelník', J("navrhStrany.view.state.doc.lastChild.attrs.body") == '0.5,0 1,1 0,1')
    page.keyboard.press(f'{MOD}+z'); page.keyboard.press(f'{MOD}+z')
    ok('Zpět oba tvary vrátí', J(pocet) == pred, J(pocet))
    page.click('[data-prikaz="naplast-obdelnik"]')
    page.click('#navrh-rezim .rezim-konec')
    st = J(STAV)
    ok('× ve štítku nástroj ukončí (zpět Výběr)', st['aktivni'] == ['vybrat'] and not st['rezim'] and st['nastroj'] == '', st)
    page.click('[data-prikaz="zkratky"]')
    ok('okno Ovládání a zkratky se otevře', J("!document.getElementById('okno-zkratek').hidden"))
    page.keyboard.press('Escape')
    ok('a Esc ho zavře', J("document.getElementById('okno-zkratek').hidden"))
    w = J("document.getElementById('navrh-plocha').clientWidth")
    page.click('[data-prikaz="panel"]')
    page.wait_for_timeout(100)
    ok('panel jde schovat (plocha se rozšíří)', J("document.getElementById('navrh-plocha').clientWidth") > w + 200
       and J("getComputedStyle(document.getElementById('navrh-panel')).display") == 'none')
    page.click('[data-prikaz="panel"]')
    page.wait_for_timeout(100)
    ok('a zase ukázat', J("getComputedStyle(document.getElementById('navrh-panel')).display") != 'none')
    # Nic nevybráno: klik na prázdné místo strany, Esc v textu.
    prazdno = J("""(() => { const r = document.getElementById('stranka').getBoundingClientRect();
      for (let y = r.top + 5; y < r.bottom; y += 8) for (let x = r.left + 5; x < r.right; x += 8) {
        const e = document.elementFromPoint(x, y); if (e && e.classList.contains('stranka-obsah')) return [x, y]; } return null; })()""")
    if prazdno:
        page.mouse.click(*prazdno)
        st = J(STAV)
        ok('klik na prázdné místo strany výběr zruší: štítek Strana, v liště formát strany, bez formátování textu',
           st['vyber'] == 'nic' and st['stitek'] == 'Strana' and not st['text'] and not J("navrhStrany.view.hasFocus()")
           and J("!document.querySelector('.navrh-kontext [data-pro=\"strana\"]').hidden"), st)
    J("navrhStrany.view.focus()")
    page.keyboard.press('Escape')
    ok('Esc v textu výběr zruší', J(STAV)['vyber'] == 'nic')
    J("T.kurzor(3)")
    ok('klik/kurzor do textu ho zase vybere', J(STAV)['vyber'] == 'text', J(STAV))
    page.click('[data-prikaz="naplast"]')
    r = J("document.querySelector('.ps-ramecek').getBoundingClientRect().toJSON()")
    page.mouse.move(r['x'] + r['width'] / 2, r['y'] + 20)
    page.wait_for_timeout(200)
    ok('s nástrojem Náplast rámeček na myš nereaguje (bez obrysu a lišty)',
       J("(() => { const e = document.querySelector('.ps-ramecek'); return getComputedStyle(e).outlineStyle === 'none' && getComputedStyle(e.querySelector('.ps-prvek-lista')).opacity === '0'; })()"))
    page.click('[data-prikaz="naplast"]')
    page.click('.navrh-nastroje .pripravuje')
    page.wait_for_timeout(100)
    ok('připravovaná funkce jen napíše do stavového řádku, že se připravuje',
       J("document.getElementById('navrh-popis').textContent").startswith('Připravuje se') and not J("!!document.querySelector('.oznameni-zaclona')"))
    J("navrhStrany.view.focus()")

    # Prázdná plocha rámečku propouští klik na prvek pod ní (jako PowerPoint).
    # Náplast pod celostránkovým rámečkem, mimo jeho text.
    r = J("document.querySelector('.ps-ramecek').getBoundingClientRect().toJSON()")
    nx, ny = r['x'] + r['width'] * 0.5, r['y'] + r['height'] * 0.9
    page.click('[data-prikaz="naplast"]')
    page.mouse.move(nx - 30, ny - 15); page.mouse.down(); page.mouse.move(nx + 30, ny + 15, steps=5); page.mouse.up()
    page.click('#navrh-rezim .rezim-konec')
    J("navrhStrany.view.focus()")
    page.keyboard.press('Escape')
    ok('nová náplast leží pod rámečkem a bod je mimo text', J(f"document.elementFromPoint({nx}, {ny}).closest('.ps-ramecek') !== null"))
    page.mouse.move(nx, ny); page.wait_for_timeout(100)
    ok('myš nad prázdnou plochou rámečku s náplastí pod ní ukáže přesun',
       J(f"getComputedStyle(document.elementFromPoint({nx}, {ny})).cursor") == 'move', J(f"getComputedStyle(document.elementFromPoint({nx}, {ny})).cursor"))
    page.mouse.click(nx, ny)
    ok('klik na prázdnou plochu rámečku vybere náplast pod ní', J(STAV)['vyber'] == 'naplast', J(STAV))
    page.mouse.click(nx + 80, ny)
    ok('klik na prázdnou plochu, pod kterou nic není, dá kurzor do rámečku', J(STAV)['vyber'] == 'text', J(STAV))
    page.mouse.click(nx, ny)
    ok('když se v rámečku píše, jeho prázdná plocha klik nepropustí (kurzor zůstane v textu)', J(STAV)['vyber'] == 'text', J(STAV))
    page.keyboard.press('Escape')
    page.mouse.click(nx, ny)
    page.keyboard.press('Delete')
    ok('a náplast jde smazat', J(pocet) == pred, J(pocet))
    J("navrhStrany.view.focus()")



def test_prohlizece(p, base, jmeno):
    print(f"\n── {jmeno} ──")
    br = getattr(p, jmeno).launch()
    page = br.new_page(viewport={'width': 1400, 'height': 1000})
    chyby = []
    page.on('pageerror', lambda e: chyby.append(str(e)))
    page.on('console', lambda m: chyby.append(m.text) if m.type == 'error' else None)
    page.goto(base + '/login')
    page.fill('input[name="email"]', 'admin@test.com')
    page.fill('input[name="password"]', T.PASSWORD)
    page.click('button[type="submit"]')
    page.wait_for_load_state('networkidle')
    otevri_editor(page, base)
    J = page.evaluate

    # Nová strana: ukázková píseň se vejde, celá strana je vidět, lišta na jednom řádku.
    ok('ukázková píseň: dvě sloky a refrén', J("[...document.querySelectorAll('.ps-zacatek')].map(p => p.dataset.znacka)") == ['1.', 'R:', '2.'])
    ok('ukázková píseň má akordy', J("document.querySelectorAll('.akord-kotva').length") >= 20)
    ok('ukázková píseň se vejde bez přetečení a kolizí',
       J("!document.querySelector('.ps-ramecek.pretece') && !document.querySelector('.kolize')"))
    ok('na začátku je vidět celá strana', J("""(() => { const r = document.getElementById('stranka').getBoundingClientRect(),
       p = document.getElementById('navrh-plocha').getBoundingClientRect();
       return r.top >= p.top && r.bottom <= p.bottom && r.left >= p.left && r.right <= p.right; })()"""))
    test_rozlozeni(page)

    # Akordy podle předchozí sloky (na ukázkové písni): smazat akordy 2. sloky a doplnit.
    J('navrhStrany.prepniRezimAkordu(true)')
    ok('s nástrojem Akord jsou vidět spojnice všech akordů',
       J("[...document.querySelectorAll('.spojnice line.vse')].filter(l => l.style.display !== 'none').length")
       == J("document.querySelectorAll('.akord-kotva').length"))
    pocet = J("document.querySelectorAll('.akord-kotva').length")
    # Panel Akordy: s nástrojem se přepne na záložku Akordy, seznam všech slok s akcí.
    page.wait_for_timeout(100)
    tlacitko_slok = "#sloky-akordu li:has(.sloka-popis:text-matches('^2\\\\. Kamarád')) button"
    radky = J("[...document.querySelectorAll('#sloky-akordu li')].map(li => ({ t: li.querySelector('.sloka-popis').textContent, b: li.querySelector('button')?.textContent || '' }))")
    ok('nástroj přepne panel na Akordy, v něm všechny sloky s akcí',
       not J("document.querySelector('[data-panel=akordy]').hidden") and len(radky) >= 3
       and any(r['t'].startswith('2. Kamarád') and r['b'] == 'Smazat' for r in radky), radky)
    ok('plovoucí tlačítko u sloky už není', J("!document.querySelector('.nabidka-sloky, #nabidka-u-slok')"))
    page.click(tlacitko_slok)
    page.wait_for_timeout(150)
    po_smazani = J("document.querySelectorAll('.akord-kotva').length")
    ok('Smazat odebere akordy sloky', po_smazani < pocet, (pocet, po_smazani))
    ok('tlačítko Doplnit hned po Smazat chvíli nejde stisknout (dvojklik nic nevrátí)', page.is_disabled(tlacitko_slok))
    ok('u sloky bez akordů je Doplnit jako 1.', page.text_content(tlacitko_slok) == 'Doplnit jako 1.', page.text_content(tlacitko_slok))
    page.click(tlacitko_slok)
    page.wait_for_timeout(150)
    ok('Doplnit vrátí akordy podle 1. sloky', J("document.querySelectorAll('.akord-kotva').length") == pocet)
    radek = J("""(() => { let s = ''; navrhStrany.view.state.doc.descendants((n) => { if (n.type.name === 'odstavec' && n.textContent.startsWith('Kamarád'))
      n.forEach(c => { s += c.type.name === 'akord' ? '[' + c.attrs.n + ']' : (c.text || ''); }); }); return s; })()""")
    ok('akordy sedí po slabikách', radek.startswith('[G]Kamarád') and '[Emi]ček' in radek, radek)
    page.keyboard.press(f'{MOD}+z')
    ok('Zpět vrátí doplnění jedním krokem', J("document.querySelectorAll('.akord-kotva').length") == po_smazani)
    page.keyboard.press(f'{MOD}+z')
    ok('Zpět vrátí i smazání', J("document.querySelectorAll('.akord-kotva').length") == pocet)
    ok('název nástroje Vložit akordy se vejde do tlačítka',
       J("(() => { const b = document.querySelector('[data-prikaz=akordy]'), t = b.querySelector('span'); return t.textContent === 'Vložit akordy' && t.scrollWidth <= t.clientWidth + 1 && b.scrollWidth <= b.clientWidth + 1 && b.offsetHeight === document.querySelector('[data-prikaz=obrazek]').offsetHeight; })()"),
       J("(() => { const b = document.querySelector('[data-prikaz=akordy]'); return [b.offsetWidth, b.offsetHeight, document.querySelector('[data-prikaz=obrazek]').offsetHeight]; })()"))
    J('navrhStrany.prepniRezimAkordu(false)')

    zacni_testovacim_textem(page)
    page.click('[data-prikaz="vetsi"]')
    page.click('[data-prikaz="vetsi"]')
    page.wait_for_timeout(100)
    m = J('navrhStrany.meritko()')
    tol = 1.2 * m           # do 1,2 CSS px (WebKit má kotvu o zlomek pixelu vedle)
    # Výchozí strana: 0 Název, 1 Autor, 2-3 sloka, 4 prázdný, 5 refrén.
    S1, S2, REF = 2, 3, 5

    ok('výchozí strana má jeden rámeček', J("document.querySelectorAll('.ps-ramecek').length") == 1)
    ok('sloka a refrén mají značky 1. a R:',
       J("[...document.querySelectorAll('.ps-zacatek')].map(p => p.dataset.znacka)") == ['1.', 'R:'])

    # Vložení nástrojem Akordy: klik do pravé půlky znaku patří pořád tomu znaku.
    rozestup0 = J(f'T.znak({S2}, 0).y - T.znak({S1}, 0).y')
    J('navrhStrany.prepniRezimAkordu(true)')
    z = J(f'T.znak({S2}, 4)')
    page.mouse.click(z['x'] + z['width'] * 0.75, z['y'] + z['height'] / 2)
    ok('klik na znak otevře pole', J("!document.querySelector('.akord-pole').hidden"))
    page.keyboard.type('Ami')
    page.keyboard.press('Enter')
    a = J('T.akordy()')
    ok('akord patří ke kliknutému znaku', len(a) == 1 and a[0]['n'] == 'Ami' and a[0]['znak'] == 'u', a)
    # Zpět vrátí vložení celé - bez prázdného akordu a výběru neexistujícího akordu.
    page.keyboard.press(f'{MOD}+z')
    page.wait_for_timeout(50)
    ok('Zpět po vložení akordu ho odebere celý jedním krokem',
       J('T.akordy()') == [] and J("document.querySelectorAll('.akord-kotva').length") == 0
       and J("document.getElementById('navrh').dataset.vyber") != 'akord',
       (J('T.akordy()'), J("document.getElementById('navrh').dataset.vyber")))
    page.keyboard.press(f'{MOD}+y')
    page.wait_for_timeout(50)
    ok('Znovu ho vrátí', [x['n'] for x in J('T.akordy()')] == ['Ami'], J('T.akordy()'))
    page.wait_for_timeout(100)
    r, z = J('T.akord(0)'), J(f'T.znak({S2}, 4)')
    ok('akord sedí nad svým znakem', abs(r['x'] - z['x']) < tol, round(r['x'] - z['x'], 2))
    ok('akord je nad řádkem, ne přes text', r['y'] + r['height'] <= z['y'] + 1,
       round(z['y'] - (r['y'] + r['height']), 2))
    rozestup1 = J(f'T.znak({S2}, 0).y - T.znak({S1}, 0).y')
    ok('řádek s akordem dostane místo nad sebou', rozestup1 > rozestup0 + 8 * m, (round(rozestup0, 1), round(rozestup1, 1)))

    # Zalomený odstavec: místo pro akordy jen nad vizuálním řádkem, kde akord je.
    J(f'T.kurzor(T.pozice({S1}, 0) + {len("Sem napiš první řádek")})')
    J('navrhStrany.prepniRezimAkordu(false)')
    page.keyboard.type(' a ještě dlouhé pokračování, které se určitě zalomí na další řádek rámečku')
    radky = J(f"""(() => {{ const p = document.querySelectorAll('.ps-p')[{S1}]; const tops = new Set();
      const w = document.createTreeWalker(p, NodeFilter.SHOW_TEXT); let n;
      while ((n = w.nextNode())) for (let i = 0; i < n.length; i++) {{ const g = document.createRange(); g.setStart(n, i); g.setEnd(n, i + 1);
        const r = g.getBoundingClientRect(); if (r.width) tops.add(Math.round(r.top)); }}
      return [...tops].sort((a, b) => a - b); }})()""")
    ok('dlouhý odstavec se zalomí', len(radky) >= 2, radky)
    vyska0 = radky[1] - radky[0]
    posledni = J(f"document.querySelectorAll('.ps-p')[{S1}].textContent.length") - 3
    J(f'T.kurzor(T.pozice({S1}, {posledni}))')
    page.keyboard.type('[')
    page.keyboard.type('G')
    page.keyboard.press('Enter')
    page.wait_for_timeout(100)
    radky2 = J(f"""(() => {{ const p = document.querySelectorAll('.ps-p')[{S1}]; const tops = new Set();
      const w = document.createTreeWalker(p, NodeFilter.SHOW_TEXT); let n;
      while ((n = w.nextNode())) for (let i = 0; i < n.length; i++) {{ const g = document.createRange(); g.setStart(n, i); g.setEnd(n, i + 1);
        const r = g.getBoundingClientRect(); if (r.width) tops.add(Math.round(r.top)); }}
      return [...tops].sort((a, b) => a - b); }})()""")
    ok('akord na zalomeném řádku zvětší jen ten řádek',
       radky2[0] == radky[0] and radky2[-1] - radky2[-2] > vyska0 + 8 * m, (radky, radky2))
    page.keyboard.press(f'{MOD}+z')     # vložení akordu je jeden krok Zpět

    # Druhý akord hned vedle: kolize se jen označí, text se nehýbe.
    J('navrhStrany.prepniRezimAkordu(true)')
    x_pred = J(f'T.znak({S2}, 5).x')
    z = J(f'T.znak({S2}, 5)')
    page.mouse.click(z['x'] + 1, z['y'] + z['height'] / 2)
    page.keyboard.type('C#mi7')
    page.keyboard.press('Enter')
    ok('stránka po akordu s # odpovídá', zije(page))
    page.wait_for_timeout(150)
    ok('akordy přes sebe se jen označí', J("document.querySelectorAll('.akord-kotva.kolize').length") == 2)
    ok('a text se neposune', abs(J(f'T.znak({S2}, 5).x') - x_pred) < 0.5)
    ukaz(page, '[data-nastaveni="automatickaMezera"]')
    page.check('[data-nastaveni="automatickaMezera"]')
    page.wait_for_timeout(150)
    r0, r1, z = J('T.akord(0)'), J('T.akord(1)'), J(f'T.znak({S2}, 5)')
    ok('se zapnutou mezerou odsunou text', r1['x'] >= r0['x'] + r0['width'], round(r1['x'] - r0['x'] - r0['width'], 2))
    ok('odsunutý akord je pořád nad svým znakem', abs(r1['x'] - z['x']) < tol, round(r1['x'] - z['x'], 2))

    # Ručně posunutý akord text neodsouvá ani se zapnutou mezerou.
    J('navrhStrany.prepniRezimAkordu(false)')
    r = J('T.akord(1)')
    page.keyboard.down('Alt')
    page.mouse.move(r['x'] + 3, r['y'] + 3)
    page.mouse.down()
    page.mouse.move(r['x'] + 4, r['y'] - 12, steps=4)
    page.mouse.up()
    page.keyboard.up('Alt')
    page.wait_for_timeout(150)
    a = J('T.akordy()')
    ok('s Altem drží svůj znak a uloží posun', a[1]['znak'] == 'h' and a[1]['dy'] < 0, a)
    ok('ručně posunutý akord text neodsouvá', J("document.querySelectorAll('.akord-kotva')[1].style.marginLeft") in ('', '0px'))
    page.keyboard.press(f'{MOD}+z')
    ukaz(page, '[data-nastaveni="automatickaMezera"]')
    page.uncheck('[data-nastaveni="automatickaMezera"]')

    # Vodicí čára: akord tažený kousek nad sousedy se přichytí k jejich výšce.
    J(f"T.kurzor(T.pozice({S2}, 12))")
    page.keyboard.type('[')
    page.keyboard.type('D')
    page.keyboard.press('Enter')
    page.wait_for_timeout(100)
    r, soused = J('T.akord(2)'), J('T.akord(0)')
    page.mouse.move(r['x'] + 3, r['y'] + 3)
    page.mouse.down()
    page.mouse.move(r['x'] + 3, r['y'] - 1, steps=3)
    page.mouse.move(r['x'] + 3, r['y'] - 3, steps=2)
    ok('při tažení blízko výšky sousedů je vidět vodicí čára', J("document.querySelector('.voditko').classList.contains('viditelne')"))
    page.mouse.up()
    page.wait_for_timeout(100)
    r = J('T.akord(2)')
    ok('a akord je na stejné výšce jako sousedé', abs((r['y'] + r['height']) - (soused['y'] + soused['height'])) < 0.6,
       round((r['y'] + r['height']) - (soused['y'] + soused['height']), 2))
    # Shift: jen vodorovně.
    pred = J('T.akordy()')[2]
    r = J('T.akord(2)')
    page.keyboard.down('Shift')
    page.mouse.move(r['x'] + 3, r['y'] + 3)
    page.mouse.down()
    page.mouse.move(r['x'] + 6, r['y'] - 25, steps=4)
    page.mouse.up()
    page.keyboard.up('Shift')
    ok('se Shiftem se akord posune jen vodorovně', J('T.akordy()')[2]['dy'] == pred['dy'], J('T.akordy()')[2])

    # Psaní před akordem: akord drží svůj znak.
    J(f'T.kurzor(T.pozice({S2}, 0))')
    page.keyboard.type('Xx ')
    a = J('T.akordy()')
    ok('psaní na začátku řádku akordy nepřesune', [x['znak'] for x in a][:2] == ['u', 'h'], a)
    J("T.kurzor(T.akordy()[0].pos + 1)")
    page.keyboard.type('Q')
    ok('psaní za akordem jde před něj', J('T.akordy()')[0]['znak'] == 'u', J('T.akordy()'))

    # Transpozice.
    ukaz(page, '.navrh-panel [data-prikaz="transp-nahoru"]')
    page.click('.navrh-panel [data-prikaz="transp-nahoru"]')
    page.click('.navrh-panel [data-prikaz="transp-nahoru"]')
    ok('transpozice +2', [x['n'] for x in J('T.akordy()')][:2] == ['Hmi', 'D#mi7'], J('T.akordy()'))
    page.wait_for_timeout(600)

    # Tažení přes jiný znak: kotva se přesune; Zpět vrátí celé tažení.
    J('T.kurzor(3)')
    pred = J('T.akordy()')[0]
    r, zs, zc = J('T.akord(0)'), J(f'T.znak({S2}, 8)'), J(f'T.znak({S2}, 12)')
    page.mouse.move(r['x'] + 3, r['y'] + 3)
    page.mouse.down()
    page.mouse.move(r['x'] + 3 + (zc['x'] - zs['x']), r['y'] + 3, steps=6)
    ok('při tažení je zvýrazněný budoucí znak', J("[...document.querySelectorAll('.kotva-znak')].map(e => e.textContent).join('')") == 'ř')
    page.mouse.up()
    page.wait_for_timeout(100)
    a = J('T.akordy()')
    ok('puštěný akord patří ke znaku pod sebou', any(x['n'] == pred['n'] and x['znak'] == 'ř' for x in a), a)
    page.keyboard.press(f'{MOD}+z')
    a = J('T.akordy()')
    ok('Zpět vrátí tažení jedním krokem', a[0]['n'] == pred['n'] and a[0]['znak'] == 'u', a)
    # Puštěný daleko od textu (za koncem řádku): přichytí se k nejbližšímu znaku, a to
    # k tomu, který při tažení svítil. Dřív svítil původní znak a akord skočil jinam.
    def tahni_akord(dx, alt=False):
        r = J('T.akord(0)')
        page.mouse.move(r['x'] + 3, r['y'] + 3)
        page.mouse.down()
        if alt:
            page.keyboard.down('Alt')
        page.mouse.move(r['x'] + 3 + dx, r['y'] + 3, steps=6)
        zvyr = J("[...document.querySelectorAll('.kotva-znak')].map(e => e.textContent).join('')")
        page.mouse.up()
        if alt:
            page.keyboard.up('Alt')
        page.wait_for_timeout(100)
        return zvyr, J('T.akordy()')[0]
    zvyr, a0 = tahni_akord(300)
    ok('daleko za koncem řádku se přichytí k nejbližšímu znaku - k tomu, co svítil',
       zvyr == a0['znak'] and zvyr not in ('u', '', ' '), (zvyr, a0))
    page.keyboard.press(f'{MOD}+z')
    zvyr, a0 = tahni_akord(300, alt=True)
    ok('s Altem zůstane kotva, akord se jen posune', a0['znak'] == 'u' and a0['dx'] > 5, (zvyr, a0))
    page.keyboard.press(f'{MOD}+z')

    # Smazání kotevního znaku: akord přejde na další znak a blikne.
    J(f"T.kurzor(T.akordy()[0].pos + 2)")
    page.keyboard.press('Backspace')
    a = J('T.akordy()')
    ok('po smazání znaku patří akord k dalšímu', a[0]['znak'] == 'h', a)
    ok('a blikne', J("document.querySelectorAll('.akord-kotva.blik').length") >= 1)

    # Styly: styl odstavce z lišty, úprava stylu v panelu, přímé formátování.
    J(f'T.kurzor(T.pozice({S2}, 2))')
    page.select_option('#lista-styl', 'normalni')
    ok('styl z lišty změní odstavec', J(f"document.querySelectorAll('.ps-p')[{S2}].dataset.styl").startswith('normalni-'))
    ok('a bez stylu Sloka zmizí číslo druhého řádku', J("[...document.querySelectorAll('.ps-zacatek')].length") == 2)
    page.keyboard.press(f'{MOD}+z')
    ukaz(page, '#seznam-stylu li[data-styl="sloka"] .upravit')
    page.click('#seznam-stylu li[data-styl="sloka"] .upravit')
    ok('tužka rozbalí úpravu stylu', J("!document.getElementById('uprava-stylu').hidden"))
    ukaz(page, '[data-styl-pole="velikost"]')
    # Psaní jako uživatel: po první číslici pole nesmí ztratit fokus (dřív z „14“ zbyl 1 pt).
    page.click('[data-styl-pole="velikost"]')
    page.keyboard.press(f'{MOD}+a')
    page.keyboard.type('14', delay=60)
    ok('velikost stylu jde napsat dvěma číslicemi (pole drží fokus)',
       J("document.activeElement.dataset.stylPole") == 'velikost' and page.input_value('[data-styl-pole="velikost"]') == '14',
       (J("document.activeElement.tagName"), page.input_value('[data-styl-pole="velikost"]')))
    page.keyboard.press('Enter')
    page.wait_for_timeout(100)
    ok('úprava stylu změní všechny sloky', J(f"getComputedStyle(document.querySelectorAll('.ps-p')[{S1}]).fontSize")
       == J("Math.round(14 * 96 / 72 * 100) / 100 + 'px'") or abs(float(J(f"parseFloat(getComputedStyle(document.querySelectorAll('.ps-p')[{S1}]).fontSize)")) - 14 * 96 / 72) < 0.1)
    r, z = J('T.akord(0)'), J('T.kotvaZnak(0)')
    ok('po zvětšení písma je akord nad svým znakem', abs(r['x'] - z['x']) < tol, round(r['x'] - z['x'], 2))
    J(f"(() => {{ const v = navrhStrany.view; const a = T.pozice({S1}, 0), b = T.pozice({S1}, 3);"
      f" v.dispatch(v.state.tr.setSelection(navrhStrany.TextSelection.create(v.state.doc, a, b))); v.focus(); }})()")
    page.fill('#lista-velikost', '20')
    page.press('#lista-velikost', 'Enter')
    ok('velikost z lišty jako přímé formátování', J(f"!!document.querySelectorAll('.ps-p')[{S1}].querySelector('[data-velikost=\"20\"]')"))

    # +/- u označeného textu funguje opakovaně; barva se použije na označený text.
    J(f"(() => {{ const v = navrhStrany.view; const a = T.pozice({S1}, 4), b = T.pozice({S1}, 9);"
      f" v.dispatch(v.state.tr.setSelection(navrhStrany.TextSelection.create(v.state.doc, a, b))); v.focus(); }})()")
    page.click('[data-prikaz="pismo-vetsi"]')
    page.click('[data-prikaz="pismo-vetsi"]')
    page.click('[data-prikaz="pismo-vetsi"]')
    velikosti = J(f"[...document.querySelectorAll('.ps-p')][{S1}].querySelectorAll('[data-velikost]').length ? [...document.querySelectorAll('.ps-p')[{S1}].querySelectorAll('[data-velikost]')].map(e => e.dataset.velikost) : []")
    ok('+ u výběru jde zmáčknout opakovaně', '20' in velikosti and len(set(velikosti)) >= 1 and J("document.getElementById('lista-velikost').value") not in ('14', '15'), velikosti)
    page.dispatch_event('label.barva-textu', 'pointerdown')
    J("(() => { const i = document.getElementById('lista-barva'); i.value = '#00aa00'; i.dispatchEvent(new Event('input', {bubbles: true})); })()")
    ok('barva textu se použije na výběr', J(f"!!document.querySelectorAll('.ps-p')[{S1}].querySelector('[data-barva=\"#00aa00\"]')"))

    # Vlastní styl: odstavec naformátovaný celý -> „Uložit“ u jeho stylu převezme formátování.
    J(f"(() => {{ const v = navrhStrany.view; const a = T.pozice({S2}, 0); const b = a + v.state.doc.resolve(a).parent.content.size;"
      f" v.dispatch(v.state.tr.setSelection(navrhStrany.TextSelection.create(v.state.doc, a, b))); v.focus(); }})()")
    page.click('[data-prikaz="kurziva"]')
    ok('u stylu odstavce se objeví Uložit', J("!document.querySelector('#seznam-stylu li[data-styl=\"sloka\"] .ulozit-styl').hidden"))
    ukaz(page, '#seznam-stylu li[data-styl="sloka"] .ulozit-styl')
    page.click('#seznam-stylu li[data-styl="sloka"] .ulozit-styl')
    ok('Uložit převezme kurzívu do stylu', J("navrhStrany.knihovna().sloka.kurziva") is True)
    ok('a přímé formátování z odstavce zmizí', not J(f"!!document.querySelectorAll('.ps-p')[{S2}].querySelector('em')"))
    ok('kurzívu mají i ostatní sloky', J(f"getComputedStyle(document.querySelectorAll('.ps-p')[{S1}]).fontStyle") == 'italic')
    # Nový styl z odstavce s rolí Sloka: odstavec ho dostane a pořád se čísluje.
    J(f"(() => {{ const v = navrhStrany.view; const a = T.pozice({S1}, 0); const b = a + v.state.doc.resolve(a).parent.content.size;"
      f" v.dispatch(v.state.tr.setSelection(navrhStrany.TextSelection.create(v.state.doc, a, b))); v.focus(); }})()")
    page.fill('#lista-velikost', '12')
    page.press('#lista-velikost', 'Enter')
    J(f"T.kurzor(T.pozice({S1}, 2))")
    ukaz(page, '#novy-styl')
    page.click('#novy-styl')
    ukaz(page, '#novy-styl-nazev')
    page.fill('#novy-styl-nazev', 'Úzká sloka')
    ukaz(page, '#novy-styl-role')
    page.select_option('#novy-styl-role', 'sloka')
    ukaz(page, '#novy-styl-vytvorit')
    page.click('#novy-styl-vytvorit')
    ok('nový styl je v seznamu', J("[...document.querySelectorAll('#seznam-stylu li')].some(l => l.textContent.startsWith('Úzká sloka'))"))
    ok('odstavec dostal nový styl', J(f"document.querySelectorAll('.ps-p')[{S1}].dataset.styl") == 'v1-1')
    ok('sloka s vlastním stylem se čísluje', J(f"document.querySelectorAll('.ps-p')[{S1}].dataset.znacka") == '1.')
    ukaz(page, '#seznam-stylu li[data-styl="v1"] .upravit')
    page.click('#seznam-stylu li[data-styl="v1"] .upravit')
    ok('vlastní styl jde přejmenovat a smazat', J("!document.querySelector('[data-styl-pole=\"nazev\"]').closest('label').hidden"))
    vzhled = J(f"(() => {{ const c = getComputedStyle(document.querySelectorAll('.ps-p')[{S1}]); return [c.fontSize, c.fontStyle, c.paddingLeft]; }})()")
    ukaz(page, '#smazat-styl')
    page.click('#smazat-styl')
    ok('smazaný styl zmizí z knihovny', not J("'v1' in navrhStrany.knihovna()"))
    ok('odstavec namalovaný smazaným stylem vypadá stejně', J(f"(() => {{ const c = getComputedStyle(document.querySelectorAll('.ps-p')[{S1}]); return [c.fontSize, c.fontStyle, c.paddingLeft]; }})()") == vzhled)
    J(f"T.kurzor(T.pozice({S1}, 2))")
    ok('a v panelu ani v liště není označený žádný styl',
       J("!document.querySelector('#seznam-stylu li.aktivni') && document.getElementById('lista-styl').value === ''"))
    ok('sloka se smazaným stylem se pořád čísluje', J(f"document.querySelectorAll('.ps-p')[{S1}].dataset.znacka") == '1.')
    page.select_option('#lista-styl', 'sloka')

    # Styl se pozná podle vzhledu: odstavec s kopií jiné verze, která vypadá stejně jako
    # Sloka v knihovně, je Sloka.
    J("navrhStrany.nastaveni().styly['sloka-0'] = { ...navrhStrany.knihovna().sloka }; null")
    J(f"""(() => {{ const v = navrhStrany.view; const p = T.pozice({S1}, 0) - 1;
      v.dispatch(v.state.tr.setNodeMarkup(p, null, {{ ...v.state.doc.nodeAt(p).attrs, styl: 'sloka-0' }})); }})()""")
    J(f"T.kurzor(T.pozice({S1}, 2))")
    ok('stejně vypadající odstavec se pozná jako styl', J("document.getElementById('lista-styl').value") == 'sloka'
       and J("document.querySelector('#seznam-stylu li.aktivni').dataset.styl") == 'sloka')

    # Štětec: upravený styl nezmění odstavec, který má kopii starší verze (jiná strana).
    J("navrhStrany.nastaveni().styly['refren-0'] = { ...navrhStrany.knihovna().refren, velikost: 8 }; null")
    J("""(() => { const v = navrhStrany.view; let p; v.state.doc.descendants((n, q) => { if (p == null && n.type.name === 'odstavec' && n.attrs.styl.startsWith('refren-')) p = q; });
      v.dispatch(v.state.tr.setNodeMarkup(p, null, { ...v.state.doc.nodeAt(p).attrs, styl: 'refren-0' })); })()""")
    ukaz(page, '#seznam-stylu li[data-styl="refren"] .upravit')
    page.click('#seznam-stylu li[data-styl="refren"] .upravit')
    ukaz(page, '[data-styl-pole="velikost"]')
    page.fill('[data-styl-pole="velikost"]', '1')
    page.press('[data-styl-pole="velikost"]', 'Enter')
    ok('velikost stylu pod nejmenší hodnotu se opraví na 5 pt', page.input_value('[data-styl-pole="velikost"]') == '5',
       page.input_value('[data-styl-pole="velikost"]'))
    page.fill('[data-styl-pole="velikost"]', '13')
    page.press('[data-styl-pole="velikost"]', 'Enter')
    page.wait_for_timeout(100)
    velikosti = J("""[...document.querySelectorAll('.ps-p')].filter(p => p.dataset.styl.startsWith('refren')).map(p => p.dataset.styl + ':' + getComputedStyle(p).fontSize)""")
    ok('štětec: starší verze stylu zůstane, jak byla', any(v.startswith('refren-0:10.66') for v in velikosti), velikosti)
    ukaz(page, '#seznam-stylu li[data-styl="refren"] .upravit')
    page.click('#seznam-stylu li[data-styl="refren"] .upravit')
    page.keyboard.press(f'{MOD}+z')

    # Smíšený výběr (Název + sloka s jinou velikostí): lišta neukáže nic a zvolený styl
    # se použije na celý výběr jednotně.
    J(f"(() => {{ const v = navrhStrany.view; const a = T.pozice(0, 2), b = T.pozice({S1}, 6);"
      f" v.dispatch(v.state.tr.setSelection(navrhStrany.TextSelection.create(v.state.doc, a, b))); v.focus(); }})()")
    ok('smíšený výběr: styl, písmo ani velikost se neukážou',
       J("[document.getElementById('lista-styl').value, document.getElementById('lista-pismo').value, document.getElementById('lista-velikost').value]") == ['', '', ''],
       J("[document.getElementById('lista-styl').value, document.getElementById('lista-pismo').value, document.getElementById('lista-velikost').value]"))
    ok('smíšený výběr: v panelu není označený žádný styl', J("!document.querySelector('#seznam-stylu li.aktivni')"))
    page.select_option('#lista-styl', 'sloka')
    ok('zvolený styl dostane celý výběr', J(f"[0, 1, {S1}].map(i => document.querySelectorAll('.ps-p')[i].dataset.styl.replace(/-\\d+$/, ''))") == ['sloka', 'sloka', 'sloka'])
    ok('a přímá velikost zmizí', not J(f"!!document.querySelectorAll('.ps-p')[{S1}].querySelector('[data-velikost]')"))
    ok('pak už lišta styl ukazuje', J("document.getElementById('lista-styl').value") == 'sloka')
    page.keyboard.press(f'{MOD}+z')

    # Číslování slok: nová sloka dostane 2., ruční značka 5. posune další na 6.
    J("T.kurzor(navrhStrany.view.state.doc.content.size - 2)")
    page.keyboard.press('Enter')
    page.select_option('#lista-styl', 'sloka')
    page.keyboard.type('Druhá sloka')
    page.keyboard.press('Enter')
    page.keyboard.press('Enter')
    page.keyboard.type('Třetí sloka')
    znacky = J("[...document.querySelectorAll('.ps-zacatek')].map(p => p.dataset.znacka)")
    ok('sloky se číslují samy', znacky == ['1.', 'R:', '2.', '3.'], znacky)
    J("T.kurzor(T.vOdstavci('Druhá sloka', 3))")
    ukaz(page, '#znacka-sloky')
    page.fill('#znacka-sloky', '5.')
    znacky = J("[...document.querySelectorAll('.ps-zacatek')].map(p => p.dataset.znacka)")
    ok('ruční značka přepíše číslo a posune další', znacky == ['1.', 'R:', '5.', '6.'], znacky)

    # Nabídka refrénu: prázdný odstavec Refrén nabídne kopii, Tab ji vloží i s akordy.
    J(f"T.kurzor(T.pozice({REF}, 3))")
    page.click('[data-prikaz="akordy"]')
    z = J(f'T.znak({REF}, 0)')
    page.mouse.click(z['x'] + 1, z['y'] + z['height'] / 2)
    page.keyboard.type('F')
    page.keyboard.press('Enter')
    page.keyboard.press('Escape')
    J("T.kurzor(navrhStrany.view.state.doc.content.size - 2)")
    page.keyboard.press('Enter')
    page.keyboard.press('Enter')
    page.select_option('#lista-styl', 'refren')
    ok('prázdný Refrén nabídne předchozí refrén', J("!!document.querySelector('.ps-nabidka')"))
    page.keyboard.press('Tab')
    ok('Tab vloží kopii refrénu i s akordem',
       J("[...document.querySelectorAll('.ps-p')].filter(p => p.textContent.includes('Tady začíná refrén')).length") == 2
       and sum(1 for x in J('T.akordy()') if x['n'] == 'F') == 2, J('T.akordy()'))

    # Rámečky: nový, přesun za lištu (Zpět ho vrátí), smazání.
    # Text je nástroj jako Náplast: tlačítko ho zapne, klik na stranu vloží rámeček.
    page.click('[data-prikaz="ramecek"]')
    ok('Text zapne nástroj (rámeček zatím nepřibude)', J("document.querySelectorAll('.ps-ramecek').length") == 1
       and J("document.querySelector('.navrh').classList.contains('rezim-textu')"))
    page.click('[data-prikaz="naplast"]')
    ok('Náplast nástroj Text vypne (zapnutý je jen jeden)', not J("document.querySelector('.navrh').classList.contains('rezim-textu')")
       and J("document.querySelector('.navrh').classList.contains('rezim-naplasti')"))
    page.click('[data-prikaz="ramecek"]')
    ok('a Text zase Náplast', J("document.querySelector('.navrh').classList.contains('rezim-textu')")
       and not J("document.querySelector('.navrh').classList.contains('rezim-naplasti')"))
    st = J("document.getElementById('stranka').getBoundingClientRect().toJSON()")
    kmm = st['width'] / 148
    page.mouse.click(st['x'] + 3 * kmm, st['y'] + 3 * kmm)
    ok('klik na stranu vloží rámeček na místo kliku a nástroj skončí', J("document.querySelectorAll('.ps-ramecek').length") == 2
       and abs(J("navrhStrany.view.state.doc.child(1).attrs.x") - 3) <= 0.3 and not J("document.querySelector('.navrh').classList.contains('rezim-textu')"),
       (J("document.querySelectorAll('.ps-ramecek').length"), J("navrhStrany.view.state.doc.toJSON().content.map(n => [n.type, n.attrs.x, n.attrs.y])"),
        J("document.querySelector('.navrh').classList.contains('rezim-textu')"), J("document.elementFromPoint(%f, %f).className" % (st['x'] + 3 * kmm, st['y'] + 3 * kmm))))
    page.keyboard.type('Poznámka')
    # Na obrazovce: obrys (CSS px, prohlížeč ho zaokrouhlí) krát zvětšení strany.
    sirky = J("""(() => { const r = document.querySelectorAll('.ps-ramecek')[1];
      const l = r.querySelector('.ps-prvek-lista').getBoundingClientRect(), b = r.getBoundingClientRect();
      const o = parseFloat(getComputedStyle(r).outlineWidth) * b.width / r.offsetWidth;
      return [Math.round((b.left - l.left - o) * 100) / 100, Math.round((l.right - b.right - o) * 100) / 100, o]; })()""")
    ok('lištička vybraného rámečku je široká jako jeho obrys (±0,5 px)', abs(sirky[0]) <= 0.5 and abs(sirky[1]) <= 0.5 and sirky[2] > 0, sirky)
    pred = J("navrhStrany.view.state.doc.child(1).attrs")
    l = J("document.querySelectorAll('.ps-ramecek .ps-prvek-lista')[1].getBoundingClientRect().toJSON()")
    J("document.activeElement.blur()")      # jako po kliknutí na panel - fokus mimo editor
    page.mouse.move(l['x'] + 20, l['y'] + l['height'] / 2)
    page.mouse.down()
    page.mouse.move(l['x'] + 20 + 40 * m * 96 / 25.4 / 10, l['y'] + l['height'] / 2 + 20 * m * 96 / 25.4 / 10, steps=5)
    page.mouse.up()
    po = J("navrhStrany.view.state.doc.child(1).attrs")
    ok('rámeček jde přesunout (o 4 a 2 mm)', abs(po['x'] - pred['x'] - 4) < 0.6 and abs(po['y'] - pred['y'] - 2) < 0.6, (pred, po))
    ok('po přesunu je fokus v editoru (Ctrl+Z jde hned)', J("navrhStrany.view.hasFocus()"))
    page.keyboard.press(f'{MOD}+z')
    ok('Zpět vrátí přesun rámečku', J("navrhStrany.view.state.doc.child(1).attrs") == pred)
    page.click('.ps-ramecek:nth-child(2) .ps-prvek-smazat', force=True)
    ok('rámeček jde smazat', J("document.querySelectorAll('.ps-ramecek').length") == 1)

    # Prvky smí přes okraj strany: editor je ukáže zašedlé, PDF vynechá, co je celé mimo.
    ok('editor stranu neořezává a okolí zašedí', J("getComputedStyle(document.getElementById('stranka')).overflow") == 'visible'
       and J("!!document.querySelector('#stranka > .ps-mimo')"))
    page.click('[data-prikaz="ramecek"]')
    st = J("document.getElementById('stranka').getBoundingClientRect().toJSON()")
    page.mouse.click(st['x'] + 3 * st['width'] / 148, st['y'] + 3 * st['width'] / 148)
    page.keyboard.type('Odsunuto')
    l = J("document.querySelectorAll('.ps-ramecek .ps-prvek-lista')[1].getBoundingClientRect().toJSON()")
    page.mouse.move(l['x'] + 20, l['y'] + l['height'] / 2)
    page.mouse.down()
    page.mouse.move(l['x'] + 20 + 100 * m * 96 / 25.4, l['y'] + l['height'] / 2, steps=8)
    page.mouse.up()
    po = J("navrhStrany.view.state.doc.child(1).attrs")
    ok('rámeček jde přetáhnout přes okraj strany', po['x'] + po['w'] > 148, po)
    J("""(() => { const v = navrhStrany.view, n = v.state.doc.child(1);
      v.dispatch(v.state.tr.setNodeMarkup(v.state.doc.child(0).nodeSize, null, { ...n.attrs, x: 160 })); })()""")
    # Počet zápisů textu (Tj) přímo v PDF: s rámečkem celým mimo stranu musí být stejný
    # jako bez něj. (Čtečka PDF by text mimo stranu při vytahování sama vynechala - ta
    # by chybu nepoznala.)
    ZAPISU = """async () => { const { pdfStrany } = await import('/static/js/strana/pdf-strany.js');
      const { bytes } = await pdfStrany(navrhStrany.zdroj(), {});
      const { PDFDocument } = await import('/static/vendor/pdf-lib/pdf-lib.js');
      const d = await PDFDocument.load(bytes);
      const obsah = d.getPage(0).node.Contents();
      const proudy = obsah.asArray ? obsah.asArray().map(r => d.context.lookup(r)) : [obsah];
      let n = 0;
      for (const p of proudy) {
        const raw = new Blob([p.getContents()]).stream().pipeThrough(new DecompressionStream('deflate'));
        const t = new TextDecoder('latin1').decode(await new Response(raw).arrayBuffer());
        n += (t.match(/Tj/g) || []).length; }
      return n; }"""
    s_mimo = J(ZAPISU)
    page.click('.ps-ramecek:nth-child(2) .ps-prvek-smazat', force=True)
    bez = J(ZAPISU)
    ok('PDF: text rámečku celého mimo stranu se nezapíše (zápisů jako bez něj)', s_mimo == bez and bez > 0, (s_mimo, bez))
    page.click('.ps-ramecek .ps-prvek-smazat', force=True)
    ok('i poslední rámeček jde smazat (strana může být bez textu)', J("document.querySelectorAll('.ps-ramecek').length") == 0)
    page.keyboard.press(f'{MOD}+z')
    ok('Zpět ho vrátí', J("document.querySelectorAll('.ps-ramecek').length") == 1)

    # Obrázek: vložení souborem, přesun, změna velikosti se zachovaným poměrem, vrstva.
    png = Path(tempfile.mkdtemp(prefix='navrh-obr-')) / 'obr.png'
    from PIL import Image as PILImage
    PILImage.new('RGB', (400, 200), (40, 120, 200)).save(png)
    page.set_input_files('#soubor-obrazku', str(png))
    page.wait_for_function("document.querySelectorAll('.ps-obrazek').length === 1", timeout=5000)
    o = J("(() => { let a; navrhStrany.view.state.doc.forEach(n => { if (n.type.name === 'obrazek') a = n.attrs; }); return a; })()")
    ok('obrázek se vloží s poměrem stran 2:1', abs(o['w'] / o['h'] - 2) < 0.05, {k: o[k] for k in 'xywh'})
    ok('vložený obrázek je vybraný a panel ukáže jeho kartu', J("!document.getElementById('vybrany-obrazek').hidden"))
    r = J("document.querySelector('.ps-obrazek img').getBoundingClientRect().toJSON()")
    krok = 10 * m * 96 / 25.4
    page.mouse.move(r['x'] + r['width'] / 2, r['y'] + r['height'] / 2)
    page.mouse.down()
    page.mouse.move(r['x'] + r['width'] / 2 + krok, r['y'] + r['height'] / 2 + krok, steps=5)
    page.mouse.up()
    o2 = J("(() => { let a; navrhStrany.view.state.doc.forEach(n => { if (n.type.name === 'obrazek') a = n.attrs; }); return a; })()")
    ok('obrázek jde přesunout za plochu (o 10 mm)', abs(o2['x'] - o['x'] - 10) < 0.6 and abs(o2['y'] - o['y'] - 10) < 0.6, (o['x'], o['y'], o2['x'], o2['y']))
    roh = J("document.querySelector('.ps-uchyty.vybrany[data-druh=obrazek] [data-uchyt=\"se\"]').getBoundingClientRect().toJSON()")
    page.mouse.move(roh['x'] + roh['width'] / 2, roh['y'] + roh['height'] / 2)
    page.mouse.down()
    page.mouse.move(roh['x'] + roh['width'] / 2 + krok, roh['y'] + roh['height'] / 2 + 2, steps=5)
    page.mouse.up()
    o3 = J("(() => { let a; navrhStrany.view.state.doc.forEach(n => { if (n.type.name === 'obrazek') a = n.attrs; }); return a; })()")
    ok('roh zvětší obrázek se stejným poměrem', o3['w'] > o2['w'] + 5 and abs(o3['w'] / o3['h'] - 2) < 0.05, (o3['w'], o3['h']))
    vrstvy = "[+getComputedStyle(document.querySelector('.ps-obrazek')).zIndex, +getComputedStyle(document.querySelector('.ps-ramecek')).zIndex]"
    ok('nový obrázek leží nad textem', J(vrstvy)[0] > J(vrstvy)[1], J(vrstvy))
    ukaz(page, '#poradi-tlacitko')
    page.click('#poradi-tlacitko')
    ok('Pořadí v liště otevře nabídku', J("!document.getElementById('poradi-nabidka').hidden"))
    page.click('#poradi-nabidka [data-poradi="pozadi"]')
    tlac = "Object.fromEntries([...document.querySelectorAll('#poradi-nabidka [data-poradi]')].map(b => [b.dataset.poradi, b.disabled]))"
    ok('Do pozadí ho dá pod text a nabídku zavře; Do pozadí a O vrstvu níž jsou pak vypnuté', J(vrstvy)[0] < J(vrstvy)[1]
       and J("document.getElementById('poradi-nabidka').hidden")
       and J(tlac) == {'popredi': False, 'dopredu': False, 'dozadu': True, 'pozadi': True}, (J(vrstvy), J(tlac)))
    page.click('#poradi-tlacitko')
    page.keyboard.press('Escape')
    ok('Esc nabídku zavře a obrázek zůstane vybraný', J("document.getElementById('poradi-nabidka').hidden")
       and J("!document.getElementById('vybrany-obrazek').hidden"))
    page.keyboard.press(f'{MOD}+Shift+ArrowUp')
    ok('Ctrl+Shift+↑ ho vrátí do popředí', J(vrstvy)[0] > J(vrstvy)[1], J(vrstvy))
    ok('kontextová lišta: štítek Obrázek, bez formátování textu, s Pořadím a Duplikovat',
       J("document.getElementById('kontext-stitek').textContent.trim()") == 'Obrázek'
       and J("document.querySelector('.navrh-kontext [data-pro=\"text\"]').hidden")
       and J("!document.querySelector('.navrh-kontext [data-pro=\"prvek\"]').hidden")
       and J("!document.querySelector('.navrh-kontext [data-prikaz=\"duplikovat\"]').hidden"))
    obrazku = "document.querySelectorAll('.ps-obrazek').length"
    page.keyboard.press(f'{MOD}+d')
    dup = J("(() => { const a = []; navrhStrany.view.state.doc.forEach(n => { if (n.type.name === 'obrazek') a.push(n.attrs); }); return a; })()")
    ok('Ctrl+D obrázek duplikuje o 5 mm vedle, nahoru, a vybere kopii', len(dup) == 2
       and abs(dup[1]['x'] - dup[0]['x'] - 5) < 0.01 and abs(dup[1]['y'] - dup[0]['y'] - 5) < 0.01 and dup[1]['z'] > dup[0]['z']
       and J("navrhStrany.view.state.selection.node?.attrs.x") == dup[1]['x'], dup)
    page.keyboard.press(f'{MOD}+z')
    ok('Zpět duplikát vrátí', J(obrazku) == 1, J(obrazku))
    r = J("document.querySelector('.ps-obrazek').getBoundingClientRect().toJSON()")
    page.mouse.click(r['x'] + r['width'] / 2, r['y'] + r['height'] / 2, button='right')
    ok('pravé tlačítko na obrázku otevře nabídku prvku', J("!document.getElementById('nabidka-prvku').hidden"))
    page.click('#nabidka-prvku [data-akce="duplikovat"]')
    ok('Duplikovat z nabídky přidá kopii a nabídku zavře', J(obrazku) == 2 and J("document.getElementById('nabidka-prvku').hidden"), J(obrazku))
    r = J("[...document.querySelectorAll('.ps-obrazek')].pop().getBoundingClientRect().toJSON()")
    page.mouse.click(r['x'] + r['width'] - 4, r['y'] + r['height'] - 12, button='right')
    page.click('#nabidka-prvku [data-akce="smazat"]')
    ok('Smazat z nabídky kopii smaže', J(obrazku) == 1, J(obrazku))
    J("""(() => { const v = navrhStrany.view; let p = null; v.state.doc.forEach((n, q) => { if (n.type.name === 'obrazek') p = q; });
      const { NodeSelection } = navrhStrany; v.dispatch(v.state.tr.setSelection(NodeSelection.create(v.state.doc, p))); })()""")
    ukaz(page, '#obrazek-smazat')
    page.click('#obrazek-smazat')
    ok('obrázek jde smazat', J("document.querySelectorAll('.ps-obrazek').length") == 0)

    # Vložení textu se závorkami a prázdnými řádky.
    J("T.kurzor(navrhStrany.view.state.doc.content.size - 2)")
    J("navrhStrany.view.pasteText('\\n\\n[C]Ahoj [G]světe\\n[Ami]druhý řádek\\n\\nR: [F]refrén')")
    odst = J("[...document.querySelectorAll('.ps-p')].slice(-5).map(p => p.dataset.styl.replace(/-\\d+$/, '') + ':' + p.textContent.replace(/[A-H]#?(mi)?7?(?=[a-zěščřžýáíéůú ])/g, ''))")
    ok('vložený text: odstavce se styly sloka a refrén',
       [o.split(':')[0] for o in odst] == ['sloka', 'sloka', 'refren', 'refren'][-4:] or [o.split(':')[0] for o in odst][-4:] == ['sloka', 'sloka', 'refren', 'refren'], odst)
    nazvy = [(x['n'], x['znak']) for x in J('T.akordy()')]
    ok('vložený text: akordy u znaků', all(x in nazvy for x in [('C', 'A'), ('G', 's'), ('Ami', 'd'), ('F', 'r')]), nazvy)

    # Číslo strany: vrstva nad stranou, tažení s přichycením ke středu, zrcadlení na levé.
    poloha = lambda: J("""(() => { const c = document.querySelector('.ps-cislo-strany'), s = document.getElementById('stranka');
      const r = c.getBoundingClientRect(), p = s.getBoundingClientRect(), k = navrhStrany.meritko() * 96 / 25.4;
      return [Math.round(((r.left + r.width / 2) - p.left) / k * 2) / 2, Math.round(((r.top + r.height / 2) - p.top) / k * 2) / 2]; })()""")
    ok('číslo strany je dole u vnějšího okraje pravé strany', poloha() == [138, 205], poloha())
    ok('číslo není v textu strany', 'ps-cislo-strany' not in J("navrhStrany.view.dom.innerHTML"))
    # Test si stranu předtím přiblížil - číslo dole může být mimo viditelnou plochu.
    J("document.querySelector('.ps-cislo-strany').scrollIntoView({ block: 'center', inline: 'center' })")
    c = J("document.querySelector('.ps-cislo-strany').getBoundingClientRect().toJSON()")
    st = J("document.getElementById('stranka').getBoundingClientRect().toJSON()")
    page.mouse.move(c['x'] + c['width'] / 2, c['y'] + c['height'] / 2)
    page.mouse.down()
    page.mouse.move(st['x'] + st['width'] / 2 + 2 * m, c['y'] + c['height'] / 2, steps=8)
    ok('při tažení je vidět náhled dvojstrany', J("!document.querySelector('.nahled-dvojstrany.plovouci').hidden"))
    page.mouse.up()
    ok('číslo se přichytí ke středu strany', poloha()[0] == 74, poloha())
    ok('a je vybrané jako prvek: štítek Číslo strany, jeho úpravy v liště, náhled dvojstrany zůstane',
       J("document.getElementById('kontext-stitek').textContent.trim()") == 'Číslo strany'
       and J("!document.getElementById('vybrane-cislo').hidden && document.querySelector('.ps-cislo-strany').classList.contains('vybrane')")
       and J("!document.querySelector('.nahled-dvojstrany.plovouci').hidden"))
    J("navrhStrany.cislo().volby.zmen({ cislo: { ...navrhStrany.nastaveni().cislo, x: 138, y: 205 } })")
    # Levou/pravou určuje pozice ve zpěvníku - tady ji test přepne přímo.
    J("navrhStrany.cislo().volby.zmen({ nahledStrany: 'L' })")
    ok('na levé straně je zrcadlově u vnějšího okraje', poloha() == [10, 205], poloha())
    ukaz(page, '[data-cislo-pole="zrcadlit"]')
    page.uncheck('[data-cislo-pole="zrcadlit"]')
    ok('bez zrcadlení na stejném místě', poloha() == [138, 205], poloha())
    ukaz(page, '[data-nastaveni="cisloSkryte"]')
    page.check('[data-nastaveni="cisloSkryte"]')
    ok('na jedné straně jde číslo skrýt', J("document.querySelector('.ps-cislo-strany').classList.contains('skryte')"))
    ukaz(page, '[data-nastaveni="cisloSkryte"]')
    page.uncheck('[data-nastaveni="cisloSkryte"]')
    pl = page.evaluate("document.getElementById('navrh-plocha').getBoundingClientRect().toJSON()")
    page.mouse.move(pl['x'] + 6, pl['y'] + pl['height'] - 6)   # na šedou plochu - bez nápovědy pod myší (první Esc by zavřel ji)
    page.wait_for_timeout(300)       # nápověda mizí s odkladem 160 ms
    page.wait_for_timeout(100)
    page.keyboard.press('Escape')
    ok('Esc výběr čísla zruší (náhled zmizí)', J("document.getElementById('navrh').dataset.vyber") == 'nic'
       and J("document.querySelector('.nahled-dvojstrany.plovouci').hidden"))
    page.click('[data-prikaz="cislo"]')
    ok('Číslo v levé liště číslo vybere (tlačítko zapnuté)', J("document.getElementById('navrh').dataset.vyber") == 'cislo'
       and J("document.querySelector('.nastroj[data-prikaz=\"cislo\"]').classList.contains('aktivni')"))
    page.click('#vypnout-cislovani')
    ok('Vypnout číslování číslo schová a výběr zruší', J("document.querySelector('#stranka .ps-cislo-strany').hidden")
       and J("document.getElementById('navrh').dataset.vyber") == 'nic' and not J("navrhStrany.nastaveni().cislo.zobrazit"))
    page.click('[data-prikaz="cislo"]')
    ok('Číslo v liště číslování zase zapne a číslo vybere', J("navrhStrany.nastaveni().cislo.zobrazit")
       and not J("document.querySelector('#stranka .ps-cislo-strany').hidden") and J("document.getElementById('navrh').dataset.vyber") == 'cislo')
    page.keyboard.press('Escape')

    # Vykreslení mimo editor (čtečka, obrázek pro PDF): musí vypadat přesně jako editor.
    v = J("""async () => {
      const mereni = (koren, meritko) => { const r0 = koren.getBoundingClientRect();
        const m = (r) => [(r.left - r0.left) / meritko, (r.top - r0.top) / meritko];
        return { akordy: [...koren.querySelectorAll('.akord')].map(a => m(a.getBoundingClientRect())),
                 odstavce: [...koren.querySelectorAll('.ps-p')].map(p => m(p.getBoundingClientRect())),
                 znacky: [...koren.querySelectorAll('.ps-zacatek')].map(p => p.dataset.znacka) }; };
      const ed = mereni(document.getElementById('stranka'), navrhStrany.meritko());
      const zdroj = navrhStrany.zdroj();
      const koren = navrhStrany.vykresliStranu(zdroj, { cislo: 7, strana: 'L' });
      const d = document.createElement('div'); d.style.cssText = 'position:fixed;left:0;top:0;z-index:-1';
      d.appendChild(koren); document.body.appendChild(d); await document.fonts.ready;
      const ct = mereni(koren, 1);
      const cislo = koren.querySelector('.ps-cislo-strany')?.textContent;
      d.remove();
      const rozdil = (a, b) => a.length !== b.length ? 999 : Math.max(0, ...a.map((x, i) => Math.max(Math.abs(x[0] - b[i][0]), Math.abs(x[1] - b[i][1]))));
      const { blob, ms } = await navrhStrany.obrazekStrany(zdroj, { cislo: 7 });
      const bmp = await createImageBitmap(blob);
      const c = document.createElement('canvas'); c.width = bmp.width; c.height = bmp.height;
      const x = c.getContext('2d'); x.drawImage(bmp, 0, 0);
      const px = x.getImageData(0, 0, c.width, c.height).data; let cervene = 0, tmave = 0;
      for (let i = 0; i < px.length; i += 4 * 13) { if (px[i] > 150 && px[i+1] < 60 && px[i+2] < 60) cervene++; if (px[i] < 80 && px[i+1] < 80 && px[i+2] < 80) tmave++; }
      const lisi = ed.odstavce.map((x, i) => [i, +(ct.odstavce[i][1] - x[1]).toFixed(1), document.querySelectorAll('#stranka .ps-p')[i].textContent.slice(0, 30)]).filter(x => Math.abs(x[1]) > 0.6).slice(0, 4);
      return { lisi, zlomy: JSON.stringify(zdroj.zlomy), akordy: rozdil(ed.akordy, ct.akordy), odstavce: rozdil(ed.odstavce, ct.odstavce), znacky: ed.znacky.join() === ct.znacky.join(),
               cislo, sirka: bmp.width, ms, cervene, tmave, dolniPolovina: (() => { const d2 = x.getImageData(0, Math.round(c.height * 0.5), c.width, Math.round(c.height * 0.4)).data; let t = 0; for (let i = 0; i < d2.length; i += 4 * 13) if (d2[i] < 80) t++; return t; })() };
    }""")
    ok('vykreslená strana: akordy přesně jako v editoru', v['akordy'] < 0.6, v['akordy'])
    ok('vykreslená strana: odstavce přesně jako v editoru', v['odstavce'] < 0.6, (v['odstavce'], v['lisi'], v['zlomy']))
    ok('vykreslená strana: stejné značky slok', v['znacky'])
    ok('vykreslená strana: číslo strany z pozice', v['cislo'] == '7', v['cislo'])
    ok('obrázek strany 1748 px s textem i akordy', v['sirka'] == 1748 and v['tmave'] > 1000 and v['cervene'] > 100, {k: v[k] for k in ('sirka', 'tmave', 'cervene', 'ms')})
    ok('obrázek strany je zvětšený celý (i spodní polovina)', v['dolniPolovina'] > 100, v['dolniPolovina'])
    # Vektorové PDF strany: vykreslí se pdf.js a porovná po pixelech s obrázkem z prohlížeče.
    # Měří se podíl tmavých pixelů PDF, které mají tmavý pixel obrázku do 2 px (A5 na
    # 1748 px: 2 px = 0,17 mm). WebKit si stránku rozmístí o 1-2 px jinak i sám proti sobě
    # (srovnávací obrázek přes foreignObject), proto má nižší práh.
    v = J("""async () => {
      await new Promise((ok, ch) => { const s = document.createElement('script'); s.src = '/static/vendor/pdfjs/pdf.min.js'; s.onload = ok; s.onerror = ch; document.head.appendChild(s); });
      pdfjsLib.GlobalWorkerOptions.workerSrc = '/static/vendor/pdfjs/pdf.worker.min.js';
      const zdroj = navrhStrany.zdroj();
      const { pdfStrany } = await import('/static/js/strana/pdf-strany.js');
      const { bytes, ms } = await pdfStrany(zdroj, { cislo: 7 });
      const W = 1748;
      const str = await (await pdfjsLib.getDocument({ data: bytes.slice() }).promise).getPage(1);
      const vp = str.getViewport({ scale: W / str.getViewport({ scale: 1 }).width });
      const c1 = document.createElement('canvas'); c1.width = Math.round(vp.width); c1.height = Math.round(vp.height);
      await str.render({ canvasContext: c1.getContext('2d'), viewport: vp }).promise;
      const polozky = (await str.getTextContent()).items.map(i => i.str);
      const { blob } = await navrhStrany.obrazekStrany(zdroj, { cislo: 7, sirkaPx: W });
      const c2 = document.createElement('canvas'); c2.width = c1.width; c2.height = c1.height;
      c2.getContext('2d').drawImage(await createImageBitmap(blob), 0, 0, c2.width, c2.height);
      const w = c1.width, h = c1.height;
      const maska = (c) => { const d = c.getContext('2d').getImageData(0, 0, w, h).data; const m = new Uint8Array(w * h);
        for (let i = 0, j = 0; i < d.length; i += 4, j++) m[j] = (d[i] * 0.3 + d[i+1] * 0.59 + d[i+2] * 0.11) < 140 ? 1 : 0; return m; };
      const A = maska(c1), B = maska(c2);
      let n = 0, shoda = 0;
      for (let y = 0; y < h; y += 2) for (let x = 0; x < w; x += 2) { if (!A[y*w+x]) continue; n++;
        let nasel = false; for (let dy = -2; dy <= 2 && !nasel; dy++) for (let dx = -2; dx <= 2; dx++) { const X = x+dx, Y = y+dy; if (X >= 0 && Y >= 0 && X < w && Y < h && B[Y*w+X]) { nasel = true; break; } } if (nasel) shoda++; }
      // I naopak: co je v prohlížeči, musí být v PDF (neviditelné glyfy, chybějící nadpis).
      let n2 = 0, shoda2 = 0;
      for (let y = 0; y < h; y += 2) for (let x = 0; x < w; x += 2) { if (!B[y*w+x]) continue; n2++;
        let nasel = false; for (let dy = -2; dy <= 2 && !nasel; dy++) for (let dx = -2; dx <= 2; dx++) { const X = x+dx, Y = y+dy; if (X >= 0 && Y >= 0 && X < w && Y < h && A[Y*w+X]) { nasel = true; break; } } if (nasel) shoda2++; }
      return { shoda: shoda / n * 100, zpet: shoda2 / n2 * 100, ms, kB: bytes.length / 1024, polozky };
    }""")
    prah = 96 if jmeno == 'webkit' else 99
    ok(f'PDF strany vypadá jako prohlížeč (shoda ≥ {prah} %)', v['shoda'] >= prah, round(v['shoda'], 2))
    ok(f'všechno z prohlížeče je i v PDF - i nadpis v Noto Serif (shoda ≥ {prah} %)', v['zpet'] >= prah, round(v['zpet'], 2))
    text = ' '.join(v['polozky'])
    ok('text v PDF jde najít (celá slova i s akordem uprostřed a háčky)',
       all(sl in v['polozky'] for sl in ('písně', 'napiš', 'řádek', 'pokračování,')) and 'druhý' in v['polozky'],
       [t for t in v['polozky'] if t.strip()][:16])
    ok('v PDF jsou akordy, značky slok i číslo strany', all(x in v['polozky'] for x in ('G', 'R:', '1.', '7')))
    ok('PDF strany je malé a rychlé', v['kB'] < 100 and v['ms'] < 3000, (round(v['kB'], 1), v['ms']))

    page.click('[data-prikaz="nahled"]')
    ok('Náhled ukáže stranu tak, jak ji uvidí čtečka', J("!document.getElementById('nahled-cteni').hidden && !!document.querySelector('#nahled-cteni .stranka.ps-cteni .akord')"))
    page.keyboard.press('Escape')
    ok('Esc náhled zavře', J("document.getElementById('nahled-cteni').hidden"))

    # Záloha v prohlížeči přežije obnovení stránky.
    page.wait_for_timeout(600)
    pocet = len(J('T.akordy()'))
    J("window.__pred_obnovenim = 1")
    page.reload()
    page.wait_for_function('window.navrhStrany', timeout=15000)
    page.evaluate(POMOCNE)
    ok('rozpracovaná strana přežije obnovení (koncept v prohlížeči)',
       J("window.__pred_obnovenim === undefined") and len(J('T.akordy()')) == pocet, len(J('T.akordy()')))

    ok('bez chyb v konzoli', not chyby, chyby[:3])
    br.close()


def prihlas_editor(p, base, jmeno):
    br = getattr(p, jmeno).launch()
    page = br.new_page(viewport={'width': 1400, 'height': 1000})
    page.goto(base + '/login')
    page.fill('input[name="email"]', 'admin@test.com')
    page.fill('input[name="password"]', T.PASSWORD)
    page.click('button[type="submit"]')
    page.wait_for_load_state('networkidle')
    otevri_editor(page, base)
    return br, page


def test_zlomy(p, base, prohlizece):
    """Strana uložená v jednom prohlížeči se jinde zalomí stejně (WebKit by jinak třetinu
    odstavců zalomil o slovo jinak). Zdroj vznikne v Chromiu, kontroluje se jinde."""
    import random
    print("\n── zlomy řádků napříč prohlížeči ──")
    random.seed(7)
    slova = ('večer ohně sedíme staré písně zpíváme nad lesem hvězdy rozsvítí nikomu spát nechce hraj kytaro '
             'celý kraj ráno kamarád podá hrneček praská suchý klacek dohasíná každý začíná přes hory doly').split()
    ramecky = []
    for _ in range(10):
        odst = []
        for _ in range(12):
            marks = [{'type': 'pismo', 'attrs': {'f': random.choice(['Noto Sans', 'Noto Serif', 'Roboto Condensed', 'Caveat'])}},
                     {'type': 'velikost', 'attrs': {'v': random.choice([8, 9, 9.5, 10, 11, 12])}}]
            if random.random() < 0.3:
                marks.append({'type': 'tucne'})
            odst.append({'type': 'odstavec', 'attrs': {'styl': 'normalni-1'},
                         'content': [{'type': 'text', 'text': ' '.join(random.choice(slova) for _ in range(random.randint(6, 22))), 'marks': marks}]})
        ramecky.append({'type': 'ramecek', 'attrs': {'x': 0, 'y': 0, 'w': random.randint(30, 120), 'h': 2000}, 'content': odst})
    br, page = prihlas_editor(p, base, 'chromium')
    page.evaluate("(o) => { const v = navrhStrany.view; v.dispatch(v.state.tr.replaceWith(0, v.state.doc.content.size, navrhStrany.schema.nodeFromJSON(o).content)); }",
                  {'type': 'doc', 'content': ramecky})
    page.wait_for_timeout(300)
    zdroj = page.evaluate("navrhStrany.zdroj()")
    br.close()
    ok('zdroj si pamatuje zlomy řádků', len(zdroj['zlomy']) > 50, len(zdroj['zlomy']))
    for jmeno in prohlizece:
        br, page = prihlas_editor(p, base, jmeno)
        v = page.evaluate("""async (zdroj) => {
          const mer = async (z) => { const k = navrhStrany.vykresliStranu(z, {}); k.style.height = '6000mm';
            const d = document.createElement('div'); d.style.cssText = 'position:fixed;left:0;top:0;z-index:-1';
            d.appendChild(k); document.body.appendChild(d); await document.fonts.ready; const z2 = navrhStrany.zmerZlomy(k); d.remove(); return z2; };
          const rozdil = (a, b) => { const kl = new Set([...Object.keys(a), ...Object.keys(b)]); let n = 0;
            for (const k of kl) if (JSON.stringify(a[k] || []) !== JSON.stringify(b[k] || [])) n++; return n; };
          return { bez: rozdil(zdroj.zlomy, await mer({ ...zdroj, zlomy: null })), se: rozdil(zdroj.zlomy, await mer(zdroj)) };
        }""", zdroj)
        ok(f'{jmeno}: strana z Chromia se zalomí stejně', v['se'] == 0, f"rozdílných odstavců {v['se']} (bez zapamatovaných zlomů by jich bylo {v['bez']})")
        br.close()


def test_vrstvy_ukazky(page):
    """Vrstvy na ukázce: náplast posunutá pod text, Alt+klik, tažení vybraného prvku pod
    jiným, pořadí, převod strany ze schématu 2. Na konci vrátí ukázku (Zpět)."""
    J = page.evaluate
    hloubka = J("navrhStrany.view.state.doc.toJSON()")
    # PDF kreslí prvky odspodu nahoru: počet výplní náplastí (operátor f) za posledním
    # textem (Tj) - náplast pod textem se kreslí před ním. Logo ukázky je SVG (PDF ho
    # nevloží - ukázka PDF nedělá), proto bez obrázků.
    VYPLNI_NAD_TEXTEM = """async () => { const { pdfStrany } = await import('/static/js/strana/pdf-strany.js');
      const zdroj = navrhStrany.zdroj();
      zdroj.obsah.content = zdroj.obsah.content.filter((n) => n.type !== 'obrazek');
      const { bytes } = await pdfStrany(zdroj, {});
      const { PDFDocument } = await import('/static/vendor/pdf-lib/pdf-lib.js');
      const d = await PDFDocument.load(bytes);
      const obsah = d.getPage(0).node.Contents();
      const proudy = obsah.asArray ? obsah.asArray().map(r => d.context.lookup(r)) : [obsah];
      let t = '';
      for (const p of proudy) {
        const raw = new Blob([p.getContents()]).stream().pipeThrough(new DecompressionStream('deflate'));
        t += new TextDecoder('latin1').decode(await new Response(raw).arrayBuffer()); }
      const radky = t.split('\\n');
      const text = radky.map((r, i) => (/Tj$/.test(r) ? i : -1)).filter((i) => i >= 0);
      return [text.length, radky.slice(text[text.length - 1]).filter((r) => r === 'f').length]; }"""
    pdf_pred = J(VYPLNI_NAD_TEXTEM)
    ok('PDF: náplasti ukázky leží pod textem (kreslí se před ním)', pdf_pred[0] > 0 and pdf_pred[1] == 0, pdf_pred)
    # Náplast o 50 mm výš - pod rámeček písně (ten je ve vrstvách nad ní).
    J("""(() => { const v = navrhStrany.view; const tr = v.state.tr;
      v.state.doc.forEach((n, o) => { if (n.type.name === 'tvar') tr.setNodeMarkup(o, null, { ...n.attrs, y: n.attrs.y - 50 }); });
      v.dispatch(tr); })()""")
    srdce = J("""(() => { const r = document.querySelectorAll('.ps-tvar polygon')[2].getBoundingClientRect();
      return [r.left + r.width / 2, r.top + r.height / 2]; })()""")
    nahore = lambda: J("([x, y]) => { const e = document.elementsFromPoint(x, y).find((x) => !x.closest('.ps-uchyty-vrstva')); return e.closest('.ps-tvar') ? 'tvar' : e.closest('.ps-ramecek') ? 'ramecek' : e.className; }", srdce)
    vyber = lambda: J("(() => { const s = navrhStrany.view.state.selection; return s.node ? s.node.type.name + ':' + s.from : 'text'; })()")
    pozice_srdce = J("(() => { let p = []; navrhStrany.view.state.doc.forEach((n, o) => { if (n.type.name === 'tvar') p.push(o); }); return p[2]; })()")
    ok('náplast posunutá pod text: nahoře je rámeček', nahore() == 'ramecek', nahore())
    na_textu = J("([x, y]) => { const r = document.createRange(), w = document.createTreeWalker(document.querySelector('.ps-ramecek'), NodeFilter.SHOW_TEXT);"
                 " for (let t = w.nextNode(); t; t = w.nextNode()) { r.selectNodeContents(t); for (const q of r.getClientRects())"
                 " if (x >= q.left - 3 && x <= q.right + 3 && y >= q.top - 3 && y <= q.bottom + 3) return true; } return false; }", srdce)
    page.mouse.click(*srdce)
    if na_textu:
        page.wait_for_function("navrhStrany.view.state.selection.empty", timeout=3000)
        ok('klik na text nad náplastí dá kurzor do textu', vyber() == 'text', vyber())
    else:
        ok('klik na prázdné místo rámečku nad náplastí ji vybere (jako PowerPoint)', vyber() == f'tvar:{pozice_srdce}', vyber())
    page.keyboard.press('Escape')
    page.keyboard.down('Alt'); page.mouse.click(*srdce); page.keyboard.up('Alt')
    ok('Alt+klik vybere náplast pod textem', vyber() == f'tvar:{pozice_srdce}', vyber())
    y0 = J(f"navrhStrany.view.state.doc.nodeAt({pozice_srdce}).attrs.y")
    tvaru = J("document.querySelectorAll('.ps-tvar').length")
    page.click('[data-prikaz="naplast"]')
    page.mouse.move(*srdce); page.mouse.down(); page.mouse.move(srdce[0], srdce[1] - 15, steps=4); page.mouse.up()
    y1 = J(f"navrhStrany.view.state.doc.nodeAt({pozice_srdce}).attrs.y")
    ok('vybraná náplast pod textem jde táhnout (i se zapnutým nástrojem, nekreslí se nová)',
       y1 < y0 - 2 and J("document.querySelectorAll('.ps-tvar').length") == tvaru, (y0, y1))
    page.click('[data-prikaz="naplast"]')
    # Bod uvnitř plochy posunutého srdce (ne na okraji).
    srdce = J("""(() => { const p = document.querySelectorAll('.ps-tvar polygon')[2], svg = p.ownerSVGElement, r = p.getBoundingClientRect();
      for (let y = r.top + r.height * 0.5; y < r.bottom; y += 1) { const b = svg.createSVGPoint(); b.x = r.left + r.width / 2; b.y = y;
        if (p.isPointInFill(b.matrixTransform(svg.getScreenCTM().inverse()))) return [b.x, y + 1]; } return null; })()""")
    page.keyboard.press(f'{MOD}+Shift+ArrowUp')
    ok('Ctrl+Shift+↑ dá náplast nad text', nahore() == 'tvar', nahore())
    pdf_po = J(VYPLNI_NAD_TEXTEM)
    ok('PDF: náplast v popředí se kreslí až po textu', pdf_po[1] == 1, pdf_po)
    page.keyboard.press(f'{MOD}+ArrowDown')
    ok('Ctrl+↓ ji dá o vrstvu níž - pod rámeček, se kterým se překrývá', nahore() == 'ramecek', nahore())
    # Vybraná náplast má úchyty (velikost, body) a ty mají přednost i pod textem - klik
    # na místo náplasti mimo ně.
    volne = J("""() => { const p = document.querySelectorAll('.ps-tvar polygon')[2]; const r = p.getBoundingClientRect();
      for (let fy = 0.15; fy < 0.9; fy += 0.05) for (let fx = 0.15; fx < 0.9; fx += 0.05) {
        const x = r.left + r.width * fx, y = r.top + r.height * fy;
        const v = document.elementsFromPoint(x, y);
        if (v.includes(p) && !v.some((e) => e.matches('[data-uchyt], [data-bod]'))) return [x, y]; }
      return null; }""")
    ok('vybraná náplast má i místo bez úchytů', volne is not None, volne)
    page.mouse.click(*(volne or srdce))
    page.wait_for_function("navrhStrany.view.state.selection.empty", timeout=3000)
    ok('obyčejný klik na místo vybrané náplasti pod textem dá kurzor do textu', vyber() == 'text', vyber())
    ok('u rámečku s kurzorem jde Pořadí v liště použít', not J("document.getElementById('poradi-tlacitko').disabled"))
    # Zpět až k původní ukázce.
    for _ in range(8):
        if J("navrhStrany.view.state.doc.toJSON()") == hloubka:
            break
        page.keyboard.press(f'{MOD}+z')
    ok('Zpět vrátí ukázku, jak byla', J("navrhStrany.view.state.doc.toJSON()") == hloubka)
    # Převod schématu 2: vrstvy podle druhu prvku -> z, sken jako podklad, pořadí uzlů beze změny.
    prevod = J("""(() => {
      const r = (x) => ({ type: 'ramecek', attrs: { x, y: 0, w: 10, h: 10 }, content: [{ type: 'odstavec' }] });
      const o = (vrstva) => ({ type: 'obrazek', attrs: { src: 'x', vrstva } });
      const d = navrhStrany.dokumentZeZdroje({ verze: 2, obsah: { type: 'doc', content: [
        o('za'), r(1), o('pred'), { type: 'tvar', attrs: {} }, r(2), o('za')] } });
      return d.content.content.map((n) => [n.type.name, n.attrs.z, !!n.attrs.podklad]);
    })()""")
    ok('strana ze schématu 2 se převede: sken podklad, náplasti a obrázky za textem < rámečky < obrázky před textem',
       prevod == [['obrazek', 0, True], ['ramecek', 3, False], ['obrazek', 5, False], ['tvar', 1, False], ['ramecek', 4, False], ['obrazek', 2, False]], prevod)


def test_uchyty_naplasti(page):
    """Náplast jako v Canvě: klik nástrojem na náplast (i pod textem) ji vybere, úchyty
    mění velikost i u otočené, kolečko otáčí, mnohoúhelník má táhnutelné body."""
    print('\n── úchyty náplasti ──')
    J = page.evaluate
    puvodni = J("navrhStrany.view.state.doc.toJSON()")
    TV = """() => { const v = navrhStrany.view; const s = v.state.selection; const n = s.node;
      return { pocet: v.state.doc.toJSON().content.filter((u) => u.type === 'tvar').length,
               vyber: n ? n.type.name : 'text', a: n ? n.attrs : null }; }"""
    page.click('[data-prikaz="naplast"]')
    page.click('[data-prikaz="naplast-obdelnik"]')
    r = J("(() => { const r = document.querySelectorAll('.ps-ramecek')[0].getBoundingClientRect(); return [r.left, r.top]; })()")
    x0, y0 = r[0] + 60, r[1] + 120
    if J("document.getElementById('navrh').dataset.vyber") == 'naplast':
        page.mouse.click(x0, y0)       # vybraná náplast z dřívějška: klik jen zruší výběr
    page.mouse.move(x0, y0); page.mouse.down(); page.mouse.move(x0 + 80, y0 + 40, steps=5); page.mouse.up()
    t = J(TV)
    pocet = t['pocet']
    page.mouse.click(x0 + 20, y0 + 20)
    t2 = J(TV)
    ok('nástroj Náplast: klik na náplast přes text ji vybere, nekreslí novou', t2['pocet'] == pocet and t2['vyber'] == 'tvar', t2)
    def uchyt(u):
        return J(f"(() => {{ const d = document.querySelector('.ps-uchyty.vybrany[data-druh=tvar] [data-uchyt=\"{u}\"]'); if (!d) return null; const r = d.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }})()")
    def tahni(bod, dx, dy):
        page.mouse.move(*bod); page.mouse.down(); page.mouse.move(bod[0] + dx, bod[1] + dy, steps=6); page.mouse.up()
        page.wait_for_timeout(60)
        return J(TV)['a']
    ok('vybraná náplast má modrý nádech (bílá na bílém jde najít), ostatní ne',
       J("getComputedStyle(document.querySelector('.ps-tvar.vybrany .ps-nadech')).display") == 'block'
       and J("[...document.querySelectorAll('.ps-tvar:not(.vybrany) .ps-nadech')].every(d => getComputedStyle(d).display === 'none')"))
    ok('vybraná náplast má 8 úchytů velikosti a kolečko otočení',
       J("document.querySelectorAll('.ps-uchyty.vybrany[data-druh=tvar] [data-uchyt]').length") == 9 and J("getComputedStyle(document.querySelector('.ps-uchyty.vybrany[data-druh=tvar]')).display") == 'block')
    ok('obdélník táhnutelné body nemá (na to jsou rohy)', J("document.querySelectorAll('.ps-uchyty.vybrany[data-druh=tvar] .ps-bod').length") == 0)
    a0 = J(TV)['a']
    a1 = tahni(uchyt('se'), 30, 15)
    ok('roh vpravo dole zvětší náplast, levý horní roh zůstane', a1['w'] > a0['w'] + 5 and a1['h'] > a0['h'] + 2
       and abs(a1['x'] - a0['x']) < 0.2 and abs(a1['y'] - a0['y']) < 0.2, (a0, a1))
    a2 = tahni(uchyt('w'), -20, 0)
    ok('levý úchyt rozšíří doleva, pravý okraj zůstane', a2['w'] > a1['w'] + 3 and abs((a2['x'] + a2['w']) - (a1['x'] + a1['w'])) < 0.2, (a1, a2))
    o = uchyt('otoc')
    c = J("(() => { const r = document.querySelector('.ps-tvar.vybrany').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
    ok('kolečko otočení je pod náplastí', o[1] > c[1], (o, c))
    page.mouse.move(*o); page.mouse.down(); page.mouse.move(c[0] - 100, c[1] + 2, steps=8); page.mouse.up()
    a3 = J(TV)['a']
    ok('kolečko pod náplastí otočí (u pravého úhlu se přichytí)', a3['otoceni'] == 90 and J("document.getElementById('prvek-otoceni').value") == '90', a3)
    ok('otočení je vidět', 'rotate(90deg)' in J("document.querySelector('.ps-tvar.vybrany').style.transform"))
    a4 = tahni(uchyt('e'), 0, 30)
    ok('u otočené náplasti úchyt táhne v jejích osách (pravý úchyt je teď dole)',
       a4['w'] > a3['w'] + 5 and abs(a4['h'] - a3['h']) < 0.2, (a3, a4))
    page.fill('#prvek-otoceni', '-30'); page.press('#prvek-otoceni', 'Enter')
    ok('otočení jde napsat v liště', J(TV)['a']['otoceni'] == -30, J(TV)['a'])
    cteni = J("""() => { const k = navrhStrany.vykresliStranu(navrhStrany.zdroj(), {});
      return [...k.querySelectorAll('.ps-tvar')].map((t) => t.style.transform).filter(Boolean); }""")
    ok('čtečka náplast otočí stejně', cteni == ['rotate(-30deg)'], cteni)
    pdf = J("""async () => { const { pdfStrany } = await import('/static/js/strana/pdf-strany.js');
      const z = navrhStrany.zdroj(); z.obsah.content = z.obsah.content.filter((n) => n.type !== 'obrazek');
      const { bytes } = await pdfStrany(z, {}); return bytes.length; }""")
    ok('PDF s otočenou náplastí se vyrobí', pdf > 1000, pdf)
    page.keyboard.press('Escape')     # vypne nástroj
    # Mnohoúhelník (srdce ukázky): body
    srd = J("""(() => { const p = document.querySelectorAll('.ps-tvar polygon')[2]; const r = p.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height * 0.6]; })()""")
    page.mouse.click(*srd)
    ok('mnohoúhelník má po výběru všechny body', J("document.querySelectorAll('.ps-uchyty.vybrany[data-druh=tvar] .ps-bod').length") == 10)
    B = "(() => { const d = document.querySelectorAll('.ps-uchyty.vybrany[data-druh=tvar] .ps-bod')[5]; const r = d.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()"
    h0 = J(TV)['a']['h']
    a5 = tahni(J(B), 0, 25)
    ok('tažení bodu změní tvar a obdélník kolem se natáhne', a5['h'] > h0 + 3 and len(a5['body'].split()) == 10, (h0, a5))
    b = J(B)
    page.mouse.click(*b); page.mouse.click(*b)
    a6 = J(TV)['a']
    ok('dvojklik na bod ho odebere', a6 and len(a6['body'].split()) == 9, a6)
    for _ in range(12):
        if J("navrhStrany.view.state.doc.toJSON()") == puvodni:
            break
        page.keyboard.press(f'{MOD}+z')
    ok('Zpět vrátí ukázku, jak byla', J("navrhStrany.view.state.doc.toJSON()") == puvodni)
    # Kreslení dalšího volného tvaru: dosavadní výběr zmizí hned prvním bodem.
    page.mouse.click(*srd)
    ok('(náplast vybraná)', J("document.getElementById('navrh').dataset.vyber") == 'naplast')
    page.click('[data-prikaz="naplast"]')
    page.click('[data-prikaz="naplast-volny"]')
    page.mouse.click(x0 + 150, y0 + 150)
    ok('klik vedle vybrané náplasti jen zruší výběr (nic nekreslí)', J("document.getElementById('navrh').dataset.vyber") == 'nic'
       and J("getComputedStyle(document.querySelector('.ps-uchyty.vybrany[data-druh=tvar]')).display") == 'none'
       and J("document.querySelectorAll('.ps-naplast-nahled *').length") == 0)
    ok('odznačená náplast má s nástrojem obrys jako ostatní',
       J("getComputedStyle(document.querySelector('.ps-tvar.vybrany polygon')).strokeDasharray") == J("getComputedStyle(document.querySelector('.ps-tvar:not(.vybrany) polygon')).strokeDasharray") != 'none')
    page.mouse.click(x0 + 150, y0 + 150)
    ok('další klik už kreslí', J("document.querySelectorAll('.ps-naplast-nahled *').length") > 0)
    page.keyboard.press('Escape'); page.keyboard.press('Escape')
    ok('kresba se nic neuložila', J("navrhStrany.view.state.doc.toJSON()") == puvodni)


def test_otoceni_a_zamek(page, jmeno):
    """Text a obrázky jde otáčet a zvětšovat úchyty jako náplast (i psát do otočeného
    rámečku), PDF otočení sedí s obrazovkou; zamčený prvek se nehne a nejde smazat."""
    print('\n── otočení a zámek ──')
    J = page.evaluate
    puvodni = J("navrhStrany.view.state.doc.toJSON()")
    R = "(() => { let a; navrhStrany.view.state.doc.forEach(n => { if (!a && n.type.name === 'ramecek') a = n.attrs; }); return a; })()"
    O = "(() => { let a; navrhStrany.view.state.doc.forEach(n => { if (!a && n.type.name === 'obrazek' && !n.attrs.podklad) a = n.attrs; }); return a; })()"
    ram = J("(() => { const r = document.querySelector('.ps-ramecek .ps-p').getBoundingClientRect(); return [r.left + 20, r.top + r.height / 2]; })()")
    page.mouse.click(*ram)
    page.wait_for_function("document.getElementById('navrh').dataset.vyber === 'text'", timeout=3000)
    ok('rámeček s kurzorem má 8 úchytů a kolečko', J("document.querySelectorAll('.ps-uchyty.aktivni[data-druh=ramecek] [data-uchyt]').length") == 9
       and J("getComputedStyle(document.querySelector('.ps-uchyty.aktivni[data-druh=ramecek]')).display") == 'block')
    def uchyt(sel, u):
        return J(f"(() => {{ const d = document.querySelector('{sel} [data-uchyt=\"{u}\"]'); const r = d.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }})()")
    def tahni(bod, dx, dy):
        page.mouse.move(*bod); page.mouse.down(); page.mouse.move(bod[0] + dx, bod[1] + dy, steps=6); page.mouse.up()
        page.wait_for_timeout(60)
    tvary = J("""(() => { const u = (k) => document.querySelector(`.ps-uchyty.aktivni[data-druh=ramecek] [data-uchyt=${k}]`).getBoundingClientRect();
      const ram = document.querySelector('.ps-ramecek.aktivni').getBoundingClientRect(); const se = u('se'), n = u('n'), e = u('e'), o = u('otoc');
      return { roh: Math.abs(se.width - se.height) < 0.1, horni: n.width > n.height * 2, bocni: e.height > e.width * 2,
        kolecko: Math.abs(o.width - o.height) < 0.1 && getComputedStyle(document.querySelector('.ps-uchyty.aktivni[data-druh=ramecek] .ps-uchyt-otoc')).borderRadius === '50%',
        naRohu: Math.hypot(se.left + se.width / 2 - ram.right, se.top + se.height / 2 - ram.bottom) < 0.6 }; })()""")
    ok('úchyty: v rozích čtverečky, na stranách pilulky, otočení kolečko; sedí přesně na rohu', all(tvary.values()), tvary)
    a0 = J(R)
    tahni(uchyt('.ps-uchyty.aktivni[data-druh=ramecek]', 's'), 0, -40)
    a1 = J(R)
    ok('spodní úchyt rámeček zkrátí, horní okraj zůstane', a1['h'] < a0['h'] - 5 and a1['y'] == a0['y'] and a1['w'] == a0['w'], (a0, a1))
    page.mouse.click(*ram)
    ok('lišta s formátováním textu a zámkem zůstane v 1280 px na jednom řádku', J("document.querySelector('.navrh-kontext').getBoundingClientRect().height") < 50)
    # Kolečko se Shiftem: po 15° (směr od středu ke kolečku je otočení).
    import math
    stred = J("(() => { const r = document.querySelector('.ps-ramecek.aktivni').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
    # S nástrojem Akord jsou vidět spojnice všech akordů - při otáčení musí jít s textem.
    J('navrhStrany.prepniRezimAkordu(true)')
    o = uchyt('.ps-uchyty.aktivni[data-druh=ramecek]', 'otoc')
    page.keyboard.down('Shift')
    page.mouse.move(*o); page.mouse.down()
    page.mouse.move(stred[0] - 200 * math.sin(math.radians(14)), stred[1] + 200 * math.cos(math.radians(14)), steps=8)
    page.wait_for_timeout(50)
    spoj = J("""(() => { const o = document.querySelector('.spojnice').getBoundingClientRect();
      const ls = [...document.querySelectorAll('.spojnice line.vse')].filter(l => l.style.display !== 'none');
      let max = 0; document.querySelectorAll('.akord-kotva').forEach((k, i) => { const a = k.querySelector('.akord').getBoundingClientRect(), l = ls[i];
        if (l) max = Math.max(max, Math.hypot(+l.getAttribute('x2') + o.left - a.left, +l.getAttribute('y2') + o.top - a.bottom)); });
      return { car: ls.length, odchylka: Math.round(max * 10) / 10 }; })()""")
    page.mouse.up()
    page.keyboard.up('Shift')
    J('navrhStrany.prepniRezimAkordu(false)')
    ok('spojnice akordů se při otáčení rámečku hýbou s ním', spoj['car'] > 0 and spoj['odchylka'] < 1, spoj)
    a2 = J(R)
    ok('kolečko pod rámečkem ho otočí (se Shiftem po 15°)', a2['otoceni'] == 15 and 'rotate(15deg)' in J("document.querySelector('.ps-ramecek').style.transform"), a2)
    delka = J("navrhStrany.view.state.doc.textContent.length")
    page.mouse.click(*J("(() => { const r = document.querySelector('.ps-ramecek .ps-p').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()"))
    page.keyboard.type('Šikmo')
    ok('do otočeného rámečku jde psát', J("navrhStrany.view.state.doc.textContent.length") == delka + 5
       and 'Šikmo' in J("navrhStrany.view.state.doc.firstChild ? navrhStrany.view.state.doc.textContent : ''"))
    # Obrázek (logo ukázky): rohy drží poměr, otočení kolečkem.
    obr = J("(() => { const r = document.querySelector('.ps-obrazek:not(.ps-podklad) img').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
    page.keyboard.press('Escape')
    page.mouse.click(*obr)
    if J("document.getElementById('navrh').dataset.vyber") != 'obrazek':
        page.keyboard.down('Alt'); page.mouse.click(*obr); page.keyboard.up('Alt')
    ok('(obrázek vybraný)', J("document.getElementById('navrh').dataset.vyber") == 'obrazek', J("document.getElementById('navrh').dataset.vyber"))
    navrchu = J("""(() => { const o = document.querySelector('.ps-uchyty.vybrany[data-druh=obrazek] .ps-uchyt-otoc'); const r = o.getBoundingClientRect();
      return [[r.left + r.width / 2, r.top + r.height / 2], [r.left + 3, r.top + r.height / 2], [r.right - 3, r.top + r.height / 2]].every(([x, y]) => document.elementFromPoint(x, y) === o); })()""")
    ok('kolečko otočení u loga dole leží navrchu (nezakryje ho okolí strany ani jiný prvek)', navrchu)
    ok('obrázek má jen 4 rohy a kolečko (strany by ho deformovaly)', J("document.querySelectorAll('.ps-uchyty.vybrany[data-druh=obrazek] [data-uchyt]').length") == 5)
    b0 = J(O)
    stred = J("(() => { const r = document.querySelector('.ps-obrazek.vybrany').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
    o = uchyt('.ps-uchyty.vybrany[data-druh=obrazek]', 'otoc')
    page.mouse.move(*o); page.mouse.down(); page.mouse.move(stred[0] - 60, stred[1] + 60, steps=8); page.mouse.up()
    b1 = J(O)
    ok('kolečko obrázek otočí', abs(b1['otoceni'] - 45) < 1 and b1['w'] == b0['w'], b1)
    tahni(uchyt('.ps-uchyty.vybrany[data-druh=obrazek]', 'se'), 20, 20)
    b2 = J(O)
    ok('roh otočeného obrázku ho zvětší se stejným poměrem', b2['w'] > b1['w'] + 2 and abs(b2['w'] / b2['h'] - b1['w'] / b1['h']) < 0.03, (b1, b2))
    # PDF s otočeným textem a obrázkem jako prohlížeč (pdf.js proti obrázku z prohlížeče).
    v = J("""async () => {
      if (!window.pdfjsLib) await new Promise((ok, ch) => { const s = document.createElement('script'); s.src = '/static/vendor/pdfjs/pdf.min.js'; s.onload = ok; s.onerror = ch; document.head.appendChild(s); });
      pdfjsLib.GlobalWorkerOptions.workerSrc = '/static/vendor/pdfjs/pdf.worker.min.js';
      const zdroj = navrhStrany.zdroj();
      // Logo ukázky je SVG (do PDF nejde) - místo něj tmavé PNG s pruhy, ať je otočení vidět.
      const pl = document.createElement('canvas'); pl.width = 480; pl.height = 140;
      const g = pl.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, 480, 140); g.fillStyle = '#123';
      for (let x = 0; x < 480; x += 60) g.fillRect(x, 0, 30, 140);
      for (const n of zdroj.obsah.content) if (n.type === 'obrazek') n.attrs.src = pl.toDataURL('image/png');
      const { pdfStrany } = await import('/static/js/strana/pdf-strany.js');
      const { bytes } = await pdfStrany(zdroj, {});
      const W = 1748;
      const str = await (await pdfjsLib.getDocument({ data: bytes.slice() }).promise).getPage(1);
      const vp = str.getViewport({ scale: W / str.getViewport({ scale: 1 }).width });
      const c1 = document.createElement('canvas'); c1.width = Math.round(vp.width); c1.height = Math.round(vp.height);
      await str.render({ canvasContext: c1.getContext('2d'), viewport: vp }).promise;
      const polozky = (await str.getTextContent()).items.map(i => i.str);
      const { blob } = await navrhStrany.obrazekStrany(zdroj, { sirkaPx: W });
      const c2 = document.createElement('canvas'); c2.width = c1.width; c2.height = c1.height;
      c2.getContext('2d').drawImage(await createImageBitmap(blob), 0, 0, c2.width, c2.height);
      const w = c1.width, h = c1.height;
      const maska = (c) => { const d = c.getContext('2d').getImageData(0, 0, w, h).data; const m = new Uint8Array(w * h);
        for (let i = 0, j = 0; i < d.length; i += 4, j++) m[j] = (d[i] * 0.3 + d[i+1] * 0.59 + d[i+2] * 0.11) < 140 ? 1 : 0; return m; };
      const A = maska(c1), B = maska(c2);
      let n = 0, shoda = 0;
      for (let y = 0; y < h; y += 2) for (let x = 0; x < w; x += 2) { if (!A[y*w+x]) continue; n++;
        let nasel = false; for (let dy = -2; dy <= 2 && !nasel; dy++) for (let dx = -2; dx <= 2; dx++) { const X = x+dx, Y = y+dy; if (X >= 0 && Y >= 0 && X < w && Y < h && B[Y*w+X]) { nasel = true; break; } } if (nasel) shoda++; }
      return { shoda: shoda / n * 100, polozky };
    }""")
    prah = 94 if jmeno == 'webkit' else 97
    ok(f'PDF s otočeným textem a obrázkem vypadá jako prohlížeč (shoda ≥ {prah} %)', v['shoda'] >= prah, round(v['shoda'], 2))
    ok('otočený text v PDF jde najít', 'Šikmo' in ''.join(v['polozky']), [t for t in v['polozky'] if t.strip()][:8])
    # Zámek: obrázek se nehne, nejde smazat, úchyty nemá; zámek na prvku ho odemkne.
    page.click('#prvek-zamek')
    ok('zámek v liště obrázek zamkne', J(O)['zamceno'] is True and J("document.getElementById('prvek-zamek').getAttribute('aria-pressed')") == 'true')
    ok('zamčený obrázek nemá úchyty, ale znak zámku', J("getComputedStyle(document.querySelector('.ps-uchyty.vybrany[data-druh=obrazek]')).display") == 'none'
       and J("getComputedStyle(document.querySelector('.ps-obrazek.vybrany .ps-zamek')).display") == 'flex')
    b3 = J(O)
    obr = J("(() => { const r = document.querySelector('.ps-obrazek.vybrany').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
    tahni(obr, 40, 30)
    ok('zamčený obrázek tažením nepohne', J(O)['x'] == b3['x'] and J(O)['y'] == b3['y'])
    # Zamčený obrázek klik propouští - vybere ho Alt+klik.
    page.keyboard.down('Alt'); page.mouse.click(*obr); page.keyboard.up('Alt')
    ok('zamčený obrázek vybere Alt+klik', J("document.getElementById('navrh').dataset.vyber") == 'obrazek'
       and J("navrhStrany.view.state.selection.node && navrhStrany.view.state.selection.node.attrs.zamceno") is True)
    page.keyboard.press('Delete')
    ok('Delete zamčený obrázek nesmaže a stavový řádek řekne proč', J(O) is not None and 'Zamčeno' in J("document.getElementById('navrh-popis').textContent"))
    page.keyboard.press(f'{MOD}+d')
    ok('duplikát zamčeného obrázku je odemčený', J("navrhStrany.view.state.selection.node.attrs.zamceno") is False)
    page.keyboard.press(f'{MOD}+z')
    page.keyboard.down('Alt'); page.mouse.click(*obr); page.keyboard.up('Alt')
    zamek = J("(() => { const r = document.querySelector('.ps-obrazek.vybrany .ps-zamek').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
    page.mouse.click(*zamek)
    ok('klik na zámek na prvku odemkne', J(O)['zamceno'] is False)
    # Rámeček: zamčený se za lištu nehne, text v něm jde psát dál.
    page.mouse.click(*ram)
    page.click('#prvek-zamek')
    ok('zámek zamkne i rámeček s kurzorem', J(R)['zamceno'] is True)
    lista = J("(() => { const r = document.querySelector('.ps-ramecek.aktivni > .ps-prvek-lista').getBoundingClientRect(); return [r.left + 30, r.top + r.height / 2]; })()")
    r0 = J(R)
    tahni(lista, 30, 30)
    ok('zamčený rámeček se za lištu nehne', J(R)['x'] == r0['x'] and J(R)['y'] == r0['y'])
    page.mouse.click(*ram)
    page.keyboard.type('Z')
    ok('do zamčeného rámečku jde psát', 'Z' in J("navrhStrany.view.state.doc.textContent"))
    # Nový text i přes existující rámeček (jinak by přes celostránkový nešel přidat další).
    pocet_r = J("document.querySelectorAll('.ps-ramecek').length")
    page.click('[data-prikaz="ramecek"]')
    page.mouse.click(*ram)
    ok('Nový text klikem do existujícího textu založí nový rámeček', J("document.querySelectorAll('.ps-ramecek').length") == pocet_r + 1
       and not J("document.querySelector('.navrh').classList.contains('rezim-textu')"))
    for _ in range(30):
        if J("navrhStrany.view.state.doc.toJSON()") == puvodni:
            break
        page.keyboard.press(f'{MOD}+z')
    ok('Zpět vrátí ukázku, jak byla', J("navrhStrany.view.state.doc.toJSON()") == puvodni)


def test_vice_prvku(page):
    """Výběr více prvků: Shift+klik přidá a odebere, tažení posune všechny (jeden krok
    Zpět), šipky, výběr obdélníkem z prázdného místa, smazání, duplikát a zámek naráz."""
    print('\n── výběr více prvků ──')
    J = page.evaluate
    puvodni = J("navrhStrany.view.state.doc.toJSON()")
    # Strana: rámeček nahoře, dvě náplasti pod ním (pod rámečkem je prázdný papír).
    J("""(o) => { const v = navrhStrany.view, S = navrhStrany.schema;
      const ram = o.content.find((n) => n.type === 'ramecek');
      ram.attrs = { ...ram.attrs, x: 10, y: 10, w: 100, h: 70, otoceni: 0, zamceno: false, z: 1 };
      const tvar = (x, z) => ({ type: 'tvar', attrs: { x, y: 140, w: 25, h: 15, barva: '#cccccc', z } });
      const obsah = S.nodeFromJSON({ type: 'doc', content: [ram, tvar(20, 2), tvar(60, 3)] }).content;
      v.dispatch(v.state.tr.replaceWith(0, v.state.doc.content.size, obsah)); }""", puvodni)
    page.wait_for_timeout(100)
    A = "navrhStrany.view.state.doc.toJSON().content.map((n) => [n.type, n.attrs.x, n.attrs.y, !!n.attrs.zamceno])"
    vyber = lambda: J("document.getElementById('navrh').dataset.vyber")
    vybranych = lambda: J("document.querySelectorAll('.ve-vyberu').length")
    def stred(sel, i=0):
        return J(f"(() => {{ const r = document.querySelectorAll('{sel}')[{i}].getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }})()")
    def tahni(bod, dx, dy, shift=False):
        if shift: page.keyboard.down('Shift')
        page.mouse.move(*bod); page.mouse.down(); page.mouse.move(bod[0] + dx, bod[1] + dy, steps=6); page.mouse.up()
        if shift: page.keyboard.up('Shift')
        page.wait_for_timeout(80)
    page.mouse.click(*stred('.ps-tvar polygon', 0))
    ok('klik vybere jednu náplast', vyber() == 'naplast')
    page.keyboard.down('Shift'); page.mouse.click(*stred('.ps-tvar polygon', 1)); page.keyboard.up('Shift')
    ok('Shift+klik přidá druhou náplast: vybrané 2', vyber() == 'vice' and vybranych() == 2, (vyber(), vybranych()))
    ok('štítek a lišta výběru více', J("document.getElementById('kontext-stitek').textContent.trim()") == 'Vybráno: 2 prvky'
       and not J("document.querySelector('.skupina[data-pro=vice]').hidden") and J("document.querySelector('.skupina[data-pro=prvek]').hidden"))
    page.keyboard.down('Shift'); page.mouse.click(*stred('.ps-ramecek .ps-p')); page.keyboard.up('Shift')
    ok('Shift+klik do textu přidá rámeček', vybranych() == 3 and not J("navrhStrany.view.hasFocus()"), vybranych())
    pred = J(A)
    k = J("navrhStrany.meritko()") * 96 / 25.4
    tahni(stred('.ps-tvar polygon', 0), 10 * k, 5 * k)
    po = J(A)
    ok('tažení posune všechny tři o 10 × 5 mm', all(abs(b[1] - a[1] - 10) < 0.01 and abs(b[2] - a[2] - 5) < 0.01 for a, b in zip(pred, po)), (pred, po))
    ok('a výběr zůstane', vyber() == 'vice' and vybranych() == 3)
    page.keyboard.press(f'{MOD}+z')
    ok('Zpět vrátí přesun všech jedním krokem', J(A) == pred, J(A))
    page.keyboard.press('ArrowRight'); page.keyboard.press('Shift+ArrowDown')
    ok('šipky posunou všechny (0,5 mm, se Shiftem 5 mm)', all(abs(b[1] - a[1] - 0.5) < 0.01 and abs(b[2] - a[2] - 5) < 0.01 for a, b in zip(pred, J(A))), J(A))
    page.keyboard.press(f'{MOD}+z'); page.keyboard.press(f'{MOD}+z')
    page.keyboard.down('Shift'); page.mouse.click(*stred('.ps-ramecek .ps-p')); page.keyboard.up('Shift')
    ok('Shift+klik na vybraný prvek ho odebere', vybranych() == 2 and not J("document.querySelector('.ps-ramecek').classList.contains('ve-vyberu')"))
    page.mouse.click(*stred('.ps-tvar polygon', 1))
    ok('klik na prvek výběru bez tahu vybere jen ten prvek', vyber() == 'naplast' and vybranych() == 0, (vyber(), vybranych()))
    # Kurzor v rámečku mimo obdélník: jeho lišta se po výběru obdélníkem nesmí ukázat.
    page.mouse.click(*stred('.ps-ramecek .ps-p'))
    # Obdélník z prázdného papíru pod rámečkem přes obě náplasti (rámeček ne).
    st = J("(() => { const r = document.getElementById('stranka').getBoundingClientRect(); return [r.left, r.top]; })()")
    bod = lambda x, y: (st[0] + x * k, st[1] + y * k)
    ok('výchozí bod obdélníku je prázdný papír', J(f"document.elementFromPoint({bod(5, 120)[0]}, {bod(5, 120)[1]}).closest('.ps-ramecek, .ps-tvar') === null"))
    a, b = bod(5, 120), bod(100, 170)
    tahni(a, b[0] - a[0], b[1] - a[1])
    ok('tažení z prázdného místa vybere obdélníkem obě náplasti', vyber() == 'vice' and vybranych() == 2 and not J("document.querySelector('.vyber-obdelnik')"), (vyber(), vybranych()))
    page.wait_for_timeout(250)
    listy = J("[...document.querySelectorAll('.ps-prvek-lista')].map((l) => getComputedStyle(l).opacity)")
    ok('po výběru obdélníkem nesvítí lišta žádného prvku (ani rámečku s kurzorem)', all(float(x) == 0 for x in listy), listy)
    page.mouse.move(*stred('.ps-ramecek .ps-p')); page.wait_for_timeout(250)
    ok('ani lišta prvku pod myší', float(J("getComputedStyle(document.querySelector('.ps-ramecek .ps-prvek-lista')).opacity")) == 0)
    # Směr tahu: doprava jen prvky celé uvnitř, doleva i dotknuté. Obdélník začíná na
    # prázdném papíře nad nebo pod rámečkem a zasáhne jeho pravý okraj.
    rr = J("document.querySelector('.ps-ramecek').getBoundingClientRect().toJSON()")
    # Řádek nad nebo pod rámečkem, kde jsou oba výchozí body (30 px vlevo a vpravo od
    # jeho pravé hrany) prázdné místo - totéž pravidlo jako editor (navrh-plocha).
    radek = J("""(r) => { const prazdne = (x, y) => { const t = document.elementFromPoint(x, y);
        return t && (t === navrhStrany.view.dom || ['stranka', 'navrh-plocha', 'dvojstrana', 'stranka-obal'].includes(t.id) || t.classList.contains('ps-mimo')); };
      for (let d = 15; d < 200; d += 5) for (const [y, smer] of [[r.bottom + d, -1], [r.top - d, 1]])
        if (prazdne(r.right - 30, y) && prazdne(r.right + 30, y)) return [y, smer, d];
      return null; }""", rr)
    y0, smer, d = radek
    zac_p, kon_p = (rr['right'] - 30, y0), (rr['right'] + 30, y0 + smer * (d + 40))
    zac_l = kon_p[0]
    ok('výchozí body tahů jsou prázdný papír', J(f"[[{zac_p[0]}, {zac_p[1]}], [{zac_l}, {zac_p[1]}]].every(([x, y]) => {{ const e = document.elementFromPoint(x, y); return e && !e.closest('.ps-ramecek, .ps-tvar, .ps-obrazek, .ps-prvek-lista'); }})"))
    tahni(zac_p, kon_p[0] - zac_p[0], kon_p[1] - zac_p[1], shift=True)
    ok('tah doprava přes část rámečku ho nevybere (jen prvky celé uvnitř)', vybranych() == 2, vybranych())
    tahni((zac_l, zac_p[1]), zac_p[0] - zac_l, kon_p[1] - zac_p[1], shift=True)
    ok('tah doleva vybere i dotknuté: se Shiftem přidá rámeček', vybranych() == 3, vybranych())
    page.keyboard.press(f'{MOD}+d')
    ok('Ctrl+D duplikuje všechny a vybere kopie', len(J(A)) == 6 and vybranych() == 3
       and all(x[0] == y[0] and abs(y[1] - x[1] - 5) < 0.01 for x, y in zip(J(A)[:3], J(A)[3:])), J(A))
    page.keyboard.press('Delete')
    ok('Delete smaže vybrané (kopie)', len(J(A)) == 3 and vyber() == 'nic', (J(A), vyber()))
    page.keyboard.press(f'{MOD}+z')
    ok('Zpět smazání vrátí', len(J(A)) == 6)
    page.keyboard.press(f'{MOD}+z')
    ok('Zpět duplikátu kopie odebere', J(A) == pred, J(A))
    tahni(a, b[0] - a[0], b[1] - a[1])
    # Rámeček skupiny: kolem obou náplastí (20..85 × 140..155 mm), kolečko otočí kolem středu.
    sk = J("(() => { const r = document.querySelector('.ps-skupina').getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; })()")
    ok('kolem výběru je rámeček skupiny s rohy a kolečkem',
       abs(sk[2] - 65 * k) < 2 and abs(sk[3] - 15 * k) < 2 and J("document.querySelectorAll('.ps-skupina [data-uchyt]').length") == 5, (sk, 65 * k))
    G = (sk[0] + sk[2] / 2, sk[1] + sk[3] / 2)
    tahni(stred('.ps-skupina .ps-uchyt-otoc'), 0, 0)      # klik na kolečko nic nezmění
    ok('klik na kolečko skupinu neotočí', J(A) == pred, J(A))
    bod_k = stred('.ps-skupina .ps-uchyt-otoc')
    page.mouse.move(*bod_k); page.mouse.down(); page.mouse.move(G[0] + 30, G[1] + 3, steps=6); page.mouse.move(G[0] + 80, G[1], steps=3); page.mouse.up()
    page.wait_for_timeout(80)
    o = J("navrhStrany.view.state.doc.toJSON().content.filter((n) => n.type === 'tvar').map((n) => n.attrs)")
    import math
    stredy = [(t['x'] + t['w'] / 2, t['y'] + t['h'] / 2) for t in o]
    ok('kolečko otočí obě náplasti o -90° kolem společného středu (52,5; 147,5)',
       all(t['otoceni'] == -90 for t in o) and abs(stredy[0][0] - 52.5) < 0.2 and abs(stredy[0][1] - 167.5) < 0.2
       and abs(stredy[1][1] - 127.5) < 0.2 and abs(math.dist(*stredy) - 40) < 0.2, o)
    page.keyboard.press(f'{MOD}+z')
    ok('Zpět otočení vrátí jedním krokem, výběr zůstane', J(A) == pred and vyber() == 'vice' and vybranych() == 2, J(A))
    nw, se = stred('.ps-skupina .ps-uchyt-nw'), stred('.ps-skupina .ps-uchyt-se')
    page.mouse.move(*se); page.mouse.down(); page.mouse.move(se[0] + 20, se[1] + 10, steps=4)
    page.mouse.move(nw[0] + 2 * (se[0] - nw[0]), nw[1] + 2 * (se[1] - nw[1]), steps=4); page.mouse.up()
    page.wait_for_timeout(80)
    o = J("navrhStrany.view.state.doc.toJSON().content.filter((n) => n.type === 'tvar').map((n) => [n.attrs.x, n.attrs.y, n.attrs.w, n.attrs.h])")
    ok('roh zvětší obě 2× od protějšího rohu', all(abs(x - y) < 0.3 for x, y in zip(o[0] + o[1], [20, 140, 50, 30, 100, 140, 50, 30])), o)
    page.keyboard.press(f'{MOD}+z')
    ok('Zpět zvětšení vrátí', J(A) == pred, J(A))
    page.mouse.move(*se); page.mouse.down(); page.mouse.move(nw[0] + 1, nw[1] + 1, steps=6); page.mouse.up()
    o = J("navrhStrany.view.state.doc.toJSON().content.filter((n) => n.type === 'tvar').map((n) => n.attrs.w)")
    ok('zmenšení se zastaví na nejmenší velikosti, nic nezmizí', all(w > 0 for w in o) and len(o) == 2, o)
    page.keyboard.press(f'{MOD}+z')
    page.click('#vice-zamek')
    ok('zamčené: rámeček skupiny zmizí', J("document.querySelector('.ps-skupina').hidden"))
    ok('Zamknout zamkne oba', all(x[3] for x in J(A)[1:]) and J("document.getElementById('vice-zamek').getAttribute('aria-pressed')") == 'true', J(A))
    tahni(stred('.ps-tvar polygon', 0), 10 * k, 0)
    ok('zamčené se tažením nehnou', [x[1] for x in J(A)] == [x[1] for x in pred], J(A))
    page.keyboard.press('Delete')
    ok('zamčené Delete nesmaže', len(J(A)) == 3)
    page.click('#vice-zamek')
    ok('druhý klik oba odemkne', not any(x[3] for x in J(A)), J(A))
    J('window.Napoveda && Napoveda.skryj()')     # Esc by nejdřív zavřel nápovědu tlačítka
    page.keyboard.press('Escape')
    ok('Esc výběr zruší', vyber() == 'nic' and vybranych() == 0)
    J("(o) => { const v = navrhStrany.view; v.dispatch(v.state.tr.replaceWith(0, v.state.doc.content.size, navrhStrany.schema.nodeFromJSON(o).content)); }", puvodni)


def test_lista_neposkoci(page):
    """Užší okno (1126 px): lišta nad stranou se zalomí, ale při psaní akordů nemění
    výšku - jinak strana poskočí a další klik trefí jiný řádek."""
    print('\n── lišta při psaní akordů ──')
    J = page.evaluate
    puvodni = page.viewport_size
    page.set_viewport_size({'width': 1126, 'height': 759})
    page.wait_for_timeout(300)
    J("navrhStrany.view.focus()")
    top = lambda: round(J("document.getElementById('stranka').getBoundingClientRect().top"))
    znak = lambda k, i: J(f"""(() => {{ const p = [...document.querySelectorAll('.ps-ramecek .ps-p')].filter(x => x.textContent.trim().length > 12 && !x.querySelector('.akord-kotva'))[{k}];
      const t = document.createTreeWalker(p, NodeFilter.SHOW_TEXT).nextNode(); const r = document.createRange(); r.setStart(t, {i}); r.setEnd(t, {i} + 1);
      const b = r.getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; }})()""")
    # Výška se smí změnit při zapnutí nástroje, při vkládání akordů už ne.
    J('navrhStrany.prepniRezimAkordu(true)'); page.wait_for_timeout(100)
    vysky = [top()]
    page.mouse.click(*znak(0, 2)); page.wait_for_timeout(100); vysky.append(top())
    page.keyboard.type('Ami'); page.keyboard.press('Enter'); page.wait_for_timeout(100); vysky.append(top())
    page.mouse.click(*znak(0, 6)); page.wait_for_timeout(100); vysky.append(top())
    page.keyboard.type('C'); page.keyboard.press('Enter'); page.wait_for_timeout(100); vysky.append(top())
    ok('strana při vkládání akordů neposkočí (lišta drží výšku)', len(set(vysky)) == 1, vysky)
    page.keyboard.press(f'{MOD}+z'); page.keyboard.press(f'{MOD}+z')
    J('navrhStrany.prepniRezimAkordu(false)')
    page.set_viewport_size(puvodni)
    page.wait_for_timeout(200)


def test_zamcene_propadaji(page):
    """Zamčený obrázek a náplast (i sken strany) jsou pro klik průhledné: klik projde
    skrz, obdélník se přes ně táhne, vybírá je Alt+klik. Sken je zamčený obrázek -
    po odemčení obyčejný (jde smazat)."""
    print('\n── zamčené prvky propadají ──')
    J = page.evaluate
    puvodni = J("navrhStrany.view.state.doc.toJSON()")
    obr = J("(() => { let s; navrhStrany.view.state.doc.forEach(n => { if (!s && n.type.name === 'obrazek') s = n.attrs.src; }); return s; })()")
    # Rámeček nahoře; pod ním zamčená náplast a uložený sken (bez zámku - starší strana).
    J("""([o, src]) => { const v = navrhStrany.view;
      const ram = o.content.find((n) => n.type === 'ramecek');
      ram.attrs = { ...ram.attrs, x: 10, y: 10, w: 100, h: 60, otoceni: 0, zamceno: false, z: 2 };
      const zdroj = { verze: 3, nastaveni: {}, obsah: { type: 'doc', content: [
        { type: 'obrazek', attrs: { src, x: 0, y: 0, w: 148, h: 210, podklad: true, zamceno: false, z: 0 } },
        ram, { type: 'tvar', attrs: { x: 20, y: 120, w: 40, h: 30, barva: '#cccccc', z: 3, zamceno: true } }] } };
      const doc = navrhStrany.dokumentZeZdroje(zdroj);
      v.dispatch(v.state.tr.replaceWith(0, v.state.doc.content.size, doc.content)); }""", [puvodni, obr])
    page.keyboard.press('Escape')
    page.wait_for_timeout(100)
    vyber = lambda: J("document.getElementById('navrh').dataset.vyber")
    A = "navrhStrany.view.state.doc.toJSON().content.map((n) => [n.type, !!n.attrs.podklad, !!n.attrs.zamceno])"
    ok('starší uložený sken se otevře zamčený', J(A)[0] == ['obrazek', True, True], J(A))
    k = J("navrhStrany.meritko()") * 96 / 25.4
    st = J("(() => { const r = document.getElementById('stranka').getBoundingClientRect(); return [r.left, r.top]; })()")
    bod = lambda x, y: (st[0] + x * k, st[1] + y * k)
    page.mouse.click(*bod(40, 135))
    ok('klik na zamčenou náplast projde skrz (nic nevybere)', vyber() == 'nic', vyber())
    page.keyboard.down('Alt'); page.mouse.click(*bod(40, 135)); page.keyboard.up('Alt')
    ok('Alt+klik zamčenou náplast vybere', vyber() == 'naplast', vyber())
    page.keyboard.press('Escape')
    # Obdélník začatý na zamčené náplasti (a skenu) vybírá dál - přes rámeček.
    a, b = bod(40, 135), bod(10, 20)     # doleva: stačí dotyk
    page.mouse.move(*a); page.mouse.down(); page.mouse.move(b[0], b[1], steps=6); page.mouse.up()
    page.wait_for_timeout(80)
    ok('výběr obdélníkem jde táhnout i přes zamčené (rámeček se vybere)', vyber() == 'text', vyber())
    page.keyboard.press('Escape')
    # Sken: Alt+klik ho vybere, odemčení z něj udělá obyčejný obrázek, pak jde smazat.
    page.keyboard.down('Alt'); page.mouse.click(*bod(130, 190)); page.keyboard.up('Alt')
    ok('Alt+klik vybere sken strany', vyber() == 'obrazek' and J("document.getElementById('navrh-popis').textContent").startswith('Sken strany'),
       (vyber(), J("document.getElementById('navrh-popis').textContent")))
    page.keyboard.press('Delete')
    ok('zamčený sken Delete nesmaže', len(J(A)) == 3)
    page.click('#prvek-zamek')
    ok('odemčený sken je obyčejný obrázek', J(A)[0] == ['obrazek', False, False], J(A))
    page.keyboard.press('Delete')
    ok('a jde smazat', [x[0] for x in J(A)] == ['ramecek', 'tvar'], J(A))
    J("(o) => { const v = navrhStrany.view; v.dispatch(v.state.tr.replaceWith(0, v.state.doc.content.size, navrhStrany.schema.nodeFromJSON(o).content)); }", puvodni)
    page.keyboard.press('Escape')


def test_volne_akordy(page):
    """Volný akord nad skenem: nástroj Akord tahem vloží akord s podkladem, klikem bez
    podkladu, transpozice, přichycení na výšku, Zarovnat na výšku, čtečka, PDF a kapátko
    (barva z původního skenu, i na kraji prvku)."""
    print('\n── volné akordy a kapátko ──')
    J = page.evaluate
    puvodni = J("navrhStrany.view.state.doc.toJSON()")
    # „Sken“: žlutý papír s černým obdélníkem (px 40-70 × 40-60 z 296 × 420 = 20-35 × 20-30 mm).
    sken = J("""(() => { const c = document.createElement('canvas'); c.width = 296; c.height = 420;
      const g = c.getContext('2d'); g.fillStyle = '#f3e9c8'; g.fillRect(0, 0, 296, 420);
      g.fillStyle = '#000000'; g.fillRect(40, 40, 30, 20); return c.toDataURL('image/png'); })()""")
    J("""(src) => { const v = navrhStrany.view, S = navrhStrany.schema;
      const doc = S.nodes.doc.create(null, [S.nodes.obrazek.create({ src, x: 0, y: 0, w: 148, h: 210, podklad: true, zamceno: true })]);
      v.dispatch(v.state.tr.replaceWith(0, v.state.doc.content.size, doc.content)); }""", sken)
    page.wait_for_timeout(200)
    volne = lambda: J("""(() => { const o = []; navrhStrany.view.state.doc.forEach((n, pos) => {
      if (n.type.name === 'volnyAkord') o.push({ pos, ...n.attrs }); }); return o; })()""")

    def bod(xmm, ymm):
        return J(f"""(() => {{ const r = document.getElementById('stranka').getBoundingClientRect(); const k = 96 / 25.4 * navrhStrany.meritko();
          return [r.left + {xmm} * k, r.top + {ymm} * k]; }})()""")

    J("navrhStrany.prepniRezimAkordu(true)")
    page.check('#akord-pozadi')
    (x0, y0), (x1, y1) = bod(20, 20), bod(36, 28)
    page.mouse.move(x0, y0); page.mouse.down(); page.mouse.move(x1, y1, steps=5); page.mouse.up()
    page.wait_for_timeout(100)
    page.keyboard.type('Ami'); page.keyboard.press('Enter'); page.wait_for_timeout(100)
    v = volne()
    ok('nástroj Akord: tah mimo text vloží volný akord s bílým podkladem přes taženou plochu',
       len(v) == 1 and v[0]['n'] == 'Ami' and v[0]['pozadi'] and v[0]['barva'] == '#ffffff'
       and abs(v[0]['w'] - 16) < 0.3 and abs(v[0]['h'] - 8) < 0.3, v)
    stred = J("""(() => { const d = document.querySelector('.ps-volny-akord'), a = d.querySelector('.akord').getBoundingClientRect(), r = d.getBoundingClientRect();
      return [Math.round(a.left + a.width / 2 - r.left - r.width / 2), Math.round(a.top + a.height / 2 - r.top - r.height / 2)]; })()""")
    ok('akord je uprostřed podkladu', stred == [0, 0], stred)
    page.keyboard.press(f'{MOD}+z'); page.wait_for_timeout(100)
    ok('vložení je jeden krok Zpět', volne() == [])
    page.keyboard.press(f'{MOD}+Shift+z'); page.wait_for_timeout(100)

    # Se zapnutým nástrojem je podklad v liště pro další akordy - vybraný (právě vložený) se nemění.
    J("navrhStrany.prepniRezimAkordu(true)")
    page.uncheck('#akord-pozadi'); page.wait_for_timeout(50)
    page.mouse.click(*bod(60, 24.5)); page.wait_for_timeout(100)
    page.keyboard.type('C#mi7'); page.keyboard.press('Enter'); page.wait_for_timeout(100)
    v = volne()
    ok('odškrtnutí podkladu platí pro další akordy, vložený zůstane s podkladem',
       len(v) == 2 and v[0]['pozadi'] and not v[1]['pozadi'], v)
    sirky = J("""(() => { const d = document.querySelectorAll('.ps-volny-akord')[1];
      return [d.querySelector('.akord').getBoundingClientRect().width, d.getBoundingClientRect().width]; })()""")
    ok('akord bez podkladu: obdélník ho obepne', sirky[0] <= sirky[1] <= sirky[0] * 1.3, sirky)
    page.click('[data-prikaz="transp-nahoru"]'); page.wait_for_timeout(100)
    v = volne()
    ok('transpozice strany posune i volné akordy (a obdélník bez podkladu se přizpůsobí)',
       [a['n'] for a in v] == ['Bmi', 'Dmi7'] and v[1]['w'] < 8.7, [(a['n'], a['w']) for a in v])

    J("navrhStrany.prepniRezimAkordu(false)")
    a, b = v
    (sx, sy) = bod(b['x'] + b['w'] / 2, b['y'] + b['h'] / 2)
    (tx, ty) = bod(b['x'] + b['w'] / 2 + 10, a['y'] + a['h'] / 2 + 0.8)
    page.mouse.move(sx, sy); page.mouse.down(); page.mouse.move(tx, ty, steps=6)
    voditko = J("!document.querySelector('.voditko-akordu').hidden")
    page.mouse.up(); page.wait_for_timeout(100)
    v = volne()
    stredy = [round(x['y'] + x['h'] / 2, 2) for x in v]
    ok('tažený akord se přichytí na výšku jiného (s vodítkem)', voditko and stredy[0] == stredy[1], stredy)
    J("""(p) => { const v = navrhStrany.view, n = v.state.doc.nodeAt(p); v.dispatch(v.state.tr.setNodeMarkup(p, null, { ...n.attrs, y: n.attrs.y + 3 })); }""", v[1]['pos'])
    page.keyboard.down('Shift')
    r = J("(() => { const r = document.querySelectorAll('.ps-volny-akord')[0].getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
    page.mouse.click(*r)
    page.keyboard.up('Shift')
    page.wait_for_timeout(100)
    ok('dva vybrané volné akordy nabídnou Zarovnat na výšku', J("!document.getElementById('vice-zarovnat').hidden"))
    page.click('#vice-zarovnat'); page.wait_for_timeout(100)
    v = volne()
    stredy = [round(x['y'] + x['h'] / 2, 2) for x in v]
    ok('Zarovnat na výšku: oba na výšce akordu vlevo', stredy[0] == stredy[1], stredy)

    zdroj = J("navrhStrany.zdroj()")
    ct = J("""(z) => { const k = navrhStrany.vykresliStranu(z); document.body.appendChild(k);
      const o = [...k.querySelectorAll('.ps-volny-akord')].map((d) => [getComputedStyle(d.querySelector('.akord'), '::before').content,
        d.classList.contains('s-pozadim'), getComputedStyle(d.querySelector('.ps-akord-pozadi')).backgroundColor]);
      k.remove(); return o; }""", zdroj)
    ok('čtečka nakreslí volné akordy i s podkladem', ct == [['"Bmi"', True, 'rgb(255, 255, 255)'], ['"Dmi7"', False, 'rgba(0, 0, 0, 0)']], ct)
    pdf = J("""async (z) => { const { pdfStrany } = await import('/static/js/strana/pdf-strany.js');
      const { bytes } = await pdfStrany(z); return Array.from(bytes.slice(0, 5)); }""", zdroj)
    ok('PDF strany s volnými akordy se vyrobí', bytes(pdf) == b'%PDF-', pdf)

    # Kapátko: vybraný akord (nástroj vypnutý), barva podkladu ze skenu.
    J("""(p) => { const v = navrhStrany.view; v.focus(); v.dispatch(v.state.tr.setSelection(navrhStrany.NodeSelection.create(v.state.doc, p))); }""", v[0]['pos'])
    page.wait_for_timeout(100)
    tl = page.locator('#akord-pozadi-barva + .kapatko')
    ok('u barvy podkladu (a u ostatních barev) je kapátko', tl.count() == 1 and J("document.querySelectorAll('.navrh-kontext .kapatko').length") >= 3)
    tl.click()
    page.mouse.move(*bod(100, 150)); page.wait_for_timeout(80)
    papir = J("document.querySelector('.kapatko-kod').textContent")
    page.mouse.move(*bod(33.5, 28.5)); page.wait_for_timeout(80)
    cerna = J("document.querySelector('.kapatko-kod').textContent")
    r = J("(() => { const r = document.querySelectorAll('.ps-volny-akord')[0].getBoundingClientRect(); return [Math.ceil(r.left) + 1, Math.ceil(r.top) + 1]; })()")
    page.mouse.move(*r); page.wait_for_timeout(80)
    kraj = J("document.querySelector('.kapatko-kod').textContent")
    ok('lupa kapátka čte barvu ze skenu (papír, černá) i z podkladu akordu až po kraj', [papir, cerna, kraj] == ['#f3e9c8', '#000000', '#ffffff'], [papir, cerna, kraj])
    page.mouse.click(*bod(33.5, 28.5)); page.wait_for_timeout(100)
    ok('klik nabere barvu do podkladu vybraného akordu a kapátko zavře',
       volne()[0]['barva'] == '#000000' and J("!document.querySelector('.kapatko-vrstva')"), volne()[0]['barva'])
    page.keyboard.press(f'{MOD}+z'); page.wait_for_timeout(100)
    ok('nabraná barva jde vrátit jedním Zpět', volne()[0]['barva'] == '#ffffff', volne()[0]['barva'])
    tl.click(); page.keyboard.press('Escape'); page.wait_for_timeout(50)
    ok('Esc kapátko zruší', J("!document.querySelector('.kapatko-vrstva')"))
    J("(o) => { const v = navrhStrany.view; v.dispatch(v.state.tr.replaceWith(0, v.state.doc.content.size, navrhStrany.schema.nodeFromJSON(o).content)); }", puvodni)
    page.wait_for_timeout(100)


def test_meritko_vydrzi(page):
    """Ručně nastavené přiblížení vydrží jen listování stranami (jdiNa ho předá cílové
    adrese); jiné otevření editoru, třeba obnovení, začne na Celá strana."""
    print('\n── přiblížení při listování ──')
    J = page.evaluate
    cela = J("navrhStrany.meritko()")
    page.click('[data-prikaz="vetsi"]'); page.click('[data-prikaz="vetsi"]')
    m = J("navrhStrany.meritko()")
    page.reload()
    page.wait_for_function('window.navrhStrany && document.fonts.status === "loaded"', timeout=15000)
    ok('obnovení stránky začne na Celá strana (ruční přiblížení nezůstane)', abs(J("navrhStrany.meritko()") - cela) < 0.05 and cela != m, (cela, m, J("navrhStrany.meritko()")))
    # Listování: jdiNa uloží přiblížení s adresou cílové strany.
    J(f"sessionStorage.setItem('navrh-meritko', JSON.stringify({{ meritko: {m}, cil: location.pathname + location.search }}))")
    page.reload()
    page.wait_for_function('window.navrhStrany && document.fonts.status === "loaded"', timeout=15000)
    ok('přiblížení předané listováním na tuto stranu se použije', J("navrhStrany.meritko()") == m, (m, J("navrhStrany.meritko()")))
    J("sessionStorage.setItem('navrh-meritko', JSON.stringify({ meritko: 0.5, cil: '/editor-strany/999999' }))")
    page.reload()
    page.wait_for_function('window.navrhStrany && document.fonts.status === "loaded"', timeout=15000)
    ok('přiblížení pro jinou adresu se nepoužije', abs(J("navrhStrany.meritko()") - cela) < 0.05, J("navrhStrany.meritko()"))
    page.click('[data-prikaz="cela-strana"]')


def test_pristup(p, base):
    print("\n── přístup ──")
    br = p.chromium.launch()
    page = br.new_page()
    page.goto(base + '/login')
    page.fill('input[name="email"]', 'user@test.com')
    page.fill('input[name="password"]', T.PASSWORD)
    page.click('button[type="submit"]')
    page.wait_for_load_state('networkidle')
    odkazy = page.evaluate("[...document.querySelectorAll('.nav-links a')].map(a => a.textContent.trim())")
    ok('běžný uživatel má v liště Editor strany', 'Editor strany' in odkazy, odkazy)
    chyby_ukazky = []
    page.on('pageerror', lambda e: chyby_ukazky.append(str(e)))
    odpovedi = []
    page.on('response', lambda r: odpovedi.append((r.request.method, r.url, r.status)) if '/api/' in r.url else None)
    odpoved = page.goto(base + '/editor-strany')
    page.wait_for_function('window.navrhStrany && document.fonts.status === "loaded"', timeout=15000)
    stav = page.evaluate("""(() => ({
      pruh: (document.querySelector('.navrh-ukazka-pruh') || {}).innerText || '',
      ulozit: !!document.querySelector('[data-prikaz="ulozit"]'),
      vyber: !!document.querySelector('#cislo-strany-zpevniku, .jina-strana, #nova-strana'),
      pdf: !!document.querySelector('#nahled-pdf, #nahled-png'),
      obrazek: document.querySelector('.navrh-lista .s-popisem[disabled] use[href="#i-obrazek"]') !== null,
      znak: (document.querySelector('#stranka .ps-ukazka-znak') || {}).textContent }))()""")
    ok('běžný uživatel dostane skutečný editor nad ukázkovou stranou', odpoved.status == 200
       and 'U ohně' in page.evaluate('navrhStrany.view.state.doc.textContent'), odpoved.status)
    ok('s pruhem, že jde o ukázku pro prémiové účty, a vodoznakem UKÁZKA',
       'Ukázka editoru' in stav['pruh'] and 'pro prémiové účty' in stav['pruh'] and stav['znak'] == 'UKÁZKA', stav)
    ok('bez Uložit, výběru strany a PDF a obrázku z náhledu', not stav['ulozit'] and not stav['vyber'] and not stav['pdf'], stav)
    druhy = page.evaluate("navrhStrany.view.state.doc.toJSON().content.map(n => n.type)")
    ok('ukázková strana předvede náplasti (jednoduché polygony přes sebe), dva textové rámečky a obrázek',
       sorted(druhy) == ['obrazek', 'ramecek', 'ramecek', 'tvar', 'tvar', 'tvar']
       and page.evaluate("navrhStrany.view.state.doc.toJSON().content.filter(n => n.type === 'tvar').every(n => n.attrs.body && n.attrs.body.split(' ').length <= 10)"), druhy)
    test_vrstvy_ukazky(page)
    test_uchyty_naplasti(page)
    test_otoceni_a_zamek(page, 'chromium')
    test_vice_prvku(page)
    test_lista_neposkoci(page)
    test_zamcene_propadaji(page)
    test_meritko_vydrzi(page)
    test_volne_akordy(page)
    page.evaluate("document.querySelector('[data-prikaz=\"sablony\"]').click()")
    page.wait_for_selector('#sablony-telo .sablona')
    ok('ukázka: okno Šablony jen se 3 šablonami pro všechny, bez ukládání vlastních',
       page.locator('#sablony-telo .sablona').count() == 3 and page.locator('#sablony-telo h3').all_inner_texts() == ['PRO VŠECHNY']
       and page.locator('[data-prikaz="ulozit-sablonu"]').count() == 0, page.locator('#sablony-telo h3').all_inner_texts())
    page.keyboard.press('Escape')
    page.wait_for_timeout(400)
    ok('a vejde se bez přetečení', page.evaluate("document.querySelectorAll('.ps-ramecek.pretece').length") == 0
       and page.evaluate("document.querySelector('.ps-obrazek img').naturalWidth") > 0)
    png = Path(tempfile.mkdtemp(prefix='ukazka-obr-')) / 'obr.png'
    from PIL import Image as _Img
    _Img.new('RGB', (200, 120), (30, 120, 200)).save(png)
    page.set_input_files('#soubor-obrazku', str(png))
    page.wait_for_function("document.querySelectorAll('.ps-obrazek').length === 2", timeout=10000)
    ok('vlastní obrázek jde vložit - zůstane jen v prohlížeči (data:)',
       page.evaluate("navrhStrany.view.state.doc.lastChild.attrs.src.startsWith('data:image/')"))
    prvku = page.evaluate("navrhStrany.view.state.doc.childCount")
    page.keyboard.type("x")
    ok('psaní při vybraném obrázku ho nesmaže ani nezaloží rámeček', page.evaluate("navrhStrany.view.state.doc.childCount") == prvku
       and page.evaluate("navrhStrany.view.state.doc.lastChild.type.name") == 'obrazek')
    page.evaluate("(() => { const v = navrhStrany.view; v.dispatch(v.state.tr.deleteSelection()); })()")
    pred = page.evaluate('navrhStrany.view.state.doc.textContent')
    page.click('.ps-ramecek .ps-p >> nth=2')
    # Výběr z kliknutí převezme editor až o chvilku později - do té doby je vybrané logo
    # a psaní by (správně) nic nezměnilo.
    page.wait_for_function("navrhStrany.view.state.selection.empty")
    page.keyboard.press('End')
    page.keyboard.type(' a ještě')
    ok('text jde upravit', page.evaluate('navrhStrany.view.state.doc.textContent') != pred
       and 'a ještě' in page.evaluate('navrhStrany.view.state.doc.textContent'))
    akordu = page.evaluate("document.querySelectorAll('.akord-kotva').length")
    page.click('[data-prikaz="akordy"]')
    znak = page.evaluate("""(() => { const p = document.querySelectorAll('.ps-ramecek .ps-p')[2]; const r = document.createRange();
      const t = document.createTreeWalker(p, NodeFilter.SHOW_TEXT).nextNode(); r.setStart(t, 1); r.setEnd(t, 2);
      const b = r.getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; })()""")
    page.mouse.click(znak[0], znak[1])
    page.keyboard.type('Ami')
    page.keyboard.press('Enter')
    ok('akord jde přidat', page.evaluate("document.querySelectorAll('.akord-kotva').length") == akordu + 1,
       (akordu, page.evaluate("document.querySelectorAll('.akord-kotva').length"), znak,
        page.evaluate("(() => { const e = document.elementFromPoint(%f, %f); return e && (e.className + ' ' + e.textContent.slice(0, 20)); })()" % (znak[0], znak[1])),
        page.evaluate("!document.querySelector('.akord-pole') || document.querySelector('.akord-pole').hidden")))
    page.click('[data-prikaz="nahled"]')
    ok('náhled jde, s vodoznakem', page.evaluate("getComputedStyle(document.querySelector('.nahled-cteni-obal'), '::after').content") == '"UKÁZKA"')
    page.keyboard.press('Escape')
    page.emulate_media(media='print')
    ok('tisk z prohlížeče editor schová', page.evaluate("getComputedStyle(document.querySelector('.navrh')).display") == 'none')
    page.emulate_media(media='screen')
    page.wait_for_timeout(1000)
    zapisy = [o for o in odpovedi if o[0] != 'GET']
    ok('ukázka nic nezapisuje na server', not zapisy, zapisy)
    kod = page.evaluate("""async () => { const fd = new FormData(); fd.append('zdroj', JSON.stringify(navrhStrany.zdroj()));
      fd.append('pdf', new Blob(['%PDF-1.4'], { type: 'application/pdf' }), 's.pdf');
      return (await fetch('/api/navrh/strana', { method: 'POST', body: fd })).status; }""")
    ok('a server uložení strany odmítne (403)', kod == 403, kod)
    ok('bez chyb JavaScriptu', not chyby_ukazky, chyby_ukazky[:3])
    odpoved = page.goto(base + '/editor-strany/1')
    ok('adresa strany v editoru vede na ukázku', page.url.endswith('/editor-strany') and odpoved.status == 200, page.url)
    br.close()

    br = p.chromium.launch()
    page = br.new_page()
    page.goto(base + '/guest-login')
    page.wait_for_load_state('networkidle')
    odkazy = page.evaluate("[...document.querySelectorAll('.nav-links a')].map(a => a.textContent.trim())")
    page.goto(base + '/editor-strany')
    page.wait_for_function('window.navrhStrany', timeout=15000)
    ok('host má odkaz i ukázkový editor, s informací o přihlášení', 'Editor strany' in odkazy
       and 'pro přihlášené uživatele s prémiovým účtem' in page.inner_text('.navrh-ukazka-pruh'),
       (odkazy, page.inner_text('.navrh-ukazka-pruh')))
    br.close()

    br = p.chromium.launch()
    page = br.new_page()
    page.goto(base + '/login')
    page.fill('input[name="email"]', 'admin@test.com')
    page.fill('input[name="password"]', T.PASSWORD)
    page.click('button[type="submit"]')
    page.wait_for_load_state('networkidle')
    # V úzké liště je odkaz v nabídce (burger) - klik skriptem.
    page.evaluate("document.querySelector('.nav-links a[href=\"/editor-strany\"]').click()")
    page.wait_for_url('**/editor-strany')
    page.wait_for_function("document.querySelector('#vyber-strany .vs-zpevniky, #vyber-strany .vs-prazdno:not(:empty)')")
    ok('admin: Editor strany v liště vede na stránku s výběrem', page.url.endswith('/editor-strany'), page.url)
    import sqlite3
    with sqlite3.connect(str(T.PROJECT_ROOT / 'backend' / 'instance' / 'zpevnik.db')) as c:
        verejne = {r[0] for r in c.execute("select id from songbooks where is_public = 1")}
    v_okne = set(page.evaluate("[...document.querySelectorAll('.vs-zpevniky button')].map(b => b.dataset.zpevnik)"))
    ok('admin: v okně nejsou Naše zpěvníky', not (v_okne & verejne), sorted(v_okne & verejne)[:5])
    br.close()


def test_akordy(p, base):
    """Transpozice jako čistá funkce - modul se načte přímo v prohlížeči."""
    print("\n── transpozice ──")
    br = p.chromium.launch()
    page = br.new_page()
    page.goto(base + '/login')
    vysledky = page.evaluate("""async () => {
      const { transponuj } = await import('/static/js/strana/akordy.js');
      const t = (a, n, notace = 'cz') => transponuj(a, n, notace);
      return [
        [t('Ami', 2), 'Hmi'], [t('Ami', 1), 'Bmi'], [t('H7', 1), 'C7'], [t('B', 2), 'C'],
        [t('C/G', 2), 'D/A'], [t('Esus4', 1), 'Fsus4'], [t('Es', 2), 'F'], [t('Fis', 1), 'G'],
        [t('Eb', 1), 'E'], [t('Db', -1), 'C'], [t('(Ami)', 3), '(Cmi)'], [t('N.C.', 3), 'N.C.'],
        [t('Cmaj7/E', 1), 'C#maj7/F'], [t('Ebmi7/Db', 2), 'Fmi7/Eb'], [t('Dmi', -3), 'Hmi'],
        [t('Bb', 2, 'en'), 'C'], [t('B', 1, 'en'), 'C'], [t('A', 1, 'en'), 'A#'],
      ];
    }""")
    spatne = [(a, b) for a, b in vysledky if a != b]
    ok(f'transpozice ({len(vysledky)} případů, česky i anglicky)', not spatne, spatne)
    br.close()


def main():
    """Server běží v tomhle procesu nad kopií databáze a klonem obrázků: editor nahrává
    obrázky stran na server (/api/navrh/obrazek), a to nesmí sáhnout na skutečná data."""
    import logging
    import os
    import subprocess
    import threading
    prohlizece = sys.argv[1:] or ['chromium', 'firefox', 'webkit']
    tmp = Path(tempfile.mkdtemp(prefix='navrh-'))
    db = tmp / 'navrh.db'
    with sqlite3.connect(str(PROJECT_ROOT / 'backend' / 'instance' / 'zpevnik.db')) as zdroj, \
            sqlite3.connect(str(db)) as cil:
        zdroj.backup(cil)
    os.environ['DATABASE_URL'] = f'sqlite:///{db}'
    os.environ.setdefault('FLASK_SECRET_KEY', 'navrh-strany')
    sys.path.insert(0, str(PROJECT_ROOT))
    import backend.app as A
    from werkzeug.security import generate_password_hash
    from werkzeug.serving import make_server
    obrazky = tmp / 'images'
    if subprocess.run(['cp', '-cR', str(A.IMAGES_DIR), str(obrazky)], capture_output=True).returncode != 0:
        shutil.copytree(A.IMAGES_DIR, obrazky)
    A.IMAGES_DIR = obrazky
    A.schedule_export_warm = lambda *a, **k: None
    A.dopocitej_nahledy = lambda *a, **k: None
    with A.app.app_context():
        for e in ('admin@test.com', 'user@test.com'):
            u = A.User.query.filter_by(email=e).first()
            u.password = generate_password_hash(T.PASSWORD, method='pbkdf2:sha256:1000')
            # Lokální data se mění pod rukama (vlastní limity ze zkoušení správy) - test
            # nesmí záviset na tom, kolik má admin zrovna místa.
            u.limit_mista = None
            u.zablokovan = False
        A.db.session.commit()
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    server = make_server('127.0.0.1', T.PORT, A.app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{T.PORT}'
    try:
        with sync_playwright() as p:
            test_pristup(p, base)
            test_akordy(p, base)
            for jmeno in prohlizece:
                test_prohlizece(p, base, jmeno)
            test_zlomy(p, base, prohlizece)
    finally:
        server.shutdown()
        shutil.rmtree(tmp, ignore_errors=True)
    if selhani:
        print(f"\n❌ Selhalo {len(selhani)}:", *selhani, sep="\n  ")
        sys.exit(1)
    print("\n✅ Editor strany v pořádku.")


if __name__ == '__main__':
    main()
