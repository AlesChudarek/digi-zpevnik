"""Ověří lištu a dlaždice na úzké obrazovce — a že se HTML necachuje.

Vzniklo ze tří hlášení: na telefonu se nedalo odhlásit ani změnit motiv (oba
vysouvací panely odjely mimo obrazovku) a ikony úprav přečuhovaly z dlaždice.
Všechno tři jsou věci, které se z kódu nepoznají — panel měl v CSS `left: 0`
a přesto končil 112 px za okrajem, protože kotvou bylo tlačítko u protilehlého
kraje menu. Proto se to měří, a proto v číslech.

Kontrola hlaviček je tu s nimi schválně: bez `Cache-Control` na HTML prohlížeč
po nasazení servíruje starou stránku, a s ní i starou adresu skriptů, takže by
kterákoliv z těch oprav mohla u uživatele tiše chybět.

Vyžaduje playwright. Běží proti KOPII databáze.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
VENV_PY = PROJECT_ROOT / ".venv" / "bin" / "python"
PORT = 5585
PASSWORD = "mobil-test"

# Šířky, na kterých se měří. 320 px je nejužší telefon, který ještě stojí za ohled,
# 1280 px je tu proto, aby se ověřilo, že se oprava netýká široké obrazovky.
SIRKY_TELEFONU = [320, 360, 390, 412]

selhani = []


def zkontroluj(podminka, popis, detail=""):
    print(f"  {'✅' if podminka else '❌'} {popis}{('  ' + detail) if detail else ''}")
    if not podminka:
        selhani.append(popis)


def start_server(db_copy):
    env = dict(os.environ)
    env["DATABASE_URL"] = f"sqlite:///{db_copy.as_posix()}"
    env["FLASK_SECRET_KEY"] = "mobil"
    env["PYTHONPATH"] = f"{PROJECT_ROOT}:{PROJECT_ROOT / 'backend'}"
    subprocess.run(
        [str(VENV_PY), "-c",
         'import os, sys\n'
         'sys.path[:0] = os.environ["PYTHONPATH"].split(":")\n'
         'from backend.app import app, db, User\n'
         'from werkzeug.security import generate_password_hash\n'
         'with app.app_context():\n'
         '    u = User.query.filter_by(email="user@test.com").first()\n'
         f'    u.password = generate_password_hash("{PASSWORD}", method="pbkdf2:sha256")\n'
         '    db.session.commit()\n'],
        env=env, check=True, capture_output=True)
    proc = subprocess.Popen(
        [str(VENV_PY), "-m", "flask", "--app", "backend.app", "run",
         "--port", str(PORT), "--no-reload"],
        cwd=str(PROJECT_ROOT), env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{PORT}"
    for _ in range(160):
        try:
            urllib.request.urlopen(base + "/login", timeout=1)
            return proc, base
        except Exception:
            time.sleep(0.25)
    proc.terminate()
    raise SystemExit("❌ server se nerozjel")


RAM = """(sel) => {
  const e = document.querySelector(sel);
  if (!e) return null;
  const r = e.getBoundingClientRect();
  return {x: Math.round(r.left), y: Math.round(r.top),
          w: Math.round(r.width), pravy: Math.round(r.right),
          vejde: r.left >= -0.5 && r.right <= window.innerWidth + 0.5};
}"""

# Jde na to tlačítko opravdu kliknout, nebo jen leží na správných souřadnicích?
TREFA = """(sel) => {
  const b = document.querySelector(sel);
  if (!b) return 'prvek není';
  const r = b.getBoundingClientRect();
  const x = Math.round(r.left + r.width / 2), y = Math.round(r.top + r.height / 2);
  if (x < 0 || x > window.innerWidth || y < 0 || y > window.innerHeight)
    return `střed je mimo obrazovku (${x}, ${y})`;
  const t = document.elementFromPoint(x, y);
  if (!t) return 'na tom místě není nic';
  return (t === b || b.contains(t)) ? 'ano' : 'překrývá .' + (t.className || t.tagName);
}"""

# Otevře nabídku Možnosti u první dlaždice a změří ji. Položky musí být celé na
# obrazovce, na jednom řádku a navrchu (ne pod dlaždicí o řádek níž).
NABIDKA_DLAZDICE = """() => {
  const akce = document.querySelector('.songbook-akce');
  if (!akce) return null;
  const karta = akce.closest('.songbook-card'), rk = karta.getBoundingClientRect();
  const spoustec = akce.querySelector('.akce-spoustec'), rs = spoustec.getBoundingClientRect();
  if (akce.querySelector('.akce-nabidka').hidden) spoustec.click();
  const polozky = [...akce.querySelectorAll('.akce-polozka')].map(e => {
    const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    const t = document.elementFromPoint(x, Math.min(y, window.innerHeight - 1));
    return {l: r.left, p: r.right, v: Math.round(r.height),
            navrchu: y > window.innerHeight || (t && (t === e || e.contains(t)))};
  });
  spoustec.click();
  return {karta: Math.round(rk.width), pocet: polozky.length,
          spoustec_venku: rs.left < rk.left - 0.5 || rs.right > rk.right + 0.5,
          mimo_obrazovku: polozky.filter(i => i.l < 0 || i.p > window.innerWidth).length,
          vyska: Math.max(...polozky.map(i => i.v)),
          prekryte: polozky.filter(i => !i.navrchu).length};
}"""


def prihlas(page, base):
    page.goto(base + "/login")
    page.fill('input[name="email"]', "user@test.com")
    page.fill('input[name="password"]', PASSWORD)
    page.click('button[type="submit"], input[type="submit"]')
    page.wait_for_load_state("networkidle")


def main():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise SystemExit("❌ chybí playwright")

    tmp = Path(tempfile.mkdtemp(prefix="mobil-"))
    db_copy = tmp / "mobil.db"
    shutil.copy(PROJECT_ROOT / "backend" / "instance" / "zpevnik.db", db_copy)

    server, base = start_server(db_copy)
    try:
        print("\n── hlavičky: HTML se neuloží natvrdo, obrázky ano ──")
        html = urllib.request.urlopen(base + "/login", timeout=5)
        zkontroluj(html.headers.get("Cache-Control") == "no-cache",
                   "HTML odpovídá s no-cache, aby po nasazení nešla stará stránka",
                   str(html.headers.get("Cache-Control")))
        telo_loginu = html.read().decode("utf-8", "replace")
        zkontroluj('rel="icon"' in telo_loginu,
                   "přihlašovací stránka má ikonu (záložky na holé doméně)")
        ikona = urllib.request.urlopen(base + "/favicon.ico", timeout=5)
        zkontroluj(ikona.status == 200 and len(ikona.read()) > 100,
                   "/favicon.ico na kořeni domény vrací ikonu")
        # Statický soubor s verzí v adrese se cachuje natvrdo, bez verze se dál ptá.
        staticky = urllib.request.urlopen(base + "/static/js/napoveda.js?v=123", timeout=5)
        zkontroluj("immutable" in (staticky.headers.get("Cache-Control") or ""),
                   "statický soubor s verzí v adrese má roční cache",
                   str(staticky.headers.get("Cache-Control")))
        bez_verze = urllib.request.urlopen(base + "/static/js/napoveda.js", timeout=5)
        zkontroluj("max-age=31536000" not in (bez_verze.headers.get("Cache-Control") or ""),
                   "bez verze v adrese se cachovat natvrdo nesmí",
                   str(bez_verze.headers.get("Cache-Control")))
        # Odkaz na /static/ musí jít přes static_bust, jinak by neměl verzi.
        import re as _re
        rucne = []
        for soubor in list((PROJECT_ROOT / "frontend" / "templates").glob("*.html")) + \
                list((PROJECT_ROOT / "frontend" / "static").rglob("*.js")) + \
                list((PROJECT_ROOT / "frontend" / "static").rglob("*.css")):
            if "vendor" in soubor.parts:
                continue
            for i, radek in enumerate(soubor.read_text(encoding="utf-8").splitlines(), 1):
                if _re.search(r"""["'(]/static/""", radek):
                    rucne.append(f"{soubor.name}:{i}")
        zkontroluj(not rucne, "nikde není ručně napsaná adresa /static/ bez verze", str(rucne[:5]))

        with sync_playwright() as pw:
            browser = pw.firefox.launch()
            chyby = []

            print("\n── lišta na 390 px: oba vysouvací panely ──")
            ctx = browser.new_context(viewport={"width": 390, "height": 780})
            page = ctx.new_page()
            page.on("pageerror", lambda e: chyby.append(str(e)))
            prihlas(page, base)
            page.goto(base + "/my-songbooks")
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(600)

            # Stará stránka by s sebou nesla i starou adresu skriptu, takže by cache
            # busting podle mtime nepomohl.
            zkontroluj("napoveda.js?v=" in page.content(),
                       "stránka nese adresu skriptu s verzí podle mtime")

            page.evaluate("() => toggleNavMenu()")
            page.wait_for_timeout(500)
            zkontroluj(page.evaluate(RAM, ".navbar .right")["vejde"],
                       "spodní část menu (účet a motiv) se vejde do obrazovky")

            # Spouštěčem účtu je e-mail, ne holá šipka: podle šipky se nedalo poznat,
            # co je pod ní, a odhlášení se tím schovalo za dvě neoznačená ťuknutí.
            zkontroluj(page.evaluate(
                "() => getComputedStyle(document.querySelector('.ucet-email'))"
                ".display") != "none",
                "spouštěč účtu ukazuje e-mail, ne jen šipku")
            # Paleta vlevo, účet vpravo, na jednom řádku. Pořadí rozhoduje o tom,
            # kterým směrem smí každý panel vyjet, takže se hlídá.
            strany = page.evaluate("""() => {
              const t = document.querySelector('.theme-picker').getBoundingClientRect();
              const u = document.querySelector('.ucet').getBoundingClientRect();
              return {paleta_x: Math.round(t.left), ucet_pravy: Math.round(u.right),
                      stejny_radek: Math.abs(t.top - u.top) < 12,
                      okno: window.innerWidth};
            }""")
            zkontroluj(strany["stejny_radek"] and strany["paleta_x"] < strany["ucet_pravy"] / 2,
                       "paleta je vlevo a účet vpravo na jednom řádku", str(strany))

            page.evaluate("() => document.getElementById('ucet-btn').click()")
            page.wait_for_timeout(400)
            ucet = page.evaluate(RAM, ".ucet-panel")
            zkontroluj(ucet and ucet["vejde"],
                       "ťuknutí na e-mail rozbalí účet a panel se vejde - dřív odjel "
                       "207 px vlevo", str(ucet))
            trefa = page.evaluate(TREFA, ".ucet-odhlasit")
            zkontroluj(trefa == "ano", "a na „Odhlásit se“ jde kliknout", trefa)
            # Oba panely vyjíždějí pod celé menu, takže by se na tom místě překryly.
            zkontroluj(not page.evaluate(
                "() => document.getElementById('theme-panel').classList.contains('visible')"),
                "rozbalení účtu zavře bublinu motivů")
            page.evaluate("() => document.getElementById('ucet-btn').click()")
            page.wait_for_timeout(300)

            page.evaluate("() => document.getElementById('theme-picker-btn').click()")
            page.wait_for_timeout(400)
            motivy = page.evaluate(RAM, ".theme-panel")
            zkontroluj(motivy["vejde"],
                       "bublina motivů se vejde celá - dřív čouhala 112 px vpravo",
                       str(motivy))
            zkontroluj(motivy["w"] < 250,
                       "a má přirozenou šířku, ne celou šířku stránky",
                       f"{motivy['w']} px")
            zkontroluj(page.evaluate(TREFA, ".theme-swatch") == "ano",
                       "a dá se na motiv kliknout",
                       page.evaluate(TREFA, ".theme-swatch"))

            print("\n── menu překrývá obsah, nestrká s ním ──")
            # Menu bylo součástí lišty, takže její výška šla do mezerníku: otevření
            # sjelo stránkou o 187 px dolů a schování lišty pak skočilo o 243 px zpátky.
            stav = """() => ({
              navbar: Math.round(document.querySelector('.navbar').getBoundingClientRect().height),
              spacer: Math.round(document.querySelector('.navbar-spacer').getBoundingClientRect().height),
              obsah: Math.round(document.querySelector('.grid-container').getBoundingClientRect().top)})"""
            page.evaluate("() => toggleNavMenu()")
            page.wait_for_timeout(500)
            zavreno = page.evaluate(stav)
            page.evaluate("() => toggleNavMenu()")
            page.wait_for_timeout(600)
            otevreno = page.evaluate(stav)
            zkontroluj(otevreno["obsah"] == zavreno["obsah"],
                       "otevření menu nepohne obsahem stránky",
                       f"{zavreno['obsah']} → {otevreno['obsah']} px")
            zkontroluj(otevreno["spacer"] == zavreno["spacer"],
                       "mezerník pod lištou zůstává na výšce zavřené lišty",
                       f"{otevreno['spacer']} px při liště {otevreno['navbar']} px")
            page.evaluate("() => toggleNavbar()")
            page.wait_for_timeout(700)
            skok = zavreno["obsah"] - page.evaluate(stav)["obsah"]
            zkontroluj(skok <= zavreno["spacer"] + 1,
                       "schování lišty posune obsah jen o výšku zavřené lišty",
                       f"{skok} px")
            page.evaluate("() => toggleNavbar()")
            page.wait_for_timeout(500)
            ctx.close()

            print("\n── menu u hosta, který účet nemá ──")
            ctx = browser.new_context(viewport={"width": 390, "height": 780})
            page = ctx.new_page()
            page.on("pageerror", lambda e: chyby.append(str(e)))
            page.goto(base + "/guest-login")
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(600)
            page.evaluate("() => toggleNavMenu()")
            page.wait_for_timeout(500)
            host = page.evaluate(RAM, ".navbar .right")
            zkontroluj(host is not None and host["vejde"],
                       "spodní část menu se vejde i bez účtu", str(host))
            zkontroluj(page.evaluate(TREFA, ".right a") == "ano",
                       "a na „Přihlásit“ jde kliknout",
                       page.evaluate(TREFA, ".right a"))
            ctx.close()

            print("\n── lišta na 1280 px: široká obrazovka beze změny ──")
            ctx = browser.new_context(viewport={"width": 1280, "height": 800})
            page = ctx.new_page()
            page.on("pageerror", lambda e: chyby.append(str(e)))
            prihlas(page, base)
            page.goto(base + "/my-songbooks")
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(500)
            page.evaluate("() => document.getElementById('ucet-btn').click()")
            page.wait_for_timeout(400)
            siroky = page.evaluate(RAM, ".ucet-panel")
            zkontroluj(siroky["vejde"] and siroky["w"] < 400,
                       "panel účtu zůstává úzký a ukotvený u tlačítka", str(siroky))
            zkontroluj(page.evaluate(TREFA, ".ucet-odhlasit") == "ano",
                       "a odhlásit se dá i tady")
            tahnou = page.evaluate("() => [...document.querySelectorAll('.songbook-card .cover-preview img')].filter(i => i.draggable).length")
            zkontroluj(tahnou == 0, "obrázky v dlaždici nejdou vytáhnout (přesouvá se jen za ≡)", f"{tahnou} tahatelných")
            ctx.close()

            print("\n── lišta: burger, jakmile se nevejde ──")
            # Dřív přepínala pevná šířka 820 px; mezi ~820 a ~1100 px se texty odkazů
            # lámaly a lišta vylezla ze stránky (Aleš 2. 11.). Teď rozhoduje měření.
            ctx = browser.new_context(viewport={"width": 1400, "height": 800})
            page = ctx.new_page()
            page.on("pageerror", lambda e: chyby.append(str(e)))
            prihlas(page, base)
            page.goto(base + "/dashboard")
            page.wait_for_load_state("networkidle")
            spatne, prechod = [], None
            for sirka in range(1400, 319, -10):
                page.set_viewport_size({"width": sirka, "height": 800})
                page.wait_for_timeout(30)
                st = page.evaluate("""() => {
                    const uzka = document.documentElement.classList.contains('lista-uzka');
                    const odkazy = [...document.querySelectorAll('.nav-links a')].filter(a => a.offsetParent);
                    const radku = Math.max(0, ...odkazy.map(a => { const g = document.createRange();
                        g.selectNodeContents(a); return new Set([...g.getClientRects()].map(x => Math.round(x.top))).size; }));
                    const ucet = document.querySelector('.navbar .right').getBoundingClientRect().left;
                    return {uzka, radku, presah: document.documentElement.scrollWidth - innerWidth,
                            kolize: !uzka && Math.max(0, ...odkazy.map(a => a.getBoundingClientRect().right)) > ucet,
                            burger: getComputedStyle(document.querySelector('.nav-burger')).display !== 'none'};
                }""")
                if st["uzka"] and prechod is None:
                    prechod = sirka
                if (st["presah"] > 0 or st["kolize"] or st["uzka"] != st["burger"]
                        or (not st["uzka"] and st["radku"] > 1)):
                    spatne.append((sirka, st))
            zkontroluj(not spatne, "320-1400 px: odkazy na jednom řádku, nic nepřetéká, jinak burger",
                       str(spatne[:3]))
            zkontroluj(prechod and 821 < prechod < 1400, "burger naskočí podle obsahu, ne na 820 px",
                       f"od {prechod} px")
            page.set_viewport_size({"width": 320, "height": 640})
            page.wait_for_timeout(100)
            tl = page.evaluate("""() => [...document.querySelectorAll('.main-buttons a')].map(a => {
                const g = document.createRange(); g.selectNodeContents(a);
                return {radku: new Set([...g.getClientRects()].map(x => Math.round(x.top))).size,
                        vpravo: Math.round(a.getBoundingClientRect().right)}; })""")
            zkontroluj(all(t["radku"] == 1 and t["vpravo"] <= 320 for t in tl),
                       "320 px: tlačítka úvodní stránky se vejdou (dřív o 13 px přes)", str(tl))
            ctx.close()

            print("\n── ikony úprav uvnitř dlaždice ──")
            for sirka in SIRKY_TELEFONU + [1280]:
                ctx = browser.new_context(viewport={"width": sirka, "height": 800})
                page = ctx.new_page()
                page.on("pageerror", lambda e: chyby.append(str(e)))
                prihlas(page, base)
                page.goto(base + "/my-songbooks")
                page.wait_for_load_state("networkidle")
                page.wait_for_timeout(600)
                v = page.evaluate(NABIDKA_DLAZDICE)
                zkontroluj(v is not None and not v["spoustec_venku"] and v["pocet"] == 6
                           and not v["mimo_obrazovku"] and not v["prekryte"] and v["vyska"] < 44,
                           f"{sirka} px: nabídka Možnosti má šest položek, celých, na jednom řádku a navrchu",
                           str(v))
                if sirka == SIRKY_TELEFONU[0]:
                    spatne = []
                    for s in range(320, 1281, 10):
                        page.set_viewport_size({"width": s, "height": 800})
                        u = page.evaluate(NABIDKA_DLAZDICE)
                        if not u or u["spoustec_venku"] or u["mimo_obrazovku"] or u["vyska"] >= 44:
                            spatne.append((s, u))
                    page.set_viewport_size({"width": sirka, "height": 800})
                    zkontroluj(not spatne, "320-1280 px po 10 px: nabídka vždy celá a položky na jednom řádku",
                               str(spatne[:4]))
                prekroceni = page.evaluate(
                    "() => document.documentElement.scrollWidth - window.innerWidth")
                zkontroluj(prekroceni <= 0,
                           f"{sirka} px: stránka se nedá táhnout do strany",
                           f"{prekroceni} px navíc")
                ctx.close()

            print("\n── nabídka ▾ u spodního okraje se otevře nahoru ──")
            # Aleš 27. 10.: nabídka se otevírala vždy dolů, i když se pod dlaždici nevešla
            ctx = browser.new_context(viewport={"width": 390, "height": 700})
            page = ctx.new_page()
            page.on("pageerror", lambda e: chyby.append(str(e)))
            prihlas(page, base)
            page.goto(base + "/my-songbooks")
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(500)
            # Šipku první dlaždice dostat kousek nad spodní okraj okna
            page.evaluate("""() => { const s = document.querySelector('.akce-spoustec');
              scrollBy(0, s.getBoundingClientRect().bottom - innerHeight + 30); }""")
            page.wait_for_timeout(400)
            page.evaluate("() => document.querySelector('.akce-spoustec').click()")
            page.wait_for_timeout(500)
            n = page.evaluate("""() => { const r = document.querySelector('.akce-nabidka:not([hidden])').getBoundingClientRect();
              return {horni: Math.round(r.top), dolni: Math.round(r.bottom), okno: innerHeight}; }""")
            zkontroluj(n["horni"] >= 0 and n["dolni"] <= n["okno"],
                       "nabídka u spodního okraje je vidět celá", str(n))
            ctx.close()

            print("\n── hledání: na telefonu kartičky místo tabulky ──")
            # Šestisloupcová tabulka měla 620 px a na telefonu se posouvala do strany,
            # tlačítka měla 22 px. Pod 640 px je z řádku kartička.
            KARTA = """() => {
              const W = innerWidth, box = document.querySelector('.table-scroll');
              const rows = [...document.querySelectorAll('#results-table tbody tr')].filter(r => r.style.display !== 'none');
              const r0 = rows[0], c = i => r0.children[i].getBoundingClientRect();
              const b = r0.querySelector('.action-btn').getBoundingClientRect();
              return {posun: box.scrollWidth - box.clientWidth, stranka: document.documentElement.scrollWidth - W,
                      tlacitko: Math.round(Math.min(b.width, b.height)),
                      podSebou: c(1).top >= c(0).bottom - 1 && c(2).top >= c(1).bottom - 1,
                      mimo: rows.slice(0, 60).filter(r => [...r.children].some(x => {
                        const q = x.getBoundingClientRect(); return q.width && q.right > W + 0.5; })).length,
                      zahlavi: getComputedStyle(document.querySelector('#results-table thead')).display,
                      // Číslo strany na stejném místě v každé kartičce, ať je zpěvník jakkoli dlouhý
                      stranyZarovnane: new Set(rows.slice(0, 60).map(r => Math.round(r.children[3].getBoundingClientRect().right))).size === 1,
                      // Rohy: levý horní a oba spodní zakulacené, přes roh nečouhá řádek
                      rohy: (() => { const q = document.querySelector('.table-scroll').getBoundingClientRect();
                        const tr = (x, y) => !!(document.elementFromPoint(x, y) || {closest: () => null}).closest('tr');
                        scrollTo(0, 0); const h = tr(q.left + 1, q.top + 1);
                        return {levyHorni: !h, levySpodni: getComputedStyle(document.querySelector('.table-scroll')).borderBottomLeftRadius}; })(),
                      razeni: getComputedStyle(document.querySelector('.razeni')).display};
            }"""
            for sirka in SIRKY_TELEFONU + [1280]:
                ctx = browser.new_context(viewport={"width": sirka, "height": 800})
                page = ctx.new_page()
                page.on("pageerror", lambda e: chyby.append(str(e)))
                page.goto(base + "/guest-login")
                page.goto(base + "/search")
                page.wait_for_load_state("networkidle")
                k = page.evaluate(KARTA)
                if sirka < 640:
                    zkontroluj(k["posun"] <= 0 and k["stranka"] <= 0 and k["mimo"] == 0
                               and k["podSebou"] and k["tlacitko"] >= 40 and k["zahlavi"] == "none"
                               and k["razeni"] == "flex" and k["stranyZarovnane"]
                               and k["rohy"]["levyHorni"] and k["rohy"]["levySpodni"] == "10px",
                               f"{sirka} px: kartičky - nic do strany, název/autor/zpěvník pod sebou, "
                               f"strany zarovnané, tlačítka na prst, řazení tlačítky, zakulacené rohy", str(k))
                    page.click('.razeni button[data-sort="page"]')
                    strany = page.evaluate("() => [...document.querySelectorAll('#results-table tbody tr')]"
                                           ".map(r => parseInt(r.dataset.page, 10) || 0)")
                    zkontroluj(strany == sorted(strany), f"{sirka} px: výběr řadí podle strany")
                else:
                    zkontroluj(k["zahlavi"] != "none" and k["razeni"] == "none"
                               and k["rohy"]["levySpodni"] == "10px",
                               f"{sirka} px: na počítači tabulka se záhlavím beze změny", str(k))
                ctx.close()

            print("\n── čtečka na malém telefonu ──")
            ctx = browser.new_context(viewport={"width": 320, "height": 640}, has_touch=True)
            page = ctx.new_page()
            page.on("pageerror", lambda e: chyby.append(str(e)))
            prihlas(page, base)
            page.goto(base + "/songbook/00006")
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(600)
            l = page.evaluate("""() => { const r = s => document.querySelector(s).getBoundingClientRect();
              const t = r('.navbar-toggle'), b = r('.nav-burger');
              return {sipka: Math.round(Math.min(t.width, t.height)), mezera: Math.round(t.left - b.right)}; }""")
            zkontroluj(l["sipka"] >= 36 and l["mezera"] >= 4,
                       "šipka ↑ skrývající lištu je na prst a nezajíždí pod burger", str(l))
            page.evaluate("() => toggleToc()")
            page.wait_for_timeout(600)
            o = page.evaluate("""() => { const c = document.querySelector('#toc-modal .content').getBoundingClientRect(),
              x = document.querySelector('.toc-close').getBoundingClientRect();
              return {dole: Math.round(c.bottom), okno: innerHeight, krizek: Math.round(x.width)}; }""")
            zkontroluj(o["dole"] <= o["okno"] and o["krizek"] >= 40,
                       "obsah se na 320 × 640 vejde celý (dřív 12 px pod okraj) a křížek je na prst", str(o))
            # Po odjetí seznamu nesmí nad lepícím nadpisem prosvítat řádky (dřív v odsazení okna).
            n = page.evaluate("""() => { const c = document.querySelector('#toc-modal .content');
              c.scrollTop = 200;
              const h = document.querySelector('.toc-head').getBoundingClientRect(), r = c.getBoundingClientRect();
              return {posun: c.scrollTop, mezera: Math.round(h.top - r.top)}; }""")
            zkontroluj(n["posun"] > 0 and n["mezera"] <= 0,
                       "nadpis obsahu kryje okno až k hornímu okraji", str(n))
            ctx.close()

            print("\n── čtečka si pamatuje stranu ──")
            ctx = browser.new_context(viewport={"width": 1280, "height": 800})
            page = ctx.new_page()
            page.on("pageerror", lambda e: chyby.append(str(e)))
            prihlas(page, base)
            page.goto(base + "/songbook/00006")
            page.wait_for_load_state("networkidle")
            page.evaluate("() => { nextPage(); nextPage(); }")
            cislo = page.evaluate("() => cisloDvojice(currentPage)")
            zkontroluj(cislo and f"page={cislo}" in page.url, "listování zapíše stranu do adresy", f"{cislo} {page.url}")
            pozice = page.evaluate("() => currentPage")
            page.reload()
            page.wait_for_load_state("networkidle")
            zkontroluj(page.evaluate("() => currentPage") == pozice, "obnovení stránky zůstane na straně",
                       str(page.evaluate("() => currentPage")))
            page.goto(base + "/songbook/00006")
            page.wait_for_load_state("networkidle")
            zkontroluj(page.evaluate("() => currentPage") == pozice, "zpěvník otevřený znovu (bez ?page) začne na poslední straně",
                       str(page.evaluate("() => currentPage")))
            ctx.close()
            ctx = browser.new_context(viewport={"width": 390, "height": 800}, has_touch=True)
            page = ctx.new_page()
            page.on("pageerror", lambda e: chyby.append(str(e)))
            prihlas(page, base)
            page.goto(base + f"/songbook/00006?page={cislo}")
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(500)
            s = page.evaluate(f"""() => {{ const w = document.querySelector('.zoom-scroll-wrapper'),
              c = document.querySelector('#scroll-mode .strana-svitku[data-page-number="{cislo}"]');
              return {{rezim: currentMode, odstup: c ? Math.round(c.getBoundingClientRect().top - w.getBoundingClientRect().top) : null}}; }}""")
            zkontroluj(s["rezim"] == "scroll" and s["odstup"] is not None and -5 <= s["odstup"] <= 60,
                       "telefon: odkaz ?page otevře svitek na té straně", str(s))
            ctx.close()

            print("\n── tablet: dotyk na širší obrazovce ──")
            # Na tabletu zůstává rozložení pro počítač, ale ovládá se prstem
            for sirka, vyska in ((768, 1024), (1024, 768)):
                ctx = browser.new_context(viewport={"width": sirka, "height": vyska}, has_touch=True)
                page = ctx.new_page()
                page.on("pageerror", lambda e: chyby.append(str(e)))
                prihlas(page, base)
                for url in ("/my-songbooks", "/search", "/songbook/00006"):
                    page.goto(base + url)
                    page.wait_for_load_state("networkidle")
                    navic = page.evaluate("() => document.documentElement.scrollWidth - innerWidth")
                    zkontroluj(navic <= 0, f"{sirka}×{vyska} {url}: nic do strany", f"{navic} px")
                page.goto(base + "/search")
                page.wait_for_load_state("networkidle")
                b = page.evaluate("() => { const r = document.querySelector('.action-btn').getBoundingClientRect(); return Math.round(Math.min(r.width, r.height)); }")
                zkontroluj(b >= 40, f"{sirka}×{vyska}: tlačítka Přidat/Odebrat v tabulce na prst", f"{b} px")
                ctx.close()

            print("\n── chyby v konzoli ──")
            zkontroluj(not chyby, "žádná chyba JavaScriptu", "; ".join(chyby[:3]))
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=10)
        shutil.rmtree(tmp, ignore_errors=True)

    if selhani:
        print(f"\n❌ neprošlo {len(selhani)} kontrol:")
        for s in selhani:
            print(f"   - {s}")
        return 1
    print("\n✅ všechny kontroly prošly")
    return 0


if __name__ == "__main__":
    sys.exit(main())
