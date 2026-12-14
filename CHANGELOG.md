# Novinky

Co přinesla která verze Digitálního zpěvníku. Píše se pro uživatele - co je nového
a co se opravilo, ne jak je to udělané. Ze souboru se skládá stránka /novinky
(backend/verze.py), proto drží pevný tvar:

- nadpis verze `## 3.1.0 · 12. 1. 2027` (číslo · datum vydání), nejnovější nahoře;
- pod ním volitelně jedna věta shrnutí a odrážky s novinkami;
- číslo: první číslo velká změna toho, co web je, druhé nová funkce, třetí jen
  opravy. Tečka u účtu svítí jen u verzí s novou funkcí (x.y.0).

Verze před 3.0.0 se číslovaly zpětně podle velkých milníků v historii projektu
(značky v0.1.0 až v2.3.0 v gitu).

## 3.13.1 · 14. 12. 2026

- Editor stran: ručně nastavené přiblížení vydrží jen listování stranami. Nová strana,
  jiný zpěvník nebo obnovení stránky začnou na „Celá strana“, takže se strana na velké
  obrazovce vejde celá.

## 3.13.0 · 14. 12. 2026

- Editor stran: výběr obdélníkem podle směru tahu. Doprava vybere jen prvky celé
  uvnitř, doleva i ty, kterých se obdélník dotkne (obdélník je pak čárkovaný).
- Strana se skenem zabírá méně místa: sken se počítá jen jednou (dřív podruhé uvnitř
  PDF strany) a uložení upravené strany už nestojí na den celou stranu navíc.
  Přepočítalo se i u stran uložených dřív.

## 3.12.0 · 14. 12. 2026

- Čtečka si pamatuje stranu: obnovení stránky ani návrat do zpěvníku už nezačnou
  na obálce a adresa s číslem strany jde poslat dál jako odkaz na píseň.
- Editor stran:
  - Klik na prázdné místo textového rámečku vybere obrázek nebo náplast pod ním,
    stejně jako v prezentačních programech. Kurzor myši to ukáže předem.
  - Strana s nadpisem bez písně při uložení nabídne píseň z nadpisu a autora
    a jedním klikem ji přidá do obsahu.
- Upozornění v Mých zpěvnících, když na účet přejde vlastnictví společného zpěvníku
  a když ze společného zpěvníku odejde člen.

## 3.11.1 · 14. 12. 2026

Opravy podle podrobného proklikání webu.

- Editor stran:
  - Tab v textu už nepřeskočí na tlačítko Smazat rámeček.
  - Nabídka pravého tlačítka pracuje vždy s prvkem, na kterém se otevřela.
  - Zalomená lišta nahoře už stranou nepohne.
  - Stav „Neuložené změny“ se ukáže hned a po Zpět až na uloženou verzi se vrátí „Uloženo“.
  - Ctrl/⌘+S funguje i z polí v liště a panelu.
  - Šablona na straně s textem se nejdřív zeptá.
  - Dvojí Enter za refrénem začne další sloku.
  - Doplnit akordy počítá slabiky jako Prv-ní nebo krk.
  - Kapátko nabere i barvu písma a akordu.
  - Okno ovládání popisuje volné akordy, náplasti, kapátko a píseň v obsahu.
  - Tmavý motiv má v pravém panelu čitelné barvy.
  - Dlouhý název zpěvníku v hlavičce se zkrátí.
  - Dotaz „Na straně není píseň“ se na nové straně ptá vždy.
- Hledání:
  - Strana hledá přesné číslo nebo rozsah (např. 10-15).
  - Filtry vydrží přidání písně i návrat zpět.
  - Prázdný výsledek ukáže hlášku.
- Zpětná vazba: Enter dělá nový řádek, odesílá se Ctrl/⌘+Enter.
- Neexistující adresa ukáže českou stránku s odkazy do zpěvníků.
- Přihlášení a registrace:
  - Popisky polí jsou přístupné.
  - Pravidla hesla svítí červeně až po začátku psaní.
- Vlastnictví zpěvníku jde předat jen účtu s ověřenou adresou.
- Nový zpěvník bez názvu dostane název, který ještě v Mých zpěvnících není.
- Opravené chybové hlášky polí v Upravit zpěvník.
- Nápovědy už nezůstávají přes otevřené nabídky.
- Ve Správě:
  - Čitelný řádek s verzí.
  - Záznam zásahů s přehlednými jmény.
  - Iniciály místo nenačtené fotky.
- Opravené texty a pomlčky na mnoha místech.

## 3.11.0 · 10. 12. 2026

- Volné akordy v editoru stran: akord, který nepatří k žádnému písmenu a leží kdekoli
  na straně. S nástrojem Akord se vloží klikem mimo text, tažením přes starý akord na
  skenu i s podkladem, který ho zakryje. Transponuje se s ostatními akordy a řídí se
  jejich vzhledem. Při posouvání se přichytí na výšku ostatních, více vybraných srovná
  Zarovnat na výšku.
- Kapátko u každé barvy v editoru stran: lupa se zvětšenými pixely, barva se nabere
  přímo ze skenu (průměr malé plošky, ať zrnitost papíru nevadí).

## 3.10.0 · 10. 12. 2026

- Správce si může Náš zpěvník zkopírovat mezi Moje zpěvníky (ve správě Našich
  zpěvníků: ▾ → Kopie do Mých zpěvníků). Veřejný zpěvník se nezmění.
- Obsah ve čtečce: nad nadpisem Obsah už při posouvání neprosvítají řádky.

## 3.9.0 · 9. 12. 2026

- Vlastnictví společného zpěvníku jde předat jinému členovi (Sdílet → Předat
  vlastnictví). Dosavadní vlastník zůstane mezi členy, místo v limitu se nikomu nemění.
- Klik na ikonu sdílení na dlaždici otevře okno Sdílet se seznamem členů.
- V okně Sdílet je jméno vlastníka zarovnané vlevo jako ostatní.
- Účty správců se v seznamech sdílení na dlaždicích zobrazují jako ostatní.

## 3.8.1 · 9. 12. 2026

- Lišta webu: aktuální stránka v rámečku, Naše zpěvníky s jemnou výplní. Odkazy se
  vejdou i do užšího okna, menu se schová až pod ~1120 px.

## 3.8.0 · 9. 12. 2026

Souběžné úpravy bez ztracené práce.

- Když stranu mezitím uložil někdo jiný (spoluautor nebo jiná záložka), editor stran se
  před uložením zeptá: přepsat jeho verzi, načíst ji, nebo zatím neukládat. Dřív se
  starší úprava tiše přepsala.
- Po přidání písně do zpěvníku (Hledat, čtečka) krátké potvrzení s možností Zpět.
- V obsahu čtečky jsou i strany bez písně s popiskem (Úvod, Osmisměrka).
- Lišta webu vyznačuje aktuální stránku.
- Opravy: počet listů u brožury (list A4 nese čtyři strany), formulář změny hesla hlídá
  chyby hned, odstranění účtu jde až po opsání e-mailu.

## 3.7.1 · 8. 12. 2026

Opravy podle dalšího zkušebního proklikání.

- Editor zpěvníku: chybná barva obálky nebo číslo první strany se ukáže červeně u pole
  a zpěvník se s ní neuloží (dřív se tiše zahodila). Šipky ↑ u první a ↓ u poslední
  strany jsou vypnuté.
- Bez ověřeného e-mailu řekne Přidat zpěvník, Duplikovat, Stáhnout i Tisk hned, že to
  zatím nejde - ne až po vyplnění celého okna.
- Editor stran na Macu ukazuje zkratky s ⌘. Nová šablona dostane název „Šablona N“.
- Čtečka: dvojstrana na menší obrazovce už nezajíždí pod tlačítka vpravo.
- Drobnosti: upozornění na cizí zpěvník správně počítá spoluautory, rušení pozvánek
  dvojklikem nezruší dvě, okno Sdílet říká, kdy kopie vzniká, výběr zpěvníku ve čtečce
  označí sdílené.

## 3.7.0 · 8. 12. 2026

Méně opakovaných dotazů a pozvánky jde vzít zpět.

- Dotaz na stranu bez písně a upozornění na cizí zpěvník mají volbu „Pro tento zpěvník
  se už neptat“.
- Čekající pozvánku ke sdílení jde zrušit - třeba při překlepu v adrese.
- Stažení zpěvníku: chybný rozsah stran se ukáže červeně u pole, všechny chyby naráz,
  a okno řekne, kde zpěvník končí.
- Kratší dotaz u prvků přes hřbet dvojstrany.
- Opravy: odchod z editoru stran se změnou jen v písni, štítky v hledání česky, hledání
  po návratu zpět, zbylé osobní texty, pruh šablon už nezakrývá vybraný rámeček,
  nabídka zpěvníku se při Sdílet zavře.

## 3.6.0 · 8. 12. 2026

Píseň na straně přímo z editoru stran.

- Panel Píseň v editoru stran: píseň na straně jde přidat, přejmenovat nebo odebrat -
  je pak v obsahu zpěvníku a v hledání. Nová píseň převezme název a autora z textu
  strany.
- Uložení strany bez písně se zeptá, jestli ji nepřidat.
- Texty na celém webu jsou neosobní - bez tykání i vykání.

## 3.5.0 · 8. 12. 2026

Zamčené prvky nepřekážejí.

- Zamčený obrázek a náplast jsou pro klik průhledné: klik projde skrz, výběr obdélníkem
  i nástroje fungují přes ně. Vybírá je Alt+klik.
- Sken strany je obyčejný zamčený obrázek - po odemčení jde posunout, zvětšit, smazat
  nebo duplikovat.
- Ručně nastavené přiblížení vydrží listování stranami.
- Strana otevřená přes Editor strany v liště se odkazem zpět vrátí do výběru stran,
  ne do editoru zpěvníku.

## 3.4.2 · 8. 12. 2026

Opravy v editoru stran podle zkušebního proklikání.

- Velikost písma a další čísla ve stylu jdou napsat celá - pole už po první číslici
  neztratí kurzor. Hodnota mimo rozsah (třeba 1 pt) se opraví na nejbližší povolenou.
- Zpět po vložení akordu ho odebere celý, bez prázdného rámečku.
- S nástrojem Vložit akordy už strana v užším okně při psaní akordů neposkakuje.
- Akordy slok v panelu: hned po Doplnit / Smazat jde tlačítko chvíli nestisknout -
  dvojklik akordy hned zase nesmaže.
- Záložka Zpětná vazba jde použít i nad otevřeným oknem (třeba editorem zpěvníku).
- Další kopie zpěvníku se číslují: „(kopie 2)“, „(kopie 3)“.

## 3.4.1 · 8. 12. 2026

- Editor stran upozorní před uložením do cizího zpěvníku (sdíleného nebo upravovaného
  správcem), že se změna projeví i u ostatních - stejně jako editor zpěvníku.

## 3.4.0 · 7. 12. 2026

Otáčení a změna velikosti více prvků naráz.

- Kolem vybraných prvků je společný rámeček: rohy je zvětší nebo zmenší ve stejném
  poměru, kolečko pod ním je otočí kolem společného středu (se Shiftem po 15°).
- Písmo zůstává podle stylů - text se do většího rámečku jen jinak zalomí.

## 3.3.0 · 7. 12. 2026

Výběr více prvků v editoru stran.

- Shift+klik přidá prvek k výběru (nebo ho odebere), tažením z prázdného místa jde
  vybrat obdélníkem.
- Vybrané prvky jde naráz přesunout - tažením i šipkami - smazat, duplikovat
  a zamknout. Zpět vrátí celou akci jedním krokem.
- Akordy slok se doplňují a mažou jen v panelu Akordy (bez tlačítka nad slokou).

## 3.2.0 · 7. 12. 2026

Snazší práce s akordy v editoru stran.

- Přetažený akord se přichytí k nejbližšímu písmenu - vždy k tomu, které při tažení
  svítí. Funguje i v natočeném textu. S klávesou Alt zůstane akord u původního
  písmene a jen se posune.
- Doplnění a smazání akordů po slokách je přehledně v panelu Akordy, pro všechny
  sloky strany naráz.
- Nástroj pro akordy se jmenuje „Vložit akordy“ - hotové akordy jde upravit
  a přesouvat i bez něj.
- Opraveno: spojnice akordů se při otáčení textu hýbou s ním.

## 3.1.0 · 7. 12. 2026

Šablony stran v editoru.

- Šablony stran: novou stranu jde začít z připravené šablony - píseň k vyplnění,
  píseň ve dvou sloupcích nebo ukázková strana.
- Vlastní šablony: hotovou stranu jde uložit jako šablonu a použít znovu
  (až deset šablon).
- Prázdné řádky v editoru napovídají šedým textem, co do nich patří.
- Nový zpěvník jde založit přímo z editoru strany, rovnou s první stranou.

## 3.0.0 · 25. 11. 2026

Vlastní strany zpěvníku: editor stran s akordy.

- Editor stran: strana zpěvníku se dá navrhnout od začátku jako v grafickém
  programu - textové rámečky, styly odstavců, písma, obrázky a náplasti.
- Akordy nad textem: vkládají se klikem na znak, dají se posouvat, transponovat
  a zarovnávají se samy, aby do sebe nenarážely.
- Sloky a refrény se samy číslují, číslo strany se kreslí podle pozice ve zpěvníku.
- Prvky jde přesouvat, zvětšovat, otáčet, řadit do vrstev a zamknout na místě.
- Náplast zakryje část naskenované strany (třeba vypálené číslo strany) - obdélník,
  elipsa, trojúhelník nebo volný tvar.
- Dvojstrana: obě protější strany vedle sebe, i s prvky přes hřbet.
- Navržené strany se čtou ve čtečce a jdou do PDF jako ostrý text, který se dá
  hledat a kopírovat.
- Z editoru zpěvníku jde stranu navrhnout nebo upravit, přidat víc stran naráz
  (prázdné, s ukázkou nebo kopie).
- Účty bez prémia si editor vyzkouší na ukázkové straně.
- Zpětná vazba: záložka u okraje stránky pro hlášení chyb a nápadů, i se snímkem
  obrazovky. Pro přihlášené účty.
- Novinky: tahle stránka a číslo verze v nabídce účtu.

## 2.3.0 · 3. 11. 2026

Správa webu pro správce.

- Správa: přehled všech zpěvníků a uživatelů a záznam zásahů správce.
- Vlastní limit místa pro účet, blokování účtů, odhlášení ze všech zařízení.
- Zpěvníky přes limit místa se zamknou; e-mailem přijde upozornění.
- Neaktivní účty: upozornění po roce, smazání po 30 dnech.
- Lišta se na úzkém okně schová pod menu, jakmile se nevejde na jeden řádek.

## 2.2.0 · 27. 10. 2026

Ovládání prstem.

- Strany v editoru i zpěvníky v přehledu jde přetahovat prstem, s rolováním u okraje.
- Hledání písní na telefonu jako kartičky.
- Nápovědy fungují i na dotykové obrazovce.
- Čtečka na telefonu a tabletu: obsah a tlačítka po ruce.

## 2.1.0 · 14. 10. 2026

Sdílení a společné zpěvníky.

- Sdílení přes pozvánky: poslat kopii, nebo upravovat zpěvník společně.
- Přátelé: žádost a potvrzení, pozvánky přátelům na jedno kliknutí.
- Profil s přezdívkou a profilovou fotkou.
- Limit místa podle stran ve zpěvnících, ukazatel zabraného místa.
- Tisk zpěvníku rovnou z webu.
- Pořadí zpěvníků přetažením, přepínač režimů čtečky jako pilulka.

## 2.0.0 · 7. 10. 2026

Zpěvník jako řada stran.

- Nový editor zpěvníku: jedno „Přidat strany“ místo tří tlačítek, strany bez typů.
- Import zpěvníku z PDF nebo ZIP přímo v editoru.

## 1.5.0 · 23. 9. 2026

Rychlejší čtečka a nové stahování.

- Čtečka načítá zmenšené strany, plné rozlišení až při přiblížení.
- Jedno okno pro stažení: rozsah stran, brožura, průběh i dokončení.
- Náhledy obálek v přehledech.

## 1.4.0 · 2. 9. 2026

Účty.

- Registrace s ověřením e-mailu, obnova zapomenutého hesla.
- Panel účtu v liště, odstranění účtu, kontrola síly hesla.
- Vybraný motiv se pamatuje u účtu.
- Ochrana proti hádání hesla.

## 1.3.0 · 19. 8. 2026

Sjíždění a stahování.

- Automatické sjíždění textu ve čtečce.
- Stažení zpěvníku do PDF a ZIP, v barvě zpěvníku.

## 1.2.0 · 12. 8. 2026

Web na telefonech.

- Stránky, čtečka i hledání se přizpůsobí telefonu.
- Přiblížení drží střed pohledu na místě.

## 1.1.0 · 30. 7. 2026

Správa zpěvníků.

- Správce upravuje veřejné zpěvníky z prohlížeče.
- Strany bez písně (úvod, obsah) jako běžné strany, víc písní na jedné straně.
- Obsah ukazuje vytištěná čísla stran.

## 1.0.0 · 12. 11. 2025

První verze na digizpevnik.cz.

## 0.2.0 · 17. 9. 2025

- Vlastní zpěvníky, barevné motivy, barva zpěvníku.

## 0.1.0 · 28. 8. 2025

- První funkční čtečka zpěvníků.
