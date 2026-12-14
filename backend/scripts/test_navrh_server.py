#!/usr/bin/env python3
"""Přejímací test serverové části editoru stran (TODO bod 11, krok 3): verze navržené
strany (zdroj + PDF), obrázky ve straně, limit místa, práva, úklid, kopie, styly účtu.

Běží na kopii databáze a na klonu obrázků (jako test_editor) - ukládá a maže soubory,
takže na skutečná data nesmí sáhnout.

    python backend/scripts/test_navrh_server.py
"""

import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

TMP = Path(tempfile.mkdtemp(prefix="navrh-server-"))
DB = TMP / "navrh.db"
with sqlite3.connect(str(PROJECT_ROOT / "backend" / "instance" / "zpevnik.db")) as zdroj, \
        sqlite3.connect(str(DB)) as cil:
    zdroj.backup(cil)
os.environ["DATABASE_URL"] = f"sqlite:///{DB}"
os.environ.setdefault("FLASK_SECRET_KEY", "navrh")

import backend.app as A  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from testovaci_ucty import dopln_testovaci_ucty  # noqa: E402
dopln_testovaci_ucty(A)
from PIL import Image  # noqa: E402

OBRAZKY = TMP / "images"
if subprocess.run(["cp", "-cR", str(A.IMAGES_DIR), str(OBRAZKY)], capture_output=True).returncode != 0:
    shutil.copytree(A.IMAGES_DIR, OBRAZKY)
A.IMAGES_DIR = OBRAZKY
A.schedule_export_warm = lambda *a, **k: None
A.dopocitej_nahledy = lambda *a, **k: None
A.app.config["TESTING"] = True

selhani = []
PDF = b"%PDF-1.7\n% testovaci strana\n" + b"0" * 90000 + b"\n%%EOF\n"     # větší než MIN_CENA_STRANY


def ok(popis, podminka, detail=""):
    print(f"  {'✅' if podminka else '❌'} {popis}{('  ' + str(detail)) if detail else ''}")
    if not podminka:
        selhani.append(popis)


def klient(uid):
    c = A.app.test_client()
    with c.session_transaction() as s:
        s["_user_id"] = str(uid)
        s["_fresh"] = True
    return c


def obrazek(fmt="PNG", rozmer=(400, 200)):
    b = io.BytesIO()
    Image.new("RGB", rozmer, (40, 120, 200)).save(b, fmt)
    b.seek(0)
    return b


def zdroj(obrazky=(), verze=2):
    prvky = [{"type": "ramecek", "attrs": {"x": 10, "y": 10, "w": 128, "h": 190}, "content": [
        {"type": "odstavec", "attrs": {"styl": "sloka-1"}, "content": [
            {"type": "akord", "attrs": {"n": "Ami"}}, {"type": "text", "text": "Večer u ohně"}]}]}]
    for src in obrazky:
        prvky.append({"type": "obrazek", "attrs": {"src": src, "x": 20, "y": 20, "w": 50, "h": 25}})
    return {"verze": verze, "nastaveni": {"format": "A5", "styly": {}}, "obsah": {"type": "doc", "content": prvky},
            "zlomy": {}}


def uloz_navrh(c, z, pdf=PDF):
    r = c.post("/api/navrh/strana", data={"zdroj": json.dumps(z), "pdf": (io.BytesIO(pdf), "strana.pdf")},
               content_type="multipart/form-data")
    return r.status_code, (r.get_json() or {})


def nahraj_obrazek(c, fmt="PNG"):
    r = c.post("/api/navrh/obrazek", data={"soubor": (obrazek(fmt), f"obr.{fmt.lower()}")},
               content_type="multipart/form-data")
    return r.status_code, (r.get_json() or {})


def misto(uid):
    with A.app.app_context():
        return A.zabrane_misto(uid)


def main():
    with A.app.app_context():
        A.db.session.get(A.User, 3).role = "premium"
        A.db.session.get(A.User, 4).role = "user"
        # Testovací zpěvník prémiového účtu 3, sdílený s účtem 4.
        sb = A.Songbook(id="test-navrh", title="Navržené strany", owner_id=3, is_public=0)
        A.db.session.add(sb)
        A.db.session.add(A.UserSongbookAccess(user_id=4, songbook_id="test-navrh"))
        A.db.session.commit()
    premium, bezny, admin = klient(3), klient(4), klient(1)

    print("\n── práva ──")
    kod, _ = uloz_navrh(bezny, zdroj())
    ok("účet bez prémia stranu neuloží", kod == 403, kod)
    kod, _ = nahraj_obrazek(bezny)
    ok("účet bez prémia obrázek nenahraje", kod == 403, kod)

    print("\n── admin bez limitu místa (Aleš 10. 11.) ──")
    with A.app.app_context():
        u = A.db.session.get(A.User, 1)
        puvodni_role, puvodni_limit = u.role, u.limit_mista
        u.role, u.limit_mista = "admin", 1024   # vlastní limit 1 kB, zabráno víc
        A.db.session.commit()
        ok("admin nemá zamčené zpěvníky ani s malým vlastním limitem", not A.zamcene_zpevniky(u))
    kod, odp = uloz_navrh(admin, zdroj())
    ok("admin s vlastním limitem 1 kB stranu uloží", kod == 200 and odp.get("id"), (kod, odp))
    kod, odp = nahraj_obrazek(admin)
    ok("a nahraje obrázek", kod == 200, (kod, odp))
    r = admin.post("/api/sprava/uzivatel/1", json={"akce": "limit", "hodnota": "5"})
    ok("limit adminu nejde nastavit", r.status_code == 400 and "nemá" in (r.get_json() or {}).get("error", ""), (r.status_code, r.get_json()))
    with A.app.app_context():
        u = A.db.session.get(A.User, 1)
        u.role, u.limit_mista = puvodni_role, puvodni_limit
        A.db.session.commit()

    print("\n── obrázky ve straně ──")
    misto0 = misto(3)
    kod, o1 = nahraj_obrazek(premium)
    ok("prémiový účet nahraje obrázek", kod == 200 and o1.get("url", "").startswith("/navrh/obrazek/"), (kod, o1))
    ok("neuložený obrázek se počítá do místa", misto(3) - misto0 >= A.MIN_CENA_STRANY, misto(3) - misto0)
    ok("autor obrázek vidí", premium.get(o1["url"]).status_code == 200)
    ok("cizí účet obrázek nevidí", bezny.get(o1["url"]).status_code == 404)
    kod, o2 = nahraj_obrazek(premium, "WEBP")
    with A.app.app_context():
        cesta2 = A.db.session.get(A.Obrazek, o2["id"]).cesta
    ok("WEBP se převede na PNG (do PDF jde jen PNG a JPEG)", kod == 200 and cesta2.endswith(".png"), cesta2)

    print("\n── uložení verze ──")
    for popis, z, pdf in (
            ("obrázek jako data: URL se odmítne", zdroj(["data:image/png;base64,AAAA"]), PDF),
            ("neznámá verze zdroje se odmítne", zdroj(verze=99), PDF),
            ("soubor, který není PDF, se odmítne", zdroj(), b"tohle neni pdf"),
            ("odkaz na neexistující obrázek se odmítne", zdroj(["/navrh/obrazek/999999"]), PDF)):
        kod, _ = uloz_navrh(premium, z, pdf)
        ok(popis, kod == 400, kod)
    pred = misto(3)
    kod, n1 = uloz_navrh(premium, zdroj([o1["url"]]))
    ok("strana se uloží jako nová verze", kod == 200 and n1.get("id"), (kod, n1))
    po = misto(3)
    with A.app.app_context():
        velikost_obr = A.db.session.get(A.Obrazek, o1["id"]).velikost
    ocekavano = max(n1["velikost"], A.MIN_CENA_STRANY) - max(velikost_obr, A.MIN_CENA_STRANY)
    ok("místo: verze se počítá jednou, obrázek v ní už ne zvlášť", po - pred == ocekavano, (po - pred, ocekavano))
    cekana = len(json.dumps(zdroj([o1["url"]])).encode()) + max(len(PDF) - velikost_obr, 0) + velikost_obr
    ok("obrázek vložený i v PDF strany se počítá jen jednou", n1["velikost"] == cekana, (n1["velikost"], cekana))
    kod, n2 = uloz_navrh(bezny, zdroj([o1["url"]]))
    ok("cizí účet nepoužije cizí obrázek", kod in (400, 403), kod)
    r = premium.get(f"/api/navrh/strana/{n1['id']}").get_json()
    ok("autor verzi načte se zdrojem", r.get("ok") and r["zdroj"]["obsah"]["content"][0]["type"] == "ramecek")
    ok("autor stáhne PDF strany", premium.get(r["pdf"]).data.startswith(b"%PDF-"))
    ok("cizí účet verzi nevidí, dokud není ve sdíleném zpěvníku",
       bezny.get(f"/api/navrh/strana/{n1['id']}").status_code == 404)

    print("\n── strana ve zpěvníku ──")
    with A.app.app_context():
        A.db.session.add(A.Strana(songbook_id="test-navrh", poradi=0, navrzena_id=n1["id"]))
        A.db.session.commit()
        cena = A.cena_zpevniku(["test-navrh"])
    ok("zpěvník počítá navrženou stranu její velikostí", cena == max(n1["velikost"], A.MIN_CENA_STRANY), (cena, n1["velikost"]))
    ok("verze ve zpěvníku se autorovi nepočítá ještě jednou", misto(3) == pred + max(n1["velikost"], A.MIN_CENA_STRANY) - max(velikost_obr, A.MIN_CENA_STRANY)
       or misto(3) == po, (misto(3), po))
    ok("člen sdíleného zpěvníku verzi vidí", bezny.get(f"/api/navrh/strana/{n1['id']}").status_code == 200)
    ok("člen vidí i obrázek ve straně a PDF", bezny.get(o1["url"]).status_code == 200
       and bezny.get(f"/navrh/strana/{n1['id']}.pdf").status_code == 200)
    ok("host verzi nevidí", klient(7).get(f"/api/navrh/strana/{n1['id']}").status_code in (302, 401, 404))

    print("\n── pojistka: uložení zpěvníku nepřepíše cizí úpravu strany ──")
    nacteno = premium.get("/api/zpevnik/test-navrh").get_json()["zpevnik"]["strany"][0]
    ok("editor zpěvníku dostane id strany a verzi", nacteno.get("id") and nacteno.get("navrzena_id") == n1["id"], nacteno)
    kod, n2 = uloz_navrh(premium, zdroj())
    with A.app.app_context():                     # mezitím uloží stranu editor stran
        A.db.session.get(A.Strana, nacteno["id"]).navrzena_id = n2["id"]
        A.db.session.commit()

    def uloz_zpevnik(polozka):
        r = premium.post("/api/zpevnik/test-navrh", data={"strany": json.dumps([polozka])},
                         content_type="multipart/form-data")
        with A.app.app_context():
            return r.status_code, A.db.session.get(A.Strana, nacteno["id"]).navrzena_id
    zaklad = {"id": nacteno["id"], "typ": "bez", "image_id": None, "popisek": "Zkouška", "pisne": [],
              "nacteno": [None, n1["id"]]}
    kod, nyni = uloz_zpevnik(dict(zaklad, navrzena_id=n1["id"]))
    ok("strana, kterou editor zpěvníku neměnil, zůstane v novější verzi", kod == 200 and nyni == n2["id"], (kod, nyni))
    kod, nyni = uloz_zpevnik(dict(zaklad, typ="prazdna", navrzena_id=None, nacteno=[None, n2["id"]]))
    ok("změnu, kterou klient opravdu udělal (vyprázdnění), server provede", kod == 200 and nyni is None, (kod, nyni))
    kod, nyni = uloz_zpevnik(dict(zaklad, navrzena_id=n1["id"], nacteno=[None, None]))
    ok("a stejně tak vrácení strany", kod == 200 and nyni == n1["id"], (kod, nyni))

    print("\n── editor stran ukládá rovnou do zpěvníku ──")
    def uloz_do(c, **pole):
        r = c.post("/api/navrh/strana", data={"zdroj": json.dumps(zdroj()), "pdf": (io.BytesIO(PDF), "strana.pdf"),
                                             **{k: str(v) for k, v in pole.items()}},
                   content_type="multipart/form-data")
        return r.status_code, (r.get_json() or {})

    def rada():
        with A.app.app_context():
            return [(st.id, st.navrzena_id, st.image_id) for st in A.db.session.get(A.Songbook, "test-navrh-ed").strany]
    with A.app.app_context():
        # Vlastní zpěvník téhle části: prázdná strana a strana s obrázkem.
        A.db.session.add(A.Songbook(id="test-navrh-ed", title="Editor stran", owner_id=3, is_public=0))
        A.db.session.add(A.Strana(songbook_id="test-navrh-ed", poradi=0))
        A.db.session.add(A.Strana(songbook_id="test-navrh-ed", poradi=1, image_id=o1["id"]))
        A.db.session.commit()
    pred_r = rada()
    kod, d = uloz_do(premium, zpevnik="test-navrh-ed", za=pred_r[0][0])
    po_r = rada()
    ok("nová strana se vloží za danou stranu", kod == 200 and len(po_r) == len(pred_r) + 1
       and po_r[1][0] == d.get("strana") and po_r[1][1] == d.get("id"), (kod, d, po_r))
    kod, d2 = uloz_do(premium, strana_id=d["strana"])
    ok("další uložení přepíše tutéž stranu (nová verze)", kod == 200 and d2.get("strana") == d["strana"]
       and rada()[1][1] == d2["id"] and len(rada()) == len(po_r), (kod, d2, rada()))
    # Souběžná úprava: uložení ze staré verze (puvodni) server odmítne, dokud se výslovně
    # nepřepisuje; ze současné verze projde.
    kod, d3 = uloz_do(premium, strana_id=d["strana"], puvodni=d["id"])
    ok("uložení ze staré verze strany: střet (409), nic se nepřepíše", kod == 409 and d3.get("konflikt")
       and "jiné záložky" in d3.get("error", "") and rada()[1][1] == d2["id"], (kod, d3))
    kod, d4 = uloz_do(premium, strana_id=d["strana"], puvodni=d["id"], prepsat=1)
    ok("s „prepsat“ se novější verze přepíše", kod == 200 and rada()[1][1] == d4.get("id"), (kod, d4))
    kod, d5 = uloz_do(premium, strana_id=d["strana"], puvodni=d4["id"])
    ok("ze současné verze se uloží bez dotazu", kod == 200 and rada()[1][1] == d5.get("id"), (kod, d5))
    with A.app.app_context():
        zbyle = [i for i in (d["id"], d2["id"], d4["id"]) if A.db.session.get(A.NavrzenaStrana, i) is not None]
    ok("nahrazené verze strany se smažou hned (nepočítají se do místa jako neuložené)", zbyle == [], zbyle)
    pred_ulozeni = misto(3)
    kod, d5b = uloz_do(premium, strana_id=d["strana"], puvodni=d5["id"])
    ok("opakované uložení stejné strany místo nepřidá", kod == 200 and misto(3) == pred_ulozeni, (kod, misto(3) - pred_ulozeni))
    d5 = d5b
    kod, d6 = uloz_do(premium, strana_id=po_r[-1][0], puvodni="")
    ok("strana bez navržené verze (sken) s prázdným puvodni projde", kod == 200, (kod, d6))
    with A.app.app_context():
        # Sken z jiného (veřejného) zpěvníku jako obrázek strany - podklad navržené strany.
        sken = (A.Obrazek.query.join(A.Strana, A.Strana.image_id == A.Obrazek.id)
                .join(A.Songbook, A.Songbook.id == A.Strana.songbook_id).filter(A.Songbook.is_public == 1).first())
        sken_id, sken_cesta = sken.id, sken.cesta
        A.db.session.get(A.Strana, po_r[-1][0]).image_id = sken_id
        A.db.session.commit()
    ok("sken strany jde načíst jako obrázek navržené strany", premium.get(f"/navrh/obrazek/{sken_id}").status_code == 200)
    r = premium.post("/api/navrh/strana", data={"zdroj": json.dumps(zdroj([f"/navrh/obrazek/{sken_id}"])),
                                                "pdf": (io.BytesIO(PDF), "strana.pdf"), "strana_id": str(po_r[-1][0])},
                     content_type="multipart/form-data")
    d3 = r.get_json() or {}
    with A.app.app_context():
        st = A.db.session.get(A.Strana, po_r[-1][0])
        navrh3 = A.db.session.get(A.NavrzenaStrana, d3.get("id"))
        ok("ze strany s obrázkem je uložením navržená strana", r.status_code == 200 and st.image_id is None
           and st.navrzena_id == d3.get("id"), (r.status_code, d3, st.image_id, st.navrzena_id))
        ok("sken je podkladem verze (navrh_obrazky) a soubor zůstal",
           [o.id for o in navrh3.obrazky] == [sken_id] and (OBRAZKY / sken_cesta).is_file())
    kod, _ = uloz_do(bezny, zpevnik="test-navrh-ed", za=0)
    ok("účet bez prémia do zpěvníku nic neuloží", kod == 403, kod)
    with A.app.app_context():
        cizi = A.Songbook(id="test-navrh-cizi", title="Cizí", owner_id=4, is_public=0)
        A.db.session.add(cizi)
        A.db.session.add(A.Strana(songbook_id="test-navrh-cizi", poradi=0))
        A.db.session.commit()
        cizi_strana = A.Strana.query.filter_by(songbook_id="test-navrh-cizi").first().id
    kod, _ = uloz_do(premium, strana_id=cizi_strana)
    ok("do cizího zpěvníku, který neupravuje, neuloží", kod == 404, kod)

    def kontext(c, adresa):
        import re
        html = c.get(adresa).get_data(as_text=True)
        m = re.search(r'<script type="application/json" id="kontext-strany">(.*?)</script>', html, re.S)
        return json.loads(m.group(1)) if m else None
    with A.app.app_context():
        vlastnik_ciziho = A.jmeno_uzivatele(A.db.session.get(A.User, 4))
    k = kontext(admin, f"/editor-strany/{cizi_strana}")
    ok("admin v editoru stran cizího zpěvníku: editor ví, že je cizí a čí (upozorní před uložením)",
       k and k["cizi"] and k["vlastnik"] == vlastnik_ciziho and k["clenu"] == 0, k and {x: k[x] for x in ("cizi", "vlastnik", "clenu")})
    with A.app.app_context():
        A.db.session.add(A.UserSongbookAccess(user_id=3, songbook_id="test-navrh-cizi", permission="edit"))
        A.db.session.commit()
    k = kontext(premium, f"/editor-strany/{cizi_strana}")
    ok("společné úpravy: také cizí; spoluautor sám sebe mezi další nepočítá", k and k["cizi"] and k["clenu"] == 0, k and k.get("clenu"))
    k = kontext(admin, f"/editor-strany/{cizi_strana}")
    ok("admin vidí jednoho dalšího spoluautora", k and k["clenu"] == 1, k and k.get("clenu"))
    k = kontext(premium, f"/editor-strany/nova?zpevnik=test-navrh-ed&za=0")
    ok("ve vlastním zpěvníku se nic nehlásí", k and not k["cizi"], k and k.get("cizi"))
    with A.app.app_context():
        A.UserSongbookAccess.query.filter_by(user_id=3, songbook_id="test-navrh-cizi").delete()
        A.db.session.commit()
    with A.app.app_context():
        # Píseň přes strany 1-2: mezi ně nová strana nesmí.
        s0, s1 = A.db.session.get(A.Songbook, "test-navrh-ed").strany[:2]
        pisen = A.Song(id="test-navrh-pisen", title="Dlouhá", author_id=1)
        A.db.session.add(pisen)
        A.db.session.add_all([A.PisenNaStrane(strana_id=s0.id, song_id=pisen.id, poradi_v_pisni=1),
                              A.PisenNaStrane(strana_id=s1.id, song_id=pisen.id, poradi_v_pisni=2)])
        A.db.session.commit()
        s0_id = s0.id
    kod, d4 = uloz_do(premium, zpevnik="test-navrh-ed", za=s0_id)
    ok("doprostřed písně, která pokračuje na další stranu, nová strana nejde", kod == 409, (kod, d4))
    ok("a stránka editoru pro takové místo vrátí do zpěvníku",
       premium.get(f"/editor-strany/nova?zpevnik=test-navrh-ed&za={s0_id}").status_code == 302)

    print("\n── písně na straně (panel Píseň) ──")
    with A.app.app_context():
        s0, s1 = A.db.session.get(A.Songbook, "test-navrh-ed").strany[:2]
        s0_id, s1_id = s0.id, s1.id
    k = kontext(premium, f"/editor-strany/{s0_id}")
    ok("editor zná písně strany: začíná tu Dlouhá a pokračuje dál",
       k and [(p["song_id"], p["pokracuje_dal"]) for p in k["pisne"]["zacinajici"]] == [("test-navrh-pisen", True)], k and k["pisne"])
    k1 = kontext(premium, f"/editor-strany/{s1_id}")
    ok("na další straně je jako pokračování", k1 and k1["pisne"]["pokracuje"] == ["Dlouhá"] and k1["pisne"]["zacinajici"] == [], k1 and k1["pisne"])
    posli = lambda c, sid, z: c.post(f"/api/navrh/strana/{sid}/pisne", json={"zacinajici": z})
    r = posli(premium, s0_id, [])
    ok("píseň, která pokračuje na další stranu, odebrat nejde", r.status_code == 409 and "pokračuje" in r.get_json()["error"], r.get_json())
    r = posli(premium, s0_id, [{"song_id": "test-navrh-pisen", "nazev": "Dlouhá píseň", "autor": "Někdo"},
                               {"nazev": "Krátká", "autor": "Lidová"}])
    d = r.get_json()
    with A.app.app_context():
        pisne_s0 = [(v.song.title, v.song.author.name, v.poradi_v_pisni) for v in A.db.session.get(A.Strana, s0_id).pisne]
    ok("přejmenování a nová píseň na straně", r.status_code == 200 and pisne_s0 == [("Dlouhá píseň", "Někdo", 1), ("Krátká", "Lidová", 1)], (d, pisne_s0))
    nova = [p["song_id"] for p in d["pisne"]["zacinajici"] if p["nazev"] == "Krátká"][0]
    r = posli(premium, s1_id, [{"nazev": "Na pokračování taky"}])
    with A.app.app_context():
        pisne_s1 = [(v.song_id, v.poradi_v_pisni) for v in A.db.session.get(A.Strana, s1_id).pisne]
    ok("strana s pokračováním: pokračování zůstane, nová píseň přibude", r.status_code == 200 and pisne_s1[0] == ("test-navrh-pisen", 2) and len(pisne_s1) == 2, pisne_s1)
    r = posli(premium, s1_id, [])
    r = posli(premium, s0_id, [{"song_id": "test-navrh-pisen", "nazev": "Dlouhá", "autor": "Spirituál kvintet"}])
    with A.app.app_context():
        ok("odebraná píseň, která už není v žádném zpěvníku, se smaže", A.db.session.get(A.Song, nova) is None and r.status_code == 200)
    ok("cizí účet písně strany nezmění", posli(bezny, s0_id, [{"nazev": "X"}]).status_code in (403, 404))
    ok("píseň bez názvu neprojde", posli(premium, s0_id, [{"song_id": "test-navrh-pisen", "nazev": ""}]).status_code == 400)

    print("\n── úklid ──")
    kod, n3 = uloz_navrh(premium, zdroj())                  # neuložená verze (žádný zpěvník)
    with A.app.app_context():
        stara = datetime.now() - timedelta(hours=A.NEULOZENA_STRANA_HODIN + 1)
        for nid in (n1["id"], n3["id"]):
            A.db.session.get(A.NavrzenaStrana, nid).vytvoreno = stara
        A.db.session.commit()
        pdf1 = A.db.session.get(A.NavrzenaStrana, n1["id"]).pdf.cesta
        pdf3 = A.db.session.get(A.NavrzenaStrana, n3["id"]).pdf.cesta
        obr1 = A.db.session.get(A.Obrazek, o1["id"]).cesta
        for c in (pdf1, pdf3, obr1):
            os.utime(OBRAZKY / c, (0, 0))                 # staré soubory
    nahraj_obrazek(premium)                                  # spustí úklid
    with A.app.app_context():
        ok("stará verze mimo zpěvník se smaže", A.db.session.get(A.NavrzenaStrana, n3["id"]) is None)
        ok("i s jejím PDF", not (OBRAZKY / pdf3).exists())
        ok("verze ve zpěvníku zůstane", A.db.session.get(A.NavrzenaStrana, n1["id"]) is not None)
        ok("její PDF a obrázek úklid nesmaže, i když jsou staré", (OBRAZKY / pdf1).exists() and (OBRAZKY / obr1).exists())

    print("\n── kopie zpěvníku ──")
    with A.app.app_context():
        nova = A.kopiruj_zpevnik(A.db.session.get(A.Songbook, "test-navrh"), 4)
        A.db.session.commit()
        kopie = [st.navrzena_id for st in A.db.session.get(A.Songbook, nova.id).strany]
    ok("kopie ukazuje na tutéž verzi (neměnná, sdílí se)", kopie == [n1["id"]], kopie)

    print("\n── knihovna stylů účtu ──")
    ok("prázdná knihovna", premium.get("/api/navrh/styly").get_json()["styly"] is None)
    styly = {"sloka": {"nazev": "Sloka", "role": "sloka", "velikost": 10, "ver": 3}}
    r = premium.put("/api/navrh/styly", json={"styly": styly})
    ok("prémiový účet uloží styly", r.status_code == 200)
    ok("a načte je zpátky", premium.get("/api/navrh/styly").get_json()["styly"] == styly)
    ok("účet bez prémia styly neuloží", bezny.put("/api/navrh/styly", json={"styly": styly}).status_code == 403)

    print("\n── šablony ──")
    kod, ob = nahraj_obrazek(premium)
    kod, ob2 = nahraj_obrazek(premium)
    zs = zdroj([ob["url"], "/navrh/obrazek/999999"])
    zs["obsah"]["content"].append({"type": "obrazek", "attrs": {"src": ob2["url"], "podklad": True, "x": 0, "y": 0, "w": 148, "h": 210}})
    ok("účet bez prémia šablony nemá", bezny.get("/api/navrh/sablony").status_code == 403
       and bezny.post("/api/navrh/sablony", json={"nazev": "x", "zdroj": zs}).status_code == 403)
    r = premium.post("/api/navrh/sablony", json={"nazev": "Moje", "zdroj": zs})
    d = r.get_json() or {}
    obrazky_sab = [u["attrs"]["src"] for u in d.get("sablona", {}).get("zdroj", {}).get("obsah", {}).get("content", []) if u["type"] == "obrazek"]
    ok("šablona se uloží jen s vlastním obrázkem: sken (podklad) a cizí obrázek vynechá",
       r.status_code == 201 and d["vynechano"] == 2 and obrazky_sab == [ob["url"]], (r.status_code, d.get("vynechano"), obrazky_sab))
    sid = d.get("sablona", {}).get("id")
    ok("bez názvu → 400", premium.post("/api/navrh/sablony", json={"nazev": " ", "zdroj": zs}).status_code == 400)
    ok("cizí šablonu nejde přejmenovat ani smazat", admin.put(f"/api/navrh/sablony/{sid}", json={"nazev": "x"}).status_code == 404
       and admin.delete(f"/api/navrh/sablony/{sid}").status_code == 404)
    ok("přejmenování", premium.put(f"/api/navrh/sablony/{sid}", json={"nazev": "Nové jméno"}).get_json()["sablona"]["nazev"] == "Nové jméno")
    ok("seznam: uložená a jednou přidaná Ukázková strana", [x["nazev"] for x in premium.get("/api/navrh/sablony").get_json()["sablony"]] == ["Nové jméno", "Ukázková strana"])
    with A.app.app_context():
        uk = A.Sablona.query.filter_by(user_id=3, nazev="Ukázková strana").first()
    premium.delete(f"/api/navrh/sablony/{uk.id}")
    ok("smazaná Ukázková strana se nevrátí", [x["nazev"] for x in premium.get("/api/navrh/sablony").get_json()["sablony"]] == ["Nové jméno"])
    with A.app.app_context():
        obr_sab = A.db.session.get(A.Obrazek, ob["id"]).cesta
        obr_skenu = A.db.session.get(A.Obrazek, ob2["id"]).cesta
    for c in (obr_sab, obr_skenu):
        os.utime(OBRAZKY / c, (0, 0))
    nahraj_obrazek(premium)                                  # spustí úklid
    ok("úklid obrázek šablony nesmaže (vynechaný sken ano)", (OBRAZKY / obr_sab).exists() and not (OBRAZKY / obr_skenu).exists())

    print("\n── zrušení účtu ──")
    with A.app.app_context():
        A.zrus_ucet(A.db.session.get(A.User, 3), "Zpěvník {nazev} byl smazán.")
        navrh = A.db.session.get(A.NavrzenaStrana, n1["id"])
        ok("verze v kopii u jiného účtu zůstane, bez vlastníka", navrh is not None and navrh.vlastnik_id is None)
        ok("knihovna stylů zrušeného účtu zmizí", A.db.session.get(A.KnihovnaStylu, 3) is None)
        ok("šablony zrušeného účtu zmizí", A.Sablona.query.filter_by(user_id=3).count() == 0)
        ok("strana v kopii dál ukazuje na verzi",
           [st.navrzena_id for st in A.db.session.get(A.Songbook, nova.id).strany] == [n1["id"]])
    ok("PDF strany v kopii zůstalo", (OBRAZKY / pdf1).exists())
    ok("i s obrázkem šablony", not (OBRAZKY / obr_sab).exists())

    shutil.rmtree(TMP, ignore_errors=True)
    if selhani:
        print(f"\n❌ Selhalo {len(selhani)}:", *selhani, sep="\n  ")
        sys.exit(1)
    print("\n✅ Serverová část editoru stran v pořádku.")


if __name__ == "__main__":
    main()
