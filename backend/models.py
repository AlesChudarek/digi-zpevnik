from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin

db = SQLAlchemy()


class Obrazek(db.Model):
    """Jeden obrázkový soubor. Identitou je řádek, ne řetězec s cestou.

    Jmenuje se česky schválně. Jako `Image` přebíral jméno PIL `Image`, protože se
    v `app.py` importuje až po něm - a tiše tím rozbil všechno, co kreslí: export do PDF
    i zmenšování nahraných obrázků nad 2 MB. Tabulka se dál jmenuje `images`.

    Dřív byla identitou obrázku jeho cesta, uložená jako text na šesti různých místech
    (`song_images` a pět sloupců obálek v `songbooks`). Otázka „ukazuje na tenhle soubor
    ještě někdo?" se pak musela ptát šestkrát a porovnávat řetězce, nic nehlídalo, že
    cesta vůbec existuje, a přesun souboru znamenal přepsat šest sloupců.

    Sdílení vychází samo: táž strana ve dvou zpěvnících je dva řádky `strany`, ale
    pořád jeden řádek `images`.

    Kód dál pracuje s `image_path` a `img_path_cover_*` jako s textem - drží to
    vlastnost `cesta_obrazku` níž, takže se kvůli téhle změně nemuselo přepsat 227 míst.
    """

    __tablename__ = "images"

    id = db.Column(db.Integer, primary_key=True)
    cesta = db.Column(db.String, unique=True, nullable=False, index=True)
    # Velikost souboru v bajtech. Z ní se počítá zabrané místo účtu, ať se kvůli každé
    # kontrole nemusí procházet disk. Doplňuje se při zápisu souboru a při startu
    # aplikace u řádků, které ji ještě nemají.
    velikost = db.Column(db.Integer, nullable=True)

    @classmethod
    def ziskej(cls, cesta):
        """Řádek pro danou cestu; když není, založí ho.

        Hledá i mezi ještě nezapsanými objekty v session. Bez toho by dvě strany nahrané
        v jednom požadavku pod stejnou cestou založily dva řádky a unikátní index by to
        shodil až při commitu.
        """
        if not cesta:
            return None
        radek = cls.query.filter_by(cesta=cesta).first()
        if radek is not None:
            return radek
        for cekajici in db.session.new:
            if isinstance(cekajici, cls) and cekajici.cesta == cesta:
                return cekajici
        radek = cls(cesta=cesta)
        db.session.add(radek)
        return radek


def cesta_obrazku(vztah):
    """Vlastnost, která se tváří jako text s cestou, ale sahá na vazbu do `images`.

    Dřív to byl `association_proxy`. Ten ale při přiřazení `None` nezrušil vazbu, nýbrž
    přepsal `cesta` na NULL v samotném řádku `images` - tedy i pro všechny ostatní, kdo
    na tentýž obrázek ukazují. Odebrání jedné obálky tak skončilo na NOT NULL a při
    troše smůly by poškodilo cizí data. Proto vlastní vlastnost: prázdná hodnota ruší
    vazbu, řádku `images` se nedotkne.
    """

    def cti(self):
        obraz = getattr(self, vztah)
        return obraz.cesta if obraz is not None else None

    def zapis(self, cesta):
        setattr(self, vztah, Obrazek.ziskej(cesta) if cesta else None)

    return property(cti, zapis)

class User(db.Model, UserMixin):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String, unique=True, nullable=False)
    password = db.Column(db.String, nullable=False)
    role = db.Column(db.String, default='user')
    # Prokázal uživatel, že mu ta adresa patří? Schválně samostatný příznak, ne další role:
    # role říká, čím uživatel je, tohle jestli je jeho adresa ověřená. Kdyby to byla role,
    # nebylo by po ověření kam ho vrátit.
    email_verified = db.Column(db.Boolean, nullable=False, default=False,
                               server_default='0')
    # Vybraný barevný motiv. Prázdno znamená "nic uloženého" - pak platí volba
    # z prohlížeče. Díky tomu si host i nepřihlášený barvu pořád mění jako dřív.
    theme = db.Column(db.String, nullable=True)
    # Profil. Obojí nepovinné: bez přezdívky se ukazuje e-mail, bez fotky kolečko
    # s iniciálami. `fotka` je jméno souboru v data/profily (čtverec 256 px, WebP);
    # nové jméno při každé změně, takže adresa může být cachovaná natvrdo.
    prezdivka = db.Column(db.String, nullable=True)
    fotka = db.Column(db.String, nullable=True)
    # Pro správu. U účtů z doby před těmi sloupci prázdné - nikdo to tehdy nezapisoval.
    # `posledni_prihlaseni` je ve skutečnosti poslední aktivita: zapisuje ho přihlášení
    # i první požadavek dne (_zapis_aktivitu) - kdo zůstává přihlášený, se nepřihlašuje.
    vytvoreno = db.Column(db.DateTime, nullable=True)
    posledni_prihlaseni = db.Column(db.DateTime, nullable=True)
    # Vlastní limit místa v bajtech, který nastavil admin. Prázdno = výchozí limit.
    limit_mista = db.Column(db.Integer, nullable=True)
    # Zablokovaný účet se nepřihlásí a už přihlášený nesmí nic (before_request v app.py).
    zablokovan = db.Column(db.Boolean, nullable=False, default=False, server_default='0')
    # Zvýšením se zneplatní všechna přihlášení účtu (i trvalá „zapamatovat si mě“):
    # verze je součástí id v relaci (get_id) a load_user v app.py přihlášení se starou
    # verzí odmítne. Flask-Login relace na serveru neeviduje, jinak to nejde.
    verze_prihlaseni = db.Column(db.Integer, nullable=False, default=0, server_default='0')
    # Upozornění na zamčené zpěvníky (flask zamky-upozorni, cron každou hodinu): od kdy
    # je účet souvisle zamčený a kdy dostal poslední e-mail.
    zamceno_od = db.Column(db.DateTime, nullable=True)
    zamky_email = db.Column(db.DateTime, nullable=True)
    # Neaktivní účty (flask neaktivni-ucty): `nemazat` je výjimka nastavená ve správě
    # (testovací účty), `neaktivita_email` kdy odešlo upozornění, že se účet smaže.
    nemazat = db.Column(db.Boolean, nullable=False, default=False, server_default='0')
    neaktivita_email = db.Column(db.DateTime, nullable=True)
    # Novinky: poslední verze s novými funkcemi (x.y.0), kterou účet viděl. Tečka
    # u účtu svítí, dokud není stejná jako nejnovější taková verze (verze.py).
    novinky_videne = db.Column(db.String, nullable=True)
    # Ukázková šablona (obrázek, náplasti, akordy) se přidá jednou - kdo ji smaže, nevrátí se.
    sablona_ukazky = db.Column(db.Boolean, nullable=False, default=False)

    def get_id(self):
        return f"{self.id}:{self.verze_prihlaseni or 0}"

class LoginAttempt(db.Model):
    """Neúspěšné pokusy o přihlášení, kvůli omezení jejich frekvence.

    Ukládá se do databáze, ne do paměti procesu: gunicorn běží ve dvou workerech a
    každý by měl vlastní počítadlo, takže by povolený počet pokusů byl ve skutečnosti
    dvojnásobný. Úspěšné přihlášení své záznamy smaže.
    """
    __tablename__ = "login_attempts"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String, index=True)
    ip = db.Column(db.String, index=True)
    cas = db.Column(db.DateTime, index=True, nullable=False)


class Author(db.Model):
    __tablename__ = "authors"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String, unique=True, nullable=False)

class Song(db.Model):
    """Píseň jako taková: název a autor. Kde ve zpěvníku leží, říká `PisenNaStrane`.

    Jedna píseň může být ve víc zpěvnících (veřejnou si lidé přidávají do svých), proto
    nenese ani obrázky, ani čísla stran. Píseň, která není v žádném zpěvníku, se maže.
    """

    __tablename__ = "songs"

    id = db.Column(db.String, primary_key=True)
    title = db.Column(db.String, nullable=False)
    author_id = db.Column(db.Integer, db.ForeignKey("authors.id"))
    author = db.relationship("Author", backref="songs")


class Strana(db.Model):
    """Jedna fyzická strana obsahu zpěvníku (obálky jsou zvlášť, ve sloupcích `Songbook`).

    Tohle je to, co uživatel vidí a s čím pracuje: zpěvník je řada stran a na každé
    něco je. Dřív strana jako věc v databázi neexistovala - dopočítávala se z písní, a
    všechno, co písní nebylo, se za píseň muselo přestrojit: prázdná strana byla
    „píseň“ bez obrázku, osmisměrka „píseň“ s příznakem `is_non_song`.

    - `poradi` je pozice ve zpěvníku od nuly. Číslo, které je vytištěné na skenu, je
      `songbook.prvni_cislo_strany + poradi`.
    - `image_id` NULL = prázdná strana.
    - Strana bez písní je nepísňová (úvod, osmisměrka, předěl). `popisek` jí může dát
      jméno, které se ukáže v editoru; do obsahu ani hledání nepatří.
    """

    __tablename__ = "strany"
    __table_args__ = (db.UniqueConstraint("songbook_id", "poradi", name="uq_strana_poradi"),)

    id = db.Column(db.Integer, primary_key=True)
    songbook_id = db.Column(db.String, db.ForeignKey("songbooks.id"), nullable=False, index=True)
    poradi = db.Column(db.Integer, nullable=False)
    image_id = db.Column(db.Integer, db.ForeignKey("images.id"), nullable=True, index=True)
    # Strana navržená v editoru stran místo obrázku (TODO bod 11). Strana má buď obrázek,
    # nebo navrženou stranu, nebo nic (prázdná).
    navrzena_id = db.Column(db.Integer, db.ForeignKey("navrzene_strany.id"), nullable=True, index=True)
    popisek = db.Column(db.String, nullable=True)

    image = db.relationship("Obrazek")
    image_path = cesta_obrazku("image")
    navrzena = db.relationship("NavrzenaStrana")
    # Pořadí písní na straně je pořadí, v jakém na ni přibyly - tak to bylo i dřív
    # (podle id řádku) a tak to ukazuje obsah.
    pisne = db.relationship("PisenNaStrane", backref="strana", cascade="all, delete-orphan",
                            order_by="PisenNaStrane.id")


# Obrázky vložené do navržené strany (grafiky): soubory v `images`, na které ukazuje
# verze strany. Úklid a limit místa podle téhle vazby vědí, že soubor někdo používá.
navrh_obrazky = db.Table(
    "navrh_obrazky",
    db.Column("navrzena_id", db.Integer, db.ForeignKey("navrzene_strany.id"), primary_key=True),
    db.Column("image_id", db.Integer, db.ForeignKey("images.id"), primary_key=True, index=True),
)


class NavrzenaStrana(db.Model):
    """Jedna neměnná verze strany navržené v editoru stran (text, akordy, rámečky).

    Neměnná jako obrázky: každé uložení z editoru je nová verze a strana zpěvníku se na
    ni přepne. Sdílený zpěvník (tentýž řádek `strany`) tak změnu vidí hned, kopie
    a přidaná píseň dál ukazují na starou verzi, dokud ji někdo neupraví.

    - `zdroj` je JSON z editoru: { verze, nastaveni, obsah, zlomy } - z něj kreslí
      čtečka (vykresleni.js) stejně jako editor.
    - `pdf` je vektorové PDF strany, které při uložení vyrobil prohlížeč autora
      (pdf-strany.js); export zpěvníku z něj skládá PDF. Bez čísla strany.
    - `velikost` (bajty) = zdroj + PDF + vložené obrázky; z ní se počítá limit místa.
    - `vlastnik_id` je ten, kdo verzi uložil - jemu se počítá, dokud verze není v žádném
      zpěvníku. Po zrušení účtu NULL (verze ve sdílených zpěvnících zůstává).
    """

    __tablename__ = "navrzene_strany"

    id = db.Column(db.Integer, primary_key=True)
    vlastnik_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True, index=True)
    vytvoreno = db.Column(db.DateTime, nullable=False)
    zdroj = db.Column(db.Text, nullable=False)
    pdf_id = db.Column(db.Integer, db.ForeignKey("images.id"), nullable=False, index=True)
    # Malý náhled strany (PNG ~420 px) pro seznam stran v editoru zpěvníku.
    nahled_id = db.Column(db.Integer, db.ForeignKey("images.id"), nullable=True, index=True)
    velikost = db.Column(db.Integer, nullable=False, default=0)

    pdf = db.relationship("Obrazek", foreign_keys=[pdf_id])
    nahled = db.relationship("Obrazek", foreign_keys=[nahled_id])
    obrazky = db.relationship("Obrazek", secondary=navrh_obrazky)


sablona_obrazky = db.Table(
    "sablona_obrazky",
    db.Column("sablona_id", db.Integer, db.ForeignKey("sablony.id"), primary_key=True),
    db.Column("image_id", db.Integer, db.ForeignKey("images.id"), primary_key=True, index=True),
)


class Sablona(db.Model):
    """Vlastní šablona strany (editor stran): zdroj strany jako u navržené strany, bez
    PDF a náhledu (náhled se kreslí ze zdroje). Nejvýš NAVRH_MAX_SABLON na účet; sama
    se do místa nepočítá, obrázky v ní ano (jako nahrané - viz zabrane_misto). Vestavěné
    šablony jsou v kódu editoru (sablony.js)."""

    __tablename__ = "sablony"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    nazev = db.Column(db.String, nullable=False)
    zdroj = db.Column(db.Text, nullable=False)
    vytvoreno = db.Column(db.DateTime, nullable=False)
    obrazky = db.relationship("Obrazek", secondary=sablona_obrazky, lazy="select")


class KnihovnaStylu(db.Model):
    """Styly odstavců účtu (štětce v editoru stran): JSON { id: vzhled }. Strana si nese
    kopii verze, kterou je namalovaná, takže změna knihovny hotové strany nemění."""

    __tablename__ = "knihovny_stylu"

    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), primary_key=True)
    data = db.Column(db.Text, nullable=False)
    zmeneno = db.Column(db.DateTime, nullable=False)


class PisenNaStrane(db.Model):
    """Tahle strana nese tuhle píseň a je to její N-tá strana.

    Unese obojí, co zpěvníky opravdu mají: píseň přes víc stran (víc řádků jedné písně
    s `poradi_v_pisni` 1, 2, 3…) i víc písní na jedné straně (víc řádků jedné strany).
    Obojí naráz taky: strana, na které jedna píseň končí a další začíná.
    """

    __tablename__ = "pisne_na_strane"
    __table_args__ = (db.UniqueConstraint("strana_id", "song_id", name="uq_pisen_na_strane"),)

    id = db.Column(db.Integer, primary_key=True)
    strana_id = db.Column(db.Integer, db.ForeignKey("strany.id"), nullable=False, index=True)
    song_id = db.Column(db.String, db.ForeignKey("songs.id"), nullable=False, index=True)
    poradi_v_pisni = db.Column(db.Integer, nullable=False, default=1)

    song = db.relationship("Song")


class Songbook(db.Model):
    __tablename__ = "songbooks"

    id = db.Column(db.String, primary_key=True)
    title = db.Column(db.String, nullable=False)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    first_page_side = db.Column(db.String, default="right")
    color = db.Column(db.String, default="#FFFFFF")
    # Čtyři obálky plus `preview`, což není pátý obrázek, ale ukazatel na tu z nich,
    # která se zobrazuje v přehledech.
    cover_preview_id = db.Column(db.Integer, db.ForeignKey("images.id"), nullable=True)
    cover_front_outer_id = db.Column(db.Integer, db.ForeignKey("images.id"), nullable=True)
    cover_front_inner_id = db.Column(db.Integer, db.ForeignKey("images.id"), nullable=True)
    cover_back_inner_id = db.Column(db.Integer, db.ForeignKey("images.id"), nullable=True)
    cover_back_outer_id = db.Column(db.Integer, db.ForeignKey("images.id"), nullable=True)

    cover_preview = db.relationship("Obrazek", foreign_keys=[cover_preview_id])
    cover_front_outer = db.relationship("Obrazek", foreign_keys=[cover_front_outer_id])
    cover_front_inner = db.relationship("Obrazek", foreign_keys=[cover_front_inner_id])
    cover_back_inner = db.relationship("Obrazek", foreign_keys=[cover_back_inner_id])
    cover_back_outer = db.relationship("Obrazek", foreign_keys=[cover_back_outer_id])

    # Jména `img_path_cover_*` zůstávají, aby se kvůli téhle změně nepřepisovaly šablony
    # a sto dalších míst; pod nimi je teď řádek v `images` místo textu.
    img_path_cover_preview = cesta_obrazku("cover_preview")
    img_path_cover_front_outer = cesta_obrazku("cover_front_outer")
    img_path_cover_front_inner = cesta_obrazku("cover_front_inner")
    img_path_cover_back_inner = cesta_obrazku("cover_back_inner")
    img_path_cover_back_outer = cesta_obrazku("cover_back_outer")
    is_public = db.Column(db.Integer, default=0)
    # Číslo vytištěné na první straně obsahu. Většinou 1, ale některé zpěvníky číslují
    # od titulní strany, takže první píseň je na straně 3.
    prvni_cislo_strany = db.Column(db.Integer, nullable=False, default=1, server_default="1")
    strany = db.relationship("Strana", backref="songbook", cascade="all, delete-orphan",
                             order_by="Strana.poradi")

class ExportPokus(db.Model):
    """Kolik skládání souborů spustil účet za jeden den.

    Jeden řádek na účet a den, ne řádek na pokus: tabulka se tím nerozroste a stejně
    z ní nic jiného než to číslo nepotřebujeme. Den je text „RRRR-MM-DD“, aby šlo
    počítat bez převodů časových pásem.
    """

    __tablename__ = "export_pokusy"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    den = db.Column(db.String, nullable=False)
    pocet = db.Column(db.Integer, nullable=False, default=0)

    __table_args__ = (db.UniqueConstraint("user_id", "den", name="uq_export_pokus_den"),)


class Pozvanka(db.Model):
    """Nevyřízená nabídka zpěvníku jinému uživateli. Dokud ji nepřijme, nic nevidí
    a nic se mu nepočítá do místa.

    `druh`:
      kopie     - po přijetí dostane vlastní kopii zpěvníku, jak vypadá v tu chvíli
      spolecny  - po přijetí upravují zpěvník společně (řádek v user_songbook_access)

    Samostatná tabulka, ne stav v user_songbook_access: ten tak dál znamená jen „má
    přístup“ a žádné z míst, která ho čtou, se nemusí učit rozlišovat pozvánku.
    """

    __tablename__ = "pozvanky"
    __table_args__ = (db.UniqueConstraint("songbook_id", "komu_id", "druh", name="uq_pozvanka"),)

    id = db.Column(db.Integer, primary_key=True)
    songbook_id = db.Column(db.String, db.ForeignKey("songbooks.id"), nullable=False, index=True)
    od_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    komu_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    druh = db.Column(db.String, nullable=False)
    vytvoreno = db.Column(db.DateTime, nullable=False)

    songbook = db.relationship("Songbook")
    od = db.relationship("User", foreign_keys=[od_id])
    komu = db.relationship("User", foreign_keys=[komu_id])


class Oznameni(db.Model):
    """Upozornění v Mých zpěvnících, že společné úpravy skončily a uživatel dostal kopii.

    Kdo přijde o přístup ke společnému zpěvníku (vlastník ho odebral, zpěvník smazal
    nebo zrušil účet), dostane rovnou vlastní kopii - a tohle upozornění s volbou
    Ponechat / Zahodit kopii. Kopie se mu počítá do místa od začátku, takže nevznikají
    data, která by nikomu nepatřila.
    """

    __tablename__ = "oznameni"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    songbook_id = db.Column(db.String, db.ForeignKey("songbooks.id"), nullable=False)
    text = db.Column(db.String, nullable=False)
    vytvoreno = db.Column(db.DateTime, nullable=False)
    # False: jen na vědomí (předané vlastnictví, odchod člena) - tlačítko Rozumím,
    # žádná kopie k ponechání ani zahození.
    kopie = db.Column(db.Boolean, nullable=False, default=True, server_default="1")

    songbook = db.relationship("Songbook")


class Pratelstvi(db.Model):
    """Přátelství dvou účtů. Vzniká žádostí (`prijato` False) a platí až po potvrzení
    druhou stranou - přítel vidí, s kým co sdílíš a kolik má kdo místa, takže
    k tomu musí dát souhlas. Jeden řádek na dvojici; směr říká jen, kdo žádal."""

    __tablename__ = "pratelstvi"
    __table_args__ = (db.UniqueConstraint("od_id", "komu_id", name="uq_pratelstvi"),)

    id = db.Column(db.Integer, primary_key=True)
    od_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    komu_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    prijato = db.Column(db.Boolean, nullable=False, default=False)
    vytvoreno = db.Column(db.DateTime, nullable=False)

    od = db.relationship("User", foreign_keys=[od_id])
    komu = db.relationship("User", foreign_keys=[komu_id])


class PoradiZpevniku(db.Model):
    """Pořadí dlaždic v Mých zpěvnících, jak si je uživatel přetáhl. Každý má své,
    i u společného zpěvníku. Zpěvník bez řádku (nový, nebo uživatel nikdy neřadil)
    jde za seřazené podle data založení - viz `serad_zpevniky` v app.py."""

    __tablename__ = "poradi_zpevniku"

    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), primary_key=True)
    songbook_id = db.Column(db.String, db.ForeignKey("songbooks.id"), primary_key=True)
    poradi = db.Column(db.Integer, nullable=False)


class ZasahAdmina(db.Model):
    """Co admin udělal ve správě: kdo, co, komu, u kterého zpěvníku a kdy.

    Uživatele a zpěvník drží i jako text, ne jen jako odkaz - záznam má dávat smysl
    i potom, co admin účet nebo zpěvník smazal. Odkazy (`*_id`) bez cizího klíče
    ze stejného důvodu.
    """

    __tablename__ = "zasahy_admina"

    id = db.Column(db.Integer, primary_key=True)
    cas = db.Column(db.DateTime, nullable=False, index=True)
    admin_id = db.Column(db.Integer, nullable=True)
    admin = db.Column(db.String, nullable=False)
    akce = db.Column(db.String, nullable=False)
    komu_id = db.Column(db.Integer, nullable=True, index=True)
    komu = db.Column(db.String, nullable=True)
    zpevnik_id = db.Column(db.String, nullable=True)
    zpevnik = db.Column(db.String, nullable=True)
    podrobnosti = db.Column(db.String, nullable=True)


class ZpetnaVazba(db.Model):
    """Zpráva ze záložky Zpětná vazba (static/js/zpetna-vazba.js): chyba, nápad nebo
    cokoli jiného, s kontextem stránky a volitelně se snímkem obrazovky.

    Snímek je soubor ve složce ZPETNA_VAZBA_DIR (app.py), v řádku je jen jeho jméno.
    Autor je jako u záznamu zásahů i textem - zpráva má dávat smysl i po smazání účtu,
    a proto `user_id` bez cizího klíče. Host a nepřihlášený mají `user_id` prázdné.
    Posílat smí jen přihlášený účet; brzda proti zahlcení je na účet (počítá se
    z databáze, ať platí napříč workery). Sloupec `ip` se už neplní a staré hodnoty
    se při startu mažou - IP není k ničemu potřeba. Po smazání účtu zpráva zůstane
    bez autora (zrus_ucet).
    """

    __tablename__ = "zpetna_vazba"

    id = db.Column(db.Integer, primary_key=True)
    cas = db.Column(db.DateTime, nullable=False, index=True)
    user_id = db.Column(db.Integer, nullable=True, index=True)
    autor = db.Column(db.String, nullable=True)
    ip = db.Column(db.String, nullable=True, index=True)
    druh = db.Column(db.String, nullable=False, default='jine')       # chyba | napad | jine
    zprava = db.Column(db.Text, nullable=False)
    url = db.Column(db.String, nullable=True)
    kontext = db.Column(db.Text, nullable=True)                       # JSON
    stav = db.Column(db.String, nullable=False, default='nova', index=True)   # nova | vyresena
    snimek = db.Column(db.String, nullable=True)


class UserSongbookAccess(db.Model):
    __tablename__ = "user_songbook_access"

    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), primary_key=True)
    songbook_id = db.Column(db.String, db.ForeignKey("songbooks.id"), primary_key=True)
    permission = db.Column(db.String, default='view')

# Funkce pro propojení db s Flask aplikací
def init_app(app):
    db.init_app(app)
