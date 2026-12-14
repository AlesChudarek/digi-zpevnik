# TODO

Značky: `[ ]` nehotové, `[X]` hotové, `(?)` nejistý nebo neověřený zápis.

## Editor zpěvníku

- [X] "odstranit píseň" do editoru zpěvníku
- [X] v editoru číslo strany na střed
- [X] v editoru pozice tlačítka uložit
- [X] přidávání blank page (non-song) mezi vlastní písničky
- [ ] duplikovat stranu nekopíruje píseň - možná by měla (ručně přidané); nápověda u tlačítka
      je zbytečně dlouhá - stačí „Duplikovat stranu“
- [X] přidávání vlastní písně v edit songbook "+ přidat píseň" s dalším vyskakovacím oknem
- [X] funkcionalita tlačítek odstranit ze zpěvníku
- [X] sjednotit tlačítka na odstraňování a přidávání písniček
- [X] divné jméno přidané blank page
- [X] odebrat možnost "Přidat obálku" - bude vždy
- [X] opravit nový zpěvník = edit zpěvník
- [X] Nový zpěvník / upravit zpěvník: kliknu uložit a zůstane okno s novým zpěvníkem otevřené
- [X] Tlačítko uložit při editaci se rozsvítí, když se udělá úprava — do té doby je
      tlumené a nic nedělá
- [X] **editor přes strany** (`static/js/editor.js`, `css/editor.css`). Jedno okno pro
      nový i upravovaný zpěvník. Strana nemá typ, který by se volil: má obrázek (nebo
      ne), písně, které na ní začínají („+ Přidat píseň na stranu“), a popisek, když
      písně nemá. Pokračování je spojení dvou stran („⛓ Píseň pokračuje na další stranu“,
      v názvu písně Alt+↓) — spojené strany jsou jeden blok s jedním držadlem a
      přesouvají se spolu; i na připojené straně může začínat další píseň. Pod seznamem
      je vždycky „+ Přidat stranu“ (prázdná strana, obrázek se doplní na ní) a přetažení
      obrázků, PDF či ZIPu; „+“ mezi bloky vkládá doprostřed. Nahrané strany mají rovnou
      pole pro název, Enter skáče dál. Píseň z cizího zpěvníku je zamčená. Kontrola
      před uložením vyznačí neúplné strany. Strany se nahrávají hned (`/api/strany/nahrat`),
      uložení (`/api/zpevnik`) posílá jen strukturu; neuložené nahrávky se po dni uklidí.
      Hlídá `test_editor.py` (API) a `test_editor_ui.py` (prohlížeč).
- [X] **Uložit se nerozsvítilo po pouhé výměně obrázku strany** (13. 10.). Výběr souboru
      leží mimo okno, takže okno nedostalo událost, podle které tlačítko obnovuje; teď
      editor hlásí každou změnu stavu nahrávání (`poZmene`). Hlídá `test_editor_ui.py`.
- [X] ~~číslo strany ve spodním čtverečku je pouze pro písničky, pro non-song se nedá překliknout~~
      — podle Aleše (13. 10.) to není problém
- [X] **přidat písničku → nový zpěvník vytvořil prázdný zpěvník** — opraveno. Hledání ani
      čtečka id písně vůbec neposílaly; teď jde v `?pisen=` a okno se otevře rovnou s jejími
      stranami (`/api/pisen/<id>/strany`), píseň zamčená. Při opravě vyšly najevo dvě
      skryté chyby: otevření z `?create=1` běželo uprostřed inicializace, padalo na ještě
      nevzniklých ovládacích prvcích barvy a prázdné `catch` to spolklo; a obnovení stránky
      po uložení by s parametry v adrese otevřelo okno znovu.

- [X] **pořadí zpěvníků v Mých zpěvnících** (13. 10.). Dřív se řadilo podle id jako
      textu (`u10-` před `u2-`, admin měl nový zpěvník skoro na začátku). Teď
      `serad_zpevniky`: nejdřív pořadí, které si uživatel přetáhl (tabulka
      `poradi_zpevniku`, každý své, i u společného zpěvníku), zbytek podle data založení
      z id, nejstarší první - nový zpěvník je tedy u „Přidat zpěvník“. Přetahování dlaždic
      myší (HTML5 drag & drop, na dotyku zatím ne); ostatní dlaždice uhýbají plynule
      (FLIP animace), ne skokem. Naše zpěvníky zůstávají podle čísla.
      Hlídá `test_editor_ui.py` (přetažení přežije obnovení stránky).
- [X] **akce zpěvníku v rozbalovací nabídce** (13. 10.). Dlaždice má jen obálku, název
      se šipkou ▾ (tlačítko „Možnosti“ přes celou šířku Alešovi přišlo divné) a pruh
      místa; pod šipkou seznam Upravit / Sdílet / Duplikovat /
      Stáhnout / Smazat (u cizího společného Odebrat). Dřív pět ikon 3 + 2 - s tiskem by
      jich bylo šest a dlaždice by se dál natahovala. Totéž v Našich zpěvnících (tam bez
      Sdílet a Duplikovat). `test_mobil.py` měří nabídku na 320-1280 px.
- [X] na dotyku se dlaždice přetáhnout nedají (HTML5 drag & drop telefon neumí).
      Aleš 20. 10.: chybí i ukazatel, že se dlaždicemi dá hýbat. Od dvou zpěvníků dostane
      dlaždice vlevo nahoře ikonu přesunu jako písně v editoru (na počítači i telefonu)
      a táhne se jen za ni. Hotovo 20. 10., viz „Mobil a vzhled“.
- [X] **v úpravách zpěvníku chybí zavření okna** (Aleš 20. 10., hotovo 27. 10.). Křížek
      v hlavičce (nadpis · Uložit · ×; Uložit dřív viselo napevno vpravo a na telefonu
      zakrylo nadpis). Esc nově zavře editor, import PDF/ZIP, sdílení (dřív jen
      s kurzorem v okně), výběr zpěvníku v hledání i čtečce a obsah ve čtečce. Editor
      se na Esc ptá `jeOknoNahore()` (dashboard_base), ať nezavře sebe místo potvrzení
      nebo nápovědy nad sebou. Hlídá `test_editor_ui.py` a `test_napovedy.py`.
- [X] **prázdná strana na začátek nebo konec zpěvníku** (9. 11., hotovo 10. 11. s bodem 11 krok 4). V editoru zpěvníku nejde
      přidat prázdnou stranu úplně na začátek ani na konec. Tlačítko „+ Přidat stranu“ na
      konci seznamu se skoro nepoužívá, strany se přidávají plusem mezi stranami. Vymyslet
      lepší způsob přidávání (plus i před první a za poslední stranou?) - spolu s pohledem
      Strany v editoru zpěvníku (bod 11, krok 4).

## Datový model

- [X] **zpěvník je řada stran** — nasazeno 7. 10. 2026. Tabulky
      `strany` a `pisne_na_strane` nahradily `songbook_pages` a `song_images`; prázdná
      a nepísňová strana už nejsou přestrojené písně. Popis a jak se to ověřovalo:
      [docs/model-stran.md](docs/model-stran.md), migrace `backend/scripts/migrace_strany.py`.
      Lokálně: 1078 stran, 974 vazeb, z 988 „písní“ zbylo 866 skutečných.
      Před nasazením ověřeno i proti snímku serverových dat a ostrým během na kopii DB
      přímo na serveru (SQLite 3.37). Po nasazení: `kontrola_zpevniku` vše sedí, 137
      požadavků na všech 33 zpěvnících 200, předgenerovaná PDF platí dál.
      Záloha před migrací: `backend/instance/zpevnik.db.pred-stranami-20261007-072605`.
      `kontrola_exportu` hlásí dva ZIPy (00001, 00101 v originále) z 16. 9., na které se
      klíč netrefí — zastaraly úpravou zpěvníků už před migrací, uklidí je LRU.
- [X] **opravy, které migrace přinesla** (našla je diferenciální kontrola):
      smazání účtu nechávalo na disku nahrané strany a v DB písně bez zpěvníku;
      smazání zpěvníku nechávalo záznamy o sdílení; odebrání obálky smazalo soubor, ale
      ne řádek v `images`; **`/api/songbook/<id>/toc` neměl kontrolu práv** — názvy písní
      cizího soukromého zpěvníku si mohl přečíst i nepřihlášený, kdo znal jeho id.
- [X] editor mluví jazykem stran — starý protokol `structure` (řádek = píseň, strana bez
      písně jako `strana-<id>`) zanikl s novým editorem.

## Sdílení: společný zpěvník a kopie

Domluveno 7. 10. 2026, hotovo a nasazeno 12. 10. ve třech krocích (limit podle DB,
pozvánky, odchody). Nahrazuje dnešní stav, kdy
se sdílený zpěvník po smazání převede na prvního ze sdílených a soubory dál zabírají
limit tomu, kdo ho smazal (smazání sdíleného zpěvníku tak místo neuvolní), a kdy
smazání účtu sdílené zpěvníky ostatním bez varování vezme.

Základní pravidlo: **každý bajt na serveru se počítá do limitu aspoň jednomu
existujícímu člověku, který s tím souhlasil**, a smazání vždycky uvolní místo tomu,
kdo maže.

- [X] **limit podle databáze, ne podle složky** (domluveno a hotovo 12. 10., `zabrane_misto`,
      `cena_zpevniku`; kontrola u nahrání, uložení, přidání písně i sdílení, a to pro
      každého, kdo zpěvník má — změna, která místo nepřidává, projde vždycky). Počítá se **každá
      strana v každém zpěvníku, který uživatel má**, i duplikáty a kopie — nic se
      neodečítá jen proto, že obrázek leží na disku jednou. Smazání zpěvníku tak vždycky
      uvolní přesně tolik, kolik zabíral. Cena strany:
      - vlastní nahraná strana: skutečná velikost obrázku
      - strana z veřejného zpěvníku a prázdná strana: pevně 50 kB (cena za místo v DB)
      - žádná strana méně než 50 kB (jinak pidiobrázek → tisíce stran zadarmo)
      Obálky skutečnou velikostí. Cena i limit nastavitelné z prostředí. Strop tím je
      ~6000 stran na účet, takže DB nejde zahltit duplikováním. Změřeno na lokálních
      datech: nikdo se limitu ani nepřiblíží (nejvíc 69 MB z 300). Do `images` přibude
      sloupec s velikostí. Jediná cesta přes limit: admin smaže veřejný zpěvník a jeho
      strany zdraží — nic se nemaže, jen se nedá nahrávat.
- [X] **texty v rozhraní** (hotovo pro krok 2; odchody a nabídky kopie v kroku 3) — „rodina“ byl jen pracovní název, svádí k propojeným účtům.
      Pojem pro uživatele: **společný zpěvník**. Volby sdílení „Poslat kopii“ a
      „Upravovat společně“; „Ukončit společné úpravy“ (vlastník u člena), „Přestat
      upravovat společně“ (člen), nabídka „Nechat si kopii / Zahodit“, u dlaždice
      „Vytvořit kopii“ (duplikace vlastního zpěvníku, třeba pro jinou verzi). Návrh
      všech textů a nápověd je v rozhovoru z 12. 10.
- [X] **kopie** (hotovo 12. 10., `kopiruj_zpevnik`; obálky se kopírují jako soubory, protože se
      při výměně přepisují na místě) = nové řádky v DB nad týmiž soubory (obrázky se nikdy nepřepisují, výměna
      nahraje nový soubor), ale **s vlastními písněmi**, jinak by byly v obou kopiích
      zamčené. Písně z veřejných zpěvníků zůstanou sdílené. Kopie vzniká **až při
      přijetí** pozvánky, ne při odeslání — jinak by do přijetí ležela data, která se
      nikomu nepočítají; když odesílatel originál mezitím smaže, pozvánka propadne.
- [X] **sdílení vyžaduje přijetí** (hotovo 12. 10., tabulka `pozvanky`, sekce pozvánek v Mých
      zpěvnících, strop 20 nevyřízených, „Duplikovat“ (pod ⋯ u dlaždice)) a je dvojí:
      - **kopie** — příjemce dostane vlastní zpěvník ve stavu v době sdílení
        (na disku nic nepřibude, jen řádky v DB)
      - **rodina** — společný zpěvník, upravují všichni. Vlastník je jediný, kdo zve
        a odebírá. Členové smějí sdílet dál jen jako kopii.
      Pozvánka do přijetí nic nezabírá. Strop na počet nevyřízených pozvánek pro
      příjemce, tlačítko „odmítnout všechny“ (útok „tisíc zpěvníků s nepěkným obrázkem“).
- [X] **nahrání do rodinného zpěvníku musí projít limitem všech členů.** (hotovo v kroku 1) Jinak se dá
      člen přeplnit a pak opakovaně „nahrát, odejít“ — data by se hromadila bez stropu.
      Když se to někomu nevejde, hláška ho jmenuje a vlastník ho může odebrat.
- [X] **odchody a nabídka kopie.** Zjednodušeno proti návrhu: místo zmrazeného zpěvníku
      jen ke čtení dostane každý, kdo přijde o přístup, rovnou vlastní kopii a upozornění
      (tabulka `oznameni`) s Ponechat / Zahodit kopii. Pro uživatele stejná volba, místo
      se počítá stejně, ale odpadl celý zvláštní stav „zmrazený“ s vlastními právy.
      Odebrání člena (vlastník v okně sdílení) a smazání společného zpěvníku vlastníkem
      dají kopii všem dotčeným; člen, který odchází sám, se zeptá, jestli ji chce.
      Původní zadání: Kdo přijde o přístup, dostane nabídku kopie stavu
      v okamžiku odchodu: odebraný člen (snímek se udělá při odebrání), člen, který odešel
      sám, i všichni členové, když vlastník rodinný zpěvník zruší. Kopie limit nezmění
      (tytéž obrázky už měl započítané), odmítnutí místo uvolní.
      Zrušený rodinný zpěvník zůstane členům jen ke čtení s nabídkou „kopie k sobě /
      smazat“ a zanikne, až se rozhodne poslední z nich. Žádné lhůty — drží ho jen ti,
      komu se počítá.
- [X] **smazání účtu** = smazání vlastních zpěvníků (s nabídkou kopie rodině) a odchod
      z cizích.
- [X] **ukázat, kolik místa zpěvník zabírá** — tenký pruh pod názvem na dlaždici, procenta
      a MB v nápovědě. Dřív zadáno: — spíš obrázkem (podíl z pruhu limitu)
      než v MB, gigabajty lidem nic neřeknou.
- [X] **převod dnešních dat:** dnešní sdílení = společný zpěvník s přijatým členstvím —
      nebylo co převádět, `user_songbook_access` dál znamená člena a pozvánky jsou zvlášť.
- Předávání vlastnictví se dělat nebude: kdo chce pokračovat bez vlastníka, udělá si
  kopii a pozve ostatní do nové rodiny.

## Import zpěvníku z PDF nebo ZIP

- [X] **založit zpěvník importem místo strana po straně.** Hotovo jako součást
      editoru: PDF nebo ZIP v „+ Přidat strany“ (nebo přetažené) se zeptá „všechny strany
      / jen strany 3-10“ a jestli je v souboru obálka (první a poslední strana zvenku,
      případně i dvě vnitřní). Rozkládá se v prohlížeči (pdf.js a JSZip v `static/vendor/`,
      načtou se až při potřebě), strany PDF se vykreslí na šířku skenů 1748 px. Server
      tím nezatíží. Původní zadání: Při vytváření nového zpěvníku
      (soukromého, nebo veřejného adminem) půjde vedle dnešní cesty „vlož obrázek, přidej
      píseň, opakuj" zvolit **Vložit PDF/ZIP**:
      - nahraje se PDF nebo zazipované obrázky a rozloží se strana po straně
      - zobrazí se seznam všech stran pod sebou s náhledy
      - u každé strany se určí, co na ní je: obálka, píseň, pokračování předchozí písně,
        prázdná strana… (přesné role doladíme)
      - rovnou se u nich vyplní názvy a autoři písniček
      - jedním uložením se to zkontroluje a založí jako nový zpěvník
- [X] Import by měl rovnou ukládat podle standardu z
      [docs/ukladani-obrazku.md](docs/ukladani-obrazku.md), ne dělat čtvrté schéma. Souvisí
      to s úkolem „zjednodušit úložiště" níž — dává smysl mít úložiště hotové dřív.
- [ ] Poznámka do začátku: `build_songbook_export_sequence`
      ([app.py:1971](backend/app.py#L1971)) je jediné místo, kde export zjišťuje, odkud
      strany pocházejí. Pokud budeme chtít do PDF vkládat původní stranu místo obrázku,
      patří to tam a renderer se měnit nemusí.

## Písničky a obsah

- [X] "odstranit píseň" do TOC u private písně
- [X] při "Zrušit" v TOC odstranit píseň zavře celé TOC
- [X] v obsahu zpěvníku je ikona pro odstranění tučně
- [X] při vytvoření nové písničky tlačítko uložit píseň zavře celé editační okno
- [X] uložit novou píseň, pak ji smazat, pak přidat další - problém
- [X] konzistentnější ukládání při úpravě zpěvníku (odeberu písničky, pak přidám novou,
      odebrané se vrátí)
- [X] přidání nové písničky neukládá hned, ale počká na "uložit" v rámci zpěvníku
- [X] zobrazit dvoustranu z písničky přes hledat = skoč na titulku
- [X] při hledání písničky by zašedlé ikony neměly dělat nic

## Čtečka

- [X] **průhledné obálky neměly náhled nikdy** (13. 10.). WebP s alfou v `method=6`
      trval u obálky 1748 × 2480 (LA) 145 s na serveru, požadavek padal na 60s limit
      gunicornu a náhled nevznikl - čtečka obálku neukázala ani u originálu, ani
      u kopie. `nahledy.vyrob` teď pro obrázky s alfou bere `method=4, alpha_quality=70`
      (0,5 s, poloviční soubor); strany bez alfy dál `method=6`.
- [X] **v rámečku obálky visela cizí strana** (13. 10.). Prohlížeč ukazuje starý obrázek,
      dokud se nový nenačte; u pomalé obálky (čerstvá kopie, náhled se teprve vyráběl)
      tak po přelistování zpátky zůstala vidět strana 1. `nastavObrazekStrany` rámeček
      nejdřív vyprázdní, takže je vidět barva zpěvníku. Kopie zpěvníku navíc přebírá
      hotové náhledy obálek pro čtečku (`_prevezmi_nahled_strany`), nic se nevyrábí.
- [X] zvýraznit režim, ve kterém jsem, nebo jedna ikona, co se mění
- [X] každá stránka po načtení sjede o pár pixelů dolů
- [X] ukazatel rychlosti je přilepený k ostatním tlačítkům: mizí s nimi a jejich schování
      ho zároveň zabalí, takže se vrací vždy bez slideru
- [X] na zastavených hodinkách se najetím nic nerozbalí; rozbalí až spuštění, najetí za
      běhu, nebo podržení tlačítka (jediná cesta na dotykové obrazovce)
- [X] **přepínač režimů čtečky je pilulka** (14. 10.). Místo jednoho tlačítka, které se
      po najetí otáčelo jako mince (na dotyku nefungovalo, ikona měnila význam pod rukou,
      ~150 řádků animační logiky), je vodorovná pilulka s oběma režimy vedle sebe; pod vybraným
      je plné kolečko v barvě tématu, obě ikony černé s bílým obrysem (Alešův návrh);
      kolečko mezi nimi sjíždí. Hlídá `test_napovedy.py`.

- [X] **zpěvník bez obálky se ve čtečce tváří, jako by ji měl jen napůl** (Aleš 14. 10.)
      — opraveno: místo bílé strany na začátku a konci je „žádná“ (jako u zavřené knihy).
      Bez obálky by čtečka neměla ukazovat obálku vůbec. Dnes navíc přidá jednu prázdnou
      stranu na místo vnitřní přední obálky - bílou, ne v barvě zpěvníku - ale vnější
      přední obálku ne, takže vyjde jedna strana obálky bez druhé. Nekonzistentní.
- [X] **zapnuté automatické sjíždění nedovolí skok nahoru** (Aleš 14. 10.) — opraveno:
      plynulý skok přerušoval krok sjíždění; za běhu se skočí rovnou a jede se dál.
      Hlídá `test_auto_scroll.py`. Tlačítko
      „nahoru“ má skočit na začátek a sjíždění pokračovat odtamtud dolů.

## Sdílení a uživatelé

- [X] přidat ikonu sdíleného zpěvníku ukazující seznam lidí s přístupem
- [X] přidávat písničku ze search seznamu můžu i do sdílených zpěvníků
- [X] při sdílení zpěvníku máme upozornění, že uživatel může zpěvník smazat, což není pravda
- [X] popup "sdíleno s" je pod obrázky zpěvníku
- [X] po sdílení uživateli okno zmizí, místo aby řeklo, jestli se podařilo

## Data, obrázky a export

> Odškrtnuté položky níž místy jmenují skripty, které už v repozitáři nejsou. Dosloužené
> nástroje se z gitu odebíraly, ne mazaly z disku — viz `.gitignore` a položka
> „smazat mrtvé skripty".

- [X] měnit velikost obrázků při nahrání, aby nebyly příliš velké - sekalo se načítání
- [X] odstraňovat obrázky po změně coveru
- [X] denní zálohy dat ze serveru na Mac (`scripts/zaloha-ze-serveru.sh`, launchd)
- [X] **úklid obrázků**: prázdná alfa pryč, šedé skeny na 8bit L. `data/public` 764 → 491 MB
- [X] **průhledné obálky**: 27 z 30 veřejných zpěvníků má barvu měnitelnou
- [X] barva zpěvníku 00005 opravena na `#c69c7c` (v DB byla bílá)
- [X] ~~detekce barvy zpěvníku bere rohy z `coverfrontin`~~ — odpadlo se zrušením
      seedování. Barvu dnes zadává admin ve webovém UI, nedetekuje se z obrázku.
      Konkrétní chyba u 00005 byla opravena už dřív ručně.
- [X] barva zpěvníku se propisuje do PDF (`_flatten_to_rgb` skládala alfu natvrdo na bílou)
- [X] export doplní chybějící stranu obálky místo aby ji vynechal, stejně jako čtečka
- [X] nasadit úklid na server
- [X] nasadit lepší rozlišení z archivu: 4 průhledné obálky (00011, 00015), 3 obálky bez
      průhlednosti (00016, 00026) a 36 vnitřních stran
- [X] ~~**dodat průhledné obálky, kde chybí.**~~ Aleš 13. 10.: není potřeba, některé
      obálky zprůhlednit prostě nejde. Změřeno 16. 9. 2026
      (`odebrat_prazdne_obalky.py`): barvu nejde měnit u 00026 a 00101. U 00101 mají
      všechny čtyři obálky alfa kanál, ale 0,0 % průhledných pixelů. Tři průhledné
      varianty pro něj leží v `~/Downloads/zpevnik-unikatni-obalky/`; čtvrtá (zadní
      vnitřní) chybí, a bez ní bude barva pořád neměnitelná — aplikace to vyžaduje
      u všech čtyř stran naráz.
- [X] ~~00022: originály v `~/Downloads/zpevnik-00022-originaly/`~~ — složka neexistuje,
      úkol zanikl. Kdyby se originály někdy našly, průhledná varianta 00022 by za to stála.
- [X] aplikace maže staré obrázky stran (`smaz_osirele_obrazky`) — smaže se jen soubor,
      na který už neukazuje žádný `SongImage` ani sloupec obálky
- [X] 00016 dostal průhledné obálky, prázdné vnitřní odebrány
- [X] náhledy obálek v přehledech (`backend/nahledy.py`, CLI `flask nahledy-warm`).
      Naměřeno na serveru po nasazení: třicet obálek **24,1 MB → 2,89 MB, tedy 8,3x
      méně**. Pozor, komentář v `nahledy.py` uvádí 0,7 MB a 34x — to nejspíš není
      celek, ale jen obálky, které se stihnou načíst nad ohybem při `loading="lazy"`.
      Neověřeno, chce to změřit v prohlížeči, než se to číslo bude někde opakovat.
- [X] **náhledové verze stran do čtečky** (`backend/nahledy.py` profil `STRANA`, routa
      `/strana/<klic>/<cesta>`, `flask nahledy-warm`). Čtečka dostane WebP o šířce 1100 px
      a originál si dotáhne teprve při přiblížení — na akordy se zoomuje a tam je plné
      rozlišení funkce, ne plýtvání. Naměřeno na 1005 stranách: **479 MB → 99,8 MB, tedy
      4,8x** (477 → 99 kB na stranu). Zpěvník 00001 v prohlížeči: **15,89 → 2,27 MB, 7x**.
      Ověřeno `backend/scripts/measure_ostrost.py` v Chromiu: běžné čtení netahá originály,
      výměna při zoomu proběhne bez probliknutí (obrázek nikdy nemá nulovou šířku),
      svitek povýší jen strany kolem obrazovky (2 z 26) a přelistování během dotahování
      nedostane cizí stranu do rámečku.
- [X] **předgenerované náhledy stran nasadit na server** — 1093 náhledů, 118 MB.
      Nepočítaly se na serveru, ale vyrobily na Macu a nahrály rsyncem: 20 sekund místo
      desítek minut na jednom jádře. Aby to šlo, musel se klíč přestat počítat
      z nanosekund — ty rsync nepřenese, takže tentýž soubor měl na každém stroji jiný
      klíč. Ověřeno, že po nahrání se na serveru nic nedogenerovalo.
- [X] **mazání zpěvníku nechává za sebou písně** — opraveno. Mazání zpěvníku teď uklidí
      i písně, které po něm nezůstanou v žádném jiném, a těch 12 sirotků smazala migrace
      úložiště. Ověřeno: 0 písní bez zpěvníku, 0 řádků `song_images` bez zpěvníku.
- [X] **zjednodušit úložiště obrázků a jeho strukturu** — lokálně hotovo,
      `backend/scripts/migrace_uloziste.py`, popsáno v
      [docs/ukladani-obrazku.md](docs/ukladani-obrazku.md). Ze čtyř tvarů cest je jeden a
      nenese nic měnitelného: `verejne/songbooks/<id>/covers/front-out.png` pro obálky,
      `verejne/pages/000123.png` pro strany, `uzivatele/<user_id>/…` pro soukromé.
      1093 souborů, 12 sirotků smazáno, struktura stran ve všech 33 zpěvnících totožná,
      `kontrola_zpevniku.py` hlásí jen starý strom, který schválně zůstal ležet.
      Vypadlo tím i to, co existovalo jen kvůli měnitelným cestám: stěhování souborů při
      odebrání písně, při změně vlastníka a celé `rewrite_path`.
- [X] **nasadit nové úložiště na server** — hotovo 15. 9. 2026. Pořadí i úložiště,
      1093 souborů, 12 sirotků pryč, po migraci 1023 stran a 33 čteček vrací 200.
- [X] **smazat starý strom** — na serveru smazáno. Nedrželo se to „až si provoz sedne",
      protože se dalo ověřit rovnou: seřazené seznamy md5 obou stromů jsou identické
      (1093 souborů v každém), v DB nezbyla jediná cesta mimo nový strom a data jsou
      i v záloze na Macu. Seedy (`data/private/seeds`, `data/public/seeds`) padly spolu
      se seedovacími skripty: 170 ze 174 obrázků byly bajtově shodné duplikáty živých dat
      a JSONy byly zastaralé — 9 z 29 se rozcházelo s databází, vždy tak, že DB měla víc
      stran a opravenější barvy. Obnova z nich by práci mazala, ne vracela. Čtyři unikátní
      obálky jsou v zálohách a v `~/Downloads/zpevnik-unikatni-obalky/`.
      V `data/` tak zůstávají jen `images`, `nahledy` a `exports`.
- [X] **odstranit z kódu čtení staré struktury.** `SONGBOOK_IMAGES_DIR` ani
      `PRIVATE_USER_IMAGES_DIR` v kódu nejsou. `_abs_image_path` teď na cestu mimo nový
      tvar vrátí `None` místo aby ji potichu poskládal do něčeho, co nikam nevede, a
      `/songbooks/<stará cesta>` vrací 404. `kontrola_zpevniku.py` hledá osiřelé soubory
      v `data/images`.
- [X] **tabulka `images`** (`backend/scripts/migrace_tabulka_images.py`). Identitou obrázku
      byl text s cestou uložený na šesti místech; teď je to řádek a všude se na něj ukazuje
      cizím klíčem. 1093 řádků nahradilo 1144 odkazů, z toho 51 byly duplicitní řetězce.
      Čtecí kód se nemusel přepisovat — `association_proxy` drží `image_path`
      i `img_path_cover_*` dál jako text, takže se nesáhlo na 227 míst ani na šablony.
- [X] **smazat mrtvé skripty.** Z gitu ven a jen lokálně: čtyři jednorázové migrace,
      `rebuild_private_from_fs.py` (jména souborů dnes nenesou informaci, z disku DB
      složit nejde), `povysit_obalky.py` (hledá `coverXT.png`), `seed_db.py`
      a `generate_public_seed.py` (seedy nikdy neuměly zpěvník založený přes web
      a obrázky ve staré struktuře už nejsou — obnovu dělá denní záloha),
      `init_db.py` (stál na seed_db a mazal přitom DB i `data/private/users`),
      `create_songbook_db.sql` (schéma bez tabulky `images`) a `scripts/uklid-a-nahrat.sh`
      (pracoval se smazaným stromem). Opravené a dál živé: `_obalky.py`,
      `odebrat_prazdne_obalky.py`, `uklid_obrazku.py`, `kontrola_zpevniku.py`.
- [X] **`song_images.poradi`** (`backend/scripts/migrace_poradi_stran.py`). Muselo jít před
      migrací úložiště: pořadí stran vícestránkové písně bylo dané jen pořadím `id` a jedinou
      nezávislou kontrolou bylo číslo v názvu souboru, které nový standard odstraňuje.
      Naplněno z názvů, **u všech 32 písní bez jediného rozporu** proti pořadí podle `id`.
      `poradi` je pořadí v rámci písně, takže unese obojí: píseň přes víc stran (32) i dvě
      písně na jedné straně (18 stran). Ověřeno, že se pořadí stran ve všech 33 zpěvnících
      nezměnilo, že čtečka `poradi` opravdu čte (prohození dvou stran se projeví) a že
      `kontrola_zpevniku.py` projde před i po. Nasazení nemá pořadí: chybějící sloupec si
      aplikace doplní při startu sama.
- [X] **spustit `migrace_poradi_stran.py --zapsat` na serveru** — hotovo, 1035 řádků,
      bez jediného rozporu.
- [X] ~~`detach_song_from_songbook` se nikde nevolá~~ — funkce toho jména už neexistuje;
      šlo o `_handle_song_delete_for_book` a ta se volá. Zdvojení s DELETE endpointem bylo
      skutečné a zaniklo při migraci úložiště: obě větve se smrskly na „odpoj vazbu, a když
      píseň není nikde jinde, smaž ji".
- [X] u 00010 zbyly nepoužité `T` soubory — už tam nejsou, uklidil je `uklid_obrazku.py`.
      Ověřeno smířením DB proti disku: 1093 souborů a na každý něco z DB ukazuje, volně
      ležící soubor není ani jeden.
- [X] velký check čtečka vs. PDF — `backend/scripts/kontrola_zpevniku.py`, pouští se kdykoliv
- [X] **rozsah stran ve stahování odklikl obálku** — opraveno 13. 10. Bylo to schválně
      (aby „3-4“ nevyšlo na 6 stran), ale působilo to jako chyba. Teď volba zůstane,
      jmenuje se „obálka i strany“ a souhrn řekne „z toho 4 strany obálky“.
- [X] **ZIP balil průhledné obálky bez barvy** — opraveno 13. 10. Obálka s průhledností
      se v `render_songbook_zip` podloží barvou zpěvníku a uloží jako PNG (bezztrátově),
      chybějící strana obálky je barevná plocha jako v PDF. Vnitřní strany dál originály.
      Starší ZIPy v cache neplatí (klíč `zip-obalky-v2`). Hlídá `test_export.py`.
- [X] **po nepovedeném duplikování zůstávaly soubory obálek** (14. 10.). Příčina nebylo
      mazání: kopie zkopírovala obálky dřív, než se zkontroloval limit místa, a při
      odmítnutí se vrátila jen databáze. Totéž přijetí pozvánky. A výměna obálky v editoru
      přepisovala soubor na místě - při odmítnutí uložení byla stará obálka pryč a úklid
      ji rovnou smazal. Teď: obálka vždy pod novým jménem (`front-out-2.png`), stará se
      maže až po uložení; zapsané soubory se po každém nepovedeném uložení uklidí
      (`_uklid_zapsane`). Na serveru nic neleželo, lokálně smazáno 18 souborů (4,8 MB).
      Hlídá `test_editor.py`.
- [X] ~~(?) **po smazání zpěvníků zůstaly soubory obálek.** Lokálně 13. 10. hlásí
      `kontrola_zpevniku` 15 souborů obálek ve složkách zpěvníků účtu 2
      (`u2-1791879641` … `u2-1791882393`, založené 10:20-11:06 při zkoušení), které už
      v DB nejsou, plus 2 neuložené strany. Strany uklidí `_uklid_neulozenych_stran`,
      obálky nejspíš ne. Ověřit, jestli mazání kopie/duplikátu nenechává obálky na disku
      (`smaz_zpevnik` → `smaz_osirele_obrazky`), a podívat se, jestli to je i na serveru.
- [X] **exporty veřejných zpěvníků se z cache nevyhazují** — stažení veřejného zpěvníku
      má být vždycky hned a aktuální. Nahradí je jedině změna v samotném zpěvníku, kdy se
      změní klíč v názvu souboru. Strop se tak vztahuje jen na soukromé exporty.
      Ověřeno: při překročení stropu zůstaly všechny veřejné a odcházely jen soukromé.
- [X] **tisk rovnou z webu** (13. 10.). Položka „Tisk“ v nabídce dlaždice otevře okno
      stahování v režimu tisku (`Stahovani.tiskni`): vždy plné rozlišení, bez
      předvoleb, kvality, barev a prázdných stran - ty nastaví tiskový dialog. Zůstaly
      Části, Strany (čísla zpěvníku, ne PDF - před nimi je obálka) a Brožura, kterou
      tiskový dialog neumí. Hotové PDF (`?tisk=1` → `inline`) jde do skrytého rámu
      a zavolá se na něm tisk; v okně zůstane odkaz „otevřete PDF“ pro prohlížeče, kde
      to nejde (telefony, Safari). Hlídá `test_export_ui.py`.
- [X] tisk i ve čtečce — tlačítko pod stažením, stejná pravidla (host a neověřený
      účet ho mají zašedlé)
- [ ] ověřit tisk ze skrytého rámu v Safari a na telefonu
- [X] `data/exports`: předgenerovaná je jen varianta `small`, na `high` se čeká —
      Aleš 13. 10.: takhle je to správně, nepředgenerovávat.
      Předgenerovat i `high` by čekání odstranilo úplně, ne jen zkrátilo: 31 veřejných
      zpěvníků × ~8 MB je zhruba 260 MB, takže by se muselo zvednout `EXPORTS_TOTAL_LIMIT_BYTES`
      z 500 MB (volného místa je 38 GB, takže to jde).
- [X] **`export-warm` si nebral zámek.** Webová cesta pak u téhož zpěvníku nenašla ani
      hotový soubor, ani zámek, a spustila druhé skládání — obě zapisovala do stejného
      `.part` souboru. Výsledkem bylo rozbité PDF, které se přejmenovalo na hotové,
      a u veřejného zpěvníku by tam zůstalo ležet, protože ty se z cache nevyhazují.
      Vidět to bylo na serveru přímo: rozepsaný `.part` a k němu žádný `.lock`.
      Příkaz teď bere týž `O_EXCL` zámek jako web, zapisuje do něj postup (takže čekající
      prohlížeč vidí čísla stran i u zpěvníku, který staví příkaz) a při chybě po sobě
      uklidí. Hlídá `test_export.py`, sekce „export-warm se nepotká se stahováním z webu".
- [X] **`export-warm --songbook ID`** na přestavění jednoho zpěvníku.
- [X] **`kontrola_exportu.py --overit-obsah`** otevře hotové soubory a ověří je (hlavička,
      `%%EOF`, počet stran z posledního `/Count`, u ZIPu `testzip`). Rozbitý export
      veřejného zpěvníku se z cache sám nevyhodí, takže ho musí najít někdo jiný.
- [X] **přidání písně nepředgenerovalo.** `schedule_export_warm` se volalo jen při uložení
      struktury a při smazání písně. Přidání písně ze seznamu (`add-song`) i založení
      vlastní písně (`custom-song`) přitom taky přidávají strany, takže klíč se změnil
      a předpřipravené PDF přestalo platit — další stažení čekalo na skládání. Stará
      verze se nikdy neservírovala, o to nešlo: cache je klíčovaná obsahem, takže
      neaktuální soubor je nedosažitelný, jen se muselo znovu čekat. Hlídá
      `test_export.py`, sekce „předgenerování po přidání písně".
- [X] **souběžná skládání omezená na jedno** (`MAX_CONCURRENT_EXPORTS`, přepsatelné
      z prostředí). Nebrzdí to procesor, ale paměť: jedno skládání má vrchol 170-250 MB
      a server má 979 MB bez swapu, takže při jednom běžícím zbývá ~310 MB. Jádra jsou
      dvě, takže po upgradu paměti dává souběh smysl — proto je to proměnná prostředí
      a ne konstanta v kódu. Pozor: po dobu, kdy `export-warm` něco opravdu staví,
      dostane stažení jiného zpěvníku z webu 429 „server je zaneprázdněn".
- [X] **strop cache počítal i to, co neumí vyhodit.** Do 500 MB se sčítaly všechny
      exporty, ale úklid smí mazat jen soukromé — veřejné jsou z vyhazování vyňaté
      schválně. Rozpočet se tak měřil věcmi, které z něj nejde ubrat: předgenerovaných
      30 veřejných zpěvníků zabírá 201 MB, takže na všechna soukromá stažení zbývalo
      z pětistovky 299 MB, a ten zbytek by se dál zmenšoval s každým veřejným zpěvníkem,
      který přibude. Do stropu se teď počítají jen soukromé exporty a je zvednutý na
      1 GB (`EXPORTS_CACHE_LIMIT_MB`, přepsatelné z prostředí). Stav při opravě: 201 MB
      veřejných, 174 MB soukromých, 375 MB celkem — tedy pod starým stropem, nic se
      zrovna nemazalo.
      Hlídá `test_export.py`, sekce „strop cache počítá jen soukromé exporty".
- [X] **chráněná je jen předgenerovaná varianta, ne všechno veřejné.** Úklid poznával
      chráněný soubor podle prefixu s id zpěvníku, takže veřejnému zpěvníku byly vyňaté
      i `high` a ZIP — a ty se nepředgenerovávají, takže se do cache dostanou až něčím
      stažením a pak už tam zůstaly navždycky. Změřený strop toho hromadění: kdyby si
      někdo postupně stáhl všechny tři varianty u všech 30 veřejných zpěvníků, leželo by
      v cache **977 MB**, které by nikdy nic neuvolnilo (175 MB small + 332 MB high
      + 470 MB ZIP). Chráněný je teď jen `PREDGENEROVANA_VARIANTA` veřejného zpěvníku,
      tedy `small` — jediná, u které platí slib „stažení veřejného zpěvníku je hned".
      U ZIPu to bylo nejabsurdnější: skládá se pod sekundu, ale zabral by nejvíc.
      Nevyhoditelná část je tím omezená na ~175 MB a roste jen s počtem veřejných
      zpěvníků, zhruba o 6 MB na zpěvník.
- [X] **úklid cache řadí podle posledního stažení.** `mtime` hotového exportu byl čas
      postavení, takže soubor stahovaný každý týden pět let vypadal jako nejstarší
      v adresáři. Stačilo na něj sáhnout `os.utime` při každém vydání a je z toho
      poctivé LRU. Odpadla tím potřeba dělit soubory na předvolby a vlastní a mazat
      jedny přednostně — to by vedlo k tomu, že cache plná předvoleb smaže každý
      vlastní export hned po prvním použití.
- [ ] **paralelizace uvnitř jednoho skládání** — zatím ne, ale je změřeno, kdyby se to
      hodilo po upgradu serveru. Na zpěvníku 00006: u varianty `small` je 89 % času
      načtení a zmenšení stran, což jsou na sobě nezávislé kusy práce, a jen 11 % je
      zápis do PDF, který sekvenční zůstat musí. Na dvou jádrech by to dalo až ~1,8×.
      Důvod, proč to nechat být: ta dvě jádra zároveň obsluhují web, takže skládání,
      které si vezme obě, udělá stránku na tu dobu trhanou pro všechny.
- [X] **předgenerovaná PDF byla na serveru nedosažitelná.** 29 z 31 veřejných zpěvníků
      mělo v `data/exports` hotové `small` PDF, na které se klíč netrefil, takže nabídka
      správně hlásila „není hned" a stahování je skládalo znovu. Nešlo o chybu v klíči:
      ty soubory jsou z 25. 8. 2026, tedy z doby **před migrací úložiště**, a ta změnila
      cesty k obrázkům, ze kterých se klíč počítá. `_drop_stale_exports` je neuklidil,
      protože běží až při uložení zpěvníku a veřejné se od té doby needitovaly.
      Zkontroluje to `backend/scripts/kontrola_exportu.py` (spočítá klíč stejně jako
      aplikace a porovná ho s diskem); doplní `flask export-warm --public-only`.
- [X] **klíč exportu z celých sekund, ne z nanosekund** — tatáž lekce jako u náhledů.
      Nanosekundy nepřežijí rsync ani obnovu ze zálohy, takže by tentýž obrázek dal na
      Macu a na serveru jiný klíč a předpřipravené PDF by se nedalo nahrát. Zatím to
      neuhodilo jen proto, že se exporty na Mac nekopírují.
- [X] **strany se na A4 doplňují, ne roztahují.** Export odvozoval DPI zvlášť pro šířku
      a zvlášť pro výšku, takže každá strana vyšla přesně na A4 — a co nemělo poměr A4,
      se na ni natáhlo. Změřeno na všech 1164 stranách: 1163 je do 0,3 % (skeny
      1748×2480), ale obálka „Fildova a Aldova zpěvníku" je čtverec 1536×1536 a
      roztahovala se o **41,4 %**. Doplňuje se teď okraji v barvě strany — u obálky
      barvou zpěvníku, u vnitřní strany bílou. Pod 8 px se nedoplňuje, ať se kvůli třem
      pixelům nesahá na jedenáct set stran. Ověřeno: MediaBox 595,3×841,9 bodů
      (210,0×297,0 mm) a obrázek uvnitř má týž poměr jako stránka, tedy nulové roztažení.
- [X] **okno se skládáním respektuje motiv** a zavře se i klikem vedle panelu. Barvy
      stojí na nových `--panel-*` v `_theme.html` (jednou pro světlé motivy, přebíjí je
      jen `theme-dark`) — panel byl natvrdo bílý s tmavým textem.
- [X] **okno se skládáním sjednocené do všech tří míst** (čtečka, Moje zpěvníky, správa
      veřejných zpěvníků). Logika i vzhled jsou v `frontend/static/js/stahovani.js`
      a `frontend/static/css/stahovani.css`, šablony jen volají `Stahovani.spust`
      a `Stahovani.oznacHotove`. V seznamech tím zmizel holý text s uběhlými sekundami;
      ukazuje se stejný postup jako ve čtečce („Strana 9 z 28, zbývá asi 5 s").
      Okno po stažení nezmizí samo, ale zůstane na stavu **Dokončeno** se zvýrazněným
      Zavřít. Tři opravy, které k tomu patřily:
      `.download-menu span` a `.download-chooser span` přebíjely atribut `hidden`, takže
      značka „✓ hned" svítila u všech variant — zúženo na `button > span` a doplněn
      `[hidden]` guard; okno leželo uvnitř `.mode-buttons` a dědilo odtud kulaté 60px
      tlačítko i `pointer-events: none`, kterým se ten sloupec schovává, takže Zavřít
      nešlo kliknout — visí teď na `<body>`.
      Hlídá to `backend/scripts/test_export_ui.py`: měří rámečky, ne screenshoty.
- [X] **stahování stojí na „receptu", ne na třech variantách.** Hotové všechny čtyři
      fáze. Jedno okno, které se otevře hned po kliknutí na
      stažení (na všech třech místech), nabídne pojmenované předvolby a pod nimi
      sbalené vlastní nastavení, a skončí tlačítkem **Stáhnout** (když to leží v cache)
      nebo **Připravit** (když ne) s dnešním ukazatelem postupu.
      Rozhodnuté:
      - Předvolby jsou jen pojmenované recepty. Ta předgenerovaná (dnešní `small`)
        zůstane jedna a jediná chráněná před úklidem cache.
      - Volby musí být **diskrétní** (3-4 pojmenované stupně, ne posuvník s libovolným
        číslem), ať se prostor receptů nerozpadne a opakované stažení trefí cache.
        Validovat se musí **na serveru**, ne jen v prohlížeči.
      - Základní stav okna je jedno mrknutí a jedno kliknutí. Vlastní volby sbalené.
      - Pojmenování podle toho, co uživatel čeká; kde to není jisté, ⓘ nápověda.
      - Obsah (generovaný rejstřík) jen ve vlastním nastavení, ne v předvolbách.
      - Rozsah stran se zadává jako `12, 24-31, 50` a **čísly stran daného zpěvníku**
        (tedy tím, co je vidět ve čtečce a v obsahu), ne pořadím v souboru. Pod polem
        živý souhrn vybraných písní; u písně, ze které je vybraná jen část stran,
        poznámka „nekompletní". Prázdné strany se tudy dostat můžou.
      - Černobíle: neslibovat menší soubor (vnitřní strany jsou často 8bit šedé už teď),
        ale nabídnout to kvůli tisku. Průhledné obálky se v něm musí skládat na bílou,
        ne na barvu zpěvníku, jinak z červené obálky bude celoplošná tmavá šedá.
        U neprůhledných obálek se nedá dělat nic.
      - Brožura (dvě strany na list A4 s přeskládáním pořadí) ano.
      - **A4/A5 zahozeno**: fyzická velikost se v našem PDF nastavuje dopočítaným DPI,
        takže „A5" by znamenalo tytéž pixely a stejně velký soubor, jen menší tiskovou
        stranu. Co z toho lidi opravdu chtějí, dělá brožura.
      - Pozor při návrhu receptu: export **schválně** nechává prázdné strany a doplňuje
        chybějící části obálky, protože obálka je složený list. „Bez prázdných stran"
        a „jen obsah" jsou volby pro čtení na displeji a tisk rozbíjejí — proto patří
        k předvolbě pojmenované podle záměru, ne jako zaškrtávátko vedle „na tisk".
      Postup: (1) backend z „varianty" na „recept" bez změny UI, (2) nové okno
      s kompresí, obálkou/obsahem a prázdnými stranami, (3) rozsah stran a brožura.
      - [X] **fáze 1 hotová.** `normalizuj_recept` / `token_receptu` / `recept_z_parametru`
        v `app.py`; předvolby `small`, `high`, `orig` jsou jen pojmenované recepty.
        Backend už umí `obsah` (vše / jen obsah / jen obálka), `prazdne` a `cernobile`,
        adresa je `…/export.pdf?obsah=jen-obsah&prazdne=0`. UI zatím beze změny.
        Předvolby si nechaly svá jména jako tokeny v názvech souborů, takže se **klíče
        cache nezměnily** — ověřeno A/B proti předchozímu commitu ve worktree, všech
        99 klíčů (33 zpěvníků × 3 předvolby) identických, nic se nepřestavovalo.
        Neznámý parametr v adrese vrací 400, ne tiše výchozí nastavení.
      - [X] **fáze 2 hotová.** Klik na stažení (ve čtečce i u dlaždice) otevře rovnou
        jedno okno: tři předvolby se značkou „✓ hned", pod nimi zašedlé vlastní
        nastavení (kvalita, formát, co stáhnout, prázdné strany, černobíle) a tlačítko
        **Stáhnout** / **Připravit** podle toho, jestli to leží v cache. Po spuštění se
        okno překlopí do průběhu, po dostavění na „Dokončeno".
        U vlastního nastavení se rovnou píše, na kolik stran to vyjde — `export-hotove`
        umí odpovědět i na jeden konkrétní recept, takže se to zjistí bez skládání.
        Nápovědy „i“ u kvality, obsahu, prázdných stran a černobílé.
        Zanikly tím dvě různé nabídky formátů (`.download-menu` ve čtečce
        a `.download-chooser` v Mých zpěvnících) — šablony se zkrátily o ~240 řádků.
      - [X] **fáze 3 hotová na backendu.** `strany` a `brozura` v receptu, UI je zatím
        neukazuje (domluveno, že se doladí potom).
        Rozsah se zadává jako `12, 24-31, 50` a čísly stran zpěvníku. Zápis se srovnává
        do kanonického tvaru (`50,12,24-31` → `12,24-31,50`), jinak by totéž přání dalo
        dva soubory v cache. Rozsah vybírá z obsahu, obálku dál řídí volba `obsah` —
        držet to odděleně je předvídatelnější než hádat, co „strany 22-23“ znamená.
        `export-hotove` u rozsahu vrací i seznam písní s příznakem `nekompletni`, takže
        souhrn pod polem nebude potřebovat další endpoint.
        Brožura skládá dvě strany na list A4 na šířku v pořadí na sešití. Ověřeno, že po
        složení jdou strany 1..N pro 4, 8, 12 i 26 stran, a že MediaBox je přesně
        297×210 mm. **Nejde odbavit stranu po straně** (první list nese poslední stranu),
        a držet celý zpěvník v paměti nešlo — 123 stran v plné kvalitě je přes 1,5 GB,
        víc, než kolik má server celkem. Strany se proto odkládají na disk a čtou po
        dvou; naměřený vrchol paměti 214 MB, tedy stejně jako u běžného exportu.
        Mezikrok se ukládá v q95, aby strana neprošla dvakrát agresivním JPEGem.
      - [X] **fáze 4 hotová.** Okno ukazuje všechny volby: formát, kvalita, zahrnout,
        strany, prázdné strany, barvy, tisk. Pořadí a tvar podle připomínek:
        formát první (jeho volba schovává řádky pod ním), „Zahrnout" jako seznam místo
        tří přepínačů (lámaly se dvě plus jedna), barvy jako přepínač originál/černobíle,
        prázdné strany jako „vynechat" místo „nechat", tlačítko výchozí **Připravit**
        (výchozí „Stáhnout" probliklo při každé změně něco, co ještě nikdo nevěděl).
        Vyplnění rozsahu přepne „Zahrnout" na „jen obsah" — jinak vyjde na víc stran,
        než kdo zadal. Přepíná se jen z výchozího stavu, výslovnou volbu nepřebije.
        Souhrn pod volbami píše počet stran, u brožury i listů papíru a u rozsahu seznam
        písní; chybný rozsah se ukáže červeně a tlačítko se vypne.
- [X] **strop na počet skládání za den na účet** (`MAX_EXPORT_BUILDS_PER_DAY`, výchozí
      20, přepsatelné z prostředí, nula limit vypne). Chrání jediný stavěcí slot: kdo by
      si pořád dokola říkal o jiný recept, obsadil by ho všem ostatním.
      Počítají se **jen skutečná skládání**, ne stažení z cache — to je pár milisekund
      a omezovat ho nemá co. Nepočítá se ani požadavek, který se jen přidal k běžícímu
      skládání, ani ten, co dostal „server je zaneprázdněn"; proto `_start_export_build`
      rozlišuje `started` od `building`. Adminovi se to nepočítá, přestavování veřejných
      zpěvníků je součást jeho práce.
      Počítadlo je v tabulce `export_pokusy`, jeden řádek na účet a den, zvyšuje se
      atomickým `ON CONFLICT DO UPDATE` (workerů je víc a nesdílejí paměť) a řádky
      starší týdne se při zápisu mažou. Odmítnutí vrací 429 s vlastní hláškou, aby
      se nepletlo se zaneprázdněným serverem.
      Pozor, `db.create_all()` se pod gunicornem nikde nevolalo, takže nová tabulka
      by na serveru sama nevznikla — doplněno do `_dopln_chybejici_sloupce`.
- [X] **sjednotit nápovědy v UI.** Implementací bylo nakonec šest: `.tooltip`
      s `data-tooltip`, `.tooltip-text` ve čtečce, plovoucí `#toc-fly-tooltip`
      v obsahu, `.shared-tooltip` u ikony sdílení, `.napoveda-znak` v okně stahování
      a na patnácti místech nativní `title`. Teď je jedna:
      `frontend/static/js/napoveda.js` + `css/napoveda.css`, načtená v `dashboard_base`,
      takže je všude.
      Dva druhy, obojí kreslí táž bublina: `data-napoveda="text"` na ikoně nebo
      tlačítku a `<button class="napoveda-znak" data-napoveda="…">` u slovních voleb.
      Delší HTML (seznam, s kým je zpěvník sdílený) se píše do `.napoveda-obsah`
      uvnitř kotvy označené `.napoveda-kotva`.
      Jedna plovoucí bublina na `<body>` místo `::after` u každého prvku: ta se ořízla
      o první nadřazený `overflow: hidden` (v tabulce hledání to dělalo 66 px
      neviditelného sloupce, o který šlo táhnout celou stránkou, u ikony sdílení 54 px
      za okrajem telefonu) a na dotykové obrazovce se neukázala vůbec. Teď umí najetí,
      dotyk i klávesnici a sama uhne okraji obrazovky.
      Hlídá to `backend/scripts/test_napovedy.py`, 40 kontrol v prohlížeči.
- [X] **formát nahraných obrázků se kontroluje** (14. 10.) — `zkontroluj_format` v
      `_save_image_with_limit` pozná formát z obsahu; projde JPG, PNG, WEBP a GIF, ostatní
      (SVG, PDF přejmenované na .png…) se odmítne hned s hláškou. Hlídá `test_editor.py`.
      Původní zápis:
- [X] ~~**kontrolovat formát nahraných obrázků**~~ (Aleš 14. 10.). Dnes se přijme třeba SVG
      a pak ho aplikace neumí zobrazit (nejspíš při převodu na náhled). Rozpoznat formát
      z obsahu souboru a nepodporované odmítnout hned s jasnou hláškou.
- [X] **vodoznak a placená úroveň připravené, vypnuté** (14. 10.). Aleš: role user
      a premium; čtečka ukazuje vždy čisté stránky (screenshotování nevadí), vodoznak jen
      ve staženém souboru. Recept má volbu `vodoznak` („Vyrobeno na digizpevnik.cz“ vpravo
      dole, `_vodoznak`), role `premium` a `ma_premium`. S `PAYWALL=1` (proměnná prostředí)
      by běžný uživatel dostal jen malé PDF s vodoznakem, skládané až při stažení, a ZIP
      ne. Zatím vypnuté - placení není vyřešené. Až se zapne: upravit okno stahování
      (ukázat jen dostupnou volbu a proč) a vymyslet, jak se premium získá.
      Hlídá `test_pratele.py`. Původní zápis:
- [X] ~~(debata o rolích) **propagační řádek nebo vodoznak ve stažených souborech**~~
      (Aleš 14. 10.). Odkaz na web v rohu každé stažené strany; běžný uživatel vždy,
      admin nikdy, případně prémiový účet bez něj. Není priorita.
- [ ] **přečíslování stran při exportu** (9. 11.). Nový zpěvník složený z písní, které mají
      čísla stran zapečená ve skenu, má čísla nesouvislá. Volba exportu „přečíslovat
      strany“: vlastní číslování a k tomu zakrytí starých čísel - číslo s barevným (bílým)
      podkladem, nebo „záplata“ (barevný/bílý obdélník) na zvoleném místě, výchozím pro
      všechny strany nebo zvlášť pro stranu. Navazuje na číslo strany jako vrstvu z editoru
      stran (bod 11) - server ho do PDF dokresluje stejně.

## Mobil a vzhled

### Editor zpěvníku na telefonu

> Změřeno 30. 9. 2026 na 390 px, ve světlém i nočním motivu. Editor je okno
> **`#new-book-modal`** (tentýž jako „Nový zpěvník", dostavěný funkcí
> `ensureEditSection`). Starší `#edit-book-modal` je smazaný, viz „Mrtvý kód".

- [X] **okno editoru se na telefonu rozbíjelo do stran** — opraveno, tři různé
      příčiny. Naměřeno na 320, 390 i 1280 px: žádná z nich už oknem ani stránkou
      nehýbe.
      1. **Tabulka písní** byla širší než rámeček (na 390 px 435 vs. 346) a protože
         `.songs-list` měla `overflow: visible`, přebíralo rolování až `.modal` —
         posouvalo se tedy celé okno a poslední sloupec „Odebrat" ležel za okrajem
         obrazovky. Teď roluje tabulka uvnitř svého rámečku a na křížky se dá
         dorolovat. `overflow: visible` tam bývalo kvůli tooltipům vykukujícím
         z řádků; ty dnes kreslí plovoucí bublina na `<body>`, takže ten důvod padl.
         K tomu užší odsazení buněk na telefonu, což ubralo ~34 px z přesahu.
      2. **Tři tlačítka na přidávání stran** vedle nadpisu „Písničky" mají dohromady
         314 px a přečuhovala o 30 px. Zalomí se (`flex-wrap`; musí být v CSS, protože
         `display:flex` sedí v atributu `style` a staví se v `ensureEditSection`).
      3. **Volič barvy obálky** měl pevné sloupce 34 + 180 + 60 px a `min-width: 260`,
         dohromady 360 px — na 320px displeji o 67 px moc. Prostřední sloupec teď
         pruží a sloupec mřížky je `minmax(0, 1fr)`, protože samotné `1fr` se pod
         šířku obsahu nestlačí.
      Pozn.: body 1 a 2 jsou provizorium do doby, než se přidávání stran předělá na
      jedno univerzální „Přidat" — pak tabulka i ta tři tlačítka stejně zmizí.
- [X] **kontrast v motivu Půlnoc** — opraveno, viz „Barvy motivů" níž.
- [X] projít zakládání nového zpěvníku a přidávání písničky stejným způsobem
      (27. 10.): na 320/390 px nic nepřetéká; na dotyku zvětšené křížky (28 → 36-40),
      „+“ mezi stranami, textová tlačítka, číselná pole a jezdce barvy.

### Ostatní mobilní

- [X] **editor na telefonu: autor pod názvem písně vypadá jako další píseň** (Aleš 27. 10.).
      Hotovo: píseň je skupinka s proužkem vlevo, název tučně, autor odsazený kurzívou.
      Na počítači stojí vedle sebe a je to jasné; na úzké obrazovce je potřeba vidět, že
      autor patří k písni nad ním.
- [X] **přesun šipkami ↑↓ v editoru bez animace** (Aleš 27. 10.) - mělo by být vidět, kam
      se písně posunuly / prohodily, jako při tažení. Hotovo: `sAnimaci()` v editor.js.
- [X] **nabídka ▾ u dlaždice se otevírá vždy dolů**, i když se pod dlaždici nevejde
      (Aleš 27. 10.). Hotovo: nahoru, když je nad šipkou místo, jinak se stránka doroluje.
- [X] **posuvníky barvy obálky na telefonu** (Aleš 27. 10.): barevné řádky mají tenký
      černý okraj, který nekopíruje zakulacené konce, a kolečko není ve správné výšce.
      Hotovo: `appearance: none` (nativní vzhled se míchal s vlastní stopou); střed
      kolečka na středu stopy ověřen pixely v Chromiu i Firefoxu.

- [X] **nápovědy na dotykové obrazovce překrývají to, k čemu patří** (20. 10.). Ťuknutí
      posílalo i napodobené mouseover a focusin, nápověda se otevřela a visela. Na
      dotyku teď u běžných tlačítek žádná; `napoveda-duvod` (proč něco nejde) se ukáže
      na zvednutí prstu a za 3 s zmizí, `napoveda-tuk` (ikona sdílení, „!“ u místa,
      spodní okraj dlaždice s pruhem místa) ťuknutí přepíná. Na dotyku otevírá nabídku
      ▾ celý řádek s názvem dlaždice. Hover v CSS jen pod `@media (hover: hover)`.
      Hlídá `test_napovedy.py`, sekce „dotyk“.
- [X] **přesouvání prstem** (20. 10.): strany v editoru i dlaždice za držadlo ≡, na
      Pointer Events místo HTML5 tažení; u okraje se seznam/stránka sama roluje
      a zrychluje. Šipky ↑↓ v editoru na dotyku schované. Oprava: blok puštěný na své
      místo zůstával zesvětlený. Hlídá `test_editor_ui.py`.
- [X] **hledání na telefonu jako kartičky** místo tabulky (27. 10.; Aleš 20. 10.: zkusit,
      kdyžtak vrátit). Pod 640 px se řádek tabulky přeskládá do mřížky: název, autor,
      „zpěvník · str. N“, vpravo tlačítka 40 px; řazení výběrem „Řadit podle“. Pořád
      táž tabulka, takže filtr, řazení a tlačítka beze změny. Vrátit = smazat blok
      `@media (max-width: 640px)` a `.razeni` v search.html. Hlídá `test_mobil.py`.
- [X] **projít UI na mobilech celkově** (27. 10.): lišta, dlaždice, nápovědy, hledání,
      editor, okna Účet/Přátelé, ořez, Vítejte, čtečka (pod sebou i dvojstrana) a tablet
      768-1024 px. Čtečka: obsah na 320 × 640 přečuhoval 12 px (padding mimo max-height),
      křížek obsahu a šipka ↑ v liště (28 × 25) zvětšené, burger o kus dál. Tablet: nic
      nepřetéká, tlačítka Přidat/Odebrat v tabulce hledání 40 px. Hlídá `test_mobil.py`.
      Tisk ze Safari a z telefonu: brán jako hotový, ale NEOVĚŘENÝ (Aleš 27. 10. nemá
      vhodné zařízení; Playwright ho neověří). Při první příležitosti zkusit.
- [X] **okna Účet a Přátelé, ořez fotky, Vítejte na telefonu** (27. 10.): nic nepřetéká,
      dlouhá okna jde dorolovat. Na dotyku větší křížek (24 → 40), „Změnit e-mail/heslo“,
      „Odstranit účet“ a odkazy na společné zpěvníky (16 px na výšku). Ořez: přiblížení
      roztažením dvou prstů, text radí prsty místo kolečka myši, vlastní posuvník.
      Hlídá `test_pratele.py`, sekce „telefon“.
- [X] **na úzké obrazovce se nedá odhlásit a nejde změnit motiv** — opraveno. Oba
      vysouvací panely se kotvily ke svému tlačítku, a v burger menu sedí tlačítka
      u protilehlých krajů: panel účtu odjel 207 px vlevo (i s „Odhlásit se", na které
      pak nešlo kliknout) a panel motivů 112 px vpravo. Naměřeno na 390 px.
      Kotvou je v úzkém menu lišta, ne tlačítko — `position: static` na obalu ji nechá
      převzít `.navbar`, která je `fixed`, a panel se roztáhne na její šířku pod celé
      menu. Na široké obrazovce se nemění nic.
      Vyšlo přitom najevo, že oba panely mohly být otevřené naráz; na široké obrazovce
      sedí vedle sebe, takže si toho nikdo nevšiml, na úzké se překryly. Otevření
      jednoho teď zavírá druhý.
- [X] **menu pod hamburgerem srovnané.** Zůstalo rozvržení, jaké mělo od začátku —
      paleta vlevo, účet vpravo, na jednom řádku — ale spouštěčem účtu je jeho
      e-mail, ne holá šipka; podle šipky se nedalo poznat, že se pod ní odhlašuje.
      Pořadí je v CSS zapsané výslovně, protože rozhoduje o tom, kterým směrem smí
      panel vyjet: každý se otevírá od kraje, u kterého jeho tlačítko sedí. Dřív oba
      mířily doprava. Bublina motivů má přirozených 162 px, ne šířku stránky.
- [X] **menu překrývá obsah, místo aby s ním strkalo.** Rozbalené menu bylo součástí
      lišty, takže se jeho výška přenesla do mezerníku pod ní: otevření sjelo celou
      stránkou o 187 px dolů a schování lišty pak skočilo o 243 px zpátky. Naměřeno
      na 390 px. `syncNavbarHeightToReality` teď výšku při otevřeném menu nepřebírá.
- [X] **ikony úprav zpěvníku přečuhují z dlaždice** — opraveno. Dlaždice jsou
      na telefonu v mřížce od 130 px, čtyři ikony po 36 px s mezerami potřebují 174 px.
      Naměřeno na 320 px: 33 px přes okraj. `flex-wrap` je zalomí na druhý řádek
      a na telefonu jsou mezery užší, takže od 390 px zůstanou na jednom.
      Všechno i hlavičky hlídá `backend/scripts/test_mobil.py`, 32 kontrol na šířkách
      320-412 px a pro jistotu i na 1280.

## Barvy motivů

- [X] **motiv Půlnoc měl nečitelná místa** — opraveno. Jedenáct motivů drží týž
      kontrakt: `--muted-bg` je plocha uvnitř oken (světlý odstín) a `--brand-dark`
      = `--muted-text` je text na ní, kontrast 7–16 : 1. Půlnoc měla obě barvy tmavé
      (`#0b1220` a `#0d366b`), tedy **1,57 : 1** — zavírací křížek v obsahu vypadal
      jako černé kolečko, „Uložit" a názvy nahraných obálek nešlo přečíst.
      Okna jsou ve všech motivech bílá, takže `--muted-bg` je i v Půlnoci světlý
      odstín; tmavý zůstává podklad stránky, lišta a `--panel-*` plochy (okno
      stahování, bubliny nápověd), které mají vlastní dvojici proměnných.
      Při té příležitosti tři místa, která byla špatně nezávisle na motivu:
      „a X dalších" v okně stahování bralo `--brand-dark` na `--panel-*` ploše,
      název zpěvníku na bílé kartě bral `--brand-strong` (akcent) místo
      `--brand-dark` (text) a `.book-type` v hledání měl natvrdo `#607d8b`.
      Hlídá `backend/scripts/test_kontrast.py` — projde každý viditelný text proti
      jeho skutečnému pozadí ve všech dvanácti motivech na pěti obrazovkách.
- [X] **bílý text v liště je pod normou v devíti motivech.** Aleš 13. 10.: teď neřešit,
      bere se jako hotové. `--brand-contrast` na
      `--brand`: Cyan 2,43 : 1, Teal 2,49, Emerald 2,54, Blue 2,57, Purple/Indigo/
      Rose/Pink podobně, Amber 3,30. Norma je 4,5 : 1. Spraví se to ztmavením
      `--brand` v každém motivu, ale je to zásah do vzhledu — a u Blue je `#00B0D5`
      značková barva Handicapu. Zatím vedené jako známá výjimka v `test_kontrast.py`.
- [ ] **bílé nadpisy a ☰ na světlém pozadí stránky** (zpětná vazba #66, #152, #153,
      14. 12.). V motivech Jantar, Mentol, Azur, Laguna a Void mají bílé nadpisy na
      pozadí stránky kontrast pod 3 : 1, ikona ☰ a záložka Zpětná vazba podobně.
      Aleš 14. 12.: teď neřešit, nejspíš to vyřeší redesign (Velké projekty na později).
      Možnosti, až na to dojde: jemný stín pod bílý text (vzhled zůstane), nebo tmavý
      text ve světlých motivech.

## Mrtvý kód

- [X] **starý editor zpěvníku smazán** (`my_songbooks.html` 2801 → 2218 řádků).
      Byl to druhý editor nad oknem `#edit-book-modal`: 346 řádků JS za
      `{% endblock %}`, které Jinja zahodí, k tomu jeho markup, CSS, „záložní“ skript,
      který by ho otevřel, kdyby hlavní skript spadl, a dvě funkce volané jen z něj
      (`hasClassicEditChanges`, `captureEditInitialStateFromClassic`). Sdílené styly
      (`.songs-list`, `.btn`, mobilní pravidla) zůstaly, živý editor je používá.
      Mrtvý markup měl i `<tbody id="eb-songs">`, tedy totéž `id` jako živý editor.
      Fungovalo to jen díky tomu, že živé okno leží ve stránce dřív.
      Jediný nápad, který živý editor nemá: **ruční číslování** (vypnout
      „Automatické číslování“ a zadat první stranu každé písni). Nikdo ho nepotřebuje,
      lokální DB nemá v číslování jedinou mezeru, ale kdyby se objevil sken s chybějící
      stranou, tady je ta myšlenka. Serverová větev (`auto_numbering=0`) zanikla
      s migrací na strany; nový model mezery v číslování nezná (číslo strany je
      `prvni_cislo_strany + poradi`), takže kdyby to bylo potřeba, chce to sloupec.
- [X] **endpoint `custom-song` smazán.** Od listopadu 2025 ho nic nevolá, editor ukládá
      nové písně přes `structure`. Byla to jednodušší podmnožina téhož (jedna píseň,
      bez sdílené strany).
- [X] **`_book_storage_base` a model `SongPart` smazány**, nic je nepoužívalo.
      Prázdné tabulky `song_parts` a `songbook_intro_outro_images` smazala migrace na strany.
- [X] **čtečka počítala obsah zpěvníku a zahazovala ho.** `songbook_detail` skládal
      `toc_entries` (dotaz na každou píseň zvlášť) a předával je šabloně, která je
      nepoužívá — obsah si čtečka bere z `/api/songbook/<id>/toc`. Smazáno s migrací.
- [X] **`dump_page_order.py`** sloužil k ověření dřívější migrace pořadí stran a stál
      na starých tabulkách. Smazán.

## Uživatelé

- [ ] **využít role pro zpřístupnění funkcí.** Role už v aplikaci jsou (`admin`, `user`,
      `guest`, viz `is_admin` v [app.py:193](backend/app.py#L193)), ale rozhodují jen o pár
      místech. Aleš 14. 10.: zatím nechat, jen admin má extra práva. Později možná
      placená úroveň (pay wall) pro některé funkce - pak se role budou hodit.
- [X] vybraný motiv se pamatuje u účtu, ne jen v prohlížeči
- [X] **profil: přezdívka a kulatá fotka** (14. 10.). Obojí nepovinné; ostatním se
      ukazuje přezdívka (lišta, sdílení, pozvánky), bez ní e-mail; bez fotky kolečko
      s iniciálami v barvě podle id. Fotka: čtverec 256 px WebP v `data/profily` (mimo
      limit místa). Po registraci stránka Vítejte s Přeskočit. Hlídá `test_pratele.py`.
- [ ] další uživatelská nastavení, až budou (motiv a profil hotové). Výchozí rychlost
      sjíždění Aleš nechce - záleží na písni, ne na uživateli.

- [X] **přátelé** (14. 10.) — vzájemně potvrzené jako na Facebooku (tabulka
      `pratelstvi`). Žádost podle e-mailu, potvrzení v Mých zpěvnících nebo na stránce
      Přátelé; když druhý už žádá nás, přijme se rovnou. V okně sdílení řada přátel,
      klik doplní e-mail. Stránka Přátelé: společné zpěvníky, čekající pozvánky, volné
      místo (vidět vždy - odhadnout se dá i pozvánkou); kopie ne, po přijetí nemají
      vazbu. „Možná znáte“: kdo se mnou sdílí zpěvník nebo si poslal pozvánku.
      Hlídá `test_pratele.py`.
- [X] **potvrzovací okno je jedno** (14. 10.) — dřív čtyři kopie (Moje zpěvníky, čtečka,
      hledání, okno Přátelé). Teď `showConfirm` / `showUnsavedConfirm` a `#app-confirm-overlay`
      v `dashboard_base`, styl v `okna.css`.
- [X] **účet s neexistující adresou jde opravit** (14. 10.) — v okně Účet změna e-mailu
      potvrzená heslem; nová adresa je neověřená a přijde na ni ověřovací e-mail.
      Původní zápis:
- [X] ~~**účet s neexistující adresou nejde opravit**~~ (Aleš 14. 10.). Registrace na adresu,
      kam se ověřovací e-mail nedoručí, skončí hláškou „Registrace proběhla, ale ověřovací
      e-mail se nepodařilo odeslat“ - účet ale vznikne a e-mail změnit nejde. Buď
      registraci při neodeslaném e-mailu nedokončit, nebo dát možnost adresu změnit
      (patří do okna Účet níž).
- [X] **okna se zavírala tahem ven** (14. 10.) — označení textu nebo posun fotky, který
      skončil na pozadí, okno zavřel. Jedna pojistka v `dashboard_base` pro všechna okna:
      klik na celoobrazovkové pozadí se zahodí, když stisk nezačal na něm.
- [X] **SVG jako profilovka se ořízlo jinak, než bylo vybrané** (14. 10.) — prohlížeč
      kreslí výřez ze SVG bez vlastní velikosti v jiných souřadnicích; SVG se teď nejdřív
      vykreslí do obrázku 1024 px. Vítejte: Uložit u přezdívky pryč, ukládá Pokračovat.
      „Zrušit účet“ → „Odstranit účet“; hlášky o neodeslaném ověření radí zkontrolovat
      adresu (překlep, neexistuje) a opravit ji v okně Účet.
- [X] **ořez profilové fotky** (14. 10.) — po výběru okno s fotkou a kruhovým výřezem,
      posun tažením, přiblížení posuvníkem a kolečkem. Odchází jen výřez 512 px (JPEG),
      takže velikost původní fotky nevadí. Hlídá `test_pratele.py`. Původní zápis:
- [X] ~~**velká profilová fotka se odmítne**~~ (Aleš 14. 10.). Místo odmítnutí jen upozornit,
      že se zmenší. K tomu okno s ořezem jako na Facebooku: celá fotka, přes ni kruhový
      výřez, posun a přiblížení.
- [X] **účet v liště a okna Účet a Přátelé** (14. 10.) — jméno a vpravo v rohu fotka 38 px,
      bez šipky; tečka na fotce u neověřené adresy nebo čekající žádosti. Nabídka účtu:
      Účet, Přátelé (s počtem žádostí), Odhlásit. Obě okna stahují obsah ze `/okno/<co>`
      a obsluhuje je `static/js/ucet.js`; /profil a /pratele okno jen otevřou. Okno Účet:
      profil, e-mail (změna, ověření), heslo, zrušení účtu. Původní zápis
      (Aleš 14. 10.):
      - fotka v liště je zbytečně malá; fotka úplně vpravo v rohu, jméno vedle ní;
      - šipka ▾ není potřeba, nabídku otevře klik na fotku i jméno;
      - v nabídce účtu položka **Přátelé** (patří k účtu, ne ke zpěvníkům - z hlavní lišty
        pryč) a otevírá **okno**, ne samostatnou stránku;
      - v nabídce i položka **Účet** (okno): změna e-mailu, poslat ověřovací e-mail znovu,
        změna hesla, fotky a přezdívky, zrušení účtu. Dnes je úprava fotky a přezdívky
        na stránce /profil, ale vede na ni jen položka „Změnit heslo“ - tak ji nikdo nenajde.
- [X] **správa uživatelů pro admina** (Aleš 20. 10., hotovo 2. 11.): stránka se seznamem uživatelů, kde
      admin může cokoli - odhlásit je z rodin, smazat účet, změnit obrázek atd. Hlavně
      přehled, jaké mají zpěvníky, a možnost se v nich přehledně dívat a upravovat je.
      Zadání a odpovědi v paměti `zpevnik-admin-sprava`. Plán schválený 2. 11.:
  - [X] **1. admin v Mých zpěvnících jen svoje** (+ nabídka „Přidat do zpěvníku“).
        V hledání filtr **Cizí** (jen admin, výchozí vypnutý) přidá ostatní soukromé.
        Hlídá `test_sprava.py`.
  - [X] **2. Všechny zpěvníky** (`/sprava/zpevniky`): seznam s hledáním, filtry Jen
        sdílené / Jen s pozvánkou, řazení sloupci, klik rozbalí detail s akcemi (otevřít,
        upravit - editor v Mých zpěvnících přes `?upravit=<id>&zpet=sprava` a zpátky,
        smazat, odebrat ze sdílení bez kopie a oznámení, zrušit pozvánku, převést
        vlastníka s volbou „původní zůstane členem“, zkopírovat k sobě). Veřejné ne.
        Na telefonu kartičky. API `/api/sprava/...`, `jen_admin` (ostatním 404/403).
  - [X] **3. záznam zásahů admina**: tabulka `zasahy_admina` (`zapis_zasah`, ve stejné
        transakci jako zásah), záložka Záznam zásahů ve správě.
  - [X] **4. Uživatelé** (`/sprava/uzivatele`, záložka): sloupce `vytvoreno`,
        `posledni_prihlaseni`, `limit_mista`, `zablokovan` (doplní `_dopln_chybejici_sloupce`).
        Seznam s hledáním (jméno/e-mail, název zpěvníku, role, jen zablokovaní) a řazením;
        detail se zpěvníky a úpravami: role (vlastní ne), ověřit e-mail, přezdívka, smazat
        fotku, vlastní limit místa (`limit_uzivatele()` místo jednoho čísla všude),
        zablokovat/odblokovat (`_zablokovany_ucet` v before_request odhlásí i běžící relaci;
        přihlášení se správným heslem hlásí blok, se špatným ne). V liště jen odkaz
        **Správa** (Aleš 2. 11.: pět odkazů se nevešlo).
  - [X] lišta: texty odkazů se pod ~1100 px lámaly na dva řádky a lišta pak vylezla ze
        stránky, burger naskočil až na 820 px. Teď rozhoduje měření (`zmerListu`,
        `html.lista-uzka`): burger hned, jak se lišta nevejde na jeden řádek - u uživatele
        kolem 1060-1090 px, u admina 1170 px. Odkazy se nelámou (nowrap). Navíc tlačítka
        úvodní stránky přečuhovala na 320 px o 13 px. Hlídá `test_mobil`.
  - [X] **5. odhlásit ze všech zařízení**: `User.verze_prihlaseni` je v `get_id()`
        (`<id>:<verze>`), `load_user` odmítne jinou verzi; `odhlas_vsude()`. Akce ve správě
        (sám sebe ne), změna hesla (tohle zařízení zůstane přihlášené) a obnova hesla
        e-mailem. Staré relace (jen id) platí, dokud se verze nezvýší.
  - [X] **6. přihlásit se jako uživatel**: tlačítko v Uživatelích (ne správce, ne
        zablokovaný), v relaci `spravce_zpet` = id admina i s verzí přihlášení; pruh
        `_pruh_spravce.html` se „Zpět do svého účtu“ (`/sprava/zpet`, vrátí na řádek
        uživatele). Zamčená změna hesla a e-mailu. Začátek i návrat v záznamu.
  - [X] **7. smazání účtu adminem**: `zrus_ucet()` je jediná cesta (Odstranit účet
        i správa). Ve správě okno s opsáním e-mailu a volbou převést jeho zpěvníky ke
        správci (členové u nich zůstanou); bez ní jako vlastní zrušení (členové dostanou
        kopii). Admin přihlášený jako uživatel smí účet zrušit taky - pak se vrátí do správy.
- [X] **zamykání zpěvníků přes limit** (Aleš 2. 11.): úpravu společného zpěvníku hlídá
      jen limit toho, kdo upravuje, a vlastníka (`kontrolovani_pri_uprave`). Účtu přes
      limit se zamknou zpěvníky - sdílené od největšího, pak vlastní od největšího, dokud
      se zbytek nevejde (`zamcene_zpevniky`, ve `can_view/can_edit`, hledání, nabídce).
      Šedá dlaždice s lock.svg, jen Odebrat/Smazat, odemkne se sám. Správa: počet zamčených
      u uživatele, náhled před snížením limitu. Hlídá `test_sprava` (zámky).
- [X] **upozornění na zamčené zpěvníky** (Aleš 2. 11.: místo časového limitu): bez
      odpočtu a bez automatického mazání. E-mail `flask zamky-upozorni` z cronu každou
      hodinu (`scripts/zamky-upozorni.sh`): až po hodině souvislého zámku, jednou na každé
      zamčení, nejvýš jednou za 7 dní, jen na ověřenou adresu, bez názvů zpěvníků (název
      volí kdokoli - nesmí jít rozesílat cizí text).
- [X] **správa: drobnosti** (Aleš 3. 11.): akce u uživatele po řádcích s popiskem
      (Přejít / Účet / Neaktivita / Zásah), zarovnané s poli Role, Přezdívka, Limit -
      dřív poslední tlačítko přeskakovalo na nový řádek; „Nemazat“ je zaškrtávátko.
      Na obou stránkách správy otevřený jen jeden řádek. V Mých zpěvnících nejde
      obrázek obálky (ani fotka člena) vytáhnout jako obrázek - vypadalo to, že se
      zpěvník přesouvá za obálku; přesouvá se jen za ≡.
- [X] **neaktivní účty** (Aleš 2. 11.): `flask neaktivni-ucty` ze stejného hodinového cronu
      (`scripts/zamky-upozorni.sh`). Ověřený účet po roce bez aktivity e-mail „do 30 dní se
      přihlaste“, pak `zrus_ucet` (členové dostanou kopii); neověřený se smaže po roce
      a 30 dnech bez upozornění. Nikdy: správce, host, zablokovaný a výjimka `nemazat`
      (tlačítko ve správě - pro testovací účty, nastavit na serveru). Aktivita =
      `posledni_prihlaseni`, zapisuje ho i první požadavek dne (`_zapis_aktivitu`), admin
      přihlášený jako uživatel ne. Stávající účty se počítají od prvního běhu. Smazání
      jde do záznamu zásahů jako „automaticky“.
- [ ] **zpětná vazba od uživatelů** (9. 11.). Ikona komiksové bubliny v rohu webu (vlevo
      dole) otevře okno, kam jde napsat cokoliv a odeslat. Nepřihlášený ji vidí vždy;
      přihlášený ji může zaškrtnutím skrýt a pak ji najde v nabídce pod profilem (nový
      řádek „Zpětná vazba“), případně jako ikonu v horní liště vedle výběru tématu. Admin
      má ve Správě okno se zpětnými vazbami: stav u každé (vyřešeno, v procesu,
      nepodstatné, zrušeno) nebo štítky, hledání a filtry.

## Obsah a prezentace

- [ ] **placení a podpora Handicapu** (závěr 14. 10., na později). Aleš nemá IČO a projekt
      dělá zdarma, takže peníze nesmí chodit přes něj - jen přímo Handicapu (žádné
      podnikání ani daně). Handicap Zlín má (www.handicap.cz/chci-darovat): transparentní
      sbírkový účet 2531036001/5500, běžný účet 1400055339/0800, DMS KLIKA (číslo ověřit,
      87 777 vs 97 777) a projekt na Darujme.cz. Postup, až přijde čas:
      1. odkaz „Podpořte Handicap“ v aplikaci s QR kódem na transparentní účet;
      2. prémium jako poděkování: domluvit s Handicapem (chtějí to? dar s protiplněním může
         zrušit dárci odpočet z daní), QR s variabilním symbolem podle uživatele, admin
         jedním tlačítkem nastaví roli `premium`; párování časem automaticky.
      Technicky připravené: role `premium`, vodoznak, vypínač `PAYWALL`.
- [ ] odkaz a lepší propagace organizace Handicap, případně i fotky — **až úplně poslední
      krok**, po veškeré funkčnosti webu (Aleš 14. 10.). Nenavrhovat dřív.

## Provoz a bezpečnost

- [X] **logy, ze kterých je poznat, co server dělá** (14. 10.). `backend/gunicorn_conf.py`
      (na serveru přes drop-in `gunicorn-zpevnik.service.d/logy.conf`): řádek za každý
      požadavek s dobou v ms, a když gunicorn zabíjí worker po 60 s, zapíše se předtím
      požadavek, na kterém visel, a výpis zásobníku všech vláken. Flask k tomu píše
      `POMALÝ POŽADAVEK` od 3 s. Číst: `sudo journalctl -u gunicorn-zpevnik -f`.
- [X] **náhledy se dopočítávají na pozadí, uživatel nečeká** (14. 10.). Chybí-li náhled,
      čtečka i dlaždice ukážou rovnou originál a `dopocitej_nahledy` spustí
      `nice flask nahledy-warm --zpevnik <id>`; totéž hned po uložení a kopii.
- [X] **duplikování na serveru se točilo přes minutu** (13. 10.). Předpřipravení PDF
      po uložení/kopii běželo jako vlákno v gunicorn workeru a drželo jediné jádro:
      worker nestihl hlásit, že žije, a gunicorn ho po 60 s zabil (i s PDF a s
      požadavkem na náhled obálky, který tak taky nedoběhl). Teď běží jako samostatný
      proces `nice -n 19 flask export-warm --songbook <id>` a kopie dostane hotový
      náhled obálky z originálu (obálka je týž soubor, klíč náhledu sedí).
- [X] **přihlašovací stránka (úvod na holé doméně) neměla favicon** (13. 10.) — záložka
      zůstala bez ikony. Odkaz na ikonu byl jen v `dashboard_base.html`; teď je
      v `_theme.html`, který mají všechny rámy stránek, a `/favicon.ico` na kořeni
      domény ikonu vrací (prohlížeče se tam ptají samy). Hlídá `test_mobil.py`.
- [X] nasadit na Oracle
- [X] doména digizpevnik.cz a HTTPS (Caddy + Let's Encrypt, obnova sama)
- [X] ověření e-mailu při registraci; stávající účty označeny za ověřené
- [X] omezení počtu pokusů o přihlášení, obnova hesla, ztvrzené session cookies
- [X] odesílání e-mailů přes Brevo (SPF, DKIM, DMARC ověřené, mail-tester 8,9/10)
- [X] měsíční kontrolní e-mail se stavem (uživatelé, zpěvníky, místo, stáří zálohy) —
      drží živý klíč u Brevo a jeho nepřítomnost sama o sobě něco znamená
      (`scripts/mesicni-hlaseni.sh`, spouští cron na serveru — **ověřit, že ten záznam
      v cronu na serveru opravdu je**)
- [X] **obrázky se servírují bez kontroly práv** — opraveno. `serve_songbook_image` má
      `@login_required` a ptá se `smi_videt_obrazek`: vidí uživatel aspoň jeden zpěvník,
      ve kterém ten obrázek je? O právech tak rozhoduje zpěvník, ne umístění souboru —
      strana veřejného zpěvníku běžně visí i v něčím soukromém a naopak. Táž kontrola
      přibyla u `/strana/`, kde dosud stačilo přihlášení.
      Při odepření se vrací 404, ne 403: 403 by potvrdilo, že soubor existuje, a cesty
      jsou očíslované od jedničky.
      Ověřeno napříč všemi 14 účty: veřejnou stranu vidí každý přihlášený, soukromou
      přesně vlastník, admin a pět lidí, se kterými je zpěvník sdílený — nikdo jiný.
      Stojí to 1,4 ms na obrázek, celý požadavek 2,5-4 ms.
- [X] **omezit, kolik toho jeden účet nahraje** — `MAX_USER_STORAGE_MB`, výchozí 300 MB.
      Kontrola sedí v `_save_image_with_limit`, což je jediné místo, kudy obrázek na disk
      teče, takže se nedá obejít jiným endpointem. Komu se soubor započítá, se bere
      z cílové cesty (`uzivatele/<id>/…`), ne z přihlášeného uživatele — veřejné zpěvníky
      se nezapočítávají nikomu. Při překročení se vrací 413 se srozumitelnou hláškou,
      transakce se vrátí zpět a rozepsané soubory se smažou, takže po nepovedeném nahrání
      nezůstane nic, co by se do kvóty počítalo.
      Pro orientaci: dnešní největší uživatel má 50 MB (17 % kvóty), běžný zpěvník ~12 MB.
- [X] **ukázat uživateli, kolik místa zabral** — v panelu účtu, nad „Změnit heslo".
      Číslo, tenký pruh a od poloviny barevný vykřičník s vysvětlením pod myší; nad 85 %
      červeně. Adminovi a hostovi se neukazuje: admin zakládá veřejné zpěvníky, které se
      nikomu nezapočítávají, takže by mu svítila pořád nula.
      Změřeno v Chromiu ve všech třech stavech na 1280 i 390 px — na úzké obrazovce je
      panel pod burgerem, ale ukazatel je v něm stejný a nikde nepřečuhuje.
- [X] bacha na attack stylem "vytvořím tisíc zpěvníků s nepěkným obrázkem, sdílím je
      s někým a pak si je smažu" (zaplním mu schránku bordelem) — vyřešeno: sdílení je
      pozvánka, kterou je potřeba přijmout, strop 20 nevyřízených a „Odmítnout všechny“
- [X] **stránky neposílaly `Cache-Control`** — opraveno. Prohlížeč si sám rozhodl,
      jak dlouho si HTML nechá, a po nasazení servíroval starou verzi. Horší, než to
      zní: verze skriptů a stylů se nese v adrese (`static_bust` podle mtime), ale ta
      adresa je napsaná v tom starém HTML — zastaralá stránka si tedy dotáhla
      i zastaralý JavaScript a cache busting byl k ničemu.
      `after_request` teď dává HTML odpovědím `no-cache`, což neznamená „neukládej",
      ale „než to použiješ, zeptej se": prohlížeč pošle podmíněný dotaz a při 304
      nepřenese data. Odpovědi, které si hlavičku nastavily samy (náhledy a strany
      s `immutable`), se nechávají být.
- [X] **statické soubory se cachují natvrdo** (14. 10.) — jen adresa s verzí (`?v=` ze
      `static_bust`) dostane `max-age` na rok a `immutable`; bez verze zůstává `no-cache`,
      takže ručně napsaná adresa nemůže uvíznout. `test_mobil.py` navíc hlídá, že nikde
      není `/static/` napsané ručně. Původní zápis:
- [X] ~~**statické soubory by se daly cachovat natvrdo.**~~ Flask jim posílá `no-cache`,
      takže se na každý skript a obrázek chodí ptát, i když se nezměnil. Přitom je
      všechny bez výjimky adresuje `static_bust` s `?v=<mtime>` (ověřeno, přímá cesta
      `/static/…` není v projektu ani jednou), takže by `SEND_FILE_MAX_AGE_DEFAULT`
      na rok ušetřilo jeden dotaz na soubor a na stránku. Háček: kdo někdy napíše
      adresu do `/static/` ručně, dostane rok starý soubor — chce to k tomu poznámku.
- [ ] **lepší hosting kvůli rychlosti odezvy.** Dnešní Oracle free tier má 1 GB RAM a
      jedno slabé jádro; skládání PDF na něm trvá 12-25 s na zpěvník.
- [X] selhání zálohy se hlásí nahlas, ne jen do logu; po úspěchu se zapisuje značka,
      kterou měsíční přehled čte a při stáří nad tři dny upozorní
- [ ] **offline režim** (zatím jen nápad, nepracujeme na tom). Hláška „jsi offline" je
      triviální. Skutečné čtení bez připojení chce service worker a naráží na velikost:
      jeden zpěvník má 15-25 MB, všechny 474 MB, a prohlížeče dávají webu jen část disku.
      Reálná podoba je „stáhnout tenhle zpěvník do zařízení" jako vědomá volba u
      konkrétního zpěvníku. Háček: offline se uživatel nepřihlásí, takže by čtečka musela
      umět běžet z cache bez ověření session. Výrazně by tomu pomohly náhledové verze.

## Zpětná vazba

- [X] (25. 11.) záložka „Zpětná vazba“ u pravého okraje na všech stránkách (převzato
      z periodikum_cropper / ČDK): Chyba / Nápad / Jiné, snímek obrazovky (pořídit, soubor,
      schránka), kontext (adresa, prohlížeč, chyby JS, u editoru stran strana). Tabulka
      `zpetna_vazba`, snímky v `data/zpetna-vazba/` (ne pod images - ty jsou veřejné),
      brzda 30/h na IP, vypínač `ZPETNA_VAZBA=0`. Správa: čtvrtá karta Zpětná vazba
      (Nové / Vyřešené / Vše, detail se snímkem, vyřešit, smazat). Test `test_zpetna_vazba`.
- [ ] rozhodnout s Alešem: smějí posílat hosté (teď ano)? Mají zprávy zmizet se smazáním
      účtu (teď zůstávají se jménem z doby odeslání)? Mazat staré IP? Zapisovat vyřešení
      a smazání do Záznamu zásahů? Na serveru nasadit (tabulka vznikne sama).

## Velké projekty na později

- [ ] **Redesign celého webu (modernější vzhled)** - Aleš 9. 12., až po současné várce.
  Postup: 1) Aleš pošle 2-3 weby/aplikace, které se mu líbí, a co mu dnes vadí;
  2) návrh v Claude Design pro Moje zpěvníky, čtečku a editor stran + pravidla vzhledu
  (barvy, písmo, rozestupy, zaoblení, stíny); 3) převod po stránkách přes CSS proměnné
  (motivy už je mají), předtím uklidit inline styly v šablonách (hlavně my_songbooks);
  4) hlídat motivy a tmavý režim, telefon, editor stran jen uhladit; testy rozvržení
  se budou muset částečně upravit.

> Nezačínat, dokud nejsou hotové a odladěné úkoly výš. Zapsané, ať se na ně nezapomene.

- [ ] **vlastní textově-grafický editor písní s akordy** (13. 10.). Dnes je píseň
      obrázek strany (sken nebo nahraný soubor); editor by umožnil napsat text písně
      přímo v aplikaci, umístit akordy nad slabiky a nechat z toho vysázet stranu,
      která se vloží do zpěvníku stejně jako nahraná. Cíl: otevřu web, vyrobím
      zpěvník, dám tisk - bez jiného programu.
      **Rozhodnuto s Alešem (3. 11.)** - průzkum: nic takového na webu není (nejblíž
      Counterpoint Studio; kotva akordu ke znaku je technika sazečů v InDesignu):
      - **akord ukotvený ke znaku** jako overlay: vlastní posun (v em, výchozí ze
        šablony) a volitelně vlastní styl; při úpravě zvýrazněný znak a čárkovaná
        spojnice. Technicky neviditelný inline uzel před znakem (ProseMirror, MIT,
        vendorovaný bundle) = totéž co `[Am]` v ChordPro, jen s posunem a stylem.
        Smazaný znak -> akord přejde na další znak (a blikne).
      - **kolize akordů**: akordy text nikdy neovlivní (Aleš 4. 11. po vyzkoušení) -
        kolize se jen označí. Automatická nejmenší mezera v textu je volba v šabloně,
        výchozí vypnutá a nikdy pro ručně posunutý akord. Tažení: přichycení ke znaku
        pod akordem (jemný posun drží kotvu), k výšce sousedů s vodicí čárou, Alt drží
        znak, Shift jen vodorovně.
      - **ChordPro** import i export; posuny a styly v direktivách `{x_…}`, ať náš
        vlastní export a zpětný import nic neztratí. Import „akordů nad textem“ z webu
        (Supermusic, pisnicky-akordy.cz) s automatickým ukotvením.
      - **transpozice**: notace je vlastnost písně, základ jako pisnicky-akordy.cz
        (česky H/B, mění se jen základní tón a bas, přípona `mi` apod. zůstane);
        přepínač dalších notací až kdyby byl potřeba. Vlastní modul (ChordSheetJS je
        GPL a H/B neumí).
      - **strana** (přepracováno 4. 11. - pevná struktura sloka/refrén byla moc
        svazující, Aleš chtěl „Word s akordovým nástrojem“): pevné plátno A4 nebo A5
        jako v Canvě s rámečky (přesun, velikost, smazání); text v rámečku jako ve
        Wordu - písmo, velikost, barva, B/I/U, zarovnání, odsazení u výběru, Shift+Enter
        zalomení. Styly odstavců (Normální, Název, Autor, Sloka, Refrén) jsou jen
        výchozí vzhled ze šablony, každý odstavec jde přenastavit. Sloky se číslují
        samy (dekorace, ne text), značka jde ručně přepsat a číselná posune další.
        Na prázdném Refrénu Tab vloží kopii předchozího refrénu i s akordy. Místo pro
        akordy dostane jen vizuální řádek s akordem (vzpěra v kotvě), i zalomený.
        Obsah nepřetéká sám, přetečení rámečku se označí. Obtékání obrázků vlevo
        a vpravo (floaty) ano, uprostřed textu ne. Píseň přes víc stran i víc písní
        na straně.
      - **uložení**: zdroj (JSON s verzí schématu) patří k obrázku; každé uložení =
        nová dvojice obrázek + zdroj (neměnná verze, jako dnes obrázky). PNG vyrábí
        prohlížeč (1748×2480 = A5 při 300 dpi; A4 větší), zbytek webu s ním zachází
        jako s nahranou stranou. Sdílený zpěvník vidí změnu hned (tentýž řádek
        strany), kopie a přidané písně až do úpravy sdílí verzi. Grafiky ve straně jako
        vlastní soubory s vazbou na verzi (úklid, limit, práva).
      - **číslo strany** je statický prvek obrázku, ne naše číslování; při vložení se
        předvyplní podle pozice a ve zdroji si pamatuje, že je číslo -> upozornění „má
        napsané 12, je na 14“, později případně „Přečíslovat“.
      - **editor**: jeden editor zpěvníku se dvěma pohledy a jedním Uložit - Přehled
        (dnešní) a Strany (svitek, u strany číslo a L/P stejnou funkcí jako čtečka,
        přepínač na dvojstranu). „Hotovo“ u strany = PNG jako neuložená nahrávka, ve
        zpěvníku až po Uložit. Záloha rozpracované strany v prohlížeči.
      - **jen prémiové účty**; ostatní tlačítka vidí zašedlá s důvodem. Ve sdíleném
        zpěvníku dělá neprémiový s navrženými stranami jen běžné úpravy.
      - **později**: přepínač formátovaný / volný režim (ve volném jen rámečky
        s přímým formátováním, bez stylů - Aleš 4. 11.), zkušební strana pro
        neprémiové (po uložení a tisku vyprší),
        transpozice a živé vykreslení ve čtečce, hledání v textech písní, export
        zpěvníku do ChordPro po písních, „Přečíslovat“, vektorové PDF.
      - **odkaz v liště** (Aleš 3. 11.): rozhodnuto 18. 11. - pro všechny přihlášené i hosty.
        Bez prémia skutečný editor nad ukázkovou stranou (`navrh_strany.html`, `ukazka=True`,
        `ukazkovyDokument`: píseň, poznámka jiným písmem, logo a nad ním obrázek náplasti ze tří polygonů - pásek se zkosenými rohy, polštářek,
        srdce z 10 bodů; Aleš 23. 11.: jednoduché tvary, ať je vidět, že jde o polygon.
        **Krajinku si Aleš chce nechat na později** (commit `056fd93`, body v mm): slunce
        `[126 + 6cos(iπ/8), 167 + 6sin(iπ/8)]` pro i = 0..15 `#ffcf3f`, kopec
        `[[92,181],[100,172],[108,168],[116,171],[126,181]]` `#9ccc65`, kopec
        `[[106,181],[116,174],[126,170],[134,172],[138,175],[138,181]]` `#558b2f`):
        text, akordy, styly, náplast, obrázky (jen v prohlížeči, data:), náhled jdou; bez
        výběru strany, Uložit a PDF/obrázku z náhledu; pruh „Ukázka editoru“, vodoznak UKÁZKA (i v náhledu),
        tisk schovaný. Zápis na server (strany, obrázky, styly) jen prémiový účet. Kód PDF
        běží v prohlížeči - zdatný člověk by ho z vývojářských nástrojů spustil (přijatelné:
        do zpěvníku ani exportu se strana nedostane). Aleš ho chce jako lákadlo -
        hodně lidí přijde jen kvůli tvorbě vlastních zpěvníků; proti je, že by to byl
        druhý vstup vedle Mých zpěvníků. Rozhodnout, až bude editor v editoru zpěvníku.
      - **číslo strany** (9. 11.): vrstva nad stranou, nikdy v obsahu ani v obrázku pro PDF
        (export ho dokreslí). Poloha středu v mm pro pravou stranu, na levé zrcadlově
        (volitelně stejně); tažením na straně s přichycením ke středu a okrajům, při tažení
        plovoucí náhled dvojstrany. Písmo, velikost, tučně, barva; na jedné straně skrýt.
        V editoru zatím ukázkové číslo a L/P - ve zpěvníku ze skutečné pozice.
      - **styly** (9. 11.): ne u zpěvníku, ale u účtu (vlastní styly k dispozici na všech
        stranách). Šablony stran nebudou - nová strana má výchozí styly a ukázkový text,
        grafiku jde převzít duplikováním strany. Dnes jsou vlastní styly jen v nastavení
        pokusné strany v prohlížeči (localStorage); na server s krokem 3.
      - **styly jako štětce** (9. 11., varianta B): knihovna stylů u účtu, strana si nese
        kopii verze, kterou je namalovaná (odstavec má klíč „id-verze“). Úprava stylu
        dá stylu novou verzi; na upravované straně se projeví hned, jinde ne. Který
        styl odstavec „je“, se pozná podle vzhledu a role (ne podle verze); když
        nevypadá jako žádný styl knihovny, je to formátovaný text bez stylu. Později
        možná „použít novou verzi na celý zpěvník“.
      - **panel**: záložky Text / Akordy / Strana / ?; výběr akordu či obrázku přepne.
      - **čtečka kreslí navržené strany z textu** (rozhodnuto 9. 11.): ostré, malá data,
        později transpozice ve čtečce.
      - **PDF vektorově, ne z obrázku** (rozhodnuto 9. 11.): prohlížeč stránku rozmístí
        a `static/js/strana/pdf-strany.js` ji opíše do PDF (pdf-lib, písma TTF): text jde
        označit a hledat, strana ~15 kB, ~60-150 ms. Server slepí zpěvník (pypdf),
        naskenované strany zůstanou obrázky, číslo strany a vodoznak dopíše server.
        Shoda s prohlížečem po pixelech: Chromium 99,98 %, Firefox 99,6 %, WebKit 98 %
        (WebKit si rozmisťuje o 1-2 px jinak i sám proti sobě). Obrázek strany odpadá.
        Zalomení řádků: Safari by stranu z Chromu zalomil jinak asi u třetiny odstavců
        (simulace 168 odstavců). Zdroj si proto pamatuje zlomy z prohlížeče autora
        (`zlomy`) a čtečka i PDF zalamují přesně tam - pak 0 rozdílů. Výjimka: odstavec
        do bloku se zalamuje sám (ručně zalomený řádek do bloku nejde).
      **Postup** (schválený 3. 11.):
      1. [X] základ editoru strany - `/editor-strany`, jen admin, odkaz v liště, bez
         ukládání (záloha v localStorage). `static/js/strana/` (schema, akord-uzel,
         ramecky, sloky, kolize, akordy, navrh), `css/strana.css`, písma `static/fonts/strana/`,
         ProseMirror `static/vendor/prosemirror/`. Test `test_navrh_strany.py`
         (Chromium, Firefox, WebKit).
      2. [X] vykreslení strany mimo editor (`static/js/strana/vykresleni.js`): stejné
         třídy a stavba jako editor, odchylka 0,00-0,01 px ve všech třech prohlížečích;
         číslo strany jako vrstva; PNG 1748 px přes SVG foreignObject za 80-190 ms
         (WebKit nezvětšuje foreignObject podle viewBox - zvětšuje se CSS transformem).
         V editoru tlačítko Náhled (+ obrázek pro PDF ke stažení).
      3. [X] server (9. 11.): `NavrzenaStrana` (neměnná verze: zdroj JSON + PDF + vazba
         na obrázky `navrh_obrazky`), `strany.navrzena_id`, `KnihovnaStylu` u účtu.
         API `/api/navrh/obrazek` (PNG/JPEG, jiné se převedou), `/api/navrh/strana`
         (POST verze, GET zdroj), `/navrh/strana/<id>.pdf`, `/api/navrh/styly`; zápis
         jen prémiový účet, čtení autor nebo kdo vidí zpěvník. Limit: verze stojí svou
         velikost (min. MIN_CENA_STRANY), mimo zpěvník se počítá autorovi, bez dvojího
         počítání obrázků; úklid nepoužitých verzí po dni a nemaže soubory verzí;
         kopie a přidaná píseň sdílí verzi; zrušení účtu verze zachová (vlastník NULL).
         Test `test_navrh_server.py`. Na serveru zatím nenasazeno (tabulky vzniknou
         samy při startu).
      3b. [X] čtečka (10. 11.): navržená strana je rámeček `.strana-navrh` se stejným
         rozměrem jako obrázek strany (dvojstrana, svitek, zoom, sjíždění, přechod mezi
         režimy). Nejdřív uložený náhled 420 px, přes něj strana z textu
         (`static/js/strana/ctecka.js`) - ukáže se až s načtenými písmy a obrázky. Kreslí
         se líně (jen kolem místa čtení), při zoomu se jen přeškáluje. Číslo a L/P z pozice.
         Moduly a písma editoru jen u zpěvníku s navrženými stranami (mapa importů je
         společná: `_strana_importmap.html`). Klíč strany ve čtečce `navrh-<id>-<pozice>`
         (tatáž verze může být ve zpěvníku víckrát). Test `test_ctecka_navrhu.py`
         (3 prohlížeče, port 5592).
      3c. [ ] PDF: vektorové PDF navržené strany vyrobí prohlížeč při uložení strany;
         export skládá pypdf (vektorové i obrázkové strany, číslo, vodoznak, brožura)
         - [X] (10. 11.) běžné PDF: Pillow složí strany jako dřív (navržená bílá) a pypdf
           ji pak nahradí vektorovým PDF strany zvětšeným na A4 (`_vloz_navrzene_strany`).
           ZIP: navržená strana jako její PDF. Klíč cache nese id verze; „bez prázdných“
           navržené nevyhodí. Nová závislost **pypdf** (requirements.txt) - na serveru
           před nasazením `pip install`.
         - [X] (18. 11.) číslo strany na navržené straně dokreslí server: TTF z fonts/strana/ttf
           vložené přes pypdf jako jednoduché písmo TrueType (šířky z Pillow, bez reportlabu -
           instalaci nové knihovny auto režim zamítl), poloha jako v editoru (sedí na 0,2 mm)
         - [X] vodoznak i na navržené straně; černobíle převede rg/RG na šedou a obrázky na L
         - [X] brožura přes pypdf: složí se běžné PDF a vyskládá po dvou stranách na list
      4. [X] editor zpěvníku (10. 11.): plus před první, mezi a za poslední stranou
         s nabídkou Prázdná / Navrhnout stranu; u prázdné strany „✎ navrhnout“, u navržené
         náhled se značkou a klik = Upravit. Editor stran se otevře v rámu (iframe,
         `/editor-strany?vlozeny=1&navrh=&cislo=&strana=`) - Hotovo nahraje zdroj, PDF
         a náhled (420 px) jako novou verzi, Uložit zpěvníku ji připojí. Číslo a L/P
         z pozice. Bez prémia zašedlé. Test `test_navrh_zpevnik.py`.
      4b. [ ] svitek všech stran uvnitř editoru stran a přepínač dvojstrany; záloha
         rozpracované strany v režimu vložení
      5. [ ] šablona zpěvníku (styly pro celý zpěvník), číslo strany, obrázky
         v rámečcích + obtékání vlevo/vpravo, vodítka při přesunu rámečků
      6. [ ] ChordPro tam i zpět, vložení „akordů nad textem“ z webu
      6a. [ ] **vzhled celého zpěvníku** (dřív štítek „Připravuje se: Šablona zpěvníku“ v panelu,
         2. 12. odebraný - pletl se se šablonami stran): jedny styly pro všechny strany zpěvníku,
         změna stylu se projeví na všech jeho stranách.
      6b. [ ] **tabulky v editoru stran** (obsah zpěvníku, rejstřík) - až budou, přidat
         vestavěnou šablonu **Obsah** (Aleš 27. 11.: obsah by byl fajn, zatím chybí tabulky).
      6c. [X] (30. 11.) **šablony stran**: vestavěné pro všechny (Prázdná, Píseň k vyplnění,
         Píseň ve dvou sloupcích, Ukázková píseň; titulní ne - to je obálka) a vlastní, nejvýš
         10 na účet (Aleš: bývá jedna na zpěvník). Vlastní je zdroj strany v tabulce `sablony`,
         sama se do místa nepočítá, obrázky v ní ano (jen vlastní, sken se vynechá; úklid je
         nesmaže). Kde: pruh „Začít ze šablony“ nad holou stranou, Přidat stranu, lišta Strana
         (Šablona… / Uložit jako šablonu… s volbou „jen rozvržení“). Prázdné odstavce mají
         všude šedou nápovědu podle stylu („Název písně“, „Sloka“…) - Aleš: uvidíme, jak to
         bude vypadat.
      7. [X] (25. 11.) nasazení jako verze 3.0.0 (s Zpětnou vazbou a Novinkami; záloha DB
         na serveru v zalohy/pred-nasazenim/zpevnik-pred-3.0.0.db)
      **Editor stran jako samostatná stránka** (rozhodnuto s Alešem 11. 11.; nahrazuje
      rám nad editorem zpěvníku - mizela lišta, adresa se neměnila):
      - Editor zpěvníku zůstává oknem v Mých zpěvnících. Editor stran je vlastní stránka
        s lištou webu a vlastním Uložit, které ukládá rovnou do zpěvníku.
      - Místo strany se určí PŘED úpravou: `/editor-strany/<id strany>` (existující),
        `/editor-strany/nova?zpevnik=&za=<id strany>` (nová; strana vznikne až uložením,
        zavření bez uložení nenechá prázdnou stranu). Nezařazená strana není.
      - Přechod z editoru zpěvníku s neuloženými změnami: okno Uložit a přejít / Přejít
        bez uložení / Zůstat. Odchod z editoru stran s neuloženou stranou upozorní stejně.
      - Listování zpěvníkem v editoru stran (později svitek a dvojstrana). Rozdělané strany
        se zálohují v prohlížeči, při listování se nikdo neptá. U Uložit ikona (výstraha),
        když jsou neuložené i jiné strany - hover je vypíše. Uložit pak otevře okno se
        seznamem neuložených stran a aktuální stranou: Uložit aktuální / Uložit všechny /
        Zrušit.
      - Pojistka: uložení zpěvníku nepřepíše navrženou stranu, kterou klient neměnil
        (jinak by člen společného zpěvníku tiše vrátil cizí úpravu strany).
      - Obrázková (naskenovaná) strana jde otevřít v editoru stran: sken jako podkladová
        vrstva, dopsat text a akordy; uložením z ní je navržená strana. Nový nástroj
        **náplast** (tvar s výplní - zakryje vypálené číslo strany, chybu ve skenu).
      - Stejná strana = jen ve společném zpěvníku (tentýž řádek strany). Kopie (duplikát
        zpěvníku, přidaná píseň, píseň z Našich zpěvníků) sdílí soubor do první úpravy,
        pak je vlastní. Později při uložení nabídka „Tato strana je i ve zpěvnících X a Y
        - použít úpravu i tam?“
      - Řádek strany v editoru zpěvníku: náhled vlevo je jen náhled STRANY (lupa ukáže
        stranu, ne holý obrázek - na šířku si ji jinak nejde představit), i u navržené;
        prázdná strana ikona prázdné strany. Vpravo vedle ✕ ikonová tlačítka (text
        v nápovědě): obrázek (nahrát/vyměnit) a tužka (upravit v editoru stran), u všech
        stran. Šipka výš na stejné vodorovné jako ✕. Pod seznamem „+ Přidat stranu“
        a „nebo navrhnout v editoru“ (nová strana na konec, rovnou do editoru).
        Ikony od Aleše: edit_page, image_add, image_sad (prázdná strana). Šipky výš/níž a ✕
        zatím text - až budou move_up/down a remove_page, vyměnit.
      Hotovo 16.-18. 11.: výběr, co upravovat (`static/js/vyber-strany.js`, vzhled
      v `okna.css`): zpěvník jen z Mých zpěvníků (ani admin ne Naše zpěvníky - ty upraví
      z editoru zpěvníku), pak mřížka stran a Nová strana. Odkaz Editor strany v liště vede
      na vlastní stránku `/editor-strany`, kde je výběr panelem ve stránce (Aleš 18. 11.:
      okno přes cizí stránku nechtěl); „Jiná strana…“ v editoru stran ho otevře jako okno. Pokusná
      stránka bez zpěvníku je pryč (18. 11.), test editoru jede nad stranou zpěvníku.
      Odchod z editorů sjednocený (odkaz uvnitř webu = okno aplikace, odchod z webu =
      upozornění prohlížeče). 18. 11.: všechny prvky (i rámeček s textem) jdou posunout
      i celé mimo stranu - do šířky strany za plátnem; editor stranu neořezává, okolí jen
      zašedí (`.ps-mimo`), čtečka a obrázek ořezávají, vektorové PDF vynechá slova, akordy,
      obrázky a náplasti celé mimo stranu (po slovech, nic se neposune). Strana nemusí mít
      žádný rámeček (schéma `prvek*`, sken bez povinného rámečku).
      18. 11.: strana bez protějšku (první, poslední) je i ve dvojstraně jedna strana;
      „+“ ve spodní liště = nová strana za upravovanou; v editoru zpěvníku ikona obrázku
      u naskenované strany (tužka u navržené), pořadí akcí tužka / Nahradit stranu
      obrázkem / Duplikovat / ✕, náhled má nápovědu „Náhled“; duplikát strany kopíruje
      i písně (jako nové písně se stejným názvem); v Mých zpěvnících klik na název otevře
      nabídku (do čtečky vede obálka).
      Hotovo 24. 11.: **nové rozložení editoru stran** (Aleš: „navrhni od základu, ať je to
      jednoduché, intuitivní a profesionální“; dva návrhy agentů - Office a Canva - sloučené):
      hlavička (zpěvník, ‹ Strana N levá/pravá ›, +, Jiná strana… | Zpět/Znovu | stav uložení,
      zkratky, schovat panel, Náhled, Uložit), vlevo svislá lišta nástrojů (Výběr, Text, Akord,
      Obrázek, Náplast; zástupné Tvary a Import), nad stranou kontextová lišta podle výběru
      se štítkem, co se upravuje (text / akord / obrázek / podklad / náplast / nový rámeček),
      vpravo panel jen s nastavením celé strany (Styly, Akordy, Strana; jde schovat), dole
      stavový řádek (co je vybrané a jak s tím pracovat, varování, jedna strana / dvojstrana,
      přiblížení). Zapnutý nástroj: modrý štítek nad stranou s × a rámeček plochy. Nové:
      Duplikovat (Ctrl+D), nabídka na pravé tlačítko u obrázku a náplasti, Ctrl+S, okno
      Ovládání a zkratky (místo záložky Ovládání), zástupná tlačítka „připravuje se“
      (Tvary, Import písně z webu/ChordPro, Oříznout obrázek, Diagramy akordů, ChordPro,
      Vodítka a mřížka, Šablona zpěvníku, Pozadí strany). Panel se už sám nepřepíná.
      Po Alešově zkoušení (24. 11.): po otevření a po kliku na prázdné místo / Esc není nic
      vybrané (dřív držel ProseMirror první prvek - náplast - a štítek ukazoval Náplast);
      číslo strany je prvek jako ostatní (klik vybere, úpravy v kontextové liště, plovoucí
      náhled dvojstrany místo statického v panelu; tlačítko Číslo v levé liště zapne
      číslování a číslo vybere, Vypnout číslování u vybraného čísla); s nástrojem Náplast rámečky a obrázky
      na myš nereagují; nástroj Text přejmenovaný na „Nový text“ (vkládá rámeček).
      25. 11.: Náplast umí i elipsu (36 bodů, se Shiftem kruh) a trojúhelník - místo zvláštních
      Tvarů (Aleš: rozšířit náplast); záložka Strana v panelu zrušena, formát je v liště při
      „nic nevybráno“ (klik na prázdnou stranu, štítek Strana) se zástupnými Pozadí a Vodítka.
      Později 25. 11.: **náplast jako v Canvě** - klik nástrojem Náplast na náplast (i pod
      textem) ji vybere, nekreslí novou; vybraná má 8 úchytů velikosti (táhnou v osách
      náplasti i otočené, roh se Shiftem drží poměr), kolečko na otočení (Shift po 15°,
      u pravého úhlu se přichytí, pole Otočení v liště; schéma: `otoceni` u tvaru, čtečka
      i PDF ho kreslí) a mnohoúhelník (volný tvar, trojúhelník) táhnutelné body - dvojklik
      bod odebere, dvojklik na okraj přidá. Úchyty vybrané náplasti mají přednost i pod
      textem. **Přidat stranu** (+ v hlavičce) je nabídka: za tuto / na konec, prázdná /
      s ukázkovou písní / kopie vybrané strany, počet; strany vzniknou hned na serveru, editor
      otevře první, bez ptaní na uložení (rozdělaná úprava zůstane jako při listování).
      I /editor-strany/nova stranu založí hned při otevření - „duch“ nové strany zmizel.
      Prázdná strana je opravdu prázdná (jeden prázdný rámeček), ne ukázková píseň.
      Souběžné ukládání se řadí za sebe a otisk je z okamžiku odeslání (úprava během
      ukládání dřív vypadala jako uložená). Záložka Zpětná vazba je poloprůhledná vrstva,
      nic neodsouvá.
      Ještě 25. 11.: **listování dole** - šipky, číslo strany, Přidat stranu (nabídka se
      otevírá nahoru), Jiná strana… uprostřed spodní lišty; vpravo Formát A5/A4, dvojstrana,
      přiblížení. Hlavička jen zpěvník, Zpět/Znovu, uložení. **Otočení a 8 úchytů i pro
      text a obrázky** (obrázek jen 4 rohy - drží poměr, se Shiftem volně), kolečko je
      teď pod prvkem; do otočeného rámečku jde psát; PDF otočený text a obrázek kreslí
      (`rotate` u drawText/drawImage, změří se neotočené), akordy se měří neotočené,
      tažení akordu v otočeném rámečku jde v jeho osách, ale bez přichycení k jinému
      znaku. Pole Otočení je v liště prvku (v textu pod 1400 px schované - lišta by se
      zalomila). **Zámek** (`zamceno` u všech prvků): v liště prvku, v nabídce na pravé
      tlačítko, na zamčeném prvku znak zámku (klik odemkne); zamčený se nehne, nemá
      úchyty, nejde smazat (Delete, ×, Smazat všechny ho vynechá), text v rámečku jde psát
      dál, duplikát je odemčený. **Šrafování náplastí** v editoru (bílá na bílém), kreslení
      nové náplasti zruší dosavadní výběr, ikona volného tvaru konkávní.
      Hotovo 23. 11.: **vrstvy jako všude jinde** (Aleš: režimy podle nástroje nechtěl -
      „finiky“). Každý prvek má `z` (schéma 3), vyšší leží výš, při shodě pořadí
      v dokumentu. Pořadí uzlů záměrně vrstvou není - je to pořadí čtení (číslování slok
      napříč rámečky, hledání, ChordPro, zlomy). Sken je `podklad`: vždy vespod, klik ho
      nechytí (jen Alt+klik), jde smazat. Příkazy Do popředí / O vrstvu výš / O vrstvu
      níž / Do pozadí v nabídce Pořadí v horní liště (ikona vrstev ▾; Aleš: obecné úpravy
      všech prvků nahoru, vpravo jen věci pro vybraný prvek nebo nástroj - formátování
      textu zatím zůstává nahoře jako ve Wordu, kontextová lišta jako v Canvě možná
      později); u obrázku a náplasti i Ctrl(+Shift)+↑/↓. Lišta je při 1920 px na jednom
      řádku jen o 1,5 px (popisek zpěvníku vlevo se jinak zalomí). O vrstvu výš/níž přeskakuje prvky, které
      se s tímhle nepřekrývají. Nový prvek nahoru, nová náplast pod nejnižší text.
      Alt+klik vybere prvek pod vybraným (cyklí dolů, i podklad) a takhle vybraný obrázek
      nebo náplast jde táhnout i pod jiným prvkem (jen po Alt+kliku - jinak by tažení
      přes text posunulo náhodou vybraný prvek). Strany schématu 2 převede editor
      i čtečka při načtení (`dokumentZeZdroje`), vzhled zůstane. PDF kreslí prvky podle
      vrstev (text po rámečcích). Před/Za textem u obrázků zrušené. Ukázka: rámeček písně
      jen na výšku textu.
      Hotovo 11. 11.: **dvojstrana s úpravou obou stran** - jedno plátno (jeden dokument,
      prvky pravé strany s x + šířka strany), přesun prvků přes hřbet, text vyjmout/vložit,
      společné Zpět; při uložení a v konceptech se dokument rozdělí podle středu prvku
      (prázdná strana dostane prázdný rámeček), ukládá se jen změněná strana. Obrázek
      a náplast přes hřbet se uloží na obě strany (každá ořízne svou část), při
      otevření dvojstrany se spojí zpět v jeden prvek; rámeček s textem podle středu.
      Při uložení dvojstrany s přesahy přes hřbet okno: Zachovat na obou stranách / Oříznout
      (jen strana podle středu) / Zrušit - pro obrázky, náplasti i textové rámečky. Kopie
      rámečku na straně, kde nemá střed, má `presah: true`: vykreslí se, sloky nepočítá
      (značky nese pevně v `znacka` odstavců), v samotné straně je jen k vidění (upravuje
      se ve dvojstraně). **Až bude hledání v textech a export do ChordPro: rámečky
      s `presah` přeskočit** (jinak je text dvakrát). Ve vektorovém PDF je text kopie
      zatím obyčejný text - hledání v PDF ho najde na obou stranách. Sloky se
      číslují po stranách. Jen u uložené strany s protější stranou stejného formátu (jinak
      protější strana k náhledu jako dřív); přepnutí režimu stránku znovu načte. Panel
      (styly, akordy, formát) platí pro obě strany, číslo strany má každá své. Listování
      po dvojstranách.
      Hotovo 11. 11. (ze schránky): duplikovat stranu (ikona clone vedle tužky - kopie za
      blok, bez písní, sdílí neměnnou verzi; úprava jedné dá novou verzi jen jí); místo
      štítku „navržená“ jen malá ikona tužky v rohu náhledu; s nástrojem Náplast všude
      křížek (nad obrázkem nehýbe); u vybrané náplasti i „Smazat všechny (N)“; image_add
      bez bílých vrstev (Aleš ji předělal). Edit_page má záměrně stejnou ikonu jako
      Upravit zpěvník.
      Hotovo: 5b. náplast jako nástroj (11. 11., `static/js/strana/naplast.js`): tlačítko
      zapne/vypne (Esc), obdélník (klik = 8×4 mm, tah = podle tahu, bez nejmenší velikosti)
      a volný tvar (klikání body; uzavře klik na první bod, dvojklik nebo Enter). Uzel tvar
      má `body` (mnohoúhelník v podílech obdélníku kolem), kreslí se SVG; bez lišty, jen
      obrys - při zapnutém nástroji obrys všech náplastí. PDF: vektorová cesta.
      Hotovo: 4b. listování dole vpravo vedle přiblížení (‹ číslo strany ›, číslo jde napsat
      jako ve čtečce) a přepínač jedna strana / dvojstrana (11. 11.). Dvojstrana ukáže
      protější stranu (rozdělanou z prohlížeče, uloženou, obrázek nebo prázdnou), klik ji
      otevře k úpravě. **Otevřené:** upravovat obě strany dvojstrany naráz (dva editory
      na jedné stránce - větší přestavba navrh.js). Uložit vpravo nahoře je nenápadné -
      zvýraznit později.
      Hotovo: 5. obrázková strana a náplast (11. 11.): sken se otevře jako obrázek za textem
      přes celou stranu (vystředěný) + malý textový rámeček; uložením je z ní navržená strana,
      sken zůstává v `navrh_obrazky` (smazaný sken se po uložení uklidí). Uzel `tvar`
      (náplast: x, y, w, h, barva) - nad obrázky za textem, pod textem; v PDF vektorový
      obdélník. PDF pozná typ obrázku z obsahu, WEBP/GIF převede na PNG.
      Hotovo: 4. listování a koncepty (11. 11.): vlevo v liště zpěvník a ‹ výběr strany ›
      (obrázkové strany zašedlé), rozdělané strany v localStorage (`navrh-koncept:<zpěvník>:
      s<id>|n<za>`, s verzí, ke které vznikly - jiná verze → otázka), označené „•“;
      výstraha u Uložit s nápovědou; Uložit → Uložit všechny / Uložit jen tuto / Zrušit
      (ostatní se uloží ze zdroje, bez otevírání); odchod → Uložit vše a odejít / Odejít bez
      uložení (koncepty zahodí). Později: svitek a dvojstrana.
      Hotovo: 3. řádek strany (11. 11.: náhled jen zvětší, lupa = list A5 s obrázkem nebo
      stranou z textu; ikony obrázek/tužka vedle ✕ - ikony zatím ZÁSTUPNÉ edit_page.svg
      a image_add.svg, empty_page.svg z nepouzite/; tužka u obrázkové strany zašedlá do
      kroku 5; na telefonu se akce zalomí pod popis; „nebo navrhnout v editoru stran“).
      Hotovo: 1. pojistka (11. 11.), 2. stránka editoru stran (11. 11.: `/editor-strany/<id>`
      a `/nova?zpevnik=&za=`, Uložit přes `/api/navrh/strana` se `strana_id` nebo
      `zpevnik`+`za` - verzi rovnou připojí, novou stranu vloží; doprostřed pokračující
      písně ne; obrázková strana zatím 400 / přesměrování). Rám (iframe) je pryč.
      **Postup**: 1. pojistka na serveru, 2. stránka editoru stran (bez rámu), 3. řádek
      strany v editoru zpěvníku, 4. listování a záloha, 5. obrázková strana + náplast,
      6. dokončení exportu a nasazení, 7. „použít i v ostatních zpěvnících“, odkaz v liště.
      - [ ] **ukázková píseň** (Aleš 25. 11.: „hrozné, jak je to generované“) - vyměnit
        ukázkovou píseň nové strany i ukázky pro neprémiové (`ukazkovyDokument`, text „U ohně“)
        za skutečně napsanou píseň s rozumně rozmístěnými akordy; vybrat s Alešem (autorská
        práva - vlastní text nebo lidová).
      **Nálezy z používání** (11. 11.):
      - [X] editor stran: lištička pro tažení vybraného rámečku je o ~2 px užší než jeho
        modrý obrys (má šířku rámečku bez obrysu)
      - [ ] číslování slok se nastavuje u každé strany zvlášť - po úpravě u jedné písně má
        další jiné. Uložitelné „modely“ číslování (jako styly v knihovně účtu), ať jde
        číslování v celém zpěvníku sjednotit
      - [ ] duplikovat navrženou stranu (novou píseň ve stejném formátu) - s tím počítá
        i rozhodnutí o stylech (grafika se převezme duplikováním)
      - [X] editor zpěvníku: nad navrženou stranou je kurzor lupa (náhled), má být
        tužka / úprava - klik ji otevře k úpravě, ne ke zvětšení
      - [X] editor zpěvníku: štítek „navržená“ na náhledu strany je mírně mimo střed

      - **Zpětná vazba z testu Claudem v Chromu (8. 12.)** - Aleš schválil všechno kromě
        snímku obrazovky bez dotazu prohlížeče a editoru stran na telefonu:
        - [X] velikost písma ve stylu: po první číslici pole ztratí fokus, styl dostane 1 pt
              (min 5 se nehlídá) - rozbije text na všech stranách se stylem
        - [X] Zpět po vložení akordu nechá prázdný akord a výběr „Akord“ (vložení = 2 kroky)
        - [X] lišta nad stranou se po potvrzení akordu zalomí (45 → 81 px na 1126 px), strana
              poskočí a další klik trefí jiný řádek
        - [X] Akordy slok v panelu: „Doplnit“ se na místě změní na „Smazat“ - dvojklik smaže
        - [X] akordy prvního řádku sloky po refrénu se dotýkají textu nad ní - není chyba:
              Claude psal sloku hned za refrén bez prázdného řádku (každý řádek je odstavec)
        - [X] záložka Zpětná vazba je pod oknem editoru zpěvníku (z-index)
        - [X] texty neosobně: „Klikni nebo přetáhni…“ (editor zpěvníku), „Vyberte…“ (editor stran)
        - [X] vykání i tykání na celém webu přepsané neosobně (stránky účtu, e-maily, hlášky)
        - [X] kopie zpěvníku: „(kopie 2)“ místo „(kopie) (kopie)“
        - [-] ~~Zpět i pro změny stylů~~ - Aleš nechce (8. 12.)
        - [X] píseň navržená v editoru stran do obsahu: panel Píseň (přidat, přejmenovat,
              odebrat; předvyplní Název/Autor) a dotaz při Uložit strany bez písně
        - [X] zapamatovat přiblížení při listování stranami
        - [X] odkaz „‹ Zpěvník“ v editoru stran: zpět tam, odkud uživatel přišel (výběr v liště)
        - [X] zamčené prvky propadají (obrázky a náplasti): klik projde skrz, Alt+klik vybere, přes ně jde přidávat
              (Aleš 8. 12.); podklad (sken) = obyčejný zamčený obrázek - teď s ním po
              Alt+kliku nejde nic dělat. Zamčený textový rámeček propadat nemá (Aleš 8. 12.: text jde psát dál)

      - **Druhý test Claudem v Chromu (8. 12., část běžela na starém serveru)** - roztříděno:
        - [X] odchod s jen změněnou písní: „Neuložené změny jsou na stranách .“ (prázdný seznam)
        - [X] selže jen uložení písně → hláška „Strana se neuložila“, i když strana uložená je
        - [X] zbytky tykání/vykání: „Vyber zpěvník“ (Hledat, čtečka), „přátelé budete“,
              „Možná znáte“, „nemáte“ (smazání účtu), „Nahrávám/Ukládám“, „Připravuji soubor“
        - [X] Hledat: štítky „(shared)/(private)“ anglicky
        - [X] Hledat: po Zpět z písně zůstane hledaný text v poli, ale filtr neplatí
        - [X] Stáhnout → vlastní rozsah: vypnuté „Připravit“ vypadá jako zapnuté
        - [X] odkaz zpět ze strany založené přes Nový zpěvník… vede do Mých zpěvníků, ne do výběru
        - [X] kontrola rozsahu stran v okně Stáhnout vracela 400 (červené řádky v logu) → 200
        - [X] dialog s přesahy mimo stranu je zbytečně dlouhý - stačí říct, že se prvek zachová
              na obou stranách, nebo jen na té, kde je ho víc (Aleš, ruční poznámka)
        - [X] varování „cizí zpěvník“ se ptá znovu po každém přechodu na jinou stranu → Aleš:
              zaškrtávátko „Pro tento zpěvník se už neptat“ (i u dotazu na píseň; localStorage);
              v textu přezdívka místo e-mailu a „1 další spoluautor“ místo „další (1)“
        - [X] Stáhnout → chyba rozsahu: červeně u pole Strany, velké písmeno, všechny chyby naráz
              (+ „Zpěvník končí stranou N“ u čísel za koncem)
        - [X] sdílení: zrušit čekající pozvánku (vlastník a odesílatel; odebrat spoluautora už
              šlo - Ukončit společné úpravy); hláška zmizí při psaní; menu karty se zavře
        - [-] Moje zpěvníky: název na kartě vycentrovaný - není chyba, krátký název je na
              středu záměrně, dlouhý vyplní šířku (Aleš správně: jde o délku, ne o obálku)
        - [ ] nápad: barevná obálka bez obrázku by mohla nést název zpěvníku
        - [ ] lišta: aktuální stránka zvýrazněná není („Naše zpěvníky“ jsou zvýrazněné záměrně
              jako důležité, Aleš 8. 12.)
        - [X] Hledat: tlačítka Přidat/Odebrat mají pro čtečku název písně (popisek „Přidat“
              a zaškrtávátka s textem tam už byly - Claude se tu spletl)
        - [ ] Hledat: po přidání písně do zpěvníku žádné potvrzení a smaže se hledaný text
        - [-] akord na prvním řádku pod modrou lištou rámečku: změřeno 1 px při 62 % - nechat
        - [X] pruh „Začít ze šablony“ zakrýval lištu vybraného rámečku → přilepený k hornímu
              kraji plochy a nižší (dole by zakrýval číslo strany)
        - [ ] nápad: ve stavovém řádku editoru stran napovědět Alt+klik nad zamčeným prvkem
        - [-] přidání přítele i pozvánka prozradí, jestli e-mail má účet - Aleš: nechat (8. 12.)
        - ověřeno, není chyba (starý server): Přidat píseň padá / panel Píseň chybí / POST
          …/pisne 404; „Můj zpěvník (kopie)“ dvakrát; „Klikni nebo přetáhni“ v okně zpěvníku

      - **Třetí test Claudem v Chromu (8. 12., zase částečně starý server)** - roztříděno:
        - [X] čtečka při 1126 px: pravá strana dvojstrany 7 px pod přepínačem režimu (z 1. kola,
              tehdy přehlédnuté) → dvojstrana se vejde mezi tlačítka
        - [X] cizí zpěvník u spoluautora: „a 1 další spoluautor“ počítal i jeho samotného
        - [X] Zrušit pozvánku: po zrušení skočí další tlačítko pod kurzor → 700 ms prodleva
        - [X] zkratky v editoru stran na Macu ⌘ místo Ctrl (nápovědy, nabídky, Znovu ⌘⇧Z)
        - [X] Uložit jako šablonu: výchozí název „Šablona N“ místo názvu zpěvníku
        - [X] editor zpěvníku: chybná barva (#zzz) a číslo první strany (-5) se tiše zahodily
              → červeně u pole, Uložit nejde; ↑ u prvního a ↓ u posledního bloku vypnuté
        - [X] neověřený e-mail: Přidat zpěvník / Duplikovat / Stáhnout / Tisk to řeknou hned
        - [X] okno Sdílet: kopie vzniká při přijetí (věta v popisu volby; záměr modelu Pozvanka)
        - [X] čtečka → přidat píseň: „(sdílený)“ u zpěvníku jako v Hledat
        - [-] dvojstrana v editoru stran při 70-90 % „nejde posunout“ - jde (kolečko/trackpad
              do strany); tažením plochy ne → nápad níž
        - [-] Esc v editoru zpěvníku s fokusem na ↑/↓ nejdřív zavře nápovědu - záměr
        - [-] veřejná píseň bez vysvětlení, proč nejde přejmenovat - nápověda při najetí už je
        - [ ] Tab v poli akordu skočí na další akord, Claude čekal další slabiku k vložení
        - [ ] Hledat: legenda k barvám řádků (barva zpěvníku); formulář jen přes 2/3 šířky;
              záložka Zpětná vazba překrývá poslední sloupec (~1150 px)
        - [ ] lišta se schová do hamburgeru už při ~1150 px, i když by se vešla - ověřit
        - [ ] úchyt otočení rámečku leží přes lištu sousedního rámečku (Píseň ve dvou sloupcích)
        - [ ] nápad: posouvání plochy editoru stran tažením (mezerník + tah)
        - [ ] k rozhodnutí: náplast je výchozí bílá - na bílé straně po odznačení neviditelná
              (tečkovaný obrys jen v editoru? barva pipetou z místa pod ní?)
        - [ ] k rozhodnutí: čtečka/Hledat → přidat píseň zkopíruje celou stranu, ale do obsahu
              jen tu jednu píseň (Malá chajda na téže straně chybí) - přenést všechny písně
              strany, nebo se zeptat?
        - [ ] po přidání písně do zpěvníku (čtečka, Hledat) žádné potvrzení; v obsahu čtečky
              chybí znak, že píseň už ve vlastním zpěvníku je
        - [ ] k rozhodnutí: řazení zpěvníků jen za úchyt ≡ (objeví se po najetí) - táhnout
              za celou kartu?
        - [ ] ukázka editoru stran pro účty bez prémia: jak prémium získat (odkaz/kontakt)
        - ověřeno, starý server: Zrušit pozvánku chybí, menu pod oknem, „(private)“ a filtr
          v Hledat, potvrdCiziZpevnik is not a function

      - **Čtvrtý test Claudem v Chromu (9. 12.)** - Aleš rozhodl (9. 12.):
        - [X] souběžná úprava téže strany (dvě záložky, spoluautoři) tiše přepsala práci →
              uložení posílá verzi (`puvodni`), při střetu dotaz Přepsat / Zahodit a načíst
              novější / Zrušit; rozpracované strany z listování se při střetu neptají
              (koncept zůstane a zeptá se po otevření)
        - [X] brožura: „14 listů“ byly strany A4 - listů je 7 (oboustranně), + kolik
              prázdných stran se doplní na násobek čtyř
        - [X] Odstranění účtu: vykání („Chystáte se“, „opište“), tlačítko červené a vypnuté,
              dokud opsaný e-mail nesedí; totéž „opište“ ve správě uživatelů a hlášky serveru
        - [X] změna hesla: prázdná pole, pravidla a shoda hlídané už ve formuláři, chyba u pole;
              prázdné současné heslo se nepočítá do ochrany proti hádání
        - [ ] lišta editoru stran poskakuje i mimo nástroj Akordy (1 ↔ 2 řádky podle výběru).
              Zkoušeno 9. 12. „nezmenšovat“: vyšší lišta schová spodek strany, přepočet
              celé strany zase posune vše pod kurzorem - vráceno. Řešení: lišta se
              nezalamuje (co se nevejde, do nabídky „…“) - větší úprava
        - [X] brožura z okna Tisk se přenášela do Stáhnout
        - [X] obsah čtečky: popisky stran bez písně (Úvod, Osmisměrka) jako položky, prázdný
              obsah s textem „Zpěvník zatím nemá žádné písně“
        - [X] nápověda „Vložit sem stranu“ visela přes nabídku
        - [X] lišta webu: aktuální stránka podtržená; Naše zpěvníky dál s rámečkem (Aleš)
        - [X] krátké potvrzení po akci (window.potvrzeni): přidání písně (Hledat, čtečka) se
              Zpět, uložení přezdívky; pořadí zpěvníků bez potvrzení - přesun je vidět
        - [-] číslo strany 999 ve čtečce, potvrzení Vypnout číslování, Ukázková strana mezi
              vlastními šablonami, ovládání čtečky při přiblížení - nechat (Aleš 9. 12.)
        - [-] okno Šablony se po smazání zavře - nepodařilo se zopakovat (zůstává otevřené)
        - [ ] úvodní stránka s obsahem (pokračovat ve čtení, pozvánky, poslední strany) -
              později, nejdřív návrh (Aleš)
        - [ ] záložka Zpětná vazba na telefonu do nabídky účtu (Aleš souhlasí)
        - [ ] lišta webu se schová do hamburgeru už kolem 1150 px - `.navbar .right` má
              padding-right 100 px kvůli šipce na skrytí lišty
        - [ ] drobnosti: malý náhled levá/pravá překrývá název písně; Náhled ve dvojstraně
              ukazuje jen jednu stranu; sjednotit „+ Přidat stranu“ s „+“ mezi stranami;
              miniatura obálky v editoru zpěvníku místo názvu souboru

### Rozpoznání akordů na skenu (navazuje na volné akordy)
Sken písně projde rozpoznáním textu, najdou se akordy (krátká slova jako G, Ami, D7 nad
řádky) a nabídnou se volné akordy s podkladem přes ně - autor je jen odsouhlasí nebo
opraví. Samostatný projekt; až po volných akordech a kapátku (10. 12. 2026).

## Rucne pridane - pokud tohle cte llm, prepis todo pod timto nadpisem do spravne kategorie
