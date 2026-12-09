/* Stažení zpěvníku: okno s nastavením a se skládáním.
 *
 * Jeden soubor pro všechna tři místa, odkud se stahuje (čtečka, Moje zpěvníky, správa
 * veřejných zpěvníků). Dřív to byly dvě různá UI: vysouvací nabídka tří formátů a teprve
 * po kliknutí okno s postupem. Teď je to jedno okno se dvěma stavy - nastavení a průběh.
 *
 * Základní stav je schválně jedno mrknutí a jedno kliknutí: předvolba je vybraná
 * a vlastní nastavení sbalené. Kdo chce jen PDF do telefonu, klikne dvakrát jako dřív.
 *
 * Server na první požádání odpoví 202 a soubor skládá na pozadí: gunicorn sync worker
 * hlásí, že žije, jen mezi požadavky, takže by dlouhý export spadl na 30s timeout.
 * Klient se proto ptá endpointu export-status, dokud nedostane 'ready'.
 *
 * Tisk je totéž okno v jiném režimu: bez předvoleb a voleb, které si člověk nastaví
 * v tiskovém dialogu sám (barvy), vždy v plném rozlišení. Zbývají jen volby, které
 * tiskový dialog neumí - brožura - nebo by v něm mátly: čísla stran zpěvníku se
 * s čísly stran PDF nekryjí, protože před nimi je obálka. Hotové PDF se otevře ve
 * skrytém rámu a zavolá se na něm tisk.
 *
 * Veřejné API:
 *   Stahovani.otevri(bookId, nazev)   otevře okno s nastavením
 *   Stahovani.tiskni(bookId, nazev)   totéž okno pro tisk
 */
window.Stahovani = (function () {
  'use strict';

  /* Předvolby jsou jen pojmenované recepty, stejně jako na serveru (PREDVOLBY v app.py).
     Jména musí sedět - jsou to tokeny v názvech souborů v cache. */
  const PREDVOLBY = [
    {
      klic: 'small', format: 'pdf',
      nazev: 'PDF pro čtení',
      popis: 'menší soubor, rychle se stáhne',
    },
    {
      klic: 'high', format: 'pdf',
      nazev: 'PDF pro tisk',
      popis: 'plné rozlišení',
    },
    {
      klic: 'orig', format: 'zip',
      nazev: 'Obrázky v ZIP',
      popis: 'původní soubory beze změny',
    },
  ];

  /* Proč se ta volba nedá přepnout. Ukazuje se na najetí na zamčený řádek. */
  const DUVODY = {
    zipKvalita: 'ZIP balí původní obrázky beze změny, takže kvalita pro něj neznamená nic.',
    zipBarvy: 'ZIP balí původní obrázky beze změny, takže je nemá jak odbarvit.',
    zipBrozura: 'Brožura přeskládá strany uvnitř PDF. ZIP je složka obrázků, ne tisková sazba.',
    obalkaStrany: 'Obálka nemá číslované strany, takže není z čeho vybírat.',
  };

  const NAPOVEDY = {
    kvalita: 'Menší soubor se rychleji stahuje a stačí na čtení. Plné rozlišení má ' +
             'smysl na tisk.',
    obsah: 'Obálka je složený list o čtyřech stranách. „Jen strany“ ji vynechá, ' +
           '„jen obálka“ nechá naopak jen ji.',
    prazdne: 'Prázdné strany drží zpěvník v podobě, ve které se tiskne. Jejich ' +
             'vynechání soubor zkrátí, ale posune číslování a zpěvník pak nemusí jít ' +
             'správně vytisknout ani složit.',
    cernobile: 'Pro černobílý tisk. Průhledné obálky se složí na bílou, aby z barevné ' +
               'obálky nebyla celoplošná šedá. U neprůhledných obálek s tím nejde nic ' +
               'dělat. Soubor tím nemusí být menší.',
    strany: 'Čísla stran tak, jak je ukazuje čtečka a obsah. Prázdné pole bere vše. ' +
            'Zápis „2, 4, 6-8, 10-“ vybere stranu 2, stranu 4, strany 6 až 8 ' +
            'a pak stranu 10 a všechny další až do konce zpěvníku.',
    brozura: 'Dvě strany vedle sebe na list A4 na šířku, v pořadí, ve kterém se listy ' +
             'po vytištění položí na sebe, přeloží napůl a sešijí středem. Tisknout ' +
             'oboustranně, otáčet podél delší hrany.',
  };

  let okno = null;          // prvky okna, postavené při prvním otevření
  let bezi = null;          // klíč běhu, na který se zrovna ptáme
  let zpevnik = null;       // id zpěvníku, se kterým je okno otevřené
  let dotazNaHotovo = null; // časovač odloženého dotazu u vlastního nastavení
  let tisk = false;         // okno je otevřené pro tisk, ne pro stažení
  const JEN_STAZENI = ['format', 'kvalita', 'prazdne', 'barvy'];  // řádky, které tisk nemá

  /* ---------- stavba okna ---------- */

  function poleVolby(id, popisek, moznosti, napoveda) {
    const volby = moznosti.map(
      m => `<label class="stahovani-volba">
              <input type="radio" name="${id}" value="${m.hodnota}"
                     ${m.vychozi ? 'checked' : ''}>
              <span>${m.popisek}</span>
            </label>`).join('');
    return `<div class="stahovani-radek" data-pole="${id}">
              <div class="stahovani-popisek">${popisek}${znakNapovedy(napoveda)}</div>
              <div class="stahovani-volby">
                <div class="stahovani-prepinac">${volby}</div>
              </div>
            </div>`;
  }

  function znakNapovedy(klic) {
    if (!klic) return '';
    return `<button type="button" class="napoveda-znak"
                    data-napoveda="${doAtributu(NAPOVEDY[klic])}"
                    aria-label="Co to znamená">i</button>`;
  }

  /* Text jde do atributu v uvozovkách, takže z něj musí zmizet uvozovka i špičatá
     závorka. */
  function doAtributu(text) {
    return String(text || '')
      .replace(/&/g, '&amp;').replace(/"/g, '&quot;')
      .replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }

  function postavOkno() {
    if (okno) return okno;
    const zaclona = document.createElement('div');
    zaclona.className = 'stahovani-zaclona';
    zaclona.id = 'stahovani-okno';
    zaclona.hidden = true;
    zaclona.innerHTML = `
      <div class="stahovani-panel" role="dialog" aria-modal="true"
           aria-labelledby="stahovani-nadpis">
        <h2 id="stahovani-nadpis">Stáhnout zpěvník</h2>
        <p class="stahovani-co" id="stahovani-co"></p>

        <div class="stahovani-telo">
        <div id="stahovani-nastaveni">
          <div class="stahovani-predvolby" id="stahovani-predvolby"></div>

          <!-- Formát je první schválně: jeho volba schová kvalitu, barvy i brožuru,
               a řádky nemají mizet nad tím, na co se člověk zrovna dívá. Zahrnout je
               seznam, ne trojice přepínačů: tři možnosti s celými větami se do řádku
               nevešly a lámaly se dvě plus jedna. -->
          <fieldset class="stahovani-vlastni" id="stahovani-vlastni" disabled>
            <legend class="stahovani-skryty">Vlastní nastavení</legend>
            ${poleVolby('format', 'Formát', [
              {hodnota: 'pdf', popisek: 'PDF', vychozi: true},
              {hodnota: 'zip', popisek: 'obrázky v ZIP'},
            ], null)}
            ${poleVolby('kvalita', 'Kvalita', [
              {hodnota: 'small', popisek: 'menší soubor', vychozi: true},
              {hodnota: 'high', popisek: 'plné rozlišení'},
            ], 'kvalita')}
            ${poleVolby('obsah', 'Části', [
              {hodnota: 'vse', popisek: 'obálka i strany', vychozi: true},
              {hodnota: 'jen-obsah', popisek: 'jen strany'},
              {hodnota: 'jen-obalka', popisek: 'jen obálka'},
            ], 'obsah')}
            <div class="stahovani-radek" data-pole="strany">
              <div class="stahovani-popisek">Strany${znakNapovedy('strany')}</div>
              <div class="stahovani-volby">
                <input type="text" id="stahovani-strany" class="stahovani-text"
                       placeholder="vše, nebo třeba 1, 3, 13-45, 50-"
                       inputmode="numeric" autocomplete="off" aria-describedby="stahovani-strany-chyba">
                <p class="stahovani-chyba-pole" id="stahovani-strany-chyba" role="alert" hidden></p>
              </div>
            </div>
            <div class="stahovani-radek" data-pole="prazdne">
              <div class="stahovani-popisek">Prázdné strany${znakNapovedy('prazdne')}</div>
              <div class="stahovani-volby">
                <label class="stahovani-volba">
                  <input type="checkbox" id="stahovani-bez-prazdnych">
                  <span>vynechat</span>
                </label>
              </div>
            </div>
            ${poleVolby('barvy', 'Barvy', [
              {hodnota: 'original', popisek: 'originál', vychozi: true},
              {hodnota: 'cernobile', popisek: 'černobíle'},
            ], 'cernobile')}
            <div class="stahovani-radek" data-pole="brozura">
              <div class="stahovani-popisek">Tisk${znakNapovedy('brozura')}</div>
              <div class="stahovani-volby">
                <label class="stahovani-volba">
                  <input type="checkbox" id="stahovani-brozura">
                  <span>brožura, dvě strany na list</span>
                </label>
              </div>
            </div>
          </fieldset>

          <p class="stahovani-souhrn" id="stahovani-souhrn"></p>
          <p class="stahovani-pisne" id="stahovani-pisne" hidden></p>
          <p class="stahovani-varovani" id="stahovani-varovani" hidden></p>
        </div>

        <div id="stahovani-postup" hidden>
          <div class="stahovani-pruh"><span id="stahovani-vypln"></span></div>
          <p class="stahovani-cislo" id="stahovani-cislo">Začínám…</p>
          <p class="stahovani-rada" id="stahovani-rada">
          </p>
        </div>
        </div>

        <div class="stahovani-tlacitka">
          <button type="button" id="stahovani-zavrit">Zavřít</button>
          <button type="button" id="stahovani-spustit" class="hlavni">Stáhnout</button>
        </div>
      </div>`;
    // Na <body>, ne vedle tlačítka, které okno otevřelo: ve čtečce by jinak sedělo
    // uvnitř .mode-buttons a dědilo odtud tvar tlačítek i mizení celého sloupce.
    document.body.appendChild(zaclona);

    okno = {
      zaclona,
      nadpis: zaclona.querySelector('#stahovani-nadpis'),
      co: zaclona.querySelector('#stahovani-co'),
      nastaveni: zaclona.querySelector('#stahovani-nastaveni'),
      predvolby: zaclona.querySelector('#stahovani-predvolby'),
      vlastni: zaclona.querySelector('#stahovani-vlastni'),
      souhrn: zaclona.querySelector('#stahovani-souhrn'),
      varovani: zaclona.querySelector('#stahovani-varovani'),
      pisne: zaclona.querySelector('#stahovani-pisne'),
      postup: zaclona.querySelector('#stahovani-postup'),
      vypln: zaclona.querySelector('#stahovani-vypln'),
      cislo: zaclona.querySelector('#stahovani-cislo'),
      rada: zaclona.querySelector('#stahovani-rada'),
      zavrit: zaclona.querySelector('#stahovani-zavrit'),
      spustit: zaclona.querySelector('#stahovani-spustit'),
    };

    okno.predvolby.innerHTML = PREDVOLBY.map(p => `
      <label class="stahovani-predvolba">
        <input type="radio" name="predvolba" value="${p.klic}"
               ${p.klic === 'small' ? 'checked' : ''}>
        <span class="stahovani-predvolba-text">
          <strong>${p.nazev} <span class="hotovo-znak" data-varianta="${p.format}-${p.klic}"
                                   hidden>✓ hned</span></strong>
          <span>${p.popis}</span>
        </span>
      </label>`).join('') + `
      <label class="stahovani-predvolba">
        <input type="radio" name="predvolba" value="vlastni">
        <span class="stahovani-predvolba-text">
          <strong>Vlastní nastavení</strong>
          <span>vlastní volba kvality, částí a rozsahu</span>
        </span>
      </label>`;

    okno.zavrit.addEventListener('click', zavri);
    okno.spustit.addEventListener('click', spust);
    // Klik na záclonu vedle panelu zavírá taky. Modální okno, které jde zavřít jedině
    // tlačítkem, je past na dotykové obrazovce, kde se Escape nemačká.
    zaclona.addEventListener('click', (e) => {
      if (e.target === zaclona) zavri();
    });
    document.addEventListener('keydown', (e) => {
      // Escape nad otevřenou nápovědou sem nedojde, zastaví ho napoveda.js.
      if (e.key !== 'Escape' || zaclona.hidden) return;
      zavri();
    });
    okno.nastaveni.addEventListener('change', zmenaVyberu);
    // `change` u textového pole přijde až při opuštění, to je na živý souhrn pozdě.
    okno.nastaveni.addEventListener('input', (e) => {
      if (e.target.type === 'text') obnovStav();
    });
    // Seznam zbylých písní se staví za běhu a je to HTML, takže se do atributu
    // nevejde a sdílený modul se o něj poprosí ručně. Na dotykové obrazovce najetí
    // neexistuje, proto i klik.
    const ukazZbytek = (kotva) => Napoveda.ukaz(
      kotva, okno.pisne.dataset.zbytek || '', { html: true, seznam: true });
    const prepniZbytek = (kotva) => {
      if (Napoveda.jeVidet(kotva)) Napoveda.skryj(); else ukazZbytek(kotva);
    };
    okno.pisne.addEventListener('mouseover', (e) => {
      const kotva = e.target.closest('.stahovani-dalsi');
      if (kotva) ukazZbytek(kotva);
    });
    okno.pisne.addEventListener('click', (e) => {
      const kotva = e.target.closest('.stahovani-dalsi');
      if (!kotva) return;
      e.preventDefault();
      prepniZbytek(kotva);
    });
    return okno;
  }

  /* ---------- nastavení ---------- */

  function vybranaPredvolba() {
    if (tisk) return 'vlastni';
    const zvolena = okno.zaclona.querySelector('input[name="predvolba"]:checked');
    return zvolena ? zvolena.value : 'small';
  }

  function hodnota(jmeno) {
    const zvolena = okno.zaclona.querySelector(`input[name="${jmeno}"]:checked`);
    return zvolena ? zvolena.value : null;
  }

  /** Recept jako dvojice {format, parametry} - přesně to, co pochopí server. */
  function recept() {
    if (tisk) return receptTisku();
    const volba = vybranaPredvolba();
    if (volba !== 'vlastni') {
      const p = PREDVOLBY.find(x => x.klic === volba);
      return {format: p.format, parametry: {q: p.klic}};
    }
    const format = hodnota('format') || 'pdf';
    const obsah = hodnota('obsah') || 'vse';
    const parametry = {obsah};
    if (okno.zaclona.querySelector('#stahovani-bez-prazdnych').checked) {
      parametry.prazdne = '0';
    }
    // Rozsah se týká stran, takže u „jen obálka" nemá co vybírat. Kdyby se přesto
    // poslal, dal by jiný token a tentýž soubor by ležel v cache dvakrát.
    const strany = okno.zaclona.querySelector('#stahovani-strany').value.trim();
    if (strany && obsah !== 'jen-obalka') parametry.strany = strany;
    if (format === 'pdf') {
      parametry.kvalita = hodnota('kvalita') || 'small';
      if (hodnota('barvy') === 'cernobile') parametry.cernobile = '1';
      if (okno.zaclona.querySelector('#stahovani-brozura').checked) parametry.brozura = '1';
    }
    return {format, parametry};
  }

  /* Bez úprav je to předvolba „PDF pro tisk“ - tatáž adresa i soubor v cache. */
  function receptTisku() {
    const obsah = hodnota('obsah') || 'vse';
    const strany = okno.zaclona.querySelector('#stahovani-strany').value.trim();
    const brozura = okno.zaclona.querySelector('#stahovani-brozura').checked;
    if (obsah === 'vse' && !strany && !brozura) {
      return {format: 'pdf', parametry: {q: 'high'}};
    }
    const parametry = {obsah, kvalita: 'high'};
    if (strany && obsah !== 'jen-obalka') parametry.strany = strany;
    if (brozura) parametry.brozura = '1';
    return {format: 'pdf', parametry};
  }

  function dotazRetezec(parametry) {
    const dvojice = Object.keys(parametry).sort()
      .map(k => `${encodeURIComponent(k)}=${encodeURIComponent(parametry[k])}`);
    return dvojice.length ? '?' + dvojice.join('&') : '';
  }

  /* Kombinace, které projdou, ale výsledek nebude ten, co člověk čeká. Nezakazují se -
     někdo je chtít může - ale nemá se na ně přijít až u tiskárny. */
  function zkontrolujKombinace() {
    const bezPrazdnych = okno.zaclona.querySelector('#stahovani-bez-prazdnych').checked;
    const brozura = okno.zaclona.querySelector('#stahovani-brozura').checked;
    const obsah = hodnota('obsah');
    let text = '';
    if (bezPrazdnych && brozura) {
      text = 'Vynechané prázdné strany posunou stránkování, takže po složení brožury ' +
             'nebude pořadí stran odpovídat zpěvníku.';
    } else if (bezPrazdnych && obsah === 'jen-obalka') {
      text = 'Obálka je složený list o čtyřech stranách. Bez prázdných stran z ní ' +
             'zbydou jen potištěné a nepůjde složit.';
    } else if (bezPrazdnych) {
      text = 'Vynecháním prázdných stran se posune číslování a zpěvník nemusí jít ' +
             'správně vytisknout ani složit.';
    }
    okno.varovani.textContent = text;
    okno.varovani.hidden = !text;
  }

  /* Zamknout, ne schovat. Mizející řádky nadskakovaly pod rukou a člověk se nedozvěděl,
     co zmizelo ani proč; zašedlý řádek zůstane na místě a na najetí řekne důvod. */
  function zamkni(pole, duvod) {
    const radek = okno.zaclona.querySelector(`[data-pole="${pole}"]`);
    if (!radek) return;
    radek.classList.toggle('zamcene', !!duvod);
    radek.classList.toggle('napoveda-duvod', !!duvod);
    if (duvod) radek.dataset.napoveda = duvod; else delete radek.dataset.napoveda;
    radek.querySelectorAll('input, select').forEach(prvek => {
      prvek.disabled = !!duvod;
    });
  }

  function zmenaVyberu() {
    const vlastni = vybranaPredvolba() === 'vlastni';
    okno.vlastni.disabled = !vlastni;
    // ZIP balí originály, takže kvalita ani černobílá pro něj neznamenají nic - a server
    // je zahodí. Ať okno neukazuje volby, které nic neudělají.
    const jeZip = hodnota('format') === 'zip';
    const jenObalka = hodnota('obsah') === 'jen-obalka';
    zamkni('kvalita', jeZip && DUVODY.zipKvalita);
    zamkni('barvy', jeZip && DUVODY.zipBarvy);
    zamkni('brozura', jeZip && DUVODY.zipBrozura);
    zamkni('strany', jenObalka && DUVODY.obalkaStrany);
    zkontrolujKombinace();
    obnovStav();
  }

  /** Zjistí u vybraného receptu, jestli leží v cache, a podle toho pojmenuje tlačítko. */
  function obnovStav() {
    const { format, parametry } = recept();
    const vlastni = vybranaPredvolba() === 'vlastni';
    if (!vlastni) {
      okno.varovani.hidden = true;
      const znak = okno.zaclona.querySelector(
        `.hotovo-znak[data-varianta="${format}-${parametry.q}"]`);
      nastavTlacitko(znak && !znak.hidden);
    }
    // Doptat se serveru. U předvolby už se tlačítko pojmenovalo podle značky „✓ hned“
    // výš, ale kolik to bude stran a písní se bez dotazu neví - a to má být vidět
    // pokaždé, ne jen u vlastního nastavení. Odložit, ať se při proklikávání voleb
    // nestřílí dotaz za každé kliknutí.
    if (vlastni) nastavTlacitko(false);
    clearTimeout(dotazNaHotovo);
    dotazNaHotovo = setTimeout(async () => {
      const soucasny = dotazRetezec(Object.assign({format}, parametry));
      try {
        const r = await fetch(
          `/songbook/${encodeURIComponent(zpevnik)}/export-hotove${soucasny}`);
        const j = await r.json();
        // Mezitím se mohlo překlikat jinam; platí jen odpověď na aktuální výběr.
        const { format: f2, parametry: p2 } = recept();
        if (dotazRetezec(Object.assign({format: f2}, p2)) !== soucasny) return;
        if (j.error) { chybaVNastaveni(j.error); return; }
        if (vlastni) nastavTlacitko(!!j.hotovo);
        chybaVNastaveni(null);
        okno.souhrn.textContent = j.stran ? popisVyberu(j)
          : 'Z tohohle nastavení nevyjde ani jedna strana.';
        vykresliPisne(j.stran ? j.pisne : []);
        okno.spustit.disabled = !j.stran;
      } catch (e) {
        nastavTlacitko(false);
        okno.souhrn.textContent = '';
      }
    }, 250);
  }

  // Chyba v zápisu stran: červeně přímo pod polem Strany (a pole červeně orámované).
  // text null chybu smaže. Jiné chyby receptu z okna vzniknout nemůžou.
  function chybaVNastaveni(text) {
    const pole = okno.zaclona.querySelector('#stahovani-strany');
    const chyba = okno.zaclona.querySelector('#stahovani-strany-chyba');
    chyba.textContent = text || '';
    chyba.hidden = !text;
    pole.classList.toggle('chybne', !!text);
    pole.setAttribute('aria-invalid', text ? 'true' : 'false');
    if (!text) return;
    okno.souhrn.textContent = '';
    vykresliPisne([]);
    okno.spustit.disabled = true;
  }

  /** Věta pod volbami: kolik stran, z toho obálky, a u brožury kolik listů papíru. */
  function popisVyberu(j) {
    let veta = `Vyjde na ${stran(j.stran)}`;
    if (j.listu) veta += `, tedy ${listu(j.listu)} A4 při oboustranném tisku`;
    const casti = [];
    if (j.obalek) casti.push(`${stran(j.obalek)} obálky`);
    if (j.bez_pisne) casti.push(`${stran(j.bez_pisne)} bez písně`);
    if (casti.length) veta += `, z toho ${casti.join(' a ')}`;
    veta += '.';
    if (j.doplneno) veta += ` Na násobek čtyř se doplní ${j.doplneno === 1 ? '1 prázdná strana' : `${j.doplneno} prázdné strany`}.`;
    if (j.posledni != null) veta += ` Zpěvník končí stranou ${j.posledni}, vyšší čísla se vynechají.`;
    return veta;
  }

  const UKAZ_PISNI = 3;   // kolik se jich vypíše rovnou; zbytek je pod „a dalších X"

  function jmenoPisne(p) {
    const poznamka = p.nekompletni
      ? ' <span class="stahovani-nekompletni">(nekompletní)</span>' : '';
    return escapuj(p.nazev) + poznamka;
  }

  function dalsich(n) {
    if (n === 1) return 'a 1 další';
    return n <= 4 ? `a ${n} další` : `a ${n} dalších`;
  }

  /* Malé info, ne nastavení: co ve výběru je. Prvních pár jmen rovnou, zbytek pod
     „a dalších X" na najetí - u stodvacetistránkového zpěvníku by vypsaný seznam
     zabral víc místa než celé okno. */
  function vykresliPisne(seznam) {
    const pisne = seznam || [];
    okno.pisne.hidden = pisne.length === 0;
    if (!pisne.length) return;
    // Každé jméno do vlastní značky: názvy písní samy obsahují čárky („Čo bolí, to
    // prebolí“), takže se z textu oddělit nedají.
    const zacatek = pisne.slice(0, UKAZ_PISNI)
      .map(p => `<span class="stahovani-pisen">${jmenoPisne(p)}</span>`).join(', ');
    let html = `Písně: ${zacatek}`;
    if (pisne.length > UKAZ_PISNI) {
      const zbytek = pisne.slice(UKAZ_PISNI);
      html += ` <button type="button" class="stahovani-dalsi">` +
              `${dalsich(zbytek.length)}</button>`;
      okno.pisne.dataset.zbytek = zbytek.map(jmenoPisne).join('<br>');
    } else {
      delete okno.pisne.dataset.zbytek;
    }
    okno.pisne.innerHTML = html + '.';
  }

  function escapuj(text) {
    const d = document.createElement('div');
    d.textContent = text;
    return d.innerHTML;
  }

  function listu(n) {
    if (n === 1) return '1 list';
    if (n >= 2 && n <= 4) return `${n} listy`;
    return `${n} listů`;
  }

  function stran(n) {
    if (n === 1) return '1 stranu';
    if (n >= 2 && n <= 4) return `${n} strany`;
    return `${n} stran`;
  }

  /* Dokud se neví, jestli soubor leží v cache, je na tlačítku „Připravit". Obráceně to
     při každé změně nastavení probliklo na „Stáhnout" a zpátky, protože odpověď serveru
     přijde až za okamžik - a blikání tvrdilo něco, co ještě nikdo nevěděl. */
  function nastavTlacitko(hotovo) {
    okno.spustit.disabled = false;
    okno.spustit.textContent = tisk ? 'Tisknout' : (hotovo ? 'Stáhnout' : 'Připravit');
  }

  /* ---------- otevření a zavření ---------- */

  function otevri(bookId, nazev, rezim) {
    const o = postavOkno();
    zpevnik = bookId;
    tisk = rezim === 'tisk';
    o.nadpis.textContent = tisk ? 'Vytisknout zpěvník' : 'Stáhnout zpěvník';
    o.predvolby.hidden = tisk;
    JEN_STAZENI.forEach(pole => {
      o.zaclona.querySelector(`[data-pole="${pole}"]`).hidden = tisk;
    });
    if (tisk) {
      o.zaclona.querySelector('#stahovani-brozura').checked = false;
      o.zaclona.querySelector('#stahovani-bez-prazdnych').checked = false;
    }
    o.rada.textContent = tisk
      ? 'Po dokončení se otevře tiskový dialog. Okno jde zavřít, skládání poběží dál ' +
        'a příště bude tisk hned.'
      : 'Soubor se po dokončení stáhne sám. Okno jde zavřít, skládání poběží dál ' +
        'a příště bude soubor ke stažení hned.';
    o.co.textContent = nazev || '';
    o.nastaveni.hidden = false;
    o.postup.hidden = true;
    o.spustit.hidden = false;
    // Po dokončeném stažení zdědilo Zavřít zvýraznění. Bez tohohle měla po
    // znovuotevření obě tlačítka stejnou barvu a nebylo poznat, které je to hlavní.
    o.zavrit.classList.remove('hlavni');
    Napoveda.skryj();
    o.zaclona.querySelector('#stahovani-strany').value = '';
    // Brožura zaškrtnutá v okně Tisk se do Stáhnout nepřenáší (u ZIP by visela zašedlá).
    o.zaclona.querySelector('#stahovani-brozura').checked = false;
    const vseObsah = o.zaclona.querySelector('input[name="obsah"][value="vse"]');
    if (vseObsah) vseObsah.checked = true;
    chybaVNastaveni(null);
    o.zaclona.hidden = false;
    zmenaVyberu();
    oznacHotove(bookId);
  }

  function tiskni(bookId, nazev) { otevri(bookId, nazev, 'tisk'); }

  function zavri() {
    if (okno) okno.zaclona.hidden = true;
    // Skládání běží dál na serveru. Jen se na ně přestaneme ptát.
    bezi = null;
  }

  /* Které předvolby leží v cache. Jedním dotazem za všechny, ne třemi - okno se otevře
     naráz celé. Až při otevření, ne při načtení stránky: jinak by se sekvence exportu
     stavěla u stránky se třiceti dlaždicemi třicetkrát pro nic. */
  async function oznacHotove(bookId) {
    try {
      const r = await fetch(`/songbook/${encodeURIComponent(bookId)}/export-hotove`);
      const hotove = await r.json();
      okno.zaclona.querySelectorAll('.hotovo-znak[data-varianta]').forEach(znak => {
        znak.hidden = !hotove[znak.dataset.varianta];
      });
      obnovStav();
    } catch (e) { /* okno funguje i bez značek */ }
  }

  /* ---------- průběh ---------- */

  function ukazPostup() {
    okno.nadpis.textContent = 'Soubor se připravuje';
    okno.nastaveni.hidden = true;
    okno.postup.hidden = false;
    okno.spustit.hidden = true;
    okno.cislo.textContent = 'Začínám…';
    okno.cislo.classList.remove('stahovani-chyba');
    okno.vypln.style.width = '0';
    okno.vypln.classList.add('ceka');
    okno.rada.hidden = false;
    okno.zavrit.classList.remove('hlavni');
  }

  function chyba(text) {
    okno.nadpis.textContent = 'Nepovedlo se';
    okno.nastaveni.hidden = true;
    okno.postup.hidden = false;
    okno.spustit.hidden = true;
    okno.cislo.textContent = text;
    okno.cislo.classList.add('stahovani-chyba');
    okno.vypln.classList.remove('ceka');
    okno.rada.hidden = true;
    okno.zavrit.classList.add('hlavni');
  }

  /* Okno po stažení nezmizí samo. Zmizet by znamenalo, že se v prohlížeči nenápadně
     objeví soubor a nikde nezůstane, že se to povedlo - uživatel, který odešel k jiné
     záložce, by se vrátil k obrazovce beze stopy po tom, na co čekal. */
  function dokonceno(url) {
    okno.nadpis.textContent = 'Dokončeno';
    okno.cislo.textContent = 'Soubor je hotový a stahuje se.';
    if (tisk) {
      // Na telefonu a v některých prohlížečích se tisk ze skrytého rámu neotevře;
      // odkaz je pak jediná cesta, proto je vidět vždycky.
      okno.cislo.innerHTML = 'Otevírá se tiskový dialog. Když se neotevře, vytisknout jde ' +
        `<a href="${doAtributu(url)}" target="_blank" rel="noopener">PDF otevřené v prohlížeči</a>.`;
    }
    okno.cislo.classList.remove('stahovani-chyba');
    okno.vypln.classList.remove('ceka');
    okno.vypln.style.width = '100%';
    okno.rada.hidden = true;
    okno.zavrit.classList.add('hlavni');
    okno.zavrit.focus();
  }

  function cas(sekundy) {
    if (sekundy < 60) return `${sekundy} s`;
    const m = Math.floor(sekundy / 60), s = sekundy % 60;
    return s ? `${m} min ${s} s` : `${m} min`;
  }

  function vykresliPostup(j) {
    if (!j.celkem) { okno.cislo.textContent = 'Začínám…'; return; }
    okno.vypln.classList.remove('ceka');
    const procent = Math.round(j.hotovo / j.celkem * 100);
    okno.vypln.style.width = `${procent}%`;
    const zbyva = j.zbyva_s ? `, zbývá asi ${cas(j.zbyva_s)}` : '';
    okno.cislo.textContent = `Strana ${j.hotovo} z ${j.celkem}${zbyva}`;
  }

  async function spust() {
    const { format, parametry } = recept();
    const dotaz = dotazRetezec(parametry);
    const url = `/songbook/${encodeURIComponent(zpevnik)}/export.${format}${dotaz}`;
    const urlTisku = url + (dotaz ? '&' : '?') + 'tisk=1';
    const klic = `${format}${dotaz}`;

    let odpoved;
    try {
      odpoved = await fetch(url, { headers: { 'Accept': 'application/pdf, application/zip' } });
    } catch (e) {
      chyba('Nepodařilo se spojit se serverem.');
      return;
    }

    // Výhradně 200, ne response.ok: to je pravdivé i pro 202, tedy "začal jsem to
    // skládat" - a na tom se dá odnavigovat na JSON místo stažení souboru.
    if (odpoved.status === 200) {
      if (tisk) {
        ukazPostup();
        dokonceno(urlTisku);
        vytiskni(urlTisku);
        return;
      }
      window.location = url;   // hotové, server ho vydá ze své cache
      zavri();
      return;
    }
    if (odpoved.status !== 202) {
      // Hláška ze serveru má přednost: 429 znamená buď „zrovna se staví něco jiného",
      // nebo „vyčerpaný denní limit", a to je pro uživatele docela rozdíl.
      let hlaska = null;
      try { hlaska = (await odpoved.json()).error; } catch (e) { /* níž náhradní */ }
      hlaska = hlaska || {
        429: 'Server teď skládá jiný zpěvník, další pokus jde za chvíli.',
        413: 'Zpěvník je na stažení příliš velký.',
      }[odpoved.status];
      chyba(hlaska || 'Stažení se nepovedlo.');
      return;
    }

    ukazPostup();
    bezi = klic;

    // Volby patří i do dotazu na stav, jinak by odpovídal za jiný recept.
    const statusUrl =
      `/songbook/${encodeURIComponent(zpevnik)}/export-status/${format}${dotaz}`;
    const zacatek = Date.now();
    const dotazSeNaStav = async () => {
      // Zavřené okno znamená "nečekám" - ptát se dál by nemělo komu co ukázat.
      if (bezi !== klic) return;
      if (Date.now() - zacatek > 10 * 60 * 1000) {
        chyba('Trvá to podezřele dlouho. Další pokus může pomoct.');
        return;
      }
      let j = { state: 'error' };
      try {
        j = await (await fetch(statusUrl)).json();
      } catch (e) { /* výpadek sítě bereme jako chybu níž */ }

      if (j.state === 'ready') {
        bezi = null;
        if (tisk) {
          dokonceno(urlTisku);
          vytiskni(urlTisku);
        } else {
          dokonceno();
          window.location = url;
        }
        return;
      }
      if (j.state === 'error') { chyba('Skládání souboru selhalo.'); return; }
      if (j.state === 'idle') {
        // Nikdo to nestaví a hotové to není - soubor mezitím zmizel z cache.
        spust();
        return;
      }
      vykresliPostup(j);
      // Zprvu se ptáme často, po chvíli řidčeji: u velkého zpěvníku nemá smysl bušit
      // na server každou vteřinu několik minut v kuse.
      const uplynulo = Date.now() - zacatek;
      setTimeout(dotazSeNaStav, uplynulo < 20000 ? 1000 : (uplynulo < 60000 ? 2000 : 5000));
    };
    setTimeout(dotazSeNaStav, 700);
  }

  /* PDF do skrytého rámu a na něm tisk. Rám nesmí mít display: none - takový
     prohlížeč nevykreslí a tisknout by nebylo co. */
  function vytiskni(url) {
    document.getElementById('stahovani-tisk')?.remove();
    const ram = document.createElement('iframe');
    ram.id = 'stahovani-tisk';
    ram.title = 'Tisk zpěvníku';
    ram.style.cssText = 'position:fixed; right:0; bottom:0; width:1px; height:1px; border:0; opacity:0;';
    ram.addEventListener('load', () => {
      setTimeout(() => {
        try { ram.contentWindow.focus(); ram.contentWindow.print(); } catch (e) { /* zbývá odkaz */ }
      }, 300);
    });
    ram.src = url;
    document.body.appendChild(ram);
  }

  return { otevri, tiskni, zavri };
})();
