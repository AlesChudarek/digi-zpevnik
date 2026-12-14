import os
import mimetypes
import sys
import subprocess
import json
import click
from flask import Flask, render_template, redirect, url_for, request, flash, session, send_from_directory, jsonify, send_file, g, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, login_user, logout_user, login_required, UserMixin, current_user
from flask.cli import with_appcontext
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.middleware.proxy_fix import ProxyFix
import re
import uuid
import unicodedata
from datetime import datetime, timedelta
from functools import wraps
import time
import hashlib
import threading
import zipfile
from pathlib import Path
from markupsafe import Markup, escape
from werkzeug.utils import secure_filename
from sqlalchemy import or_, func, text
import shutil
import tempfile
from uuid import uuid4
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont, ImageOps

# Cesty k obrázkům zpěvníků
# Jediný kořen obrázků, viz docs/ukladani-obrazku.md. Starý strom
# (data/public/images/songbooks, data/private/users) byl smazán 15. 9. 2026 poté, co
# se ověřilo, že má v novém stromu přesnou kopii - proto se už nikde nečte.
IMAGES_DIR = Path(__file__).parent.parent / 'data' / 'images'

# Ubuntu 22.04 nemá .webp ve své tabulce typů, takže Flask posílal náhledy jako
# application/octet-stream. Prohlížeč si obsah domyslí, ale proxy ani cache nemusí.
mimetypes.add_type('image/webp', '.webp')

try:
    MAX_IMAGE_UPLOAD_MB = max(0.5, float(os.getenv("MAX_IMAGE_UPLOAD_MB", "2.0")))
except Exception:
    MAX_IMAGE_UPLOAD_MB = 2.0
MAX_IMAGE_UPLOAD_BYTES = int(MAX_IMAGE_UPLOAD_MB * 1024 * 1024)
# Strop na to, kolik smí jeden účet nahrát. Jeden obrázek smí 2 MB, ale počet nikdo
# nehlídal, takže se aplikace dala použít jako cloud na fotky - a při 38 GB volných by
# ji zaplnilo asi 19 000 obrázků. Pro orientaci naměřeno: nejobsáhlejší dnešní uživatel
# má 50 MB (123stránkový zpěvník), běžný zpěvník váží kolem 12 MB.
try:
    MAX_USER_STORAGE_MB = max(10.0, float(os.getenv("MAX_USER_STORAGE_MB", "300")))
except Exception:
    MAX_USER_STORAGE_MB = 300.0
MAX_USER_STORAGE_BYTES = int(MAX_USER_STORAGE_MB * 1024 * 1024)
# Nejnižší cena strany v limitu. Za tolik se počítá strana z veřejného zpěvníku a prázdná
# strana, a pod tolik nejde ani vlastní nahraná. Bez toho by se daly zakládat tisíce
# stran zadarmo (duplikováním veřejných nebo pidiobrázkem) a zahltit databázi.
try:
    MIN_CENA_STRANY = int(max(1.0, float(os.getenv("MIN_CENA_STRANY_KB", "50"))) * 1024)
except ValueError:
    MIN_CENA_STRANY = 50 * 1024

MIN_RESIZE_DIMENSION = max(320, int(os.getenv("MIN_RESIZE_DIMENSION", "640")))
RESIZE_SCALE_FACTOR = 0.85
RESIZE_MAX_STEPS = 8
ALLOWED_RESIZE_FORMATS = {'JPEG', 'PNG', 'WEBP'}

# Export zpěvníků do PDF a ZIP.
# Leží záměrně MIMO oba obrazové kořeny: route /songbooks/<path> servíruje cokoliv pod
# nimi bez jakékoli autorizace, takže hotový export soukromého zpěvníku by se dal
# stáhnout uhodnutím URL. Sem se dostane jen přes routu, která práva kontroluje.
EXPORTS_DIR = Path(__file__).parent.parent / 'data' / 'exports'
# Skenované strany jsou A4 při 210 DPI. Jedno místo, ne trojí zopakované 1748 v kódu.
PAGE_DPI = 210
PAGE_PX = (1748, 2480)
A4_INCHES = (8.268, 11.693)
# Dvě varianty PDF. Čísla jsou naměřená na zpěvníku 00101 (123 stran, 51 MB originálů):
#   menší    q75 + zmenšení na 1754 px  ->  25,5 MB
#   kvalitní q85 v plném rozlišení      ->  49,8 MB
# Kvalita 95 se nepoužívá schválně: vyšla na 73,6 MB, tedy víc než originály, a přitom
# ztrátově. Bezztrátovou cestu plní stažení obrázků v ZIP, ne PDF - Pillow vkládá RGB do
# PDF vždycky jako JPEG, takže bezztrátové PDF by chtělo další závislost.
EXPORT_KVALITY = {
    'small': {'quality': 75, 'max_edge': 1754},
    'high': {'quality': 85, 'max_edge': 0},
    # ZIP se nepřekóduje, jen zabalí originály - kvalita pro něj nemá význam.
    'originaly': {'quality': 0, 'max_edge': 0},
}

# --- Recept stažení ---------------------------------------------------------------
# Co přesně se má stáhnout. Dřív to byla jedna ze tří zadrátovaných variant; recept je
# totéž zobecněné na sadu voleb, aby šlo přidávat další (rozsah stran, brožura,
# rejstřík), aniž by se sahalo na cache, na názvy souborů nebo na předgenerování.
#
# Předvolby jsou pojmenované recepty, nic víc. Jejich jména jsou zároveň tokeny v názvech
# souborů, takže se jmenují stejně jako dřívější varianty - hotová cache tím zůstala
# platná a nic se po téhle změně nepřestavovalo.
RECEPT_VYCHOZI = {
    'format': 'pdf',        # pdf | zip
    'kvalita': 'small',     # small | high | originaly
    'obsah': 'vse',         # vse | jen-obsah | jen-obalka
    'prazdne': True,        # nechat prázdné strany (u tisku nutné, obálka je složený list)
    'cernobile': False,
    'strany': '',           # '' = celý zpěvník, jinak '12,24-31,50' čísly stran zpěvníku
    'brozura': False,       # dvě strany na list A4 na šířku, v pořadí na složení
    'vodoznak': False,      # „Vyrobeno na digizpevnik.cz“ v rohu každé strany (viz PAYWALL)
}

# Placená úroveň (zatím vypnutá). Role `premium` (a admin) stahuje cokoli; ostatní by se
# zapnutým PAYWALL směli stáhnout jen malé PDF s vodoznakem, skládané až při stažení -
# nic se kvůli tomu nepředgeneruje. Čtečka ukazuje čisté stránky vždycky.
PAYWALL = os.getenv('PAYWALL', '0') == '1'
VODOZNAK_TEXT = 'Vyrobeno na digizpevnik.cz'


def ma_premium(user):
    return getattr(user, 'role', None) in ('premium', 'admin')
PREDVOLBY = {
    'small': {'format': 'pdf', 'kvalita': 'small'},
    'high': {'format': 'pdf', 'kvalita': 'high'},
    'orig': {'format': 'zip', 'kvalita': 'originaly'},
}
# CLI příkazy skládají jen PDF, ZIPová předvolba mezi jejich volby nepatří.
PREDVOLBY_PDF = sorted(j for j, p in PREDVOLBY.items() if p['format'] == 'pdf')
EXPORT_MAX_PAGES = 400
# Kolik skládání smí běžet naráz. Omezuje to paměť, ne procesor: jedno skládání má
# vrchol 170-250 MB a server má 979 MB bez swapu, takže když jedno běží, zbývá kolem
# 310 MB - druhé by se dostalo pod strop a OOM killer by sebral gunicorn. Jader jsou
# dvě, takže po upgradu paměti dává souběh smysl; proto se to dá zvednout z prostředí
# a ne přepsáním kódu.
MAX_CONCURRENT_EXPORTS = max(1, int(os.getenv("MAX_CONCURRENT_EXPORTS", "1")))
# Kolik skládání smí jeden účet spustit za den. Počítají se jen skutečná skládání,
# ne stažení z cache - to je pár milisekund a omezovat ho nemá co.
#
# Chrání to jediný stavěcí slot: kdo by si pořád dokola říkal o jiný recept, obsadil by
# ho všem ostatním. Dvacet je pro člověka velkorysé (běžné stažení je trefa do cache
# a nepočítá se) a nejvýš to stojí ~8 minut procesoru. Nula limit vypne.
MAX_EXPORT_BUILDS_PER_DAY = max(0, int(os.getenv("MAX_EXPORT_BUILDS_PER_DAY", "20")))
# Předvolba, která se po každé úpravě předgeneruje. Jediná, u které platí slib, že
# stažení veřejného zpěvníku je hned - a proto taky jediná, která se z cache nevyhazuje.
PREDGENEROVANA_VARIANTA = 'small'
# Kolik místa smí zabrat vyhoditelná část cache, než se začne uklízet od nejstaršího.
# Počítá se jen to, co úklid opravdu umí vyhodit; sčítat do stropu i chráněné soubory by
# znamenalo měřit rozpočet věcmi, které z něj nejde ubrat.
EXPORTS_CACHE_LIMIT_MB = max(50, int(os.getenv("EXPORTS_CACHE_LIMIT_MB", "1024")))
EXPORTS_CACHE_LIMIT_BYTES = EXPORTS_CACHE_LIMIT_MB * 1024 * 1024
EXPORT_LOCK_STALE_SECONDS = 600
# v2: strany se na A4 doplňují, místo aby se na ni roztahovaly, a klíč cache se počítá
# z celých sekund. Obojí mění výsledek, takže starší buildy musí přestat platit.
EXPORT_GENERATOR_VERSION = b'v2'


def _ext_to_format(ext_hint, detected):
    ext = (ext_hint or '').lower()
    mapping = {
        '.jpg': 'JPEG',
        '.jpeg': 'JPEG',
        '.png': 'PNG',
        '.webp': 'WEBP',
    }
    if ext in mapping:
        fmt = mapping[ext]
    else:
        fmt = (detected or '').upper()
    if fmt in ALLOWED_RESIZE_FORMATS:
        return fmt
    return None


def _prepare_image_bytes(file_storage, ext_hint=None, max_bytes=None):
    if not file_storage:
        return b''
    max_bytes = max_bytes or MAX_IMAGE_UPLOAD_BYTES
    try:
        file_storage.stream.seek(0)
    except Exception:
        pass
    data = file_storage.read()
    try:
        file_storage.stream.seek(0)
    except Exception:
        pass
    if not data or len(data) <= max_bytes:
        return data
    try:
        with Image.open(BytesIO(data)) as pil_image:
            if getattr(pil_image, "is_animated", False):
                return data  # skip GIFs/animated formats to avoid breaking them
            pil_image = ImageOps.exif_transpose(pil_image)
            fmt = _ext_to_format(ext_hint, pil_image.format)
            if not fmt:
                return data
            if fmt == 'JPEG':
                current = pil_image.convert('RGB')
            elif fmt == 'PNG':
                current = pil_image.convert('RGBA') if 'A' in pil_image.getbands() else pil_image.convert('RGB')
            else:  # WEBP
                current = pil_image.convert('RGBA') if 'A' in pil_image.getbands() else pil_image.convert('RGB')
    except Exception:
        return data

    quality = 95
    result = data
    for _ in range(RESIZE_MAX_STEPS):
        buf = BytesIO()
        save_kwargs = {}
        if fmt == 'JPEG':
            save_kwargs = {'quality': quality, 'optimize': True, 'progressive': True}
        elif fmt == 'WEBP':
            save_kwargs = {'quality': quality, 'method': 5}
        else:  # PNG
            save_kwargs = {'optimize': True}
        current.save(buf, format=fmt, **save_kwargs)
        result = buf.getvalue()
        if len(result) <= max_bytes:
            break
        if current.width <= MIN_RESIZE_DIMENSION and current.height <= MIN_RESIZE_DIMENSION:
            break
        new_w = max(1, int(current.width * RESIZE_SCALE_FACTOR))
        new_h = max(1, int(current.height * RESIZE_SCALE_FACTOR))
        if new_w == current.width and new_h == current.height:
            break
        current = current.resize((new_w, new_h), Image.LANCZOS)
        if fmt in {'JPEG', 'WEBP'}:
            quality = max(60, int(quality * RESIZE_SCALE_FACTOR))
    return result


class KvotaPrekrocena(Exception):
    """Změna by někomu překročila limit. Nese čísla, ať se dá říct o kolik, a komu -
    ve sdíleném zpěvníku to nemusí být ten, kdo zrovna ukládá."""

    def __init__(self, zabrano: int, pridavek: int, kdo=None):
        self.zabrano, self.pridavek, self.kdo = zabrano, pridavek, kdo
        super().__init__("překročena kvóta")


def _uzivatel_z_cilove_cesty(dest_path: Path):
    """Komu se nahraný, ještě neuložený soubor započítá: podle kořene, kam padl.

    Strana nahraná do existujícího zpěvníku leží v kořeni jeho vlastníka, strana nového
    zpěvníku v kořeni toho, kdo ho zakládá. Veřejný kořen se nepočítá nikomu.
    """
    try:
        rel = dest_path.resolve().relative_to(IMAGES_DIR.resolve())
    except (ValueError, OSError):
        return None
    casti = rel.parts
    if len(casti) >= 2 and casti[0] == 'uzivatele' and casti[1].isdigit():
        return int(casti[1])
    return None


def zabrane_misto(user_id: int) -> int:
    """Kolik místa z limitu účet zabírá. Pravidla (domluvená 12. 10. 2026):

    - Počítá se každá strana v každém zpěvníku, který účet má (vlastní i sdílený
      s ním), i když tentýž obrázek leží ve víc zpěvnících. Smazání zpěvníku tak
      vždycky uvolní přesně tolik, kolik zabíral.
    - Vlastní nahraná strana stojí svou velikost, ale aspoň MIN_CENA_STRANY.
    - Strana z veřejného zpěvníku a prázdná strana stojí MIN_CENA_STRANY - cena za
      místo v databázi, ne za soubor. Bez ní by šlo databázi zahltit zadarmo.
    - Obálky stojí svou velikost.
    - K tomu nahrané strany, které ještě nejsou v žádném zpěvníku (rozpracovaný
      editor), jinak by se jich za den dalo nahrát kolik libo.
    - Navržená strana (editor stran) stojí svou velikost (zdroj + PDF + vložené
      obrázky), aspoň MIN_CENA_STRANY. Verze, která ještě není v žádném zpěvníku, se
      počítá tomu, kdo ji uložil; obrázek nahraný do editoru stran, který zatím není
      v žádné verzi, jako neuložená nahrávka.
    """
    knihy = [r[0] for r in db.session.query(Songbook.id).filter(
        Songbook.owner_id == user_id, Songbook.is_public != 1)]
    knihy += [r[0] for r in db.session.query(UserSongbookAccess.songbook_id).filter(
        UserSongbookAccess.user_id == user_id)]
    celkem = cena_zpevniku(knihy)
    celkem += db.session.execute(text("""
        SELECT COALESCE(SUM(MAX(COALESCE(i.velikost, 0), :minimum)), 0) FROM images i
        WHERE i.cesta LIKE :koren
          AND NOT EXISTS (SELECT 1 FROM strany s WHERE s.image_id = i.id)
          AND NOT EXISTS (SELECT 1 FROM songbooks b WHERE i.id IN (b.cover_preview_id,
              b.cover_front_outer_id, b.cover_front_inner_id, b.cover_back_inner_id,
              b.cover_back_outer_id))
          AND NOT EXISTS (SELECT 1 FROM navrzene_strany n WHERE i.id IN (n.pdf_id, n.nahled_id))
          AND NOT EXISTS (SELECT 1 FROM navrh_obrazky o WHERE o.image_id = i.id)"""),
        {'koren': f'uzivatele/{user_id}/%', 'minimum': MIN_CENA_STRANY}).scalar()
    celkem += db.session.execute(text("""
        SELECT COALESCE(SUM(MAX(n.velikost, :minimum)), 0) FROM navrzene_strany n
        WHERE n.vlastnik_id = :uid
          AND NOT EXISTS (SELECT 1 FROM strany s WHERE s.navrzena_id = n.id)"""),
        {'uid': user_id, 'minimum': MIN_CENA_STRANY}).scalar()
    return int(celkem or 0)


def cena_zpevniku(knihy) -> int:
    """Kolik místa zabírají dané zpěvníky podle pravidel ze zabrane_misto (bez
    neuložených nahrávek). Každý zpěvník zvlášť, i kdyby sdílely obrázky."""
    knihy = list(knihy)
    if not knihy:
        return 0
    params = {f'k{i}': k for i, k in enumerate(knihy)}
    seznam = ', '.join(f':k{i}' for i in range(len(knihy)))
    strany = db.session.execute(text(f"""
        SELECT COALESCE(SUM(CASE
            WHEN s.navrzena_id IS NOT NULL THEN CASE
                WHEN EXISTS (SELECT 1 FROM strany v JOIN songbooks vb ON vb.id = v.songbook_id
                             WHERE v.navrzena_id = s.navrzena_id AND vb.is_public = 1) THEN :minimum
                ELSE MAX(COALESCE(n.velikost, 0), :minimum) END
            WHEN s.image_id IS NULL THEN :minimum
            WHEN EXISTS (SELECT 1 FROM strany v JOIN songbooks vb ON vb.id = v.songbook_id
                         WHERE v.image_id = s.image_id AND vb.is_public = 1) THEN :minimum
            ELSE MAX(COALESCE(i.velikost, 0), :minimum) END), 0)
        FROM strany s LEFT JOIN images i ON i.id = s.image_id
        LEFT JOIN navrzene_strany n ON n.id = s.navrzena_id
        WHERE s.songbook_id IN ({seznam})"""), {**params, 'minimum': MIN_CENA_STRANY}).scalar()
    obalky = db.session.execute(text(f"""
        SELECT COALESCE(SUM(COALESCE(i.velikost, 0)), 0) FROM songbooks b
        JOIN images i ON i.id IN (b.cover_front_outer_id, b.cover_front_inner_id,
                                  b.cover_back_inner_id, b.cover_back_outer_id)
        WHERE b.id IN ({seznam})"""), params).scalar()
    return int((strany or 0) + (obalky or 0))


# Admin limit místa nemá (Aleš 10. 11.): nahrání ani uložení strany ho nikdy nezastaví
# a nic se mu nezamyká. Nekonečno místo výjimek po celém kódu - porovnání a odčítání
# s ním fungují samy; kde se limit ukazuje nebo posílá jako JSON, je potřeba bez_limitu().
BEZ_LIMITU = float('inf')


def bez_limitu(kdo) -> bool:
    u = db.session.get(User, kdo) if isinstance(kdo, int) else kdo
    return getattr(u, 'role', None) == 'admin'


def limit_uzivatele(kdo):
    """Kolik místa účet smí zabrat: vlastní limit, který mu nastavil admin, jinak
    výchozí MAX_USER_STORAGE_BYTES; admin BEZ_LIMITU. `kdo` je uživatel nebo jeho id."""
    u = db.session.get(User, kdo) if isinstance(kdo, int) else kdo
    if bez_limitu(u):
        return BEZ_LIMITU
    return getattr(u, 'limit_mista', None) or MAX_USER_STORAGE_BYTES


def zamcene_zpevniky(user, limit=None) -> dict:
    """Zpěvníky, které má účet zamčené, protože je přes limit: {id: cena}, v pořadí
    zamykání. Vlastní zamčený zpěvník jde dál upravit v editoru (jen ubrat). Pravidla (Aleš 2. 11. 2026):

    - Zamyká se, jen když účet zabírá víc, než je jeho limit - třeba proto, že někdo
      z rodiny do společného zpěvníku přidal, nebo admin limit zmenšil.
    - Nejdřív sdílené zpěvníky, od největšího, potom vlastní, od největšího - dokud se
      zbytek nevejde. Pořadí se může měnit, jak zpěvníky rostou; to nevadí.
    - Zamčený zpěvník účet nevidí ani neupraví (can_view/can_edit), ale v Mých
      zpěvnících má šedou dlaždici a může ho opustit nebo smazat. Do zabraného místa
      (zabrane_misto, kontrola limitu) se počítá dál - zámek ho jen zpřístupní znovu,
      až se účet do limitu zase vejde.

    `limit` jiný než skutečný slouží správě: co by se zamklo po změně limitu.
    Admin a host nemají zámky nikdy.
    """
    if user is None or getattr(user, 'role', None) in ('admin', 'guest'):
        return {}
    klic = (user.id, limit)
    try:
        cache = g._zamky
    except (AttributeError, RuntimeError):
        cache = {}
        try:
            g._zamky = cache
        except RuntimeError:
            pass
    if klic in cache:
        return cache[klic]
    limit = limit if limit is not None else limit_uzivatele(user)
    zbyva = zabrane_misto(user.id) - limit
    zamcene = {}
    if zbyva > 0:
        vlastni = [r[0] for r in db.session.query(Songbook.id).filter(
            Songbook.owner_id == user.id, Songbook.is_public != 1)]
        sdilene = [r[0] for r in db.session.query(UserSongbookAccess.songbook_id).filter(
            UserSongbookAccess.user_id == user.id)]
        for skupina in (sdilene, vlastni):
            for sid, cena in sorted(((k, cena_zpevniku([k])) for k in skupina),
                                    key=lambda x: (-x[1], x[0])):
                if zbyva <= 0:
                    break
                if cena <= 0:
                    continue    # prázdný zpěvník - zámek by nic neuvolnil
                zamcene[sid] = cena
                zbyva -= cena
    cache[klic] = zamcene
    return zamcene


def je_zamceny(user, sb) -> bool:
    return (sb is not None and not getattr(sb, 'is_public', 0)
            and getattr(user, 'is_authenticated', False)
            and sb.id in zamcene_zpevniky(user))


def kontrolovani_pri_uprave(sb) -> list:
    """Komu se při úpravě společného zpěvníku hlídá limit: tomu, kdo upravuje,
    a vlastníkovi (ať mu člen rodiny nemůže zpěvník přes limit zvětšit). Ostatním
    členům se zpěvník, který se jim přestane vejít, jen zamkne - úpravu neblokují."""
    if sb is None or sb.is_public:
        return []
    return sorted({current_user.id, *([sb.owner_id] if sb.owner_id else [])})


def zjisti_mista(ids) -> dict:
    return {uid: zabrane_misto(uid) for uid in ids}


def zkontroluj_limity(pred: dict) -> None:
    """Po změně (před commitem) ověří, že se nikomu nepřekročil limit.

    Odmítne se jen změna, která místo přidala - kdo je přes limit (třeba proto, že
    admin smazal veřejný zpěvník a jeho strany zdražily), smí dál mazat a přesouvat.
    """
    db.session.flush()
    for uid, predtim in pred.items():
        potom = zabrane_misto(uid)
        if potom > limit_uzivatele(uid) and potom > predtim:
            kdo = None if uid == getattr(current_user, 'id', None) else db.session.get(User, uid)
            raise KvotaPrekrocena(predtim, potom - predtim, kdo=kdo)


def _zbyva_uzivateli(user_id: int) -> int:
    """Zbývající místo. V rámci jednoho požadavku se sečte jednou a pak se jen odečítá,
    ať nahrání víc souborů nepočítá totéž znovu."""
    try:
        cache = g._kvota_cache
    except (AttributeError, RuntimeError):
        cache = {}
        try:
            g._kvota_cache = cache
        except RuntimeError:
            pass  # mimo požadavek (CLI, skripty) - jen se necachuje
    if user_id not in cache:
        cache[user_id] = limit_uzivatele(user_id) - zabrane_misto(user_id)
    return cache[user_id]


def _zapocti(user_id: int, bajtu: int, cesta: Path) -> None:
    try:
        g._kvota_cache[user_id] -= bajtu
    except (AttributeError, KeyError, RuntimeError):
        pass
    try:
        g._zapsane_soubory.append(cesta)
    except (AttributeError, RuntimeError):
        try:
            g._zapsane_soubory = [cesta]
        except RuntimeError:
            pass


# Formáty, které umí celá cesta: náhledy, export do PDF i prohlížeč, když ukazuje originál.
PODPOROVANE_FORMATY = {'JPEG', 'PNG', 'WEBP', 'GIF'}


class NeplatnyObrazek(ValueError):
    """Nahraný soubor není obrázek, se kterým aplikace umí pracovat. Hláška jde ven."""


def zkontroluj_format(data: bytes) -> str:
    """Rozpozná formát z obsahu, ne z přípony. Dřív prošlo třeba SVG (nebo cokoli
    s příponou .png) a rozbilo se až při zobrazení a v náhledech."""
    try:
        with Image.open(BytesIO(data)) as im:
            fmt = (im.format or '').upper()
            im.verify()
    except Exception:
        raise NeplatnyObrazek('Soubor není obrázek, který jde nahrát. Podporované jsou JPG, PNG, WEBP a GIF.')
    if fmt not in PODPOROVANE_FORMATY:
        raise NeplatnyObrazek(f'Formát {fmt or "souboru"} nejde nahrát. Podporované jsou JPG, PNG, WEBP a GIF.')
    return fmt


def _save_image_with_limit(file_storage, dest_path: Path, ext_hint=None):
    data = _prepare_image_bytes(file_storage, ext_hint=ext_hint)
    zkontroluj_format(data)
    # Jediné místo, kudy obrázek na disk teče, takže i jediné, kde se kvóta musí hlídat.
    uid = _uzivatel_z_cilove_cesty(dest_path)
    if uid is not None:
        zbyva = _zbyva_uzivateli(uid)
        if max(len(data), MIN_CENA_STRANY) > zbyva:
            # Strana do cizího (společného) zpěvníku jde do kořene vlastníka - hláška
            # pak musí říct, že místo chybí jemu.
            kdo = None if uid == getattr(current_user, 'id', None) else db.session.get(User, uid)
            raise KvotaPrekrocena(limit_uzivatele(uid) - zbyva, len(data), kdo=kdo)
    with open(dest_path, 'wb') as fh:
        fh.write(data)
    if uid is not None:
        _zapocti(uid, max(len(data), MIN_CENA_STRANY), dest_path)
    # Velikost rovnou do řádku obrázku, ať se limit počítá z databáze.
    try:
        obraz = Obrazek.ziskej(str(dest_path.resolve().relative_to(IMAGES_DIR.resolve())))
        obraz.velikost = len(data)
    except ValueError:
        pass

try:
    # Prefer balíčkové importy pro nasazení (backend.app jako modul)
    from .models import (
        ExportPokus,
        Song,
        Obrazek,
        Strana,
        PisenNaStrane,
        NavrzenaStrana,
        KnihovnaStylu,
        navrh_obrazky,
        Sablona,
        sablona_obrazky,
        Songbook,
        Author,
        User,
        UserSongbookAccess,
        Pozvanka,
        Oznameni,
        PoradiZpevniku,
        Pratelstvi,
        LoginAttempt,
        ZasahAdmina,
        ZpetnaVazba,
        db,
        init_app,
    )
except ImportError:  # fallback pro přímé spuštění skriptu
    from models import Song, Obrazek, Strana, PisenNaStrane, NavrzenaStrana, KnihovnaStylu, navrh_obrazky, Sablona, sablona_obrazky, Songbook, Author, User, UserSongbookAccess, Pozvanka, Oznameni, PoradiZpevniku, Pratelstvi, LoginAttempt, ExportPokus, ZasahAdmina, ZpetnaVazba, db, init_app
try:
    from backend import verze as verze_webu
except ImportError:
    import verze as verze_webu

# Permission functions
def can_view_songbook(user, songbook):
    if not user.is_authenticated:
        return False
    # Admin can view all songbooks
    if user.role == 'admin':
        return True
    if songbook.is_public:
        return True
    if je_zamceny(user, songbook):
        return False
    if songbook.owner_id == user.id:
        return True
    access = UserSongbookAccess.query.filter_by(user_id=user.id, songbook_id=songbook.id).first()
    if access:
        return True
    return False

def can_edit_songbook(user, songbook):
    if not user.is_authenticated:
        return False
    # Admin can edit all songbooks
    if user.role == 'admin':
        return True
    # Vlastní zamčený zpěvník smí vlastník dál upravovat, ať z něj může ubrat a dostat
    # se pod limit (přidat nic nepůjde - to zarazí limit). Číst ho nesmí (can_view).
    if songbook.owner_id == user.id:
        return True
    if je_zamceny(user, songbook):
        return False
    access = UserSongbookAccess.query.filter_by(user_id=user.id, songbook_id=songbook.id).first()
    if access and access.permission in ['edit', 'admin']:
        return True
    return False

def is_admin(user):
    return user.is_authenticated and user.role == 'admin'

def smi_tvorit(user):
    """Smí uživatel zakládat obsah a stahovat zpěvníky?

    Dvě podmínky, každá z jiného důvodu: host je sdílený účet, takže mu nic vlastního
    nepatří, a neověřená adresa znamená, že o uživateli nevíme, jak ho zastihnout. Obojí
    jsou zároveň ty operace, které stojí server nejvíc výkonu.
    """
    if not user.is_authenticated or is_guest(user):
        return False
    return bool(getattr(user, 'email_verified', False))


def is_guest(user):
    """Jediné místo, kde se rozhoduje, jestli jde o hosta.

    Dřív se to zjišťovalo třemi způsoby zároveň - podle role, podle e-mailu
    guest@guest.com a podle příznaku v session. Tři odpovědi na jednu otázku se dřív nebo
    později rozejdou, takže platí jen role.
    """
    return user.is_authenticated and getattr(user, 'role', None) == 'guest'


# Načti konfiguraci z .env
load_dotenv()

def _str_to_bool(value, default=False):
    if value is None:
        return default
    return str(value).strip().lower() in {'1', 'true', 't', 'yes', 'on'}


app = Flask(__name__, template_folder='../frontend/templates', static_folder='../frontend/static')

# Nastavení tajného klíče a databáze z prostředí s bezpečným fallbackem pro vývoj
app.config['SECRET_KEY'] = os.getenv("FLASK_SECRET_KEY", "dev-secret-key-change-me")

# Za reverzní proxy (Caddy) dorazí požadavek na gunicorn jako obyčejné HTTP, takže by si
# Flask myslel, že běží nešifrovaně. ProxyFix mu dá přečíst hlavičky X-Forwarded-*, které
# Caddy posílá. Bez toho by odkazy generované přes url_for(_external=True) vycházely jako
# http:// - to zatím nikde nepoužíváme, ale ověřovací odkaz v registračním e-mailu ano bude.
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

# Cookie s přihlášením se nikdy nesmí poslat nešifrovaně a nemá co dělat v JavaScriptu.
# Zapíná se podle prostředí: na produkci ano, ve vývoji na http://localhost by Secure
# znamenalo, že se cookie neuloží vůbec a nešlo by se přihlásit.
app.config['SESSION_COOKIE_SECURE'] = _str_to_bool(os.getenv("HTTPS_ONLY"), False)
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['REMEMBER_COOKIE_SECURE'] = app.config['SESSION_COOKIE_SECURE']
app.config['REMEMBER_COOKIE_HTTPONLY'] = True
basedir = os.path.abspath(os.path.dirname(__file__))
project_root = Path(basedir).parent
backend_instance_dir = Path(basedir) / 'instance'
default_sqlite_path = Path(os.getenv("SQLITE_PATH", backend_instance_dir / 'zpevnik.db'))
legacy_sqlite_path = project_root / 'instance' / 'zpevnik.db'
database_url = os.getenv("DATABASE_URL")

def _normalize_sqlite_url(url: str) -> str:
    raw_path = url.replace("sqlite:///", "", 1)
    if not raw_path or raw_path == ":memory:":
        return url
    sqlite_path = Path(raw_path)
    if not sqlite_path.is_absolute():
        sqlite_path = (project_root / sqlite_path).resolve()
    else:
        sqlite_path = sqlite_path.resolve()
    sqlite_path.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{sqlite_path.as_posix()}"

if database_url:
    if database_url.startswith("sqlite:///"):
        database_url = _normalize_sqlite_url(database_url)
else:
    target_path = default_sqlite_path
    if not target_path.exists() and legacy_sqlite_path.exists():
        target_path = legacy_sqlite_path
    target_path = target_path.resolve()
    target_path.parent.mkdir(parents=True, exist_ok=True)
    database_url = f"sqlite:///{target_path.as_posix()}"

app.config['SQLALCHEMY_DATABASE_URI'] = database_url
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['DEBUG'] = _str_to_bool(os.getenv("FLASK_DEBUG"), False)

# Inicializace databáze
init_app(app)


def _dopln_chybejici_sloupce():
    """Při startu založí chybějící tabulky a zkontroluje, že schéma odpovídá kódu.

    Projekt nemá migrační nástroj a `create_all` umí jen chybějící tabulky, ne sloupce
    ani přestavbu dat. Pod gunicornem se jinak nezavolá nikde, takže by nová tabulka
    na serveru nevznikla dřív než ručním zásahem.

    Kdyby se nasadil kód dřív, než proběhne `migrace_strany.py`, `create_all` by
    založil prázdné `strany` a všechny zpěvníky by vypadaly prázdné, zatímco data leží
    ve starých tabulkách. Neztratí se nic (migrace s tím počítá), ale musí to být
    vidět v logu, ne jen na webu.
    """
    with app.app_context():
        try:
            db.create_all()
            uzivatele = {r[1] for r in db.session.execute(text("PRAGMA table_info(users)"))}
            for sloupec, typ in (('prezdivka', 'TEXT'), ('fotka', 'TEXT'),
                                 ('vytvoreno', 'DATETIME'), ('posledni_prihlaseni', 'DATETIME'),
                                 ('limit_mista', 'INTEGER'),
                                 ('zablokovan', 'BOOLEAN NOT NULL DEFAULT 0'),
                                 ('verze_prihlaseni', 'INTEGER NOT NULL DEFAULT 0'),
                                 ('zamceno_od', 'DATETIME'), ('zamky_email', 'DATETIME'),
                                 ('nemazat', 'BOOLEAN NOT NULL DEFAULT 0'),
                                 ('neaktivita_email', 'DATETIME'), ('novinky_videne', 'TEXT'),
                                 ('sablona_ukazky', 'BOOLEAN NOT NULL DEFAULT 0')):
                if uzivatele and sloupec not in uzivatele:
                    db.session.execute(text(f"ALTER TABLE users ADD COLUMN {sloupec} {typ}"))
                    db.session.commit()
            # Upozornění bez kopie (jen na vědomí: předané vlastnictví, odchod člena).
            ozn_sl = {r[1] for r in db.session.execute(text("PRAGMA table_info(oznameni)"))}
            if ozn_sl and 'kopie' not in ozn_sl:
                db.session.execute(text("ALTER TABLE oznameni ADD COLUMN kopie BOOLEAN NOT NULL DEFAULT 1"))
                db.session.commit()
            navrhy_sl = {r[1] for r in db.session.execute(text("PRAGMA table_info(navrzene_strany)"))}
            if navrhy_sl and 'nahled_id' not in navrhy_sl:
                db.session.execute(text(
                    "ALTER TABLE navrzene_strany ADD COLUMN nahled_id INTEGER REFERENCES images(id)"))
                db.session.commit()
            strany_sl = {r[1] for r in db.session.execute(text("PRAGMA table_info(strany)"))}
            if strany_sl and 'navrzena_id' not in strany_sl:
                db.session.execute(text(
                    "ALTER TABLE strany ADD COLUMN navrzena_id INTEGER REFERENCES navrzene_strany(id)"))
                db.session.commit()
            # Zpětná vazba: IP adresy se neukládají (posílá jen přihlášený, brzda je na
            # účet) - co zbylo z doby, kdy se ukládaly, pryč.
            if db.session.execute(text("UPDATE zpetna_vazba SET ip = NULL WHERE ip IS NOT NULL")).rowcount:
                db.session.commit()
            sloupce = {r[1] for r in db.session.execute(text("PRAGMA table_info(images)"))}
            if sloupce and 'velikost' not in sloupce:
                db.session.execute(text("ALTER TABLE images ADD COLUMN velikost INTEGER"))
                db.session.commit()
            # Velikosti, které ještě chybí (řádky z doby před sloupcem). Stat tisíce
            # souborů trvá pár milisekund a po prvním doplnění už není co dělat.
            chybi = db.session.execute(text(
                "SELECT id, cesta FROM images WHERE velikost IS NULL")).fetchall()
            for obraz_id, cesta in chybi:
                soubor = IMAGES_DIR / cesta      # _abs_image_path je definovaná až níž
                velikost = soubor.stat().st_size if soubor.is_file() else 0
                db.session.execute(text("UPDATE images SET velikost = :v WHERE id = :i"),
                                   {'v': velikost, 'i': obraz_id})
            if chybi:
                db.session.commit()
                app.logger.info("doplněna velikost u %d obrázků", len(chybi))
            # Velikost verzí navržených stran podle pravidla z 14. 12. 2026: obrázky
            # (i sken) jen jednou, z PDF jen to, co je nad nimi. Dřív se počítaly i uvnitř
            # PDF. Přepočet je opakovatelný - u už přepočtených se nic nezmění.
            if db.session.execute(text("""
                UPDATE navrzene_strany SET velikost =
                  length(CAST(zdroj AS BLOB))
                  + MAX(COALESCE((SELECT i.velikost FROM images i WHERE i.id = navrzene_strany.pdf_id), 0)
                        - (SELECT COALESCE(SUM(i.velikost), 0) FROM navrh_obrazky o JOIN images i ON i.id = o.image_id
                           WHERE o.navrzena_id = navrzene_strany.id), 0)
                  + COALESCE((SELECT i.velikost FROM images i WHERE i.id = navrzene_strany.nahled_id), 0)
                  + (SELECT COALESCE(SUM(i.velikost), 0) FROM navrh_obrazky o JOIN images i ON i.id = o.image_id
                     WHERE o.navrzena_id = navrzene_strany.id)""")).rowcount:
                db.session.commit()
            stare = db.session.execute(text(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='songbook_pages'"
            )).first()
            if stare:
                app.logger.error("DATABÁZE NENÍ PO MIGRACI: existuje songbook_pages. "
                                 "Pusť backend/scripts/migrace_strany.py --zapsat.")
        except Exception as chyba:  # noqa: BLE001 - chybějící DB při startu není důvod spadnout
            # Gunicorn startuje víc workerů naráz; souběžné create_all může u některého
            # skončit na "already exists". Výsledek je správný.
            zprava = str(chyba).lower()
            if 'already exists' not in zprava and 'duplicate column' not in zprava:
                app.logger.warning("kontrola schématu neproběhla: %s", chyba)


_dopln_chybejici_sloupce()


def _uklid_zapsane():
    """Smaže soubory, které tenhle požadavek zapsal, když se jeho změna nakonec
    neuložila. Zapisují se sem jen nové soubory (nové jméno), nikdy už existující."""
    for cesta in getattr(g, '_zapsane_soubory', []):
        try:
            Path(cesta).unlink(missing_ok=True)
        except OSError:
            pass
    g._zapsane_soubory = []


@app.teardown_request
def _uklid_po_chybe(chyba):
    # Neošetřená výjimka: databáze se vrátí sama, soubory ne.
    if chyba is not None:
        try:
            _uklid_zapsane()
        except RuntimeError:
            pass


@app.errorhandler(NeplatnyObrazek)
def _neplatny_obrazek(chyba):
    db.session.rollback()
    _uklid_zapsane()
    return jsonify({'ok': False, 'error': str(chyba)}), 400


@app.errorhandler(KvotaPrekrocena)
def _kvota_prekrocena(chyba):
    """Upload přes strop účtu. Vrátí se to, co se stihlo zapsat, aby po nepovedeném
    nahrání nezůstaly na disku kusy, které by se do kvóty počítaly."""
    db.session.rollback()
    _uklid_zapsane()

    limit = limit_uzivatele(chyba.kdo if chyba.kdo is not None else current_user)
    zbyva = max(0, limit - chyba.zabrano)
    if chyba.kdo is not None:
        zprava = (f"Změna se nevejde do limitu místa vlastníka zpěvníku "
                  f"({jmeno_uzivatele(chyba.kdo)}): volných má {mb(zbyva)}, změna potřebuje "
                  f"{mb(chyba.pridavek)}. Místo uvolní vlastník smazáním nepotřebného zpěvníku.")
    else:
        zprava = (f"Změna by překročila limit místa {mb(limit)}: volných "
                  f"je {mb(zbyva)}, změna potřebuje {mb(chyba.pridavek)}. Místo uvolní "
                  f"smazání nepotřebného zpěvníku.")
    return jsonify({
        'ok': False,
        'error': zprava,
        'kvota_bytes': limit,
        'zabrano_bytes': chyba.zabrano,
    }), 413


# Chybové stránky (neexistující adresa, zakázaný přístup, chyba serveru). Bez nich Flask
# ukazuje anglické „Not Found“. API vrací JSON ve stejném tvaru jako jinde
# ({'ok': False, 'error': ...}), aby ho fetch v JS (posli, oznam) přečetl jako chybu.
CHYBOVE_STRANKY = {
    403: ('Přístup odepřen', 'K této stránce není přístup.'),
    404: ('Stránka nenalezena',
          'Stránka nebo zpěvník neexistuje (mohl být smazán nebo už není sdílený).'),
    500: ('Chyba serveru', 'Stránku se kvůli chybě serveru nepodařilo zobrazit. '
                           'Za chvíli to může fungovat znovu.'),
}


def _chybova_stranka(kod):
    nadpis, text = CHYBOVE_STRANKY[kod]
    if request.path.startswith('/api/') or request.is_json:
        return jsonify({'ok': False, 'error': text}), kod
    # Statické soubory a náhledy hledá prohlížeč sám (obrázky, ikony) - celá stránka
    # s lištou by tam jen zbytečně zatěžovala server.
    if request.path.startswith('/static/'):
        return text, kod, {'Content-Type': 'text/plain; charset=utf-8'}
    try:
        prihlaseny = current_user.is_authenticated and not is_guest(current_user)
        return render_template('chyba_stranky.html', kod=kod, nadpis=nadpis, text=text,
                               guest=not prihlaseny), kod
    except Exception:  # noqa: BLE001 - chybová stránka nesmí sama spadnout
        app.logger.exception("Chybovou stránku %s se nepodařilo vykreslit", kod)
        return text, kod, {'Content-Type': 'text/plain; charset=utf-8'}


@app.errorhandler(403)
def _chyba_403(_chyba):
    return _chybova_stranka(403)


@app.errorhandler(404)
def _chyba_404(_chyba):
    return _chybova_stranka(404)


@app.errorhandler(500)
def _chyba_500(_chyba):
    # Rozbitá transakce by shodila i načtení uživatele pro lištu.
    db.session.rollback()
    return _chybova_stranka(500)

# Správa loginu
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'




# --------- STATIC CACHE BUSTING ---------
def static_bust(filename: str) -> str:
    try:
        static_dir = Path(app.static_folder)
        mtime = int((static_dir / filename).stat().st_mtime)
    except Exception:
        mtime = int(time.time())
    return url_for('static', filename=filename, v=mtime)

app.jinja_env.globals['static_bust'] = static_bust


@app.after_request
def bez_cache_html(odpoved):
    """HTML se nesmí cachovat, obrázky a skripty ano.

    Stránky dosud neposílaly žádnou hlavičku o cachování, takže si prohlížeč sám
    rozhodl, jak dlouho si je nechá, a po nasazení servíroval starou verzi. Horší,
    než to zní: verze skriptů a stylů se nese v adrese (`static_bust` podle mtime),
    ale **ta adresa je napsaná v tom starém HTML**. Zastaralá stránka si tedy
    dotáhne i zastaralý JavaScript a cache busting je k ničemu.

    `no-cache` neznamená „neukládej", ale „než to použiješ, zeptej se". Prohlížeč si
    stránku nechá a pošle podmíněný dotaz; když se nic nezměnilo, dostane 304 a data
    po síti neputují. Stojí to jeden dotaz na stránku, ne přenos navíc.

    Odpovědi, které si hlavičku nastavily samy (náhledy a strany s `immutable`),
    se nechávají být.
    """
    # Statický soubor s verzí v adrese (`static_bust`, ?v=<mtime>) se už nikdy
    # nezmění - nová verze dostane jinou adresu. Prohlížeč se ho tedy nemusí ptát
    # znovu. Adresa bez verze zůstává na `no-cache` od Flasku, takže ručně napsaná
    # `/static/...` nemůže uvíznout v cache.
    if (request.endpoint == 'static' and request.args.get('v')
            and odpoved.status_code == 200):
        odpoved.headers['Cache-Control'] = 'public, max-age=31536000, immutable'
        return odpoved
    if 'Cache-Control' in odpoved.headers:
        return odpoved
    if odpoved.mimetype == 'text/html':
        odpoved.headers['Cache-Control'] = 'no-cache'
    return odpoved

def zpevniky_s_obrazkem(cesta: str):
    """Zpěvníky, ve kterých ten obrázek je - jako strana nebo obálka.

    O právech nerozhoduje, kde soubor leží, ale komu patří zpěvník, který ho ukazuje.
    Umístění to říct nemůže: strana veřejného zpěvníku běžně visí i v něčím soukromém
    (dnes 70 písniček) a naopak. Od zavedení tabulky `images` je to pár dotazů na
    `image_id` místo porovnávání řetězců v šesti sloupcích.
    """
    obraz = Obrazek.query.filter_by(cesta=cesta).first()
    if obraz is None:
        return []
    ids = {r[0] for r in db.session.query(Strana.songbook_id)
           .filter(Strana.image_id == obraz.id).distinct()}
    ids |= {r[0] for r in db.session.query(Songbook.id).filter(db.or_(
        Songbook.cover_preview_id == obraz.id,
        Songbook.cover_front_outer_id == obraz.id,
        Songbook.cover_front_inner_id == obraz.id,
        Songbook.cover_back_inner_id == obraz.id,
        Songbook.cover_back_outer_id == obraz.id))}
    return Songbook.query.filter(Songbook.id.in_(ids)).all() if ids else []


def smi_videt_obrazek(user, cesta: str) -> bool:
    """Vidí uživatel aspoň jeden zpěvník, ve kterém ten obrázek je?

    Obrázek, na který neukazuje žádný zpěvník, nevidí nikdo. Je to buď sirotek před
    úklidem, nebo uhodnutá cesta.
    """
    return any(can_view_songbook(user, sb) for sb in zpevniky_s_obrazkem(cesta))


# Originální obrázky zpěvníků. Zmenšené varianty servírují /nahled/ a /strana/.
@app.route('/songbooks/<path:filename>')
@login_required
def serve_songbook_image(filename):
    try:
        if not _je_nova_cesta(filename):
            return ("Not Found", 404)
        if not smi_videt_obrazek(current_user, filename):
            # Schválně 404, ne 403: 403 by potvrdilo, že takový soubor existuje, a cesty
            # jsou dnes očíslované od jedničky, takže by se daly procházet.
            return ("Not Found", 404)
        return send_from_directory(str(IMAGES_DIR), filename)
    except Exception:
        # Fallback 404-like behavior without exposing internals
        return ("Not Found", 404)


# ---------- Storage layout helpers (public vs private songbooks) ----------
def _je_nova_cesta(rel_path) -> bool:
    return isinstance(rel_path, str) and rel_path.startswith(('verejne/', 'uzivatele/'))


def _abs_image_path(rel_path: str):
    """Z uložené cesty udělá soubor na disku.

    Cesta musí začínat `verejne/` nebo `uzivatele/<uid>/`. Cokoliv jiného je pozůstatek
    starého tvaru nebo překlep a vrací se None - dřív se to potichu poskládalo do cesty,
    která nikam nevedla.
    """
    if not _je_nova_cesta(rel_path):
        return None
    return IMAGES_DIR / rel_path


ROLE_OBALEK = {'coverfrontout': 'front-out', 'coverfrontin': 'front-in',
               'coverbackin': 'back-in', 'coverbackout': 'back-out'}
# Slot obálky (jak mu říká formulář a sloupce img_path_cover_*) -> role v ROLE_OBALEK
ROLE_OBALEK_PODLE_SLOTU = {'front_outer': 'coverfrontout', 'front_inner': 'coverfrontin',
                           'back_inner': 'coverbackin', 'back_outer': 'coverbackout'}


def _koren_pro_zpevnik(book) -> str:
    """`verejne`, nebo `uzivatele/<user_id>`.

    Dělí se podle toho, kdo obrázek nahrál - ne podle názvu zpěvníku a e-mailu jako dřív.
    `user_id` je celé číslo, které se nikdy nemění, takže se cesta nemá jak rozejít
    se skutečností.
    """
    if getattr(book, 'is_public', 0):
        return 'verejne'
    return f"uzivatele/{book.owner_id}" if getattr(book, 'owner_id', None) else 'verejne'


def _cesta_obalky(book, role: str, pripona: str) -> str:
    """Cesta pro novou obálku. Jméno podle role, ale nikdy ne přes existující soubor:
    přepsání na místě znamenalo, že při nepovedeném uložení (limit místa) byla stará
    obálka pryč, i když databáze ukazovala dál na ni - a úklid po chybě pak ten soubor
    rovnou smazal. S novým jménem zůstane stará obálka netknutá, dokud se uložení
    nepovede; pak ji uklidí smaz_osirele_obrazky."""
    zaklad = f"{_koren_pro_zpevnik(book)}/songbooks/{book.id}/covers/{ROLE_OBALEK.get(role, role)}"
    rel, n = f"{zaklad}{pripona}", 1
    while (IMAGES_DIR / rel).exists() or db.session.query(Obrazek.id).filter_by(cesta=rel).first():
        n += 1
        rel = f"{zaklad}-{n}{pripona}"
    return rel


def _nova_cesta_strany(koren: str, pripona: str) -> str:
    """Další volné číslo v `<koren>/pages/`, rovnou zarezervované prázdným souborem.

    Strana nepatří zpěvníku ani písni - viz docs/ukladani-obrazku.md - takže leží plochá
    a dostane jen pořadové číslo. Číslo se zabírá výhradním vytvořením souboru
    (O_EXCL): editor nahrává strany po jedné a workerů je víc, takže dva souběžné
    požadavky by jinak spočítaly totéž číslo a druhý by první stranu přepsal.
    Volající soubor pak přepíše obsahem; když nahrání selže, má ho smazat.
    """
    adresar = IMAGES_DIR / koren / 'pages'
    adresar.mkdir(parents=True, exist_ok=True)
    nejvyssi = 0
    for p in adresar.iterdir():
        try:
            nejvyssi = max(nejvyssi, int(p.stem))
        except (ValueError, OSError):
            continue
    cislo = nejvyssi + 1
    while True:
        rel = f"{koren}/pages/{cislo:06d}{pripona}"
        try:
            os.close(os.open(IMAGES_DIR / rel, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            return rel
        except FileExistsError:
            cislo += 1


def _nove_id_zpevniku(user_id) -> str:
    """Id soukromého zpěvníku. Ze sekund - dvě kopie založené v téže sekundě by se
    jinak srazily, proto se při kolizi přidá pořadí."""
    zaklad = f"u{user_id}-{int(time.time())}"
    kandidat, n = zaklad, 1
    while db.session.get(Songbook, kandidat) is not None:
        n += 1
        kandidat = f"{zaklad}-{n}"
    return kandidat


def _next_public_songbook_id() -> str:
    """Lowest free 5-digit id, so admin-created books keep the 00001.. numbering."""
    taken = {sid for (sid,) in db.session.query(Songbook.id).all()}
    n = 1
    while f"{n:05d}" in taken:
        n += 1
    return f"{n:05d}"


# ---------- Strany zpěvníku ----------
def cislo_strany(sb: Songbook, strana: Strana) -> int:
    """Číslo vytištěné na straně - to, co uživatel vidí ve čtečce a v obsahu."""
    return (sb.prvni_cislo_strany or 1) + strana.poradi


def prerovnej_strany(sb: Songbook, strany):
    """Zapíše `strany` jako obsah zpěvníku v tomhle pořadí, od nuly bez mezer.

    Dvakrát, protože (songbook_id, poradi) je unikátní a SQLite to hlídá řádek po
    řádku: přehození dvou stran by v jednom kroku narazilo samo na sebe.
    """
    for i, strana in enumerate(strany):
        strana.poradi = -1 - i
    db.session.flush()
    for i, strana in enumerate(strany):
        strana.poradi = i
    db.session.flush()


def strany_pisne(song_id, songbook_id=None):
    """Strany, na kterých píseň leží, v pořadí písně.

    Bez zpěvníku vrátí strany z jednoho (prvního podle id) zpěvníku, kde píseň je - to
    je „píseň sama“, když ji někdo přidává jinam. Ve všech zpěvnících je tatáž.
    """
    q = (db.session.query(Strana).join(PisenNaStrane, PisenNaStrane.strana_id == Strana.id)
         .filter(PisenNaStrane.song_id == song_id))
    if songbook_id is None:
        prvni = (db.session.query(Strana.songbook_id)
                 .join(PisenNaStrane, PisenNaStrane.strana_id == Strana.id)
                 .filter(PisenNaStrane.song_id == song_id)
                 .order_by(Strana.songbook_id).limit(1).scalar())
        if prvni is None:
            return []
        songbook_id = prvni
    return (q.filter(Strana.songbook_id == songbook_id)
            .order_by(PisenNaStrane.poradi_v_pisni, Strana.poradi).all())


def odeber_pisen_ze_zpevniku(sb: Songbook, song_id) -> list:
    """Odebere píseň ze zpěvníku. Strany, které nesly jen ji, zmizí; strana sdílená
    s jinou písní zůstane a přijde jen o vazbu.

    Necommituje. Vrací cesty obrázků, které po commitu zkontroluje
    `smaz_osirele_obrazky` - tutéž stranu může mít i jiný zpěvník.
    """
    kandidati = []
    # Kolekce mohla zastarat, když v témže požadavku přibyly strany přes session.
    db.session.flush()
    db.session.expire(sb, ['strany'])
    for strana in strany_pisne(song_id, sb.id):
        for vazba in list(strana.pisne):
            if vazba.song_id == song_id:
                strana.pisne.remove(vazba)
        if not strana.pisne:
            if strana.image_path:
                kandidati.append(strana.image_path)
            sb.strany.remove(strana)
    db.session.flush()
    prerovnej_strany(sb, list(sb.strany))
    return kandidati


def smaz_pisne_mimo_zpevniky(song_ids):
    """Smaže písně, které po úpravě nejsou v žádném zpěvníku. Necommituje.

    Píseň bez zpěvníku nikdo nenajde ani neotevře, takže ji nemá smysl držet. Dřív
    tohle dělala jen část cest (smazání písně ano, uložení editoru a smazání účtu ne)
    a písně bez zpěvníku se hromadily.
    """
    smazano = 0
    for song_id in set(song_ids):
        if db.session.query(PisenNaStrane.id).filter_by(song_id=song_id).first():
            continue
        pisen = db.session.get(Song, song_id)
        if pisen is not None:
            db.session.delete(pisen)
            smazano += 1
    return smazano


def pisne_zpevniku(sb_id):
    """Id všech písní ve zpěvníku."""
    return {r[0] for r in db.session.query(PisenNaStrane.song_id)
            .join(Strana, Strana.id == PisenNaStrane.strana_id)
            .filter(Strana.songbook_id == sb_id).distinct()}


# Sloupce s obálkami. Na jednom místě, ať se seznam nemusí opisovat v každé funkci,
# která obálky prochází.
SLOTY_OBALEK = [
    ('img_path_cover_preview', 'náhled'),
    ('img_path_cover_front_outer', 'přední ven'),
    ('img_path_cover_front_inner', 'přední dovnitř'),
    ('img_path_cover_back_inner', 'zadní dovnitř'),
    ('img_path_cover_back_outer', 'zadní ven'),
]


def smaz_osirele_obrazky(kandidati):
    """Smaže obrázky, na které už z databáze nikdo neukazuje.

    Odebrání strany ze zpěvníku dosud mazalo soubor jen u soukromých zpěvníků. U veřejných
    se jen zrušil odkaz a soubor zůstal ležet - tak vznikly ty, které se musely uklízet
    ručně. Tohle to dodělává pro obě cesty.

    Smazat se smí teprve tehdy, když na řádek v `images` neukazuje žádná strana ani
    obálka. Tentýž obrázek totiž může být stranou ve víc zpěvnících - když si někdo
    přidá veřejnou píseň do svého, sedmdesát písniček dnes je.

    Volat až po commitu, jinak dotazy uvidí ještě neodstraněné řádky.
    """
    kandidati = {c for c in kandidati if c}
    if not kandidati:
        return 0

    smazano = 0
    osirele = []
    for obraz in Obrazek.query.filter(Obrazek.cesta.in_(kandidati)).all():
        pouzity = (
            db.session.query(Strana.id).filter_by(image_id=obraz.id).first()
            or db.session.query(NavrzenaStrana.id).filter(db.or_(
                NavrzenaStrana.pdf_id == obraz.id, NavrzenaStrana.nahled_id == obraz.id)).first()
            or db.session.query(navrh_obrazky.c.navrzena_id).filter(navrh_obrazky.c.image_id == obraz.id).first()
            or db.session.query(sablona_obrazky.c.sablona_id).filter(sablona_obrazky.c.image_id == obraz.id).first()
            or db.session.query(Songbook.id).filter(db.or_(
                Songbook.cover_preview_id == obraz.id,
                Songbook.cover_front_outer_id == obraz.id,
                Songbook.cover_front_inner_id == obraz.id,
                Songbook.cover_back_inner_id == obraz.id,
                Songbook.cover_back_outer_id == obraz.id)).first()
        )
        if pouzity:
            continue
        cesta = _abs_image_path(obraz.cesta)
        try:
            if cesta and cesta.is_file():
                cesta.unlink()
                smazano += 1
        except OSError as chyba:
            # Nepodařené smazání nesmí shodit požadavek, který uživatel poslal. Nejhorší
            # následek je soubor navíc na disku, což kontrola_zpevniku.py stejně najde.
            app.logger.warning("obrázek %s se nepodařilo smazat: %s", obraz.cesta, chyba)
        # Řádek jde pryč i tehdy, když soubor na disku nebyl - jinak by v images
        # zůstával odkaz na nic.
        osirele.append(obraz)

    if osirele:
        for obraz in osirele:
            db.session.delete(obraz)
        db.session.commit()
    return smazano


def slugify(value: str, maxlen: int = 60) -> str:
    """Create filesystem-friendly slug from arbitrary string.

    - Normalizes unicode to ASCII
    - Lowercases, replaces non [a-z0-9._-] with '-'
    - Collapses duplicate separators and trims length
    """
    if not value:
        return ""
    value = unicodedata.normalize('NFKD', str(value)).encode('ascii', 'ignore').decode('ascii')
    value = value.lower()
    # replace '@' with '-' explicitly to keep email readable
    value = value.replace('@', '-')
    value = re.sub(r"[^a-z0-9._-]+", "-", value)
    value = re.sub(r"[-_.]{2,}", lambda m: m.group(0)[0], value).strip("-._")
    return value[:maxlen] or "_"


def _lighten_hex(hex_color: str, pct: float) -> str:
    try:
        h = (hex_color or '').strip()
        if not h:
            return '#ffffff'
        if h.startswith('#'):
            h = h[1:]
        if len(h) == 3:
            h = ''.join(c*2 for c in h)
        r = int(h[0:2], 16)
        g = int(h[2:4], 16)
        b = int(h[4:6], 16)
        p = max(0.0, min(100.0, float(pct))) / 100.0
        mix = lambda c: int(round(c + (255 - c) * p))
        to2 = lambda n: format(n, '02x')
        return f"#{to2(mix(r))}{to2(mix(g))}{to2(mix(b))}"
    except Exception:
        return '#ffffff'

# ---------- VALIDACE ----------
def is_valid_email(email):
    return re.match(r"[^@]+@[^@]+\.[^@]+", email)


VELKA_PISMENA = 'ABCDEFGHIJKLMNOPQRSTUVWXYZÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ'
PISMENA_A_CISLICE = VELKA_PISMENA + VELKA_PISMENA.lower() + '0123456789'


def chyba_hesla(heslo: str):
    """Vrací popis první nesplněné podmínky, nebo None když je heslo v pořádku.

    Stejná pravidla hlídá i formulář v prohlížeči, ale ten se dá obejít vypnutým
    JavaScriptem, takže poslední slovo má server.
    """
    if len(heslo) < 8:
        return 'Heslo musí mít aspoň 8 znaků.'
    if not any(z in VELKA_PISMENA for z in heslo):
        return 'Heslo musí obsahovat velké písmeno.'
    if all(z in PISMENA_A_CISLICE for z in heslo):
        return 'Heslo musí obsahovat speciální znak, například . , ! ? - _ # @'
    return None


# ---------- OMEZENÍ POKUSŮ O PŘIHLÁŠENÍ ----------
# Bez tohohle jde hesla zkoušet donekonečna. Počítá se ve dvou rovinách zvlášť: na e-mail,
# aby nešlo louskat konkrétní účet, a na IP adresu, aby nešlo zkoušet jedno heslo proti
# mnoha účtům.
OKNO_POKUSU = timedelta(minutes=15)
MAX_POKUSU_EMAIL = 5
MAX_POKUSU_IP = 20
DRZET_POKUSY = timedelta(hours=24)


def _ip_klienta():
    # ProxyFix už hlavičku X-Forwarded-For vyhodnotil, takže remote_addr je skutečný klient.
    return request.remote_addr or 'neznama'


def prihlaseni_zablokovano(email):
    """Vyčerpal někdo počet pokusů? Vrací zbývající minuty, nebo None když je čisto."""
    od = datetime.utcnow() - OKNO_POKUSU
    for sloupec, hodnota, limit in ((LoginAttempt.email, (email or '').lower(), MAX_POKUSU_EMAIL),
                                    (LoginAttempt.ip, _ip_klienta(), MAX_POKUSU_IP)):
        pokusy = (LoginAttempt.query
                  .filter(sloupec == hodnota, LoginAttempt.cas >= od)
                  .order_by(LoginAttempt.cas.asc()).all())
        if len(pokusy) >= limit:
            # Odblokuje se, až nejstarší pokus vypadne z okna.
            zbyva = (pokusy[0].cas + OKNO_POKUSU) - datetime.utcnow()
            return max(1, int(zbyva.total_seconds() // 60) + 1)
    return None


def zaznamenej_neuspesny_pokus(email):
    db.session.add(LoginAttempt(email=(email or '').lower(), ip=_ip_klienta(),
                                cas=datetime.utcnow()))
    # Úklid starých záznamů při zápisu, ať tabulka neroste donekonečna.
    LoginAttempt.query.filter(LoginAttempt.cas < datetime.utcnow() - DRZET_POKUSY).delete()
    db.session.commit()


def zapomen_pokusy(email):
    LoginAttempt.query.filter(
        (LoginAttempt.email == (email or '').lower()) | (LoginAttempt.ip == _ip_klienta())
    ).delete(synchronize_session=False)
    db.session.commit()

# ---------- MODELY ----------
# Používej modely pouze z backend/models.py (viz import výše)

# ---------- LOGIN ----------
@login_manager.user_loader
def load_user(user_id):
    """`<id>:<verze přihlášení>` (User.get_id). Přihlášení se starší verzí neplatí -
    tak funguje odhlášení ze všech zařízení. Relace z doby před verzí nesou jen id;
    platí, dokud se účtu verze nezvýší, takže nasazení nikoho neodhlásilo."""
    uid, _, verze = str(user_id).partition(':')
    try:
        user = db.session.get(User, int(uid))
        verze = int(verze or 0)
    except ValueError:
        return None
    if user is None or verze != (user.verze_prihlaseni or 0):
        return None
    return user


def odhlas_vsude(user):
    """Zneplatní všechna přihlášení účtu. Necommituje."""
    user.verze_prihlaseni = (user.verze_prihlaseni or 0) + 1

# ---------- ROUTY ----------
POMALY_POZADAVEK_S = 3   # od kolika sekund se požadavek zapíše do logu jako pomalý


@app.before_request
def _zacatek_pozadavku():
    g.zacatek_pozadavku = time.time()


@app.before_request
def _zapis_aktivitu():
    """Poslední aktivita účtu, nejvýš jeden zápis denně. Podle ní se pozná neaktivní
    účet (flask neaktivni-ucty) - samotné přihlášení by nestačilo, kdo zůstává
    přihlášený, se znovu nepřihlašuje. Admin přihlášený jako uživatel se nepočítá."""
    if (request.endpoint == 'static' or not current_user.is_authenticated
            or is_guest(current_user) or session.get('spravce_zpet') or current_user.zablokovan):
        return None
    posledni = current_user.posledni_prihlaseni
    if posledni is None or posledni.date() < datetime.now().date():
        current_user.posledni_prihlaseni = datetime.now()
        db.session.commit()
    return None


ZABLOKOVANY_UCET = 'Účet je zablokovaný. Pro odblokování kontaktujte správce.'


@app.before_request
def _zablokovany_ucet():
    """Zablokovaný účet nesmí nic, ani v relaci přihlášené před zablokováním: odhlásí
    se a dostane hlášku. Statické soubory projdou, ať se přihlašovací stránka vykreslí."""
    if request.endpoint == 'static' or not current_user.is_authenticated:
        return None
    if not getattr(current_user, 'zablokovan', False):
        return None
    session.pop('spravce_zpet', None)
    logout_user()
    if request.path.startswith('/api/') or request.is_json:
        return jsonify({'ok': False, 'error': ZABLOKOVANY_UCET}), 403
    flash(ZABLOKOVANY_UCET, 'error')
    return redirect(url_for('login'))


@app.after_request
def _zapis_pomaly_pozadavek(odpoved):
    """Pomalý požadavek do logu s cestou a účtem - ať je vidět, co server brzdí, dřív
    než to gunicorn zabije na timeoutu (to zapisuje gunicorn_conf.worker_abort)."""
    zacatek = g.get('zacatek_pozadavku')
    if zacatek is not None:
        trvani = time.time() - zacatek
        if trvani >= POMALY_POZADAVEK_S:
            ucet = getattr(current_user, 'id', None) if current_user else None
            app.logger.warning("POMALÝ POŽADAVEK %.1f s: %s %s (účet %s, stav %s)",
                               trvani, request.method, request.full_path.rstrip('?'),
                               ucet, odpoved.status_code)
    return odpoved


@app.route('/favicon.ico')
def favicon():
    """Prohlížeče si o ikonu říkají i samy na kořeni domény (záložky, historie), bez
    ohledu na <link rel="icon"> ve stránce."""
    return send_from_directory(app.static_folder, 'img/icons/favicon.ico',
                               mimetype='image/vnd.microsoft.icon', max_age=86400)


@app.route('/')
def index():
    return render_template('index.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    # Přihlášený účet nemá na přihlašovací stránce co dělat. Jen GET a ne host - host se
    # přes tlačítko Přihlásit dostává právě sem, aby se přihlásil vlastním účtem.
    if (request.method == 'GET' and current_user.is_authenticated
            and not is_guest(current_user)):
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']

        zbyva = prihlaseni_zablokovano(email)
        if zbyva is not None:
            # Heslo se schválně ani neověřuje - jinak by šlo měřením času zjistit,
            # jestli bylo správné.
            flash(f'Příliš mnoho pokusů o přihlášení. Další pokus jde za {zbyva} min.', 'error')
            return render_template('auth.html')

        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password, password):
            zapomen_pokusy(email)
            if user.zablokovan:
                # Až po ověření hesla - jinak by šlo zjistit, které účty jsou zablokované.
                flash(ZABLOKOVANY_UCET, 'error')
                return render_template('auth.html')
            user.posledni_prihlaseni = datetime.now()
            db.session.commit()
            session.pop('spravce_zpet', None)
            login_user(user)
            return redirect(url_for('dashboard'))
        else:
            zaznamenej_neuspesny_pokus(email)
            # Stejná hláška pro neexistující účet i špatné heslo, ať se nedá zjistit,
            # které e-maily jsou zaregistrované.
            flash('Nesprávné přihlašovací údaje', 'error')
    return render_template('auth.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']

        if not is_valid_email(email):
            flash('Neplatná e-mailová adresa', 'error')
            return redirect(url_for('register'))

        chyba = chyba_hesla(password)
        if chyba:
            flash(chyba, 'error')
            return redirect(url_for('register'))
        if password != (request.form.get('password2') or password):
            flash('Hesla se neshodují.', 'error')
            return redirect(url_for('register'))

        if User.query.filter_by(email=email).first():
            flash('Účet už existuje', 'error')
            return redirect(url_for('register'))
        else:
            hashed_password = generate_password_hash(password, method='pbkdf2:sha256', salt_length=16)
            ted = datetime.now()
            # Nový účet nic nezmeškal - tečka Novinek až u další verze.
            new_user = User(email=email, password=hashed_password, role='user',
                            email_verified=False, vytvoreno=ted, posledni_prihlaseni=ted,
                            novinky_videne=verze_webu.posledni_funkcni())
            db.session.add(new_user)
            db.session.commit()
            # Nepouštíme ho pryč a nenutíme ho nejdřív ověřit. Kdyby si adresu překlepl nebo
            # zpráva spadla do spamu, zůstal by s mrtvým účtem a nemá se jak dostat dovnitř.
            # Dovnitř tedy může, jen s omezením a s pruhem nahoře.
            login_user(new_user)
            if posli_overovaci_email(new_user):
                flash('Registrace proběhla. Na adresu odešel ověřovací e-mail.', 'success')
            else:
                flash('Registrace proběhla, ale ověřovací e-mail se nepodařilo odeslat. '
                      'Adresa může obsahovat překlep nebo neexistovat - opravit ji jde '
                      'v nabídce účtu (Účet → E-mail).', 'error')
            return redirect(url_for('vitejte'))

    return render_template('auth.html')

@app.route('/logout', methods=['POST'])
def logout():
    session.pop('spravce_zpet', None)
    logout_user()
    return redirect(url_for('login'))

@app.route('/guest-login')
def guest_login():
    guest_email = "guest@guest.com"
    guest_password = "guest"  # může být cokoliv

    user = User.query.filter_by(email=guest_email).first()
    if not user:
        hashed_password = generate_password_hash(guest_password, method='pbkdf2:sha256')
        user = User(email=guest_email, password=hashed_password, role='guest')
        db.session.add(user)
        db.session.commit()

    login_user(user)
    return redirect(url_for('dashboard'))

def posli_overovaci_email(user) -> bool:
    """Odešle ověřovací odkaz. Vrací, jestli se to povedlo - volající o tom uživatele zpraví."""
    try:
        from .mail import posli_email
        from .tokeny import token_overeni
    except ImportError:
        from mail import posli_email
        from tokeny import token_overeni
    odkaz = url_for('overit_email', token=token_overeni(user), _external=True)
    try:
        posli_email(
            user.email,
            "Potvrzení e-mailové adresy - Digi zpěvník",
            "Dobrý den,\n\n"
            "někdo si na webu Digi zpěvník zaregistroval účet s touto e-mailovou adresou. "
            "Registraci dokončí potvrzení adresy - otevřením následující stránky "
            "a stisknutím tlačítka na ní:\n\n"
            f"{odkaz}\n\n"
            "Odkaz platí 24 hodin. Samotné otevření stránky nic nepotvrzuje, potvrzení "
            "provede až stisknutí tlačítka.\n\n"
            "Bez potvrzení se s adresou nedá pracovat a účet zůstane omezený - zprávu, "
            "která přišla omylem, stačí smazat.\n\n"
            "https://digizpevnik.cz\n\n"
            "Tato zpráva byla vygenerována automaticky, odpovědi na ni se nečtou.\n",
            "<p>Dobrý den,</p>"
            "<p>někdo si na webu <strong>Digi zpěvník</strong> zaregistroval účet s touto "
            "e-mailovou adresou. Registraci dokončí potvrzení adresy:</p>"
            f'<p><a href="{odkaz}">Potvrdit e-mailovou adresu</a></p>'
            "<p>Odkaz platí 24 hodin. Samotné otevření stránky nic nepotvrzuje, potvrzení "
            "provede až stisknutí tlačítka na ní.</p>"
            "<p>Bez potvrzení se s adresou nedá pracovat a účet zůstane omezený - zprávu, "
            "která přišla omylem, stačí smazat.</p>"
            "<p>Tato zpráva byla vygenerována automaticky, odpovědi na ni se nečtou.</p>",
        )
        return True
    except Exception as chyba:  # noqa: BLE001 - registrace nesmí spadnout kvůli poště
        app.logger.error("Ověřovací e-mail pro %s se neodeslal: %s", user.email, chyba)
        return False


ZNAME_MOTIVY = {'green', 'blue', 'dark', 'purple', 'amber', 'slate', 'teal',
                'emerald', 'cyan', 'indigo', 'rose', 'pink'}


NAHLEDY_DIR = Path(__file__).parent.parent / 'data' / 'nahledy'
# Profilové fotky. Mimo data/images schválně: nejsou stranou ani obálkou, do limitu
# místa se nepočítají a kontrola osiřelých obrázků o nich nemá co vědět.
PROFILY_DIR = Path(__file__).parent.parent / 'data' / 'profily'
PROFILOVKA_PX = 256
MAX_PREZDIVKA = 40

# Barvy koleček s iniciálami. Podle id uživatele, aby měl každý pořád tutéž a lidé
# v seznamu přátel šli od sebe rozeznat i bez fotky. Všechny nesou bílý text (>= 4,5 : 1).
BARVY_INICIAL = ['#2E7D32', '#1565C0', '#6A1B9A', '#AD1457', '#C62828', '#00695C',
                 '#4E342E', '#283593', '#B34700', '#37474F']


def jmeno_uzivatele(u):
    """Jak uživatele ukazovat ostatním: přezdívka, a když není, e-mail."""
    if u is None:
        return ''
    return (getattr(u, 'prezdivka', None) or '').strip() or getattr(u, 'email', '') or ''


def inicialy(u):
    prez = (getattr(u, 'prezdivka', None) or '').strip()
    if prez:
        slova = [w for w in re.split(r'[\s·\-–_.]+', prez) if w]
        return ''.join(w[0] for w in slova[:2]).upper() or prez[0].upper()
    email = getattr(u, 'email', '') or '?'
    return email[0].upper()


def url_profilovky(u):
    if not getattr(u, 'fotka', None):
        return None
    return url_for('profilovka', uid=u.id, soubor=u.fotka)


def uzivatel_info(u):
    """Uživatel pro JavaScript (okno sdílení, přátelé): jméno, e-mail a podoba kolečka."""
    return {'id': u.id, 'email': u.email, 'jmeno': jmeno_uzivatele(u),
            'prezdivka': (u.prezdivka or '').strip() or None,
            'fotka': url_profilovky(u), 'inicialy': inicialy(u),
            'barva': BARVY_INICIAL[u.id % len(BARVY_INICIAL)]}


def avatar(u, velikost=32):
    """Kulatý obrázek uživatele do šablony: fotka, nebo kolečko s iniciálami."""
    if u is None:
        return Markup('')
    info = uzivatel_info(u)
    titulek = escape(info['jmeno'])
    if info['fotka']:
        # data-inicialy/barva: když soubor fotky chybí, nahradí ji iniciálami JS v dashboard_base.
        return Markup(f'<img class="avatar" src="{escape(info["fotka"])}" alt="" draggable="false" '
                      f'data-inicialy="{escape(info["inicialy"])}" data-barva="{info["barva"]}" '
                      f'width="{velikost}" height="{velikost}" title="{titulek}" '
                      f'style="--avatar: {velikost}px">')
    return Markup(f'<span class="avatar avatar-inicialy" aria-hidden="true" title="{titulek}" '
                  f'style="--avatar: {velikost}px; background: {info["barva"]}">'
                  f'{escape(info["inicialy"])}</span>')


app.jinja_env.globals.update(jmeno=jmeno_uzivatele, avatar=avatar)


def _nahledy():
    try:
        from . import nahledy
    except ImportError:
        import nahledy
    return nahledy


def url_nahledu(songbook):
    """Adresa zmenšeného náhledu obálky, nebo None když zpěvník obálku nemá.

    Klíč je součástí adresy schválně - po výměně obálky se adresa změní, takže se náhled
    udělá znovu sám a prohlížeč nepodstrčí starý obrázek z cache.
    """
    rel = getattr(songbook, 'img_path_cover_preview', None)
    if not rel:
        return None
    zdroj = _abs_image_path(rel)
    if not zdroj:
        return None
    n = _nahledy()
    k = n.klic(zdroj, n.OBALKA)
    if not k:
        return None
    if not n.soubor_nahledu(NAHLEDY_DIR, songbook.id, k).exists():
        # Stejně jako u stran: originál hned, náhled se dopočítá na pozadí.
        dopocitej_nahledy(songbook.id)
        return url_for('serve_songbook_image', filename=rel)
    return url_for('nahled_obalky', book_id=songbook.id, klic=k)


app.jinja_env.globals['url_nahledu'] = url_nahledu


@app.route('/nahled/<book_id>/<klic>.webp')
@login_required
def nahled_obalky(book_id, klic):
    songbook = Songbook.query.get_or_404(book_id)
    if not can_view_songbook(current_user, songbook):
        return ("Access denied", 403)

    rel = songbook.img_path_cover_preview
    zdroj = _abs_image_path(rel) if rel else None
    n = _nahledy()
    if not zdroj or n.klic(zdroj, n.OBALKA) != klic:
        # Klíč nesedí na dnešní obálku - odkaz je z dřívějška. Ať si prohlížeč vyzvedne
        # aktuální adresu, místo aby dostal cizí obrázek.
        return ("Not Found", 404)

    cil = n.soubor_nahledu(NAHLEDY_DIR, book_id, klic)
    if not cil.exists() and not n.vyrob(zdroj, cil, n.OBALKA):
        # Když se náhled nepovede, ať stránka nezůstane bez obrázku.
        return redirect(url_for('serve_songbook_image', filename=rel))
    n.uklid_starych(NAHLEDY_DIR, book_id, klic)

    odpoved = send_from_directory(str(NAHLEDY_DIR), cil.name)
    # Ta adresa už nikdy neponese jiný obsah, protože klíč je z obsahu originálu.
    odpoved.headers['Cache-Control'] = 'public, max-age=31536000, immutable'
    return odpoved


def url_strany(rel):
    """Adresa zmenšené strany pro čtečku, nebo původní obrázek, když se klíč nedá spočítat.

    Vrací se vždycky něco použitelného - když se na náhled nedostane (chybějící soubor,
    nečitelný stat), čtečka dostane originál a jen se nic neušetří.
    """
    if not rel:
        return None
    zdroj = _abs_image_path(rel)
    n = _nahledy()
    k = n.klic(zdroj, n.STRANA) if zdroj else None
    if not k:
        return url_for('serve_songbook_image', filename=rel)
    # Náhled ještě není: rovnou originál, ať čtečka nečeká na výrobu. Dopočítá ho
    # dopocitej_nahledy na pozadí a příští otevření už dostane náhled.
    if not n.soubor_strany(NAHLEDY_DIR, n.otisk_cesty(rel), k).exists():
        g.chybi_nahled = True
        return url_for('serve_songbook_image', filename=rel)
    # `.webp` na konci schválně: adresa nese cestu k originálu, aby se z ní dal náhled
    # vyrobit, ale obsah je WebP. Bez té přípony vypadá v inspektoru jako plné PNG
    # a není jak poznat, že zmenšování vůbec funguje.
    return url_for('nahled_strany', klic=k, filename=rel + '.webp')


app.jinja_env.globals['url_strany'] = url_strany


def misto_uzivatele(user):
    """Kolik místa účet zabral, pro zobrazení v panelu účtu.

    Vrací None u hosta a admina - admin zakládá veřejné zpěvníky, které se nikomu
    nezapočítávají, takže by mu ukazatel pořád svítil nulu a jen mátl.
    """
    if not getattr(user, 'is_authenticated', False) or getattr(user, 'role', None) in ('guest', 'admin'):
        return None
    zabrano = zabrane_misto(user.id)
    limit = limit_uzivatele(user)
    podil = zabrano / limit if limit else 0
    return {
        'zabrano': zabrano,
        'kvota': limit,
        'procent': min(100, round(podil * 100)),
        # Dva prahy: nad polovinou stojí za to o tom vědět, nad 85 % už je potřeba
        # něco udělat, než nahrávání spadne na strop.
        'stav': 'kriticky' if podil >= 0.85 else ('varovani' if podil >= 0.5 else 'ok'),
        'zamceno': len(zamcene_zpevniky(user)),
    }


def mb(bajtu):
    """Velikost pro člověka. Desetinné místo jen pod 100 MB, ať to neskáče."""
    h = (bajtu or 0) / 1024 / 1024
    if h < 1:
        # Pod megabajt v kB, jinak by strana za 50 kB vypadala jako „0,0 MB“.
        return f"{(bajtu or 0) / 1024:.0f} kB"
    return (f"{h:.1f}".replace('.', ',') if h < 100 else f"{h:.0f}") + " MB"


def misto_zpevniku(book):
    """Kolik místa zpěvník zabírá, pro pruh u dlaždice. U veřejného, u admina a hosta
    nic - jim se nic nepočítá."""
    if (book is None or getattr(book, 'is_public', 0) or not current_user.is_authenticated
            or getattr(current_user, 'role', None) in ('guest', 'admin')):
        return None
    bajtu = cena_zpevniku([book.id])
    # Celek účtu je u všech dlaždic stejný, počítá se jednou za požadavek.
    try:
        celkem = g._misto_uctu
    except AttributeError:
        celkem = g._misto_uctu = zabrane_misto(current_user.id)
    limit = limit_uzivatele(current_user) or 1

    def procenta(b):
        p = b * 100 / limit
        return p, ('méně než 1 %' if p < 1 else f"{p:.0f} %")

    procent, text_ = procenta(bajtu)
    procent_celkem, text_celkem = procenta(max(celkem, bajtu))
    return {
        'bajtu': bajtu,
        'sirka': max(1.5, min(100.0, procent)),     # i malý zpěvník je v pruhu vidět
        'text': text_,
        'celkem_bajtu': max(celkem, bajtu),
        'celkem_sirka': max(1.5, min(100.0, procent_celkem)),
        'celkem_text': text_celkem,
        'limit': limit,
    }


app.jinja_env.globals['misto_uzivatele'] = misto_uzivatele
app.jinja_env.globals['misto_zpevniku'] = misto_zpevniku
app.jinja_env.globals['mb'] = mb



def mapa_stran(page_files):
    """Pro každou stranu ve zpěvníku adresa jejího náhledu: {cesta: adresa}.

    Čtečka si adresu náhledu nemůže složit sama, protože v sobě nese otisk originálu.
    Počítá se tedy jednou na serveru a do stránky se pošle hotová mapa.
    """
    mapa = {}
    for pair in page_files or []:
        for page in pair or []:
            if not page:
                continue
            if isinstance(page, dict) and page.get('navrh'):
                continue
            rel = page if isinstance(page, str) else page.get('file')
            if not rel or rel in ('none', 'blank') or rel in mapa:
                continue
            adresa = url_strany(rel)
            if adresa:
                mapa[rel] = adresa
    return mapa


app.jinja_env.globals['mapa_stran'] = mapa_stran



def _je_pod(cesta: Path, koren: Path) -> bool:
    """Leží soubor opravdu pod povoleným kořenem? Jméno přichází z adresy, takže se na
    jeho nevinnost nedá spoléhat."""
    try:
        return koren.resolve() in cesta.resolve().parents
    except OSError:
        return False


@app.route('/strana/<klic>/<path:filename>')
@login_required
def nahled_strany(klic, filename):
    """Zmenšená strana pro čtečku. Originál zůstává na /songbooks/<filename>."""
    if not filename.endswith('.webp'):
        return ("Not Found", 404)
    filename = filename[:-len('.webp')]
    zdroj = _abs_image_path(filename)
    n = _nahledy()
    if not zdroj or not _je_pod(zdroj, IMAGES_DIR):
        return ("Not Found", 404)
    if n.klic(zdroj, n.STRANA) != klic:
        # Klíč nesedí na dnešní podobu obrázku - odkaz je z dřívějška. Ať si prohlížeč
        # vyzvedne aktuální adresu, místo aby dostal cizí obrázek.
        return ("Not Found", 404)
    if not smi_videt_obrazek(current_user, filename):
        return ("Not Found", 404)

    otisk = n.otisk_cesty(filename)
    cil = n.soubor_strany(NAHLEDY_DIR, otisk, klic)
    if not cil.exists() and not n.vyrob(zdroj, cil, n.STRANA):
        # Když se náhled nepovede, ať čtečka nezůstane bez strany.
        return redirect(url_for('serve_songbook_image', filename=filename))
    n.uklid_starych_stran(NAHLEDY_DIR, otisk, klic)

    odpoved = send_from_directory(str(NAHLEDY_DIR / 'strany'), cil.name)
    # Ta adresa už nikdy neponese jiný obsah, protože klíč je z obsahu originálu.
    odpoved.headers['Cache-Control'] = 'public, max-age=31536000, immutable'
    return odpoved


@app.route('/api/nastaveni/tema', methods=['POST'])
@login_required
def uloz_tema():
    """Zapamatuje si vybraný motiv u účtu, ať ho uživatel nepřepíná na každém zařízení."""
    tema = (request.get_json(silent=True) or {}).get('tema') or request.form.get('tema')
    if tema not in ZNAME_MOTIVY:
        return jsonify({'ok': False, 'error': 'neznámý motiv'}), 400
    if is_guest(current_user):
        # Host je sdílený účet, takže by si volbu přepisovali navzájem.
        return jsonify({'ok': True, 'ulozeno': False})
    current_user.theme = tema
    db.session.commit()
    return jsonify({'ok': True, 'ulozeno': True})


@app.route('/profil')
@login_required
def profil():
    """Účet je okno v nabídce účtu; stará adresa ho jen otevře."""
    return redirect(url_for('dashboard', okno='ucet'))


@app.route('/okno/<co>')
@login_required
def okno_uctu(co):
    """Obsah oken Účet a Přátelé. Okno si ho stáhne při otevření a po každé změně znovu,
    takže je vždycky aktuální (místo přátel, žádosti)."""
    if is_guest(current_user) or co not in ('ucet', 'pratele'):
        return ("Not Found", 404)
    if co == 'ucet':
        return render_template('_ucet_obsah.html')
    pratele = [(u, prehled_pritele(current_user, u)) for u in pratele_uzivatele(current_user.id)]
    odeslane = (Pratelstvi.query.filter_by(od_id=current_user.id, prijato=False)
                .order_by(Pratelstvi.vytvoreno).all())
    return render_template('_pratele_obsah.html', pratele=pratele, odeslane=odeslane,
                           prichozi=zadosti_pro(current_user),
                           navrhy=navrhy_pratel(current_user))


@app.route('/profil/email', methods=['POST'])
@login_required
def zmena_emailu():
    """Nová adresa, potvrzená heslem. Do ověření nové adresy platí omezení jako u nového
    účtu - jinak by šlo ověřený účet přepsat na adresu, která nikomu nepatří.
    Řeší i překlep při registraci: účet s nedoručitelnou adresou jde opravit."""
    if is_guest(current_user):
        return jsonify({'ok': False, 'error': 'Host e-mail nemá.'}), 403
    zamek = zamceno_v_cizim_uctu()
    if zamek:
        return zamek
    data = request.get_json(silent=True) or {}
    novy = (data.get('email') or '').strip()
    if not check_password_hash(current_user.password, data.get('heslo') or ''):
        zaznamenej_neuspesny_pokus(current_user.email)
        return jsonify({'ok': False, 'error': 'Současné heslo nesouhlasí.'}), 400
    if not is_valid_email(novy):
        return jsonify({'ok': False, 'error': 'Neplatná e-mailová adresa.'}), 400
    if novy.lower() == current_user.email.lower():
        return jsonify({'ok': False, 'error': 'To je současná adresa.'}), 400
    if User.query.filter(db.func.lower(User.email) == novy.lower()).first():
        return jsonify({'ok': False, 'error': 'Tuto adresu už používá jiný účet.'}), 400
    current_user.email = novy
    current_user.email_verified = False
    db.session.commit()
    odeslano = posli_overovaci_email(current_user)
    return jsonify({'ok': True, 'zprava': 'E-mail je změněný. ' + (
        'Na novou adresu jsme poslali ověřovací e-mail.' if odeslano else
        'Ověřovací e-mail se ale nepodařilo odeslat. Adresa může obsahovat překlep nebo '
        'neexistovat - po opravě jde ověření poslat znovu.')})


# ---------- Verze a Novinky (CHANGELOG.md, backend/verze.py) ----------
app.jinja_env.globals['verze_webu'] = verze_webu.verze
app.jinja_env.globals['stav_gitu'] = verze_webu.stav_gitu
app.jinja_env.globals['ma_novinky'] = lambda u: (u.is_authenticated and not is_guest(u)
                                                 and verze_webu.ma_novinky(u))


@app.route('/novinky')
def novinky():
    """Co přinesla která verze. Veřejná stránka; přihlášenému zhasne tečku Novinek."""
    prihlaseny = current_user.is_authenticated and not is_guest(current_user)
    posledni = verze_webu.posledni_funkcni()
    # Admin přihlášený jako uživatel mu přečtení nezapisuje (jako u aktivity účtu).
    if prihlaseny and posledni and current_user.novinky_videne != posledni and not session.get('spravce_zpet'):
        current_user.novinky_videne = posledni
        db.session.commit()
    return render_template('novinky.html', verze=verze_webu.vsechny_verze(), guest=not prihlaseny)


@app.route('/vitejte')
@login_required
def vitejte():
    """Hned po registraci: nabídka doplnit přezdívku a fotku. Dá se přeskočit."""
    if is_guest(current_user):
        return redirect(url_for('dashboard'))
    return render_template('vitejte.html')


@app.route('/profil/udaje', methods=['POST'])
@login_required
def uloz_profil():
    """Přezdívka. Prázdná = žádná, ukazuje se pak e-mail."""
    if is_guest(current_user):
        return jsonify({'ok': False, 'error': 'Host profil nemá.'}), 403
    data = request.get_json(silent=True) or request.form
    prez = ' '.join((data.get('prezdivka') or '').split())
    if len(prez) > MAX_PREZDIVKA:
        return jsonify({'ok': False, 'error': f'Přezdívka může mít nejvýš {MAX_PREZDIVKA} znaků.'}), 400
    current_user.prezdivka = prez or None
    db.session.commit()
    return jsonify({'ok': True, 'uzivatel': uzivatel_info(current_user)})


@app.route('/profil/fotka', methods=['POST', 'DELETE'])
@login_required
def uloz_profilovku():
    """Nahraje (POST, pole `fotka`) nebo smaže (DELETE) profilovou fotku. Ukládá se
    čtverec vyříznutý ze středu, 256 px, WebP - na kolečko v rozhraní stačí a má pár
    desítek kB. Původní soubor se neukládá."""
    if is_guest(current_user):
        return jsonify({'ok': False, 'error': 'Host profil nemá.'}), 403
    stara = current_user.fotka
    if request.method == 'DELETE':
        current_user.fotka = None
    else:
        soubor = request.files.get('fotka')
        if not soubor:
            return jsonify({'ok': False, 'error': 'Chybí obrázek.'}), 400
        data = soubor.read(MAX_IMAGE_UPLOAD_BYTES + 1)
        if len(data) > MAX_IMAGE_UPLOAD_BYTES:
            return jsonify({'ok': False, 'error': f'Obrázek je větší než {MAX_IMAGE_UPLOAD_MB:g} MB.'}), 413
        try:
            with Image.open(BytesIO(data)) as im:
                im = ImageOps.exif_transpose(im)
                im = im.convert('RGBA' if 'A' in im.getbands() else 'RGB')
                strana = min(im.size)
                levo, nahore = (im.width - strana) // 2, (im.height - strana) // 2
                im = im.crop((levo, nahore, levo + strana, nahore + strana))
                im = im.resize((PROFILOVKA_PX, PROFILOVKA_PX), Image.LANCZOS)
                if im.mode == 'RGBA':
                    podklad = Image.new('RGB', im.size, (255, 255, 255))
                    podklad.paste(im, mask=im.getchannel('A'))
                    im = podklad
                PROFILY_DIR.mkdir(parents=True, exist_ok=True)
                jmeno = f"{current_user.id}-{uuid4().hex[:10]}.webp"
                im.save(PROFILY_DIR / jmeno, 'WEBP', quality=85, method=4)
        except Exception:  # noqa: BLE001 - cokoliv nečitelného je pro uživatele totéž
            return jsonify({'ok': False, 'error': 'Soubor se nepodařilo přečíst jako obrázek.'}), 400
        current_user.fotka = jmeno
    db.session.commit()
    if stara and stara != current_user.fotka:
        (PROFILY_DIR / stara).unlink(missing_ok=True)
    return jsonify({'ok': True, 'uzivatel': uzivatel_info(current_user)})


@app.route('/profilovka/<int:uid>/<soubor>')
@login_required
def profilovka(uid, soubor):
    """Fotku vidí každý přihlášený - ukazuje se u sdílení a v přátelích. Jméno souboru
    se při změně mění, takže adresa smí být v cache natvrdo."""
    u = db.session.get(User, uid)
    if u is None or u.fotka != soubor:
        return ("Not Found", 404)
    odpoved = send_from_directory(str(PROFILY_DIR), soubor, mimetype='image/webp')
    odpoved.headers['Cache-Control'] = 'private, max-age=31536000, immutable'
    return odpoved


@app.route('/profil/zmena-hesla', methods=['POST'])
@login_required
def zmena_hesla():
    """Z okna Účet (JSON). Vrací chybu jako text pro oznam()."""
    if is_guest(current_user):
        return jsonify({'ok': False, 'error': 'Host heslo nemění.'}), 403
    zamek = zamceno_v_cizim_uctu()
    if zamek:
        return zamek
    data = request.get_json(silent=True) or request.form
    stare = data.get('stare') or ''
    nove = data.get('nove') or ''
    nove2 = data.get('nove2') or ''

    if not stare:
        # Prázdné pole není pokus o heslo - do ochrany proti hádání se nepočítá.
        chyba = 'Chybí současné heslo.'
    elif not check_password_hash(current_user.password, stare):
        # Počítá se stejně jako neúspěšné přihlášení: kdo zná session, ale ne heslo,
        # by tudy jinak mohl heslo hádat bez omezení.
        zaznamenej_neuspesny_pokus(current_user.email)
        chyba = 'Současné heslo nesouhlasí.'
    elif chyba_hesla(nove):
        chyba = chyba_hesla(nove)
    elif nove != nove2:
        chyba = 'Nová hesla se neshodují.'
    else:
        current_user.password = generate_password_hash(nove, method='pbkdf2:sha256',
                                                       salt_length=16)
        # Kdo heslo znal (a třeba si ho poznamenal na cizím počítači), se změnou vypadne
        # všude. Tohle zařízení zůstane přihlášené - relace dostane novou verzi.
        odhlas_vsude(current_user)
        db.session.commit()
        login_user(current_user._get_current_object())
        zapomen_pokusy(current_user.email)
        return jsonify({'ok': True, 'zprava': 'Heslo bylo změněno.'})
    return jsonify({'ok': False, 'error': chyba}), 400


def zrus_ucet(user, co_se_stalo, prevest_k=None):
    """Zruší účet i s tím, co k němu patří, a commitne. Jediná cesta pro uživatele
    (Odstranit účet) i pro správu.

    Vlastní zpěvníky se smažou - členové společných úprav dostanou kopii (`co_se_stalo`
    je první věta jejich upozornění, s {nazev}). S `prevest_k` (admin) se soukromé
    zpěvníky místo smazání převedou na něj; členové u nich zůstanou.
    """
    uid, email, fotka = user.id, user.email, user.fotka
    moje = Songbook.query.filter_by(owner_id=uid).all()
    pred = zjisti_mista([prevest_k.id]) if prevest_k is not None else {}
    soubory = []
    for sb in moje:
        if prevest_k is not None and not sb.is_public:
            UserSongbookAccess.query.filter_by(songbook_id=sb.id, user_id=prevest_k.id).delete()
            Pozvanka.query.filter_by(songbook_id=sb.id, komu_id=prevest_k.id).delete()
            sb.owner_id = prevest_k.id
        else:
            soubory += smaz_zpevnik(sb, co_se_stalo)
    db.session.query(UserSongbookAccess).filter_by(user_id=uid).delete()
    db.session.query(Pozvanka).filter(db.or_(Pozvanka.od_id == uid, Pozvanka.komu_id == uid)).delete()
    db.session.query(Oznameni).filter_by(user_id=uid).delete()
    db.session.query(PoradiZpevniku).filter_by(user_id=uid).delete()
    db.session.query(Pratelstvi).filter(db.or_(Pratelstvi.od_id == uid,
                                               Pratelstvi.komu_id == uid)).delete()
    db.session.query(ExportPokus).filter_by(user_id=uid).delete()
    db.session.query(KnihovnaStylu).filter_by(user_id=uid).delete()
    for sablona in Sablona.query.filter_by(user_id=uid):
        soubory += [o.cesta for o in sablona.obrazky]
        sablona.obrazky = []
        db.session.delete(sablona)
    # Navržené strany ve sdílených a převedených zpěvnících zůstávají; nepoužité smaže
    # úklid (_uklid_neulozenych_navrhu).
    db.session.query(NavrzenaStrana).filter_by(vlastnik_id=uid).update({'vlastnik_id': None})
    # Zpětná vazba zůstane (pro vývoj je cenná), ale bez autora: jméno, e-mail a účet
    # i z kontextu pryč.
    for zv in ZpetnaVazba.query.filter_by(user_id=uid):
        try:
            kontext = json.loads(zv.kontext or '{}')
        except ValueError:
            kontext = {}
        if isinstance(kontext, dict):
            kontext['uzivatel'] = {'smazany': True}
            zv.kontext = json.dumps(kontext, ensure_ascii=False)
        zv.user_id, zv.autor = None, None
    db.session.query(User).filter_by(id=uid).delete()
    if pred:
        zkontroluj_limity(pred)
    db.session.commit()

    # Až po commitu a jen to, na co už nikdo neukazuje - písničku můžou sdílet i cizí
    # zpěvníky a smazat jim obrázky by je rozbilo.
    smaz_osirele_obrazky(soubory)
    if fotka:
        (PROFILY_DIR / fotka).unlink(missing_ok=True)
    app.logger.info("Účet %s smazán, %d zpěvníků %s", email, len(moje),
                    "převedeno" if prevest_k is not None else "smazáno")


@app.route('/smazat-ucet', methods=['GET', 'POST'])
@login_required
def smazat_ucet():
    """Zrušení účtu i s tím, co k němu patří.

    Potvrzuje se opsáním vlastní e-mailové adresy, ne jen kliknutím. Je to nevratné a
    mizí při tom i soukromé zpěvníky, takže omylem spuštěné to být nemá.
    """
    if is_guest(current_user):
        flash('Účet hosta se ruší odhlášením.', 'error')
        return redirect(url_for('dashboard'))

    moje = Songbook.query.filter_by(owner_id=current_user.id).all()
    if request.method == 'POST':
        if (request.form.get('potvrzeni') or '').strip().lower() != current_user.email.lower():
            flash('Opsaná adresa nesouhlasí s e-mailem účtu.', 'error')
            return render_template('smazat_ucet.html', zpevniky=moje)

        email = current_user.email
        spravce = spravce_v_cizim_uctu()
        uzivatel = current_user._get_current_object()
        logout_user()
        session.pop('spravce_zpet', None)
        if spravce is not None:
            # Admin přihlášený jako tenhle uživatel účet zrušil - zpátky do svého účtu.
            login_user(spravce)
            zapis_zasah('smazal účet (přihlášený jako uživatel)', komu=uzivatel,
                        podrobnosti=f"zpěvníků: {len(moje)}")
        zrus_ucet(uzivatel, f"Vlastník ({email}) zrušil účet i se společným zpěvníkem „{{nazev}}“.")
        if spravce is not None:
            flash(f'Účet {email} byl odstraněn.', 'success')
            return redirect(url_for('sprava_uzivatelu'))
        flash('Účet byl odstraněn.', 'success')
        return redirect(url_for('index'))

    return render_template('smazat_ucet.html', zpevniky=moje)


@app.route('/zapomenute-heslo', methods=['GET', 'POST'])
def zapomenute_heslo():
    if request.method == 'POST':
        email = (request.form.get('email') or '').strip()
        user = User.query.filter_by(email=email).first()
        # Odpověď je vždycky stejná, i když účet neexistuje. Jinak by šlo přes tenhle
        # formulář zjišťovat, které adresy jsou zaregistrované.
        if user and not is_guest(user):
            if prihlaseni_zablokovano(email) is None:
                zaznamenej_neuspesny_pokus(email)
                try:
                    from .mail import posli_email
                    from .tokeny import token_hesla
                except ImportError:
                    from mail import posli_email
                    from tokeny import token_hesla
                odkaz = url_for('obnova_hesla', token=token_hesla(user), _external=True)
                try:
                    posli_email(
                        user.email,
                        "Obnova hesla - Digi zpěvník",
                        "Dobrý den,\n\n"
                        "někdo požádal o obnovu hesla k účtu na webu Digi zpěvník. Nové heslo "
                        "jde nastavit na této stránce:\n\n"
                        f"{odkaz}\n\n"
                        "Odkaz platí dvě hodiny a dá se použít jen jednou. Po změně "
                        "hesla přestane platit.\n\n"
                        "Bez otevření odkazu zůstává heslo beze změny a nikdo se k účtu "
                        "nedostal - zprávu, která přišla omylem, stačí smazat.\n\n"
                        "https://digizpevnik.cz\n\n"
                        "Tato zpráva byla vygenerována automaticky, odpovědi na ni se nečtou.\n",
                        "<p>Dobrý den,</p>"
                        "<p>někdo požádal o obnovu hesla k účtu na webu "
                        "<strong>Digi zpěvník</strong>. Nové heslo jde nastavit "
                        "tady:</p>"
                        f'<p><a href="{odkaz}">Nastavit nové heslo</a></p>'
                        "<p>Odkaz platí dvě hodiny a dá se použít jen jednou. Po změně "
                        "hesla přestane platit.</p>"
                        "<p>Bez otevření odkazu zůstává heslo beze změny a nikdo se k účtu "
                        "nedostal - zprávu, která přišla omylem, stačí smazat.</p>"
                        "<p>Tato zpráva byla vygenerována automaticky, odpovědi "
                        "na ni se nečtou.</p>",
                    )
                except Exception as chyba:  # noqa: BLE001
                    app.logger.error("Obnova hesla pro %s se neodeslala: %s", email, chyba)
        flash('Pokud k adrese existuje účet, přijde na ni odkaz na obnovu hesla.', 'success')
        return redirect(url_for('login'))
    return render_template('heslo.html', rezim='zadost')


@app.route('/obnova-hesla/<token>', methods=['GET', 'POST'])
def obnova_hesla(token):
    try:
        from .tokeny import uzivatel_z_hesla
    except ImportError:
        from tokeny import uzivatel_z_hesla
    user = uzivatel_z_hesla(token, User)
    if not user:
        return render_template('heslo.html', rezim='neplatny')
    if request.method == 'POST':
        heslo = request.form.get('password') or ''
        chyba = chyba_hesla(heslo)
        if chyba:
            flash(chyba, 'error')
            return render_template('heslo.html', rezim='nastaveni', token=token)
        user.password = generate_password_hash(heslo, method='pbkdf2:sha256', salt_length=16)
        # Kdo si dokázal vyzvednout odkaz z e-mailu, prokázal tím i vlastnictví adresy.
        user.email_verified = True
        odhlas_vsude(user)
        db.session.commit()
        zapomen_pokusy(user.email)
        flash('Heslo bylo změněno, teď jde přihlásit.', 'success')
        return redirect(url_for('login'))
    return render_template('heslo.html', rezim='nastaveni', token=token)


@app.route('/overit-email/<token>', methods=['GET', 'POST'])
def overit_email(token):
    """Ověření adresy.

    GET jen ukáže stránku s tlačítkem, POST teprve ověří. Vypadá to zbytečně, ale je to
    nutné: Brevo u transakčních zpráv přepisuje odkazy kvůli sledování a bezpečnostní
    skenery v poštovních systémech si odkazy samy otevírají, aby zkontrolovaly, kam vedou.
    Kdyby ověřovalo samotné otevření, skener by odkaz spotřeboval dřív než uživatel.
    """
    try:
        from .tokeny import uzivatel_z_overeni
    except ImportError:
        from tokeny import uzivatel_z_overeni
    user = uzivatel_z_overeni(token, User)
    if not user:
        return render_template('overeni.html', stav='neplatny')
    if user.email_verified:
        return render_template('overeni.html', stav='hotovo', email=user.email)
    if request.method == 'POST':
        user.email_verified = True
        db.session.commit()
        return render_template('overeni.html', stav='potvrzeno', email=user.email)
    return render_template('overeni.html', stav='potvrdit', email=user.email)


@app.route('/poslat-overeni-znovu', methods=['POST'])
@login_required
def poslat_overeni_znovu():
    """Z pruhu nahoře (formulář) i z okna Účet (JSON)."""
    jako_json = request.is_json

    def odpoved(ok, text):
        if jako_json:
            return jsonify({'ok': ok, 'zprava' if ok else 'error': text}), (200 if ok else 400)
        flash(text, 'success' if ok else 'error')
        return redirect(request.referrer or url_for('dashboard'))

    if current_user.email_verified or is_guest(current_user):
        return odpoved(False, 'Adresa už je ověřená.')
    # Stejné počítadlo jako u přihlašování, ať z toho není nástroj na zahlcení cizí schránky.
    if prihlaseni_zablokovano(current_user.email) is not None:
        return odpoved(False, 'Ověřovací e-mail odešel před chvílí. Další jde poslat za pár minut.')
    zaznamenej_neuspesny_pokus(current_user.email)
    if posli_overovaci_email(current_user):
        return odpoved(True, 'Ověřovací e-mail jsme poslali znovu.')
    return odpoved(False, 'E-mail se nepodařilo odeslat. Adresa může obsahovat překlep nebo '
                          'neexistovat - opravit ji jde v okně Účet.')


@app.route('/api/songbook/<songbook_id>/toc')
@login_required
def get_songbook_toc(songbook_id):
    """Obsah: jedna položka na píseň (a na stranu bez písně s popiskem), v pořadí stran,
    u každé strana, kde začíná.

    Píseň na víc stranách se uvede jednou, u své první strany. Víc písní na jedné
    straně se uvede všechny, v pořadí, v jakém na stranu přibyly.
    """
    # Dřív tu žádná kontrola nebyla: názvy písní v cizím soukromém zpěvníku si mohl
    # přečíst kdokoli, i nepřihlášený, kdo znal (nebo uhodl) jeho id. 404 jako u obrázků,
    # ať se nedá zjišťovat, které zpěvníky existují.
    sb = db.session.get(Songbook, songbook_id)
    if sb is None or not can_view_songbook(current_user, sb):
        return jsonify({"pages": []}), 404

    toc = []
    uvedene = set()
    for strana in sb.strany:
        # Strana bez písně s popiskem (Úvod, Osmisměrka) je v obsahu taky - jinak by
        # popisek nebyl k ničemu. Bez song_id, takže se nepřidává ani neodebírá.
        if not strana.pisne and (strana.popisek or '').strip():
            toc.append({"title": strana.popisek.strip(), "author": "", "page": strana.image_path or "",
                        "page_number": cislo_strany(sb, strana), "song_id": None, "popisek": True})
            continue
        for vazba in strana.pisne:
            song = vazba.song
            if song.id in uvedene:
                continue
            uvedene.add(song.id)
            author_name = song.author.name if song.author else ""
            toc.append({
                "title": song.title,
                "author": author_name or "-",
                "page": strana.image_path or "",
                "page_number": cislo_strany(sb, strana),
                "song_id": song.id,
            })

    return jsonify({"pages": toc})

@app.route('/dashboard')
@login_required
def dashboard():
    return render_template('dashboard.html', guest=is_guest(current_user))

@app.route('/search')
@login_required
def search():
    """Global search page listing all songs across accessible songbooks.

    Accessible songbooks include:
    - Public songbooks (is_public == 1)
    - Songbooks owned by the current user
    - Songbooks shared with the current user (UserSongbookAccess)
    """
    # Collect shared songbook ids for the current user
    shared_ids = []
    shared_access = {}
    if current_user.is_authenticated:
        access_rows = UserSongbookAccess.query.filter_by(user_id=current_user.id).all()
        shared_ids = [row.songbook_id for row in access_rows]
        for row in access_rows:
            shared_access[row.songbook_id] = (row.permission or 'view')

    # První strana každé písně v každém zpěvníku (pořadí, číslo se dopočte níž)
    first_pages_subq = (
        db.session.query(
            Strana.songbook_id.label('songbook_id'),
            PisenNaStrane.song_id.label('song_id'),
            func.min(Strana.poradi).label('first_poradi')
        )
        .join(PisenNaStrane, PisenNaStrane.strana_id == Strana.id)
        .group_by(Strana.songbook_id, PisenNaStrane.song_id)
        .subquery()
    )
    first_page_number = (Songbook.prvni_cislo_strany + first_pages_subq.c.first_poradi)

    shared_counts_subq = (
        db.session.query(
            UserSongbookAccess.songbook_id.label('songbook_id'),
            func.count(UserSongbookAccess.user_id).label('shared_count')
        )
        .group_by(UserSongbookAccess.songbook_id)
        .subquery()
    )

    # Build query across first-pages -> song -> author -> songbook
    q = db.session.query(
        first_page_number.label('page_number'),
        Song.title.label('song_title'),
        Song.id.label('song_id'),
        Author.name.label('author_name'),
        Songbook.id.label('songbook_id'),
        Songbook.title.label('songbook_title'),
        Songbook.color.label('songbook_color'),
        Songbook.owner_id.label('owner_id'),
        Songbook.is_public.label('is_public'),
        shared_counts_subq.c.shared_count.label('shared_count')
    ).select_from(first_pages_subq
    ).join(Song, Song.id == first_pages_subq.c.song_id
    ).join(Songbook, Songbook.id == first_pages_subq.c.songbook_id
    ).outerjoin(shared_counts_subq, shared_counts_subq.c.songbook_id == Songbook.id
    ).join(Author, Song.author_id == Author.id, isouter=True)

    # Filter accessible songbooks. Admins search across every songbook, matching
    # can_view_songbook() and the admin branch of /my-songbooks.
    if not is_admin(current_user):
        filters = [Songbook.is_public == 1]
        if current_user.is_authenticated:
            filters.append(Songbook.owner_id == current_user.id)
            if shared_ids:
                filters.append(Songbook.id.in_(shared_ids))
        q = q.filter(or_(*filters))
        zamcene = list(zamcene_zpevniky(current_user))
        if zamcene:
            q = q.filter(Songbook.id.notin_(zamcene))

    rows = (
        q.order_by(Song.title.asc(), Songbook.title.asc(), first_page_number.asc())
         .all()
    )

    results = []
    for r in rows:
        shared_count = r.shared_count or 0

        # Determine book type label: '' for public, 'shared' if the songbook has any shares,
        # otherwise 'private' when owned solely by the current user.
        if r.is_public == 1:
            book_type = ''
        elif shared_count > 0:
            book_type = 'shared'
        elif current_user.is_authenticated and r.owner_id == current_user.id:
            book_type = 'private'
        else:
            book_type = 'shared'

        can_edit = False
        if current_user.is_authenticated:
            if current_user.role == 'admin':
                can_edit = True
            elif r.owner_id == current_user.id:
                can_edit = True
            else:
                perm = (shared_access.get(r.songbook_id) or '').lower()
                if perm in ('edit', 'admin'):
                    can_edit = True

        base_color = (r.songbook_color or '#FFFFFF')
        # Compute lighter tints for row background and accents
        bg = _lighten_hex(base_color, 85)
        hover = _lighten_hex(base_color, 78)
        accent = _lighten_hex(base_color, 62)
        divider = _lighten_hex(base_color, 50)
        # Special handling for pure white to make accent visible
        if str(base_color).strip().lower() in ('#ffffff', '#fff'):
            accent = '#e6e6e6'
            divider = '#cacaca'
        results.append({
            'song_title': r.song_title,
            'song_id': r.song_id,
            'author_name': r.author_name or '',
            'songbook_id': r.songbook_id,
            'songbook_title': r.songbook_title,
            'songbook_color': r.songbook_color or '#FFFFFF',
            'tint_bg': bg,
            'tint_hover': hover,
            'tint_accent': accent,
            'tint_divider': divider,
            'book_type': book_type,
            'page_number': r.page_number,
            'owned_by_user': (current_user.is_authenticated and r.owner_id == current_user.id),
            # Soukromý zpěvník, ke kterému se admin dostane jen díky roli. Skrývá ho
            # filtr „Cizí“ (výchozí vypnutý), takže admin hledá jako každý jiný.
            'cizi': (r.is_public != 1 and r.owner_id != current_user.id
                     and r.songbook_id not in shared_access),
            'can_edit': can_edit
        })

    return render_template('search.html', rows=results, guest=is_guest(current_user),
                           admin=is_admin(current_user))

# API: List current user's private songbooks (for adding songs)
@app.route('/api/my-songbooks/options')
@login_required
def list_my_songbooks_options():
    if current_user.role == 'guest':
        return jsonify({'ok': True, 'items': []})

    books_by_id = {}

    def add_books(rows):
        for book in rows:
            if book and book.id not in books_by_id:
                books_by_id[book.id] = book

    # I admin jen do svých a sdílených, stejně jako v Mých zpěvnících.
    owned_books = db.session.execute(
        db.select(Songbook).where(
            (Songbook.is_public == 0) & (Songbook.owner_id == current_user.id)
        )
    ).scalars().all()
    add_books(owned_books)

    shared_books = db.session.execute(
        db.select(Songbook)
        .join(UserSongbookAccess, UserSongbookAccess.songbook_id == Songbook.id)
        .where(
            (Songbook.is_public == 0)
            & (UserSongbookAccess.user_id == current_user.id)
            & (UserSongbookAccess.permission.in_(('edit', 'admin')))
        )
    ).scalars().all()
    add_books(shared_books)

    zamcene = zamcene_zpevniky(current_user)
    books = [b for b in books_by_id.values() if b.id not in zamcene]
    song_id = request.args.get('song_id')
    present_ids = set()
    if song_id:
        ids = [b.id for b in books]
        if ids:
            present_rows = (db.session.query(Strana.songbook_id)
                            .join(PisenNaStrane, PisenNaStrane.strana_id == Strana.id)
                            .filter(PisenNaStrane.song_id == song_id,
                                    Strana.songbook_id.in_(ids)).distinct().all())
            present_ids = {row[0] for row in present_rows}
    return jsonify({
        'ok': True,
        'items': [
            {
                'id': b.id,
                'title': b.title,
                'color': getattr(b, 'color', '#FFFFFF') or '#FFFFFF',
                'has_song': (b.id in present_ids),
                'owned': (b.owner_id == current_user.id)
            } for b in sorted(books, key=lambda sb: (sb.title or '').lower())
        ]
    })

# API: Add a song (all its pages) to target songbook, appended at the end
@app.route('/api/songbooks/<songbook_id>/add-song', methods=['POST'])
@login_required
def add_song_to_songbook(songbook_id):
    sb = Songbook.query.get_or_404(songbook_id)
    # Require edit permission (owner, admin, or shared with edit)
    if not can_edit_songbook(current_user, sb):
        return jsonify({'ok': False, 'error': 'Forbidden'}), 403

    song_id = request.form.get('song_id') or (request.json.get('song_id') if request.is_json else None)
    if not song_id:
        return jsonify({'ok': False, 'error': 'Missing song_id'}), 400

    song = Song.query.get(song_id)
    if not song:
        return jsonify({'ok': False, 'error': 'Song not found'}), 404

    # If already present in this songbook, do nothing
    if song.id in pisne_zpevniku(sb.id):
        return jsonify({'ok': True, 'already_present': True, 'added_pages': 0})

    # Strany písně se připojí na konec jako nové strany tohohle zpěvníku. Obrázek je
    # tentýž (řádek v `images`), strana je vlastní - jejím pořadím tenhle zpěvník
    # nehýbe s nikým jiným. Když píseň ve zdroji sdílí stranu s jinou, přejde sem
    # obrázek celé strany, ale vazba jen na tuhle píseň.
    pred = zjisti_mista(kontrolovani_pri_uprave(sb))
    zdroj = strany_pisne(song.id)
    dalsi = len(sb.strany)
    added = 0
    for poradi_v_pisni, puvodni in enumerate(zdroj, start=1):
        nova = Strana(songbook_id=sb.id, poradi=dalsi, image_id=puvodni.image_id,
                      navrzena_id=puvodni.navrzena_id)
        nova.pisne.append(PisenNaStrane(song_id=song.id, poradi_v_pisni=poradi_v_pisni))
        db.session.add(nova)
        dalsi += 1
        added += 1

    zkontroluj_limity(pred)
    db.session.commit()
    # Přibyly strany, takže se změnila sekvence a s ní klíč exportu. Bez tohohle by
    # předpřipravené PDF přestalo platit a další stažení by na skládání čekalo.
    schedule_export_warm(sb.id)
    return jsonify({'ok': True, 'added_pages': added})

# API: Delete song from songbook with origin/reference logic for private songs
@app.route('/api/my-songbooks/<songbook_id>/songs/<song_id>', methods=['DELETE'])
@login_required
def delete_song_from_songbook(songbook_id, song_id):
    sb = Songbook.query.get_or_404(songbook_id)
    if not can_edit_songbook(current_user, sb):
        return jsonify({'ok': False, 'error': 'Forbidden'}), 403

    song = Song.query.get_or_404(song_id)
    kandidati = odeber_pisen_ze_zpevniku(sb, song.id)
    smazana = smaz_pisne_mimo_zpevniky([song.id])
    db.session.commit()
    # Soubory až po commitu a přes smaz_osirele_obrazky, protože tutéž stranu může mít
    # i jiný zpěvník.
    smaz_osirele_obrazky(kandidati)
    schedule_export_warm(songbook_id)
    return jsonify({'ok': True, 'deleted_song': True} if smazana
                   else {'ok': True, 'detached_only': True})

@app.route('/public-songbooks')
@login_required
def public_songbooks():
    # Show all public songbooks for everyone
    songbooks = db.session.execute(
        db.select(Songbook).where(Songbook.is_public == 1)
    ).scalars().all()
    return render_template(
        'public_songbooks.html',
        songbooks=songbooks,
        guest=is_guest(current_user),
        can_manage=is_admin(current_user),
    )


@app.route('/public-songbooks/manage')
@login_required
def manage_public_songbooks():
    """Admin-only management of the public "Naše zpěvníky" section.

    Reuses the private songbook editor: public and private books share the
    songbooks table, and can_edit_songbook() already grants admins access, so
    the only difference is which books are listed and where images are stored.
    """
    if not is_admin(current_user):
        flash("Na správu veřejných zpěvníků chybí oprávnění.", "error")
        return redirect(url_for('public_songbooks'))
    books = db.session.execute(
        db.select(Songbook).where(Songbook.is_public == 1).order_by(Songbook.id)
    ).scalars().all()
    return render_template(
        'my_songbooks.html',
        songbooks=books,
        shared_users_map={},
        max_upload_bytes=MAX_IMAGE_UPLOAD_BYTES,
        max_upload_mb=MAX_IMAGE_UPLOAD_MB,
        manage_public=True,
    )

def serad_zpevniky(books, user):
    """Pořadí dlaždic v Mých zpěvnících: nejdřív, jak si je uživatel přetáhl, zbytek
    podle data založení (nejstarší první, nový tedy u dlaždice „Přidat zpěvník“).

    Dřív se řadilo podle id jako textu - cizí sdílené zpěvníky vycházely podle čísla
    účtu (`u10-` před `u2-`) a admin měl svůj nový zpěvník skoro na začátku.
    Datum je v id (`u<účet>-<sekundy>`); starší id bez něj (`00101`) jdou na začátek.
    """
    ulozene = {r.songbook_id: r.poradi
               for r in PoradiZpevniku.query.filter_by(user_id=user.id)}

    def zalozeno(sb):
        m = re.match(r'u\d+-(\d+)', sb.id)
        return int(m.group(1)) if m else 0

    return sorted(books, key=lambda sb: (sb.id not in ulozene, ulozene.get(sb.id, 0),
                                         zalozeno(sb), sb.id))


@app.route('/api/poradi-zpevniku', methods=['POST'])
@login_required
def uloz_poradi_zpevniku():
    """Uloží pořadí dlaždic po přetažení. Posílá se celé, jak je na stránce."""
    ids = (request.get_json(silent=True) or {}).get('ids')
    if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
        return jsonify({"ok": False, "error": "Chybí seznam zpěvníků."}), 400
    existujici = {sid for (sid,) in db.session.query(Songbook.id)
                  .filter(Songbook.id.in_(ids))}
    PoradiZpevniku.query.filter_by(user_id=current_user.id).delete()
    for i, sid in enumerate(dict.fromkeys(ids)):
        if sid in existujici:
            db.session.add(PoradiZpevniku(user_id=current_user.id, songbook_id=sid, poradi=i))
    db.session.commit()
    return jsonify({"ok": True})


@app.route('/my-songbooks')
@login_required
def my_songbooks():
    # Guests cannot access "My Songbooks"
    if current_user.role == 'guest':
        return render_template(
            'my_songbooks.html',
            songbooks=[],
            shared_users_map={},
            max_upload_bytes=MAX_IMAGE_UPLOAD_BYTES,
            max_upload_mb=MAX_IMAGE_UPLOAD_MB,
        )
    # Vlastní a sdílené - i u admina. Dřív tu admin viděl všechny soukromé zpěvníky
    # a mezi cizími se ztrácely jeho vlastní; cizí jsou ve Správě (Všechny zpěvníky).
    shared_ids = [row.songbook_id for row in UserSongbookAccess.query.filter_by(user_id=current_user.id).all()]
    books = db.session.execute(
        db.select(Songbook).where(
            (Songbook.owner_id == current_user.id) | (Songbook.id.in_(shared_ids))
        )
    ).scalars().all()
    book_ids = [book.id for book in books]
    user_map_by_book = {bid: {} for bid in book_ids}
    if book_ids:
        shared_rows = db.session.execute(
            db.select(UserSongbookAccess.songbook_id, User)
            .join(User, UserSongbookAccess.user_id == User.id)
            .where(UserSongbookAccess.songbook_id.in_(book_ids))
        ).all()
        for songbook_id, u in shared_rows:
            if u.email:
                per_book = user_map_by_book.setdefault(songbook_id, {})
                per_book[u.email] = {"email": u.email, "jmeno": jmeno_uzivatele(u),
                                     "user": u, "is_owner": False}
        owner_rows = db.session.execute(
            db.select(Songbook.id, User)
            .join(User, Songbook.owner_id == User.id)
            .where(Songbook.id.in_(book_ids))
        ).all()
        for songbook_id, u in owner_rows:
            if u.email:
                per_book = user_map_by_book.setdefault(songbook_id, {})
                info = per_book.get(u.email, {"email": u.email, "jmeno": jmeno_uzivatele(u),
                                              "user": u, "is_owner": False})
                info["is_owner"] = True
                per_book[u.email] = info

    shared_users_map = {}
    current_email = getattr(current_user, "email", None)
    for book_id, entries in user_map_by_book.items():
        filtered = [
            info for email, info in entries.items()
            if email and (not current_email or email != current_email)
        ]
        filtered.sort(key=lambda info: (0 if info.get("is_owner") else 1, info.get("email", "").lower()))
        shared_users_map[book_id] = filtered
    zamcene = zamcene_zpevniky(current_user)
    misto = misto_uzivatele(current_user) if zamcene else None
    return render_template(
        'my_songbooks.html',
        songbooks=serad_zpevniky(books, current_user),
        shared_users_map=shared_users_map,
        zamcene=zamcene,
        volne=max(0, misto['kvota'] - misto['zabrano']) if misto else 0,
        max_upload_bytes=MAX_IMAGE_UPLOAD_BYTES,
        max_upload_mb=MAX_IMAGE_UPLOAD_MB,
    )

# API: Create a new songbook — private for the current user, or public for an admin
# API: Delete a private songbook (owner or admin)
@app.route('/api/my-songbooks/<songbook_id>', methods=['DELETE'])
@login_required
def api_delete_songbook(songbook_id):
    sb = Songbook.query.get_or_404(songbook_id)
    access = UserSongbookAccess.query.filter_by(user_id=current_user.id, songbook_id=sb.id).first()
    has_edit_share = bool(access and access.permission in ('edit', 'admin'))
    is_owner = bool(sb.owner_id and sb.owner_id == current_user.id)
    # Admin tudy maže jen veřejné zpěvníky (Správa našich zpěvníků). Cizí soukromé
    # spravuje ve Správě, kde se zásah zapíše.
    verejny_adminem = current_user.role == 'admin' and bool(sb.is_public)

    if not (verejny_adminem or is_owner or has_edit_share):
        return jsonify({"ok": False, "error": "Forbidden"}), 403

    if has_edit_share and not is_owner and not verejny_adminem:
        # Člen odchází ze společného zpěvníku; kopii si nechá, jen když o ni řekne.
        if request.args.get('kopie') == '1':
            kopiruj_zpevnik(sb, current_user.id)
        db.session.delete(access)
        if sb.owner_id:
            db.session.add(Oznameni(
                user_id=sb.owner_id, songbook_id=sb.id, vytvoreno=datetime.now(), kopie=False,
                text=f"{jmeno_uzivatele(current_user)} už společný zpěvník „{sb.title}“ neupravuje (odchod ze společných úprav)."))
        db.session.commit()
        return jsonify({"ok": True, "odesel": True})

    co = f"Vlastník ({current_user.email}) smazal společný zpěvník „{{nazev}}“."
    kandidati = smaz_zpevnik(sb, co)
    db.session.commit()
    smaz_osirele_obrazky(kandidati)
    return jsonify({"ok": True})


def predej_kopie_clenum(sb, co_se_stalo, jen=None):
    """Členům společných úprav (nebo jen jednomu) dá vlastní kopii zpěvníku a upozornění,
    a ukončí jejich členství. Necommituje. `co_se_stalo` je první věta upozornění,
    s {nazev} místo názvu zpěvníku.

    Dřív se zpěvník po smazání převedl na prvního ze sdílených podle abecedy - a jeho
    soubory dál zabíraly místo tomu, kdo ho smazal. Teď si každý člen nechá svou kopii,
    počítanou do svého místa, a sám rozhodne, jestli ji chce.
    """
    q = UserSongbookAccess.query.filter_by(songbook_id=sb.id)
    if jen is not None:
        q = q.filter_by(user_id=jen)
    for clen in q.all():
        kopie = kopiruj_zpevnik(sb, clen.user_id)
        db.session.add(Oznameni(
            user_id=clen.user_id, songbook_id=kopie.id, vytvoreno=datetime.now(),
            text=co_se_stalo.format(nazev=sb.title) + " Kopie v tehdejší podobě je mezi Mými zpěvníky."))
        db.session.delete(clen)
    db.session.flush()


def smaz_zpevnik(sb, co_se_stalo):
    """Smaže zpěvník; členům společných úprav předtím dá kopii. Necommituje.

    Vrací cesty obrázků, které po commitu zkontroluje smaz_osirele_obrazky - tutéž
    stranu může mít ještě jiný zpěvník (třeba ty kopie).
    """
    predej_kopie_clenum(sb, co_se_stalo)
    song_ids = pisne_zpevniku(sb.id)
    kandidati = [st.image_path for st in sb.strany if st.image_path]
    kandidati += [c for c in (sb.img_path_cover_front_outer, sb.img_path_cover_front_inner,
                              sb.img_path_cover_back_inner, sb.img_path_cover_back_outer,
                              sb.img_path_cover_preview) if c]
    UserSongbookAccess.query.filter_by(songbook_id=sb.id).delete()
    Pozvanka.query.filter_by(songbook_id=sb.id).delete()
    Oznameni.query.filter_by(songbook_id=sb.id).delete()
    PoradiZpevniku.query.filter_by(songbook_id=sb.id).delete()
    koren = _koren_pro_zpevnik(sb)
    db.session.delete(sb)
    db.session.flush()
    smaz_pisne_mimo_zpevniky(song_ids)
    # Prázdná složka obálek může pryč; obrázky z ní uklidí smaz_osirele_obrazky.
    try:
        adresar = IMAGES_DIR / koren / 'songbooks' / sb.id / 'covers'
        if adresar.is_dir() and not any(adresar.iterdir()):
            adresar.rmdir()
            adresar.parent.rmdir()
    except OSError:
        pass
    return kandidati


@app.route('/api/zpevnik/<songbook_id>/clenove')
@login_required
def clenove_zpevniku(songbook_id):
    """Kdo zpěvník upravuje společně a komu čeká pozvánka - pro okno sdílení."""
    sb = db.session.get(Songbook, songbook_id)
    if sb is None or not can_edit_songbook(current_user, sb):
        return jsonify({'ok': False, 'error': 'Zpěvník nenalezen.'}), 404
    clenove = [dict(uzivatel_info(u), smi_vlastnit=smi_tvorit(u)) for u in
               User.query.join(UserSongbookAccess, UserSongbookAccess.user_id == User.id)
               .filter(UserSongbookAccess.songbook_id == sb.id).order_by(User.email)]
    vlastnik = db.session.get(User, sb.owner_id) if sb.owner_id else None
    # Vlastník vidí všechny čekající pozvánky, ostatní jen ty svoje (kopie, které poslali).
    # Kdo pozvánku vidí, ten ji může i zrušit (zrus_pozvanku).
    pozvanky = Pozvanka.query.filter_by(songbook_id=sb.id)
    if sb.owner_id != current_user.id:
        pozvanky = pozvanky.filter_by(od_id=current_user.id)
    pozvani = [{'id': p.id, 'email': p.komu.email if p.komu else '', 'jmeno': jmeno_uzivatele(p.komu),
                'druh': p.druh}
               for p in pozvanky.order_by(Pozvanka.vytvoreno)]
    return jsonify({'ok': True, 'vlastnik': uzivatel_info(vlastnik) if vlastnik else None,
                    'jsem_vlastnik': sb.owner_id == current_user.id,
                    'clenove': clenove, 'pozvani': pozvani})


@app.route('/api/zpevnik/<songbook_id>/pozvanky/<int:pozvanka_id>/zrusit', methods=['POST'])
@login_required
def zrus_pozvanku(songbook_id, pozvanka_id):
    """Vzít zpět čekající pozvánku (překlep v adrese, rozmyšlení). Smí vlastník zpěvníku
    a ten, kdo ji poslal. Už vyřízená pozvánka tu není - pak není co rušit."""
    p = db.session.get(Pozvanka, pozvanka_id)
    sb = db.session.get(Songbook, songbook_id)
    if p is None or sb is None or p.songbook_id != sb.id:
        return jsonify({'ok': False, 'error': 'Pozvánka už nečeká - mezitím ji příjemce vyřídil.'}), 404
    if current_user.id not in (sb.owner_id, p.od_id):
        return jsonify({'ok': False, 'error': 'Pozvánku ruší jen vlastník zpěvníku nebo ten, kdo ji poslal.'}), 403
    db.session.delete(p)
    db.session.commit()
    return jsonify({'ok': True})


@app.route('/api/zpevnik/<songbook_id>/clenove/<int:user_id>/odebrat', methods=['POST'])
@login_required
def odeber_clena(songbook_id, user_id):
    """Vlastník ukončí společné úpravy s jedním členem. Ten dostane kopii a upozornění."""
    sb = db.session.get(Songbook, songbook_id)
    if sb is None or sb.owner_id != current_user.id:
        return jsonify({'ok': False, 'error': 'Členy odebírá jen vlastník zpěvníku.'}), 403
    if not UserSongbookAccess.query.filter_by(songbook_id=sb.id, user_id=user_id).first():
        return jsonify({'ok': False, 'error': 'Tenhle uživatel zpěvník neupravuje.'}), 404
    predej_kopie_clenum(sb, f"Vlastník ({current_user.email}) ukončil společné úpravy "
                            "zpěvníku „{nazev}“.", jen=user_id)
    db.session.commit()
    return jsonify({'ok': True})


@app.route('/api/zpevnik/<songbook_id>/clenove/<int:user_id>/predat', methods=['POST'])
@login_required
def predej_vlastnictvi(songbook_id, user_id):
    """Vlastník předá zpěvník členovi společných úprav a sám zůstane členem. Místo se
    nikomu nemění - zpěvník se počítá vlastníkovi i členům stejně (zabrane_misto)."""
    sb = db.session.get(Songbook, songbook_id)
    if sb is None or sb.owner_id != current_user.id:
        return jsonify({'ok': False, 'error': 'Vlastnictví předává jen vlastník zpěvníku.'}), 403
    clen = UserSongbookAccess.query.filter_by(songbook_id=sb.id, user_id=user_id).first()
    if clen is None:
        return jsonify({'ok': False, 'error': 'Vlastnictví jde předat jen členovi společných úprav.'}), 404
    novy = db.session.get(User, user_id)
    if novy is None or not smi_tvorit(novy):
        # Stejné pravidlo jako pro založení zpěvníku: vlastníkem jen ověřený účet.
        return jsonify({'ok': False, 'error': 'Vlastnictví jde předat jen účtu s ověřenou e-mailovou adresou.'}), 403
    db.session.delete(clen)
    Pozvanka.query.filter_by(songbook_id=sb.id, komu_id=user_id).delete()
    sb.owner_id = user_id
    db.session.add(UserSongbookAccess(user_id=current_user.id, songbook_id=sb.id, permission='edit'))
    db.session.add(Oznameni(
        user_id=user_id, songbook_id=sb.id, vytvoreno=datetime.now(), kopie=False,
        text=f"Zpěvník „{sb.title}“ je nově ve vlastnictví tohoto účtu (předání: {jmeno_uzivatele(current_user)})."))
    db.session.commit()
    return jsonify({'ok': True})


def _moje_oznameni(oznameni_id):
    o = db.session.get(Oznameni, oznameni_id)
    return o if o is not None and o.user_id == current_user.id else None


@app.route('/api/oznameni/<int:oznameni_id>/ponechat', methods=['POST'])
@login_required
def ponechej_kopii(oznameni_id):
    o = _moje_oznameni(oznameni_id)
    if o is not None:
        db.session.delete(o)
        db.session.commit()
    return jsonify({'ok': True})


@app.route('/api/oznameni/<int:oznameni_id>/zahodit', methods=['POST'])
@login_required
def zahod_kopii(oznameni_id):
    o = _moje_oznameni(oznameni_id)
    if o is None:
        return jsonify({'ok': True})
    sb = o.songbook
    kandidati = []
    if sb is not None and sb.owner_id == current_user.id:
        kandidati = smaz_zpevnik(sb, "Společný zpěvník „{nazev}“ byl smazán.")
    else:
        db.session.delete(o)
    db.session.commit()
    smaz_osirele_obrazky(kandidati)
    return jsonify({'ok': True})


def oznameni_pro(user):
    if not getattr(user, 'is_authenticated', False) or is_guest(user):
        return []
    return [{'id': o.id, 'text': o.text, 'zpevnik': o.songbook_id, 'kopie': o.kopie is not False}
            for o in Oznameni.query.filter_by(user_id=user.id).order_by(Oznameni.vytvoreno)]


app.jinja_env.globals['oznameni_pro'] = oznameni_pro


# API: Share a private songbook with another user
@app.route('/api/my-songbooks/<songbook_id>/share', methods=['POST'])
@login_required
def api_share_songbook(songbook_id):
    sb = Songbook.query.get_or_404(songbook_id)
    if not can_edit_songbook(current_user, sb):
        return jsonify({"ok": False, "error": "Forbidden"}), 403

    payload = request.get_json(silent=True) or {}
    email = (payload.get('email') or request.form.get('email') or '').strip()

    if not email:
        return jsonify({"ok": False, "error": "Chybí e-mail příjemce."}), 400

    normalized = email.lower()
    target = User.query.filter(func.lower(User.email) == normalized).first()

    if not target or target.role in ('admin', 'guest'):
        return jsonify({"ok": False, "error": "Uživatel s tímto e-mailem neexistuje."}), 404
    if sb.is_public:
        return jsonify({"ok": False, "error": "Veřejný zpěvník vidí všichni, není potřeba ho sdílet."}), 400

    druh = (payload.get('druh') or request.form.get('druh') or 'kopie').strip()
    if druh not in ('kopie', 'spolecny'):
        return jsonify({"ok": False, "error": "Neznámý způsob sdílení."}), 400
    if target.id == current_user.id:
        return jsonify({"ok": False, "error": "Sdílet sám se sebou nejde. Kopii vlastního "
                        "zpěvníku vytvoří Duplikovat."}), 400
    if druh == 'spolecny':
        # Ke společným úpravám zve jen vlastník; ostatní smějí poslat kopii.
        if sb.owner_id != current_user.id:
            return jsonify({"ok": False, "error": "Ke společným úpravám zve jen vlastník "
                            "zpěvníku."}), 403
        if target.id == sb.owner_id or UserSongbookAccess.query.filter_by(
                user_id=target.id, songbook_id=sb.id).first():
            return jsonify({"ok": False, "error": f"Uživatel {target.email} už zpěvník upravuje."}), 400
    if Pozvanka.query.filter_by(songbook_id=sb.id, komu_id=target.id, druh=druh).first():
        return jsonify({"ok": True, "message": f"Pozvánka pro {target.email} už čeká na odpověď."})
    # Strop nevyřízených pozvánek: kdo by chtěl někoho zahltit, narazí tady.
    if Pozvanka.query.filter_by(komu_id=target.id).count() >= MAX_POZVANEK:
        return jsonify({"ok": False, "error": f"Uživatel {target.email} má příliš mnoho "
                        "nevyřízených pozvánek."}), 429

    db.session.add(Pozvanka(songbook_id=sb.id, od_id=current_user.id, komu_id=target.id,
                            druh=druh, vytvoreno=datetime.now()))
    db.session.commit()
    return jsonify({"ok": True, "message": f"Pozvánka pro {target.email} byla odeslána."}), 200


# ---------- Správa pro admina ----------
def jen_admin(f):
    """Stránka nebo akce správy. Ostatním se tváří jako neexistující - nemusí vědět,
    že tam něco je."""
    @wraps(f)
    def obal(*args, **kwargs):
        if not is_admin(current_user):
            if request.path.startswith('/api/'):
                return jsonify({'ok': False, 'error': 'Jen pro správce.'}), 403
            abort(404)
        return f(*args, **kwargs)
    return obal


def zapis_zasah(akce, komu=None, zpevnik=None, podrobnosti=None):
    """Záznam zásahu admina. Necommituje - jde do téže transakce jako zásah sám,
    takže se nezapíše nic, co se nakonec neprovedlo."""
    db.session.add(ZasahAdmina(
        cas=datetime.now(), admin_id=current_user.id, admin=current_user.email, akce=akce,
        komu_id=getattr(komu, 'id', None),
        komu=(f"{jmeno_uzivatele(komu)} ({komu.email})" if komu is not None
              and jmeno_uzivatele(komu) != komu.email else getattr(komu, 'email', None)),
        zpevnik_id=getattr(zpevnik, 'id', None), zpevnik=getattr(zpevnik, 'title', None),
        podrobnosti=podrobnosti))


# Uložené akce jsou v rodě („smazal zpěvník“) a zůstávají tak v DB i v testech;
# stránka Záznam zásahů je ukazuje neosobně jako podstatná jména.
POPIS_ZASAHU = {
    'smazal účet (přihlášený jako uživatel)': 'Smazání účtu (při přihlášení jako uživatel)',
    'změnil roli': 'Změna role',
    'ověřil e-mail': 'Ověření e-mailu',
    'změnil přezdívku': 'Změna přezdívky',
    'smazal fotku': 'Smazání fotky',
    'změnil limit místa': 'Změna limitu místa',
    'odhlásil ze všech zařízení': 'Odhlášení ze všech zařízení',
    'nastavil výjimku z mazání neaktivních': 'Nastavení výjimky z mazání neaktivních',
    'zrušil výjimku z mazání neaktivních': 'Zrušení výjimky z mazání neaktivních',
    'zablokoval účet': 'Zablokování účtu',
    'odblokoval účet': 'Odblokování účtu',
    'přihlásil se jako uživatel': 'Přihlášení jako uživatel',
    'vrátil se z účtu uživatele': 'Návrat z účtu uživatele',
    'smazal účet': 'Smazání účtu',
    'smazal zpěvník': 'Smazání zpěvníku',
    'odebral ze společného zpěvníku': 'Odebrání ze společného zpěvníku',
    'zrušil pozvánku': 'Zrušení pozvánky',
    'převedl zpěvník': 'Převod zpěvníku',
    'zkopíroval si zpěvník': 'Kopie zpěvníku do vlastních',
    'označil zpětnou vazbu za vyřešenou': 'Označení zpětné vazby za vyřešenou',
    'vrátil zpětnou vazbu mezi nové': 'Vrácení zpětné vazby mezi nové',
    'smazal zpětnou vazbu': 'Smazání zpětné vazby',
    'upravil zpěvník': 'Úprava zpěvníku',
    'smazal neaktivní účet': 'Smazání neaktivního účtu',
}


def popis_zasahu(akce):
    """Akce ze záznamu k zobrazení; neznámou ukáže, jak je, s velkým písmenem."""
    return POPIS_ZASAHU.get(akce) or (akce[:1].upper() + akce[1:])


def osoba_zasahu(text, uid, ucty):
    """Kdo/Komu v záznamu jako (jméno, e-mail). Jméno z účtu, pokud ještě existuje,
    jinak z uloženého textu „Jméno (e-mail)“ nebo jen „e-mail“."""
    if not text:
        return None
    m = re.fullmatch(r'(.*) \(([^()\s]+@[^()\s]+)\)', text)
    jmeno, email = (m.group(1), m.group(2)) if m else (text, text)
    u = ucty.get(uid)
    if u is not None:
        jmeno, email = jmeno_uzivatele(u), u.email
    return {'jmeno': jmeno, 'email': email if '@' in email else None}


def datum_zalozeni(sb):
    """Kdy zpěvník vznikl - je to v id (`u<účet>-<sekundy>`). Starší id bez času nic."""
    m = re.match(r'u\d+-(\d+)', sb.id)
    return datetime.fromtimestamp(int(m.group(1))) if m else None


def prehled_zpevniku_pro_spravu():
    """Všechny soukromé zpěvníky s tím, co o nich admin potřebuje vidět. Veřejné ne -
    na ty správa nesahá."""
    knihy = Songbook.query.filter(Songbook.is_public != 1).all()
    uzivatele = {u.id: u for u in User.query}
    clenove, pozvanky = {}, {}
    for a in UserSongbookAccess.query:
        clenove.setdefault(a.songbook_id, []).append(a.user_id)
    for p in Pozvanka.query.order_by(Pozvanka.vytvoreno):
        pozvanky.setdefault(p.songbook_id, []).append(p)
    stran = dict(db.session.query(Strana.songbook_id, func.count(Strana.id))
                 .group_by(Strana.songbook_id))

    def info(uid):
        u = uzivatele.get(uid)
        return uzivatel_info(u) if u is not None else None

    radky = []
    for sb in knihy:
        zalozeno = datum_zalozeni(sb)
        misto = cena_zpevniku([sb.id])
        radky.append({
            'id': sb.id, 'nazev': sb.title, 'barva': sb.color or '#FFFFFF',
            'vlastnik': info(sb.owner_id),
            'clenove': sorted(filter(None, (info(uid) for uid in clenove.get(sb.id, []))),
                              key=lambda i: i['jmeno'].lower()),
            'pozvanky': [{'id': p.id, 'druh': p.druh, 'komu': info(p.komu_id),
                          'od': info(p.od_id)} for p in pozvanky.get(sb.id, [])],
            'stran': stran.get(sb.id, 0),
            'misto': misto, 'misto_text': mb(misto),
            'zalozeno': zalozeno.strftime('%-d. %-m. %Y') if zalozeno else '',
            'zalozeno_ts': int(zalozeno.timestamp()) if zalozeno else 0,
        })
    radky.sort(key=lambda r: r['nazev'].lower())
    return radky


@app.route('/editor-strany')
@login_required
def navrh_strany():
    """Editor navržené strany s akordy (bod 11 v TODO), jen pro prémiové účty.

    Bez zadané strany okno „Upravit stranu“ (výběr zpěvníku a strany). Strana se vždy
    upravuje na svém místě ve zpěvníku - strana_ve_zpevniku, nova_strana."""
    if not smi_navrhovat(current_user):
        # Běžný účet a host: skutečný editor nad ukázkovou stranou, aby si ho mohli
        # vyzkoušet - ale nic z něj nedostanou: bez výběru strany, bez uložení, bez PDF
        # a obrázku, s vodoznakem UKÁZKA a bez tisku (rozhodnuto 18. 11.). Zapisovat na
        # server (strany, obrázky, styly) smí stejně jen prémiový účet.
        return render_template('navrh_strany.html', kontext=None, ukazka=True)
    # Výběr je okno (static/js/vyber-strany.js); stránka ho jen rovnou otevře.
    return render_template('vyber_strany.html')


def zpevniky_k_navrhu(user):
    """Zpěvníky, ve kterých smí uživatel navrhovat strany: jen z Mých zpěvníků (vlastní
    a sdílené, ne zamčené). Naše zpěvníky ne ani u admina - ten je upraví z editoru
    zpěvníku."""
    sdilene = [r.songbook_id for r in UserSongbookAccess.query.filter_by(user_id=user.id)]
    zpevniky = [sb for sb in Songbook.query.filter(
                    ((Songbook.owner_id == user.id) | (Songbook.id.in_(sdilene))) & (Songbook.is_public != 1)).all()
                if can_edit_songbook(user, sb) and not je_zamceny(user, sb)]
    return sorted(zpevniky, key=lambda sb: (sb.title or '').lower())


@app.route('/api/navrh/vyber')
@login_required
def vyber_strany_api():
    """Data okna „co upravovat“: bez parametru zpěvníky, se `zpevnik` jeho strany."""
    if not smi_navrhovat(current_user):
        return jsonify({'ok': False, 'error': 'Editor stran je pro prémiové účty.'}), 403
    zpevniky = zpevniky_k_navrhu(current_user)
    sb_id = request.args.get('zpevnik')
    if not sb_id:
        return jsonify({'ok': True, 'zpevniky': [
            {'id': sb.id, 'nazev': sb.title or 'Bez názvu', 'barva': sb.color or '#FFFFFF', 'stran': len(sb.strany)}
            for sb in zpevniky]})
    sb = next((z for z in zpevniky if z.id == sb_id), None)
    if sb is None:
        return jsonify({'ok': False, 'error': 'Zpěvník nenalezen.'}), 404
    prvni = sb.prvni_cislo_strany or 1
    strany = []
    for i, st in enumerate(strany_pro_editor(sb)):
        if st['pisne']:
            popis = ', '.join(p['nazev'] for p in st['pisne'])
        else:
            popis = st['popisek'] or ('pokračování' if st['typ'] == 'pokracovani'
                                      else 'bez písně' if (st['image_id'] or st['navrzena_id']) else 'prázdná')
        strany.append({'id': st['id'], 'cislo': prvni + i, 'popis': popis, 'navrzena': bool(st['navrzena_id']),
                       'nahled': st['nahled_navrhu'] if st['navrzena_id'] else st['nahled'],
                       'adresa': url_for('strana_ve_zpevniku', strana_id=st['id'])})
    nova = url_for('nova_strana', zpevnik=sb.id, za=strany[-1]['id'] if strany else 0)
    return jsonify({'ok': True, 'zpevnik': {'id': sb.id, 'nazev': sb.title or 'Bez názvu'}, 'strany': strany, 'nova': nova})


def strana_lp(sb, index) -> str:
    """Levá/pravá strana podle pozice v obsahu (od nuly) - stejně jako čtečka."""
    prvni_vpravo = (sb.first_page_side or 'right') != 'left'
    return 'P' if (index % 2 == 0) == prvni_vpravo else 'L'


def _cizi_zpevnik(sb):
    """Upravuje se zpěvník někoho jiného (admin, společné úpravy)? Editor zpěvníku
    i editor stran pak před uložením upozorní, že se změna projeví vlastníkovi a těm,
    kdo ho upravují společně."""
    vlastnik = db.session.get(User, sb.owner_id) if sb.owner_id else None
    return {
        'cizi': bool(vlastnik and vlastnik.id != current_user.id and not sb.is_public),
        'vlastnik': jmeno_uzivatele(vlastnik) if vlastnik else None,
        # Spoluautoři kromě toho, kdo ukládá - spoluautor sám sebe za „dalšího“ nepočítá.
        'clenu': UserSongbookAccess.query.filter(UserSongbookAccess.songbook_id == sb.id,
                                                 UserSongbookAccess.user_id != current_user.id).count(),
    }


def _kontext_editoru(sb, strana=None, za=None):
    """Co editor stran potřebuje vědět o místě strany ve zpěvníku. U nové strany
    (`strana` None) pozice za stranou `za` (None = na začátek)."""
    index = strana.poradi if strana is not None else (za.poradi + 1 if za is not None else 0)
    return {
        **_cizi_zpevnik(sb),
        'pisne': _pisne_strany(strana),
        'zpevnik': sb.id, 'nazev': sb.title or '', 'strana': strana.id if strana else None,
        'za': (za.id if za else 0) if strana is None else None,
        'navrh': strana.navrzena_id if strana else None,
        # Strana s nahraným obrázkem (sken): v editoru je obrázek podkladem přes celou stranu.
        'obrazek': (url_for('obrazek_navrhu', obraz_id=strana.image_id)
                    if strana is not None and strana.image_id else None),
        'cislo': (sb.prvni_cislo_strany or 1) + index, 'lp': strana_lp(sb, index),
        'zpet': url_for('my_songbooks', upravit=sb.id),
        # Pro listování zpěvníkem v editoru a protější stranu ve dvojstraně.
        'strany': [{'id': st.id, 'cislo': (sb.prvni_cislo_strany or 1) + st.poradi,
                    'druh': 'obrazek' if st.image_id else ('navrh' if st.navrzena_id else 'prazdna'),
                    'navrh': st.navrzena_id,
                    'obrazek': url_for('obrazek_navrhu', obraz_id=st.image_id) if st.image_id else None}
                   for st in sb.strany],
    }


def _smi_navrhovat_ve_zpevniku(sb) -> bool:
    return sb is not None and smi_navrhovat(current_user) and can_edit_songbook(current_user, sb)


def _za_stranou(sb, za_id):
    """Strana, za kterou se vloží nová (0 = na začátek). Nová strana nesmí rozdělit
    píseň, která pokračuje na další stranu. Vrací (strana nebo None, chyba)."""
    za = None
    if za_id:
        za = db.session.get(Strana, za_id)
        if za is None or za.songbook_id != sb.id:
            return None, 'Strana, za kterou se má nová vložit, ve zpěvníku už není.'
    dalsi = Strana.query.filter_by(songbook_id=sb.id, poradi=(za.poradi + 1 if za else 0)).first()
    if dalsi is not None and any(v.poradi_v_pisni > 1 for v in dalsi.pisne):
        return None, 'Sem nová strana nejde: píseň tu pokračuje na další stranu.'
    return za, None


@app.route('/editor-strany/<int:strana_id>')
@login_required
def strana_ve_zpevniku(strana_id):
    """Editor stran nad stranou zpěvníku. Uložit ji uloží rovnou na její místo."""
    if not smi_navrhovat(current_user):
        return redirect(url_for('navrh_strany'))      # ukázka pro účet bez prémia
    strana = db.session.get(Strana, strana_id)
    sb = strana.songbook if strana else None
    if strana is None or not _smi_navrhovat_ve_zpevniku(sb):
        abort(404)
    return render_template('navrh_strany.html', kontext=_kontext_editoru(sb, strana=strana))


@app.route('/editor-strany/nova')
@login_required
def nova_strana():
    """Editor stran pro novou stranu zpěvníku za stranou `za` (0 = na začátek). Strana
    vznikne až uložením - zavření bez uložení ve zpěvníku nic nenechá."""
    if not smi_navrhovat(current_user):
        return redirect(url_for('navrh_strany'))      # ukázka pro účet bez prémia
    sb = db.session.get(Songbook, request.args.get('zpevnik') or '')
    if not _smi_navrhovat_ve_zpevniku(sb):
        abort(404)
    za, chyba = _za_stranou(sb, request.args.get('za', type=int) or 0)
    if chyba:
        flash(chyba, 'error')
        return redirect(url_for('my_songbooks', upravit=sb.id))
    return render_template('navrh_strany.html', kontext=_kontext_editoru(sb, za=za))


@app.route('/sprava')
@app.route('/sprava/')
def sprava():
    """Holá adresa správy vede na první záložku. Oprávnění hlídá až cílová stránka."""
    return redirect(url_for('sprava_zpevniku'))


@app.route('/sprava/zpevniky')
@login_required
@jen_admin
def sprava_zpevniku():
    vlastnici = [dict(uzivatel_info(u), role=u.role)
                 for u in User.query.filter(User.role != 'guest').order_by(User.email)]
    return render_template('sprava_zpevniky.html', zpevniky=prehled_zpevniku_pro_spravu(),
                           uzivatele=vlastnici, karta='zpevniky')


@app.route('/sprava/zaznam')
@login_required
@jen_admin
def sprava_zaznam():
    zaznam = ZasahAdmina.query.order_by(ZasahAdmina.cas.desc()).limit(500).all()
    idcka = {z.admin_id for z in zaznam} | {z.komu_id for z in zaznam}
    ucty = {u.id: u for u in User.query.filter(User.id.in_(idcka - {None}))} if idcka - {None} else {}
    radky = [dict(cas=z.cas, akce=popis_zasahu(z.akce), zpevnik=z.zpevnik, podrobnosti=z.podrobnosti,
                  kdo=osoba_zasahu(z.admin, z.admin_id, ucty), komu=osoba_zasahu(z.komu, z.komu_id, ucty))
             for z in zaznam]
    return render_template('sprava_zaznam.html', zaznam=radky, karta='zaznam')


ROLE_UZIVATELU = {'user': 'Uživatel', 'premium': 'Prémiový', 'admin': 'Správce'}


def prehled_uzivatelu_pro_spravu():
    """Všechny účty kromě hosta: profil, role, zpěvníky, místo, přátelé a data."""
    uzivatele = User.query.filter(User.role != 'guest').all()
    vlastni, sdilene, pratel = {}, {}, {}
    for sb in Songbook.query.filter(Songbook.is_public != 1):
        vlastni.setdefault(sb.owner_id, []).append({'id': sb.id, 'nazev': sb.title})
    nazvy = {sb_id: nazev for sb_id, nazev in db.session.query(Songbook.id, Songbook.title)}
    for a in UserSongbookAccess.query:
        sdilene.setdefault(a.user_id, []).append({'id': a.songbook_id, 'nazev': nazvy.get(a.songbook_id, '')})
    for p in Pratelstvi.query.filter_by(prijato=True):
        pratel[p.od_id] = pratel.get(p.od_id, 0) + 1
        pratel[p.komu_id] = pratel.get(p.komu_id, 0) + 1

    def datum(d):
        return d.strftime('%-d. %-m. %Y') if d else ''

    radky = []
    for u in uzivatele:
        zabrano = zabrane_misto(u.id)
        limit = limit_uzivatele(u)
        radky.append(dict(
            uzivatel_info(u), role=u.role, role_text=ROLE_UZIVATELU.get(u.role, u.role),
            overen=bool(u.email_verified), zablokovan=bool(u.zablokovan), nemazat=bool(u.nemazat),
            vlastni=sorted(vlastni.get(u.id, []), key=lambda z: z['nazev'].lower()),
            sdilene=sorted(sdilene.get(u.id, []), key=lambda z: z['nazev'].lower()),
            pratel=pratel.get(u.id, 0),
            zabrano=zabrano, zabrano_text=mb(zabrano),
            limit=None if bez_limitu(u) else limit, limit_text='bez limitu' if bez_limitu(u) else mb(limit),
            bez_limitu=bez_limitu(u),
            limit_mb=round(u.limit_mista / 1024 / 1024) if u.limit_mista else None,
            procent=0 if bez_limitu(u) else (min(100, round(zabrano * 100 / limit)) if limit else 0),
            zamceno=len(zamcene_zpevniky(u)),
            vytvoreno=datum(u.vytvoreno), vytvoreno_ts=int(u.vytvoreno.timestamp()) if u.vytvoreno else 0,
            prihlaseni=datum(u.posledni_prihlaseni),
            prihlaseni_ts=int(u.posledni_prihlaseni.timestamp()) if u.posledni_prihlaseni else 0,
            ja=(u.id == current_user.id),
        ))
    radky.sort(key=lambda r: r['jmeno'].lower())
    return radky


@app.route('/sprava/uzivatele')
@login_required
@jen_admin
def sprava_uzivatelu():
    return render_template('sprava_uzivatele.html', uzivatele=prehled_uzivatelu_pro_spravu(),
                           role=ROLE_UZIVATELU, vychozi_limit_mb=round(MAX_USER_STORAGE_MB),
                           karta='uzivatele')


@app.route('/api/sprava/uzivatel/<int:user_id>', methods=['POST'])
@login_required
@jen_admin
def sprava_uprav_uzivatele(user_id):
    """Jedna úprava účtu adminem: `akce` a případně `hodnota`. Každá se zapíše."""
    u = db.session.get(User, user_id)
    if u is None or is_guest(u):
        return jsonify({'ok': False, 'error': 'Uživatel nenalezen.'}), 404
    data = request.get_json(silent=True) or {}
    akce, hodnota = data.get('akce'), data.get('hodnota')

    if akce == 'role':
        if hodnota not in ROLE_UZIVATELU:
            return jsonify({'ok': False, 'error': 'Neznámá role.'}), 400
        if u.id == current_user.id:
            return jsonify({'ok': False, 'error': 'Vlastní roli změnit nejde - účet by mohl '
                            'přijít o správu.'}), 400
        if u.role == hodnota:
            return jsonify({'ok': True})
        zapis_zasah('změnil roli', komu=u, podrobnosti=f"{ROLE_UZIVATELU.get(u.role, u.role)} → "
                                                       f"{ROLE_UZIVATELU[hodnota]}")
        u.role = hodnota
    elif akce == 'overit':
        if u.email_verified:
            return jsonify({'ok': True})
        zapis_zasah('ověřil e-mail', komu=u)
        u.email_verified = True
    elif akce == 'prezdivka':
        nova = (hodnota or '').strip()[:MAX_PREZDIVKA] or None
        if nova == u.prezdivka:
            return jsonify({'ok': True})
        zapis_zasah('změnil přezdívku', komu=u, podrobnosti=f"„{u.prezdivka or ''}“ → „{nova or ''}“")
        u.prezdivka = nova
    elif akce == 'fotka':
        if not u.fotka:
            return jsonify({'ok': True})
        zapis_zasah('smazal fotku', komu=u)
        stara, u.fotka = u.fotka, None
        db.session.commit()
        (PROFILY_DIR / stara).unlink(missing_ok=True)
        return jsonify({'ok': True})
    elif akce == 'limit':
        if bez_limitu(u):
            return jsonify({'ok': False, 'error': 'Admin limit místa nemá.'}), 400
        if hodnota in (None, ''):
            novy = None
        else:
            try:
                # Textové pole: „1,5“ i „ 50 MB“ projde.
                novy = int(float(str(hodnota).lower().replace('mb', '').replace(',', '.').strip())
                           * 1024 * 1024)
            except (TypeError, ValueError):
                novy = 0
            if novy <= 0:
                return jsonify({'ok': False, 'error': 'Limit musí být kladné číslo v MB.'}), 400
            if novy == MAX_USER_STORAGE_BYTES:
                novy = None
        if data.get('nahled'):
            # Co se po změně zamkne - okno se na to zeptá dřív, než se limit uloží.
            zamkne = zamcene_zpevniky(u, limit=novy or MAX_USER_STORAGE_BYTES)
            nazvy = dict(db.session.query(Songbook.id, Songbook.title)
                         .filter(Songbook.id.in_(list(zamkne)))) if zamkne else {}
            return jsonify({'ok': True, 'zabrano': mb(zabrane_misto(u.id)),
                            'limit': mb(novy or MAX_USER_STORAGE_BYTES),
                            'zamkne': [f"{nazvy.get(k, k)} ({mb(c)})" for k, c in zamkne.items()]})
        if novy == u.limit_mista:
            return jsonify({'ok': True})
        zapis_zasah('změnil limit místa', komu=u,
                    podrobnosti=f"{mb(limit_uzivatele(u))} → {mb(novy or MAX_USER_STORAGE_BYTES)}"
                                + ('' if novy else ' (výchozí)'))
        u.limit_mista = novy
    elif akce == 'odhlasit':
        if u.id == current_user.id:
            return jsonify({'ok': False, 'error': 'Vlastní přihlášení se ruší odhlášením.'}), 400
        zapis_zasah('odhlásil ze všech zařízení', komu=u)
        odhlas_vsude(u)
    elif akce in ('nemazat', 'mazat'):
        if u.nemazat == (akce == 'nemazat'):
            return jsonify({'ok': True})
        zapis_zasah('nastavil výjimku z mazání neaktivních' if akce == 'nemazat'
                    else 'zrušil výjimku z mazání neaktivních', komu=u)
        u.nemazat = akce == 'nemazat'
    elif akce in ('zablokovat', 'odblokovat'):
        if u.role == 'admin':
            return jsonify({'ok': False, 'error': 'Správce zablokovat nejde.'}), 400
        if u.zablokovan == (akce == 'zablokovat'):
            return jsonify({'ok': True})
        zapis_zasah('zablokoval účet' if akce == 'zablokovat' else 'odblokoval účet', komu=u)
        u.zablokovan = akce == 'zablokovat'
    else:
        return jsonify({'ok': False, 'error': 'Neznámá akce.'}), 400
    db.session.commit()
    return jsonify({'ok': True})


def spravce_v_cizim_uctu():
    """Admin, který je právě přihlášený jako jiný uživatel, nebo None. V relaci je
    jeho id i s verzí přihlášení - když mezitím přišel o roli nebo byl odhlášen ze
    všech zařízení, zpátky se nepustí."""
    ulozeno = session.get('spravce_zpet')
    if not ulozeno or not current_user.is_authenticated:
        return None
    admin = load_user(ulozeno)
    return admin if admin is not None and admin.role == 'admin' else None


app.jinja_env.globals['spravce_v_cizim_uctu'] = spravce_v_cizim_uctu


@app.route('/api/sprava/uzivatel/<int:user_id>/prihlasit', methods=['POST'])
@login_required
@jen_admin
def sprava_prihlas_jako(user_id):
    """Admin se přihlásí jako uživatel - vidí a smí totéž co on (kromě změny hesla
    a e-mailu). Zpátky ho vrátí pruh nahoře, bez hesla."""
    u = db.session.get(User, user_id)
    if u is None or is_guest(u):
        return jsonify({'ok': False, 'error': 'Uživatel nenalezen.'}), 404
    if u.id == current_user.id or u.role == 'admin':
        return jsonify({'ok': False, 'error': 'Jako správce se přihlásit nejde.'}), 400
    if u.zablokovan:
        return jsonify({'ok': False, 'error': 'Účet je zablokovaný - nejdřív ho odblokujte.'}), 400
    zapis_zasah('přihlásil se jako uživatel', komu=u)
    db.session.commit()
    spravce = current_user.get_id()
    login_user(u)
    session['spravce_zpet'] = spravce
    return jsonify({'ok': True, 'kam': url_for('my_songbooks')})


@app.route('/sprava/zpet', methods=['POST'])
@login_required
def sprava_zpet():
    """Konec přihlášení jako uživatel: zpátky do účtu admina, na řádek toho uživatele."""
    if not session.get('spravce_zpet'):
        # Žádné převzetí neběží (dvojklik, tlačítko Zpět v prohlížeči) - nic nedělat.
        return redirect(url_for('dashboard'))
    admin = spravce_v_cizim_uctu()
    session.pop('spravce_zpet', None)
    if admin is None:
        logout_user()
        return redirect(url_for('login'))
    uzivatel = current_user._get_current_object()
    login_user(admin)
    zapis_zasah('vrátil se z účtu uživatele', komu=uzivatel)
    db.session.commit()
    return redirect(url_for('sprava_uzivatelu') + f'#u-{uzivatel.id}')


@app.route('/api/sprava/uzivatel/<int:user_id>/smazat', methods=['POST'])
@login_required
@jen_admin
def sprava_smaz_ucet(user_id):
    """Smazání účtu adminem - stejně, jako by si ho uživatel zrušil sám, jen se dají
    jeho soukromé zpěvníky převést k adminovi místo smazání. Potvrzuje se opsáním
    e-mailu toho účtu."""
    u = db.session.get(User, user_id)
    if u is None or is_guest(u):
        return jsonify({'ok': False, 'error': 'Uživatel nenalezen.'}), 404
    if u.id == current_user.id or u.role == 'admin':
        return jsonify({'ok': False, 'error': 'Účet správce se tady smazat nedá.'}), 400
    data = request.get_json(silent=True) or {}
    if (data.get('potvrzeni') or '').strip().lower() != u.email.lower():
        return jsonify({'ok': False, 'error': 'Opsaný e-mail nesouhlasí s e-mailem účtu.'}), 400
    prevest = bool(data.get('prevest'))
    pocet = Songbook.query.filter_by(owner_id=u.id).count()
    zapis_zasah('smazal účet', komu=u,
                podrobnosti=f"zpěvníků: {pocet}" + (", převedeny ke správci" if prevest and pocet else ""))
    zrus_ucet(u, f"Účet vlastníka ({u.email}) byl zrušen i se společným zpěvníkem „{{nazev}}“.",
              prevest_k=current_user._get_current_object() if prevest else None)
    return jsonify({'ok': True})


def zamceno_v_cizim_uctu():
    """Odpověď pro akce, které admin v cizím účtu dělat nesmí (heslo, e-mail)."""
    if session.get('spravce_zpet'):
        return jsonify({'ok': False, 'error': 'Při přihlášení jako jiný uživatel se heslo '
                        'ani e-mail nemění.'}), 403
    return None


def _zpevnik_pro_spravu(songbook_id):
    sb = db.session.get(Songbook, songbook_id)
    return sb if sb is not None and not sb.is_public else None


NENALEZEN = ({'ok': False, 'error': 'Zpěvník nenalezen.'}, 404)


@app.route('/api/sprava/zpevnik/<songbook_id>/smazat', methods=['POST'])
@login_required
@jen_admin
def sprava_smaz_zpevnik(songbook_id):
    """Smazání jako u vlastníka: členové společných úprav dostanou kopii."""
    sb = _zpevnik_pro_spravu(songbook_id)
    if sb is None:
        return jsonify(NENALEZEN[0]), NENALEZEN[1]
    zapis_zasah('smazal zpěvník', komu=db.session.get(User, sb.owner_id), zpevnik=sb)
    kandidati = smaz_zpevnik(sb, "Správce smazal společný zpěvník „{nazev}“.")
    db.session.commit()
    smaz_osirele_obrazky(kandidati)
    return jsonify({'ok': True})


@app.route('/api/sprava/zpevnik/<songbook_id>/clen/<int:user_id>/odebrat', methods=['POST'])
@login_required
@jen_admin
def sprava_odeber_clena(songbook_id, user_id):
    """Odebere přístup ke společnému zpěvníku. Stejně, jako když člen odejde sám:
    jen vazba, bez kopie a bez upozornění - správa běží na pozadí."""
    sb = _zpevnik_pro_spravu(songbook_id)
    pristup = sb and UserSongbookAccess.query.filter_by(songbook_id=sb.id, user_id=user_id).first()
    if not pristup:
        return jsonify({'ok': False, 'error': 'Tenhle uživatel zpěvník neupravuje.'}), 404
    zapis_zasah('odebral ze společného zpěvníku', komu=db.session.get(User, user_id), zpevnik=sb)
    db.session.delete(pristup)
    PoradiZpevniku.query.filter_by(user_id=user_id, songbook_id=sb.id).delete()
    db.session.commit()
    return jsonify({'ok': True})


@app.route('/api/sprava/pozvanka/<int:pozvanka_id>/zrusit', methods=['POST'])
@login_required
@jen_admin
def sprava_zrus_pozvanku(pozvanka_id):
    p = db.session.get(Pozvanka, pozvanka_id)
    if p is None:
        return jsonify({'ok': False, 'error': 'Pozvánka už neexistuje.'}), 404
    zapis_zasah('zrušil pozvánku', komu=p.komu, zpevnik=p.songbook,
                podrobnosti=f"od {p.od.email if p.od else '?'}, "
                            + ('ke společným úpravám' if p.druh == 'spolecny' else 'na kopii'))
    db.session.delete(p)
    db.session.commit()
    return jsonify({'ok': True})


@app.route('/api/sprava/zpevnik/<songbook_id>/prevest', methods=['POST'])
@login_required
@jen_admin
def sprava_preved_zpevnik(songbook_id):
    """Převede zpěvník na jiného vlastníka. Původní vlastník podle volby zůstane členem
    společných úprav, nebo o zpěvník přijde. Soubory zůstávají, kde jsou - cesta je
    v databázi, nové strany už půjdou do kořene nového vlastníka."""
    sb = _zpevnik_pro_spravu(songbook_id)
    if sb is None:
        return jsonify(NENALEZEN[0]), NENALEZEN[1]
    data = request.get_json(silent=True) or {}
    novy = db.session.get(User, data.get('komu')) if isinstance(data.get('komu'), int) else None
    if novy is None or is_guest(novy):
        return jsonify({'ok': False, 'error': 'Chybí uživatel, na kterého zpěvník převést.'}), 400
    if novy.id == sb.owner_id:
        return jsonify({'ok': False, 'error': 'Tenhle uživatel už zpěvník vlastní.'}), 400
    stary = db.session.get(User, sb.owner_id) if sb.owner_id else None
    ponechat = bool(data.get('ponechat')) and stary is not None
    pred = zjisti_mista([novy.id] + ([stary.id] if ponechat else []))

    UserSongbookAccess.query.filter_by(songbook_id=sb.id, user_id=novy.id).delete()
    Pozvanka.query.filter_by(songbook_id=sb.id, komu_id=novy.id).delete()
    sb.owner_id = novy.id
    if ponechat:
        db.session.add(UserSongbookAccess(user_id=stary.id, songbook_id=sb.id, permission='edit'))
    elif stary is not None:
        PoradiZpevniku.query.filter_by(user_id=stary.id, songbook_id=sb.id).delete()
    zapis_zasah('převedl zpěvník', komu=novy, zpevnik=sb,
                podrobnosti=f"od {stary.email if stary else 'nikoho'}"
                            + ('; původní vlastník zůstal členem' if ponechat else ''))
    zkontroluj_limity(pred)
    db.session.commit()
    return jsonify({'ok': True})


@app.route('/api/sprava/zpevnik/<songbook_id>/kopie', methods=['POST'])
@login_required
@jen_admin
def sprava_zkopiruj_zpevnik(songbook_id):
    sb = _zpevnik_pro_spravu(songbook_id)
    if sb is None:
        return jsonify(NENALEZEN[0]), NENALEZEN[1]
    pred = zjisti_mista([current_user.id])
    nova = kopiruj_zpevnik(sb, current_user.id, nazev_kopie(sb.title, current_user.id))
    zapis_zasah('zkopíroval si zpěvník', komu=db.session.get(User, sb.owner_id), zpevnik=sb)
    zkontroluj_limity(pred)
    db.session.commit()
    dopocitej_nahledy(nova.id)
    schedule_export_warm(nova.id)
    return jsonify({'ok': True, 'id': nova.id})


# ---------- Zpětná vazba ----------
# Záložka u pravého okraje každé stránky (static/js/zpetna-vazba.js): zpráva, druh,
# volitelně snímek obrazovky a kontext stránky. Prohlíží se ve Správě, karta Zpětná vazba.
# Vypíná se proměnnou prostředí ZPETNA_VAZBA=0 - záložka zmizí a API vrací 404. Zprávy,
# které už přišly, zůstávají ve Správě.
#
# Snímky leží MIMO obrazový kořen ze stejného důvodu jako exporty: /songbooks/<path>
# servíruje cokoliv pod IMAGES_DIR bez kontroly, a snímek obrazovky může ukazovat
# cizí soukromý zpěvník. Ven ho pustí jen route pro admina.
ZPETNA_VAZBA_DIR = Path(__file__).parent.parent / 'data' / 'zpetna-vazba'
DRUHY_ZPETNE_VAZBY = {'chyba': 'Chyba', 'napad': 'Nápad', 'jine': 'Jiné'}
STAVY_ZPETNE_VAZBY = {'nova': 'Nová', 'vyresena': 'Vyřešená'}
ZV_MAX_ZPRAVA = 5000
ZV_MAX_KONTEXT = 200_000        # JSON kontextu v znacích
ZV_MAX_SNIMEK = 3_000_000       # data URL; klient posílá JPEG zmenšený na ≤ 1600 px
ZV_ZA_HODINU = 30               # zpráv z jednoho účtu za hodinu (výchozí)


def zv_za_hodinu() -> int:
    """Brzda zpětné vazby. Proměnná ZPETNA_VAZBA_ZA_HODINU ji zvedne - lokálně pro
    dlouhé testování Claudem v prohlížeči, který píše desítky zpráv za hodinu."""
    try:
        return max(1, int(os.environ.get('ZPETNA_VAZBA_ZA_HODINU', ZV_ZA_HODINU)))
    except ValueError:
        return ZV_ZA_HODINU
_ZV_SNIMEK_RE = re.compile(r'^data:image/(jpeg|png|webp);base64,([A-Za-z0-9+/=]+)$')


def zpetna_vazba_zapnuta() -> bool:
    """Čte se při každém požadavku, ať jde vypnout bez úpravy kódu (stačí restart)."""
    return os.environ.get('ZPETNA_VAZBA', '1').strip().lower() not in ('0', 'off', 'false', 'ne', '')


def pocet_novych_zpetnych_vazeb() -> int:
    return ZpetnaVazba.query.filter_by(stav='nova').count()


app.jinja_env.globals['zpetna_vazba_zapnuta'] = zpetna_vazba_zapnuta
app.jinja_env.globals['pocet_novych_zpetnych_vazeb'] = pocet_novych_zpetnych_vazeb


class ChybaZpetneVazby(ValueError):
    """Chyba vstupu - jde klientovi jako 400 s tímhle textem."""


def _zkontroluj_zpetnou_vazbu(data):
    """Zkontroluje a ořízne zprávu od klienta. Vrací slovník, nebo vyhodí ChybaZpetneVazby."""
    zprava = str(data.get('zprava') or '').strip()
    if not zprava:
        raise ChybaZpetneVazby('Zpráva je prázdná.')
    if len(zprava) > ZV_MAX_ZPRAVA:
        raise ChybaZpetneVazby(f'Zpráva je delší než {ZV_MAX_ZPRAVA} znaků.')
    druh = str(data.get('druh') or 'jine')
    if druh not in DRUHY_ZPETNE_VAZBY:
        druh = 'jine'

    snimek = None
    surovy = data.get('snimek') or None
    if surovy is not None:
        surovy = str(surovy)
        if len(surovy) > ZV_MAX_SNIMEK:
            raise ChybaZpetneVazby('Snímek obrazovky je příliš velký.')
        shoda = _ZV_SNIMEK_RE.match(surovy)
        if not shoda:
            raise ChybaZpetneVazby('Snímek obrazovky není obrázek.')
        import base64
        import binascii
        try:
            obsah = base64.b64decode(shoda.group(2), validate=True)
            # Jen hlavička nestačí - prohlížeč by pak adminovi ukázal rozbitý obrázek.
            with Image.open(BytesIO(obsah)) as obr:
                obr.verify()
        except (binascii.Error, ValueError, OSError, SyntaxError) as chyba:
            raise ChybaZpetneVazby('Snímek obrazovky je poškozený.') from chyba
        snimek = (obsah, 'jpg' if shoda.group(1) == 'jpeg' else shoda.group(1))

    kontext = data.get('kontext') or {}
    if not isinstance(kontext, dict):
        kontext = {}
    if len(json.dumps(kontext, ensure_ascii=False)) > ZV_MAX_KONTEXT:
        kontext = {'oriznuto': True, 'url': str(kontext.get('url') or '')[:2000]}

    return {'druh': druh, 'zprava': zprava, 'url': str(data.get('url') or '')[:2000],
            'kontext': kontext, 'snimek': snimek}


@app.route('/api/zpetna-vazba', methods=['POST'])
def odeslat_zpetnou_vazbu():
    """Zpráva ze záložky Zpětná vazba. Jen pro přihlášený účet (ne hosta) - Aleš
    25. 11.; proti zahlcení brzda na účet."""
    if not zpetna_vazba_zapnuta():
        return jsonify({'ok': False, 'error': 'Zpětná vazba je vypnutá.'}), 404
    if not current_user.is_authenticated or is_guest(current_user):
        return jsonify({'ok': False, 'error': 'Zpětnou vazbu jde poslat po přihlášení.'}), 401
    # JSON se snímkem má nejvýš kolem 3,2 MB; víc ani nečíst.
    if (request.content_length or 0) > ZV_MAX_SNIMEK + ZV_MAX_KONTEXT * 4 + 100_000:
        return jsonify({'ok': False, 'error': 'Zpráva je příliš velká.'}), 413
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'ok': False, 'error': 'Chybný požadavek.'}), 400
    try:
        cista = _zkontroluj_zpetnou_vazbu(data)
    except ChybaZpetneVazby as chyba:
        return jsonify({'ok': False, 'error': str(chyba)}), 400

    pred_hodinou = datetime.now() - timedelta(hours=1)
    if ZpetnaVazba.query.filter(ZpetnaVazba.user_id == current_user.id, ZpetnaVazba.cas >= pred_hodinou).count() >= zv_za_hodinu():
        return jsonify({'ok': False, 'error': 'Za poslední hodinu odešlo z tohoto účtu příliš mnoho zpráv. '
                                              'Další půjde odeslat později.'}), 429

    kontext = dict(cista['kontext'])
    kontext['userAgent'] = (request.headers.get('User-Agent') or '')[:400]
    kontext['uzivatel'] = {'id': current_user.id, 'email': current_user.email, 'role': current_user.role}
    zaznam = ZpetnaVazba(
        cas=datetime.now(), user_id=current_user.id,
        autor=(f"{jmeno_uzivatele(current_user)} ({current_user.email})"
               if jmeno_uzivatele(current_user) != current_user.email else current_user.email),
        ip=None, druh=cista['druh'], zprava=cista['zprava'], url=cista['url'],
        kontext=json.dumps(kontext, ensure_ascii=False), stav='nova')
    soubor = None
    if cista['snimek']:
        obsah, pripona = cista['snimek']
        ZPETNA_VAZBA_DIR.mkdir(parents=True, exist_ok=True)
        jmeno = f"{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:10]}.{pripona}"
        soubor = ZPETNA_VAZBA_DIR / jmeno
        soubor.write_bytes(obsah)
        zaznam.snimek = jmeno
    try:
        db.session.add(zaznam)
        db.session.commit()
    except Exception:
        db.session.rollback()
        if soubor is not None:
            soubor.unlink(missing_ok=True)
        raise
    return jsonify({'ok': True, 'id': zaznam.id}), 201


def _soubor_snimku(zaznam):
    """Cesta ke snímku, jen když opravdu leží ve složce snímků."""
    if not zaznam.snimek or '/' in zaznam.snimek or '\\' in zaznam.snimek or zaznam.snimek.startswith('.'):
        return None
    return ZPETNA_VAZBA_DIR / zaznam.snimek


def _cas_zpetne_vazby(cas):
    dnes = datetime.now().date()
    if cas.date() == dnes:
        return f"dnes {cas:%H:%M}"
    if cas.date() == dnes - timedelta(days=1):
        return f"včera {cas:%H:%M}"
    return cas.strftime('%-d. %-m. %Y %H:%M')


@app.route('/sprava/zpetna-vazba')
@login_required
@jen_admin
def sprava_zpetne_vazby():
    zaznamy = ZpetnaVazba.query.order_by(ZpetnaVazba.cas.desc()).limit(1000).all()
    uzivatele = {u.id: u for u in User.query.filter(
        User.id.in_({z.user_id for z in zaznamy if z.user_id}))} if zaznamy else {}
    radky = []
    for z in zaznamy:
        try:
            kontext = json.loads(z.kontext or '{}')
        except ValueError:
            kontext = {}
        if not isinstance(kontext, dict):
            kontext = {}
        u = uzivatele.get(z.user_id)
        chyby = kontext.get('chybyJs') if isinstance(kontext.get('chybyJs'), list) else []
        radky.append({
            'id': z.id, 'cas': _cas_zpetne_vazby(z.cas), 'cas_iso': z.cas.isoformat(timespec='seconds'),
            'druh': z.druh, 'druh_text': DRUHY_ZPETNE_VAZBY.get(z.druh, z.druh),
            'zprava': z.zprava, 'url': z.url or '', 'stav': z.stav,
            'autor_info': uzivatel_info(u) if u is not None else None,
            # Bez účtu: smazaný (zpráva je zanonymizovaná), u starých zpráv host
            'anonym': 'host' if (kontext.get('uzivatel') or {}).get('host') else 'smazaný účet',
            'snimek': bool(_soubor_snimku(z)),
            'kontext': kontext, 'chyby': [c for c in chyby if isinstance(c, dict)][:20],
            'kontext_json': json.dumps(kontext, ensure_ascii=False, indent=2),
        })
    return render_template('sprava_zpetna_vazba.html', zpravy=radky, karta='zpetna-vazba',
                           zapnuta=zpetna_vazba_zapnuta())


def _popis_zpetne_vazby(z):
    """Řádek do záznamu zásahů: druh, od koho, kdy a začátek zprávy."""
    zacatek = ' '.join(z.zprava.split())
    zacatek = zacatek[:80] + ('…' if len(zacatek) > 80 else '')
    return f"{DRUHY_ZPETNE_VAZBY.get(z.druh, z.druh)} od {z.autor or 'smazaného účtu'}, {z.cas:%-d. %-m. %Y %H:%M}: {zacatek}"


def _zpetna_vazba_pro_spravu(zprava_id):
    return db.session.get(ZpetnaVazba, zprava_id)


@app.route('/sprava/zpetna-vazba/<int:zprava_id>/snimek')
@login_required
@jen_admin
def sprava_snimek_zpetne_vazby(zprava_id):
    zaznam = _zpetna_vazba_pro_spravu(zprava_id)
    soubor = _soubor_snimku(zaznam) if zaznam else None
    if soubor is None or not soubor.is_file():
        abort(404)
    odpoved = send_from_directory(str(ZPETNA_VAZBA_DIR), soubor.name)
    odpoved.headers['Cache-Control'] = 'private, max-age=3600'
    return odpoved


@app.route('/api/sprava/zpetna-vazba/<int:zprava_id>/stav', methods=['POST'])
@login_required
@jen_admin
def sprava_stav_zpetne_vazby(zprava_id):
    zaznam = _zpetna_vazba_pro_spravu(zprava_id)
    if zaznam is None:
        return jsonify({'ok': False, 'error': 'Zpráva nenalezena.'}), 404
    stav = str((request.get_json(silent=True) or {}).get('stav') or '')
    if stav not in STAVY_ZPETNE_VAZBY:
        return jsonify({'ok': False, 'error': 'Neznámý stav.'}), 400
    if zaznam.stav != stav:
        zapis_zasah('označil zpětnou vazbu za vyřešenou' if stav == 'vyresena' else 'vrátil zpětnou vazbu mezi nové',
                    podrobnosti=_popis_zpetne_vazby(zaznam))
    zaznam.stav = stav
    db.session.commit()
    return jsonify({'ok': True, 'stav': stav, 'novych': pocet_novych_zpetnych_vazeb()})


@app.route('/api/sprava/zpetna-vazba/<int:zprava_id>/smazat', methods=['POST'])
@login_required
@jen_admin
def sprava_smaz_zpetnou_vazbu(zprava_id):
    zaznam = _zpetna_vazba_pro_spravu(zprava_id)
    if zaznam is None:
        return jsonify({'ok': False, 'error': 'Zpráva nenalezena.'}), 404
    soubor = _soubor_snimku(zaznam)
    zapis_zasah('smazal zpětnou vazbu', podrobnosti=_popis_zpetne_vazby(zaznam))
    db.session.delete(zaznam)
    db.session.commit()
    if soubor is not None:
        soubor.unlink(missing_ok=True)
    return jsonify({'ok': True, 'novych': pocet_novych_zpetnych_vazeb()})


# ---------- Kopie a pozvánky ----------
MAX_POZVANEK = 20


def verejne_pisne(song_ids):
    """Které z písní jsou ve veřejném zpěvníku. Ty kopie sdílí (a jsou zamčené)."""
    if not song_ids:
        return set()
    return {r[0] for r in db.session.query(PisenNaStrane.song_id)
            .join(Strana, Strana.id == PisenNaStrane.strana_id)
            .join(Songbook, Songbook.id == Strana.songbook_id)
            .filter(PisenNaStrane.song_id.in_(list(song_ids)), Songbook.is_public == 1).distinct()}


def _prevezmi_nahled_strany(stara, nova, zdroj):
    """Zkopírovaná obálka má jinou cestu, a tedy jiné jméno náhledu pro čtečku - ten by
    se jinak vyráběl znovu při prvním otevření. Na slabém serveru to u čtyř obálek
    trvalo desítky sekund a čtečka mezitím obálku neukázala. Obsah i čas změny jsou
    stejné (copy2), takže hotový náhled originálu platí i pro kopii."""
    try:
        n = _nahledy()
        k = n.klic(zdroj, n.STRANA)
        hotovy = n.soubor_strany(NAHLEDY_DIR, n.otisk_cesty(stara), k) if k else None
        if hotovy and hotovy.exists():
            shutil.copy2(hotovy, n.soubor_strany(NAHLEDY_DIR, n.otisk_cesty(nova), k))
    except OSError:
        pass   # vyrobí se při prvním zobrazení jako dřív


MAX_NAZEV_ZPEVNIKU = 100


def nazev_kopie(nazev, vlastnik_id):
    """Název kopie zpěvníku: „Název (kopie)“, další „Název (kopie 2)“, „(kopie 3)“… -
    ne „(kopie) (kopie)“. Kopie kopie dostane číslo podle původního názvu."""
    zaklad = re.sub(r'\s*\(kopie(?: \d+)?\)$', '', nazev or '').strip() or (nazev or '')
    obsazene = {t for (t,) in db.session.query(Songbook.title).filter_by(owner_id=vlastnik_id)}
    kandidat, n = f"{zaklad} (kopie)", 2
    while kandidat in obsazene:
        kandidat, n = f"{zaklad} (kopie {n})", n + 1
    return kandidat


def kopiruj_zpevnik(sb, vlastnik_id, nazev=None):
    """Samostatná kopie zpěvníku pro daného vlastníka. Necommituje.

    Strany ukazují na tytéž obrázky - obrázek se nikdy nepřepisuje (výměna nahraje nový
    soubor), takže se to sdílet dá a na disku nic nepřibude. Písně ale dostane kopie
    vlastní, jinak by byly v obou zpěvnících zamčené; jen písně z veřejných zpěvníků
    zůstanou sdílené. Obálky se zkopírují jako soubory, protože se při výměně přepisují
    na místě a změna v originálu by se jinak projevila i v kopii.
    """
    nova = Songbook(id=_nove_id_zpevniku(vlastnik_id), title=nazev or sb.title,
                    owner_id=vlastnik_id, is_public=0, first_page_side=sb.first_page_side,
                    color=sb.color, prvni_cislo_strany=sb.prvni_cislo_strany or 1)
    db.session.add(nova)
    db.session.flush()
    for role in ('front_outer', 'front_inner', 'back_inner', 'back_outer'):
        cesta = getattr(sb, f'img_path_cover_{role}')
        zdroj = _abs_image_path(cesta) if cesta else None
        if not zdroj or not zdroj.is_file():
            continue
        rel = _cesta_obalky(nova, ROLE_OBALEK_PODLE_SLOTU[role], zdroj.suffix.lower())
        cil = IMAGES_DIR / rel
        cil.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(zdroj, cil)
        # Když kopie nakonec neprojde (limit místa), soubor se zase smaže.
        _zapocti(vlastnik_id, 0, cil)
        _prevezmi_nahled_strany(cesta, rel, zdroj)
        setattr(nova, f'img_path_cover_{role}', rel)
        Obrazek.ziskej(rel).velikost = cil.stat().st_size
    nova.img_path_cover_preview = nova.img_path_cover_front_outer
    # Obálka je kopie téhož souboru (copy2 nechá čas změny), takže má i týž klíč
    # náhledu - stačí zkopírovat hotový náhled, ne ho znovu vyrábět.
    try:
        n = _nahledy()
        zdroj = _abs_image_path(sb.img_path_cover_preview) if sb.img_path_cover_preview else None
        k = n.klic(zdroj, n.OBALKA) if zdroj else None
        hotovy = n.soubor_nahledu(NAHLEDY_DIR, sb.id, k) if k else None
        if hotovy and hotovy.exists():
            shutil.copy2(hotovy, n.soubor_nahledu(NAHLEDY_DIR, nova.id, k))
    except OSError:
        pass   # vyrobí se jako dřív

    vsechny = {v.song_id for st in sb.strany for v in st.pisne}
    sdilene = verejne_pisne(vsechny)
    nove_id = {}
    for st in sb.strany:
        kopie = Strana(songbook_id=nova.id, poradi=st.poradi, image_id=st.image_id,
                       navrzena_id=st.navrzena_id,
                       popisek=st.popisek)
        for v in st.pisne:
            sid = v.song_id
            if sid not in sdilene:
                if sid not in nove_id:
                    puvodni = v.song
                    nova_pisen = Song(id=f"custom_{uuid4().hex[:12]}", title=puvodni.title,
                                      author_id=puvodni.author_id)
                    db.session.add(nova_pisen)
                    nove_id[sid] = nova_pisen.id
                sid = nove_id[sid]
            kopie.pisne.append(PisenNaStrane(song_id=sid, poradi_v_pisni=v.poradi_v_pisni))
        db.session.add(kopie)
    db.session.flush()
    return nova


@app.route('/api/zpevnik/<songbook_id>/kopie', methods=['POST'])
@login_required
def vytvor_kopii(songbook_id):
    """„Duplikovat“ u vlastního nebo společného zpěvníku - třeba pro jinou verzi.
    Admin si tak může vzít i kopii veřejného zpěvníku mezi své (soukromá kopie)."""
    sb = db.session.get(Songbook, songbook_id)
    if (sb is None or not can_edit_songbook(current_user, sb)
            or (sb.is_public and not is_admin(current_user))):
        return jsonify({'ok': False, 'error': 'Zpěvník nenalezen.'}), 404
    if is_guest(current_user) or not smi_tvorit(current_user):
        return jsonify({'ok': False, 'error': 'Duplikovat může jen ověřený účet.'}), 403
    pred = zjisti_mista([current_user.id])
    nova = kopiruj_zpevnik(sb, current_user.id, nazev_kopie(sb.title, current_user.id))
    zkontroluj_limity(pred)
    db.session.commit()
    dopocitej_nahledy(nova.id)
    schedule_export_warm(nova.id)
    return jsonify({'ok': True, 'id': nova.id})


_bezici_nahledy = {}   # id zpěvníku -> proces, ať se týž zpěvník nepočítá dvakrát


def dopocitej_nahledy(book_id):
    """Dopočítá náhledy obálky i stran zpěvníku na pozadí: samostatný proces
    `flask nahledy-warm --zpevnik <id>` s nejnižší prioritou.

    Volá se po uložení a kopii a ve chvíli, kdy stránka narazí na chybějící náhled
    (místo něj pak ukazuje originál). Proces, ne vlákno - vlákno ve workeru drželo
    jediné jádro serveru a gunicorn worker zabil (viz schedule_export_warm). Chyby
    procesu jdou do stejného logu jako server.
    """
    bezi = _bezici_nahledy.get(book_id)
    if bezi is not None and bezi.poll() is None:
        return
    try:
        _bezici_nahledy[book_id] = subprocess.Popen(
            ['nice', '-n', '19', sys.executable, '-m', 'flask', '--app', 'backend.app',
             'nahledy-warm', '--zpevnik', book_id],
            cwd=str(Path(__file__).resolve().parent.parent),
            stdout=subprocess.DEVNULL, start_new_session=True)
    except Exception:  # noqa: BLE001 - jen urychlení, bez náhledu se ukáže originál
        app.logger.exception("Náhledy zpěvníku %s se nepodařilo spustit", book_id)
    # Doběhlé procesy uklidit, ať po nich nezůstanou zombie.
    for klic, proces in list(_bezici_nahledy.items()):
        if proces.poll() is not None:
            del _bezici_nahledy[klic]


def _moje_pozvanka(pozvanka_id):
    p = db.session.get(Pozvanka, pozvanka_id)
    if p is None or p.komu_id != current_user.id:
        return None
    return p


@app.route('/api/pozvanky/<int:pozvanka_id>/prijmout', methods=['POST'])
@login_required
def prijmi_pozvanku(pozvanka_id):
    p = _moje_pozvanka(pozvanka_id)
    if p is None:
        return jsonify({'ok': False, 'error': 'Pozvánka už neplatí.'}), 404
    sb = p.songbook
    pred = zjisti_mista([current_user.id])
    if p.druh == 'spolecny':
        if not UserSongbookAccess.query.filter_by(user_id=current_user.id, songbook_id=sb.id).first():
            db.session.add(UserSongbookAccess(user_id=current_user.id, songbook_id=sb.id,
                                              permission='edit'))
        cil = sb
    else:
        # Kopie vzniká až teď, ne při odeslání: do přijetí by jinak ležela data, která se
        # nikomu nepočítají do místa.
        cil = kopiruj_zpevnik(sb, current_user.id)
    db.session.delete(p)
    zkontroluj_limity(pred)
    db.session.commit()
    if cil is not sb:
        dopocitej_nahledy(cil.id)
        schedule_export_warm(cil.id)
    return jsonify({'ok': True, 'id': cil.id})


@app.route('/api/pozvanky/<int:pozvanka_id>/odmitnout', methods=['POST'])
@login_required
def odmitni_pozvanku(pozvanka_id):
    p = _moje_pozvanka(pozvanka_id)
    if p is not None:
        db.session.delete(p)
        db.session.commit()
    return jsonify({'ok': True})


@app.route('/api/pozvanky/odmitnout-vse', methods=['POST'])
@login_required
def odmitni_vse():
    Pozvanka.query.filter_by(komu_id=current_user.id).delete()
    db.session.commit()
    return jsonify({'ok': True})


def pozvanky_pro(user):
    """Nevyřízené pozvánky pro stránku Moje zpěvníky, i s tím, kolik by zabraly."""
    if not getattr(user, 'is_authenticated', False) or is_guest(user):
        return []
    vysledek = []
    limit = limit_uzivatele(user)
    for p in Pozvanka.query.filter_by(komu_id=user.id).order_by(Pozvanka.vytvoreno):
        cena = cena_zpevniku([p.songbook_id])
        vysledek.append({
            'id': p.id, 'druh': p.druh, 'nazev': p.songbook.title,
            'od': jmeno_uzivatele(p.od),
            'procent': ('méně než 1 %' if cena < limit / 100
                        else f"{cena * 100 / limit:.0f} %"),
        })
    return vysledek


app.jinja_env.globals['pozvanky_pro'] = pozvanky_pro


# ---------- Přátelé ----------
# Přítel je účet, se kterým si člověk vzájemně potvrdil přátelství (jako na Facebooku).
# Dává to rychlou volbu v okně sdílení, aby se nemusel pamatovat e-mail, a stránku
# Přátelé s tím, co spolu sdílí a kolik má kdo místa.

MAX_ZADOSTI_O_PRATELSTVI = 20   # nevyřízených od jednoho člověka, proti zahlcení


def _vztah(a_id, b_id):
    return Pratelstvi.query.filter(db.or_(
        db.and_(Pratelstvi.od_id == a_id, Pratelstvi.komu_id == b_id),
        db.and_(Pratelstvi.od_id == b_id, Pratelstvi.komu_id == a_id))).first()


def pratele_uzivatele(user_id):
    """Potvrzení přátelé, seřazení podle jména."""
    radky = Pratelstvi.query.filter(Pratelstvi.prijato.is_(True), db.or_(
        Pratelstvi.od_id == user_id, Pratelstvi.komu_id == user_id)).all()
    lide = [r.komu if r.od_id == user_id else r.od for r in radky]
    return sorted((u for u in lide if u), key=lambda u: jmeno_uzivatele(u).lower())


def zadosti_pro(user):
    """Nevyřízené žádosti o přátelství, které čekají na odpověď tohoto uživatele."""
    if not getattr(user, 'is_authenticated', False) or is_guest(user):
        return []
    return (Pratelstvi.query.filter_by(komu_id=user.id, prijato=False)
            .order_by(Pratelstvi.vytvoreno).all())


app.jinja_env.globals['zadosti_pro'] = zadosti_pro


def _pristupne_soukrome(user_id):
    """Id soukromých zpěvníků, které uživatel vlastní nebo spolu-upravuje."""
    vlastni = {sid for (sid,) in db.session.query(Songbook.id).filter(
        Songbook.owner_id == user_id, Songbook.is_public == 0)}
    sdilene = {sid for (sid,) in db.session.query(UserSongbookAccess.songbook_id)
               .filter_by(user_id=user_id)}
    return vlastni | sdilene


def navrhy_pratel(user):
    """Lidé, se kterými uživatel už sdílí zpěvník nebo si poslali pozvánku, ale přáteli
    ještě nejsou - ať se seznam přátel nemusí skládat od nuly."""
    moje = _pristupne_soukrome(user.id)
    kandidati = set()
    if moje:
        kandidati |= {uid for (uid,) in db.session.query(UserSongbookAccess.user_id)
                      .filter(UserSongbookAccess.songbook_id.in_(moje))}
        kandidati |= {uid for (uid,) in db.session.query(Songbook.owner_id)
                      .filter(Songbook.id.in_(moje)) if uid}
    for p in Pozvanka.query.filter(db.or_(Pozvanka.od_id == user.id, Pozvanka.komu_id == user.id)):
        kandidati |= {p.od_id, p.komu_id}
    kandidati.discard(user.id)
    if not kandidati:
        return []
    uz = set()
    for r in Pratelstvi.query.filter(db.or_(Pratelstvi.od_id == user.id, Pratelstvi.komu_id == user.id)):
        uz |= {r.od_id, r.komu_id}
    lide = User.query.filter(User.id.in_(kandidati - uz), User.role.in_(('user', 'premium'))).all()
    return sorted(lide, key=lambda u: jmeno_uzivatele(u).lower())


def prehled_pritele(ja, pritel):
    """Co spolu dva přátelé sdílí: společné zpěvníky, čekající pozvánky, místo přítele.
    Kopie se neukazují - po přijetí je to samostatný zpěvník bez vazby na originál."""
    spolecne_id = _pristupne_soukrome(ja.id) & _pristupne_soukrome(pritel.id)
    spolecne = (Songbook.query.filter(Songbook.id.in_(spolecne_id)).order_by(Songbook.title).all()
                if spolecne_id else [])
    pozvanky = []
    for p in Pozvanka.query.filter(db.or_(
            db.and_(Pozvanka.od_id == ja.id, Pozvanka.komu_id == pritel.id),
            db.and_(Pozvanka.od_id == pritel.id, Pozvanka.komu_id == ja.id))):
        pozvanky.append({'nazev': p.songbook.title if p.songbook else '', 'druh': p.druh,
                         'odeslana': p.od_id == ja.id})
    zabrano = zabrane_misto(pritel.id)
    limit = limit_uzivatele(pritel)
    return {'spolecne': spolecne, 'pozvanky': pozvanky,
            'misto': None if bez_limitu(pritel) else
                     {'zabrano': zabrano, 'volne': max(0, limit - zabrano),
                      'procent': min(100, round(zabrano * 100 / limit)) if limit else 0}}


@app.route('/pratele')
@login_required
def stranka_pratel():
    """Přátelé jsou okno v nabídce účtu; stará adresa ho jen otevře."""
    return redirect(url_for('dashboard', okno='pratele'))


@app.route('/api/pratele', methods=['GET'])
@login_required
def seznam_pratel():
    """Přátelé pro okno sdílení."""
    if is_guest(current_user):
        return jsonify({'ok': True, 'pratele': []})
    return jsonify({'ok': True, 'pratele': [uzivatel_info(u) for u in pratele_uzivatele(current_user.id)]})


@app.route('/api/pratele', methods=['POST'])
@login_required
def pozadej_o_pratelstvi():
    """Žádost o přátelství podle e-mailu (nebo id z návrhů). Když už druhý žádá nás,
    žádost se rovnou přijme - obě strany chtějí totéž."""
    if is_guest(current_user) or not smi_tvorit(current_user):
        return jsonify({'ok': False, 'error': 'Přátele si může přidávat jen ověřený účet.'}), 403
    data = request.get_json(silent=True) or {}
    if data.get('id'):
        cil = db.session.get(User, int(data['id']))
    else:
        cil = User.query.filter(db.func.lower(User.email) == (data.get('email') or '').strip().lower()).first()
    if cil is None or cil.role == 'guest':
        return jsonify({'ok': False, 'error': 'Uživatel s touto adresou nemá účet.'}), 404
    if cil.id == current_user.id:
        return jsonify({'ok': False, 'error': 'Vlastní adresu nejde přidat do přátel.'}), 400
    vztah = _vztah(current_user.id, cil.id)
    if vztah and vztah.prijato:
        return jsonify({'ok': False, 'error': f'{jmeno_uzivatele(cil)} už je mezi přáteli.'}), 400
    if vztah and vztah.od_id == current_user.id:
        return jsonify({'ok': False, 'error': 'Žádost už je odeslaná a čeká na odpověď.'}), 400
    if vztah:
        vztah.prijato = True
        db.session.commit()
        return jsonify({'ok': True, 'prijato': True,
                        'zprava': f'{jmeno_uzivatele(cil)} je teď mezi přáteli.'})
    if Pratelstvi.query.filter_by(od_id=current_user.id, prijato=False).count() >= MAX_ZADOSTI_O_PRATELSTVI:
        return jsonify({'ok': False, 'error': f'Nevyřízených žádostí může být nejvýš '
                                              f'{MAX_ZADOSTI_O_PRATELSTVI}.'}), 429
    db.session.add(Pratelstvi(od_id=current_user.id, komu_id=cil.id, prijato=False,
                              vytvoreno=datetime.now()))
    db.session.commit()
    return jsonify({'ok': True, 'prijato': False,
                    'zprava': f'Žádost o přátelství odeslána ({jmeno_uzivatele(cil)}).'})


@app.route('/api/pratele/zadost/<int:zadost_id>/<akce>', methods=['POST'])
@login_required
def odpovez_na_zadost(zadost_id, akce):
    z = db.session.get(Pratelstvi, zadost_id)
    if z is None or z.komu_id != current_user.id or z.prijato or akce not in ('prijmout', 'odmitnout'):
        return jsonify({'ok': False, 'error': 'Žádost nenalezena.'}), 404
    if akce == 'prijmout':
        z.prijato = True
    else:
        db.session.delete(z)
    db.session.commit()
    return jsonify({'ok': True})


@app.route('/api/pratele/<int:user_id>', methods=['DELETE'])
@login_required
def odeber_pritele(user_id):
    """Zruší přátelství, nebo vlastní nevyřízenou žádost. Na sdílených zpěvnících se nic
    nemění - přátelství je jen adresář, ne přístup."""
    vztah = _vztah(current_user.id, user_id)
    if vztah is None or (not vztah.prijato and vztah.od_id != current_user.id):
        return jsonify({'ok': False, 'error': 'Mezi přáteli není.'}), 404
    db.session.delete(vztah)
    db.session.commit()
    return jsonify({'ok': True})


# ---------- Editor zpěvníku ----------
# Zpěvník se v editoru upravuje jako řada stran. Strana má typ podle toho, co na ní je:
#   pisen        - začíná na ní jedna nebo víc písní (název, autor)
#   pokracovani  - pokračuje na ni poslední píseň předchozí strany (a může na ní
#                  začínat i další, i když to dnes žádný zpěvník nemá)
#   bez          - obrázek bez písně (úvod, osmisměrka); může mít popisek
#   prazdna      - strana bez obrázku; taky může mít popisek
# Editor typy nevolí - odvozuje je z toho, co na straně je (viz static/js/editor.js).
# Nové strany se nahrávají předem jedna po druhé (/api/strany/nahrat), takže uložení
# posílá jen strukturu a obálky, ne stovky obrázků v jednom požadavku.

TYPY_STRAN = ('pisen', 'pokracovani', 'bez', 'prazdna')
# Nahraná strana, kterou nikdo neuložil (zavřené okno), se po téhle době smaže.
NEULOZENA_STRANA_HODIN = 24
MAX_STRAN_V_ZPEVNIKU = 1000


def _pisne_jinde(sb_id, song_ids):
    """Které z písní jsou i v jiném zpěvníku. Ty má editor zamčené: přejmenování by
    se projevilo všude, kde jsou."""
    if not song_ids:
        return set()
    return {r[0] for r in db.session.query(PisenNaStrane.song_id)
            .join(Strana, Strana.id == PisenNaStrane.strana_id)
            .filter(PisenNaStrane.song_id.in_(list(song_ids)),
                    Strana.songbook_id != sb_id).distinct()}


def strany_pro_editor(sb):
    """Strany zpěvníku ve tvaru, se kterým pracuje editor."""
    jinde = _pisne_jinde(sb.id, pisne_zpevniku(sb.id))
    vysledek = []
    for strana in sb.strany:
        zacinajici = [v for v in strana.pisne if v.poradi_v_pisni == 1]
        if not strana.pisne:
            typ = 'bez' if (strana.image_id or strana.navrzena_id) else 'prazdna'
        elif len(zacinajici) < len(strana.pisne):
            typ = 'pokracovani'
        else:
            typ = 'pisen'
        vysledek.append({
            'id': strana.id,
            'image_id': strana.image_id,
            'navrzena_id': strana.navrzena_id,
            'nahled_navrhu': url_nahledu_navrhu(strana.navrzena),
            'nahled': url_strany(strana.image_path) if strana.image_path else None,
            'obrazek': (url_for('serve_songbook_image', filename=strana.image_path)
                        if strana.image_path else None),
            'typ': typ,
            'popisek': strana.popisek or '',
            'pisne': [{
                'song_id': v.song_id,
                'nazev': v.song.title,
                'autor': (v.song.author.name if v.song.author else '') or '',
                'zamcena': v.song_id in jinde,
            } for v in zacinajici],
        })
    return vysledek


@app.route('/api/zpevnik/<songbook_id>')
@login_required
def nacti_zpevnik_pro_editor(songbook_id):
    sb = db.session.get(Songbook, songbook_id)
    if sb is None or not can_edit_songbook(current_user, sb):
        return jsonify({'ok': False, 'error': 'Zpěvník nenalezen'}), 404
    obalky = {}
    for role in ('front_outer', 'front_inner', 'back_inner', 'back_outer'):
        cesta = getattr(sb, f'img_path_cover_{role}')
        obalky[role] = {'cesta': cesta, 'jmeno': Path(cesta).name if cesta else None}
    return jsonify({
        'ok': True,
        'zpevnik': {
            'id': sb.id,
            **_cizi_zpevnik(sb),
            'nazev': sb.title,
            'barva': sb.color or '#FFFFFF',
            'prvni_cislo': sb.prvni_cislo_strany or 1,
            'obalky': obalky,
            'strany': strany_pro_editor(sb),
        },
    })


def _uklid_neulozenych_navrhu():
    """Smaže verze navržených stran, které nejsou v žádném zpěvníku a jsou starší než
    den (neuložený editor, strana odebraná ze zpěvníku). Commitne. Vrací cesty jejich
    souborů - smaže je úklid obrázků, pokud na ně nic jiného neukazuje."""
    hranice = datetime.now() - timedelta(hours=NEULOZENA_STRANA_HODIN)
    stare = NavrzenaStrana.query.filter(
        NavrzenaStrana.vytvoreno < hranice,
        ~db.session.query(Strana.id).filter(Strana.navrzena_id == NavrzenaStrana.id).exists()).all()
    cesty = []
    for n in stare:
        cesty += _smaz_verzi_navrhu(n)
    if stare:
        db.session.commit()
    return cesty


def _smaz_verzi_navrhu(n):
    """Smaže verzi navržené strany (necommituje). Vrací cesty jejích souborů pro
    smaz_osirele_obrazky - obrázek může mít i jiná verze."""
    cesty = [n.pdf.cesta if n.pdf else None, n.nahled.cesta if n.nahled else None]
    cesty += [o.cesta for o in n.obrazky]
    n.obrazky = []
    db.session.delete(n)
    return [c for c in cesty if c]


def _uklid_neulozenych_stran():
    """Smaže nahrané strany, které nikdo neuložil a jsou starší než den.

    Bez tohohle by každé zavřené okno s rozpracovaným importem nechalo na disku soubory,
    které nikdo nevidí a které se počítají do limitu. Běží při nahrávání, takže nic
    nepotřebuje cron; dotaz je jeden a levný.
    """
    hranice = time.time() - NEULOZENA_STRANA_HODIN * 3600
    kandidati = _uklid_neulozenych_navrhu()
    for obraz in Obrazek.query.filter(
            ~db.session.query(Strana.id).filter(Strana.image_id == Obrazek.id).exists(),
            ~db.session.query(NavrzenaStrana.id).filter(db.or_(
                NavrzenaStrana.pdf_id == Obrazek.id, NavrzenaStrana.nahled_id == Obrazek.id)).exists(),
            ~db.session.query(navrh_obrazky.c.navrzena_id).filter(navrh_obrazky.c.image_id == Obrazek.id).exists(),
            ~db.session.query(sablona_obrazky.c.sablona_id).filter(sablona_obrazky.c.image_id == Obrazek.id).exists(),
            ~db.session.query(Songbook.id).filter(db.or_(
                Songbook.cover_preview_id == Obrazek.id,
                Songbook.cover_front_outer_id == Obrazek.id,
                Songbook.cover_front_inner_id == Obrazek.id,
                Songbook.cover_back_inner_id == Obrazek.id,
                Songbook.cover_back_outer_id == Obrazek.id)).exists()).all():
        cesta = _abs_image_path(obraz.cesta)
        try:
            stari = cesta.stat().st_mtime if cesta and cesta.exists() else 0
        except OSError:
            stari = 0
        if stari < hranice:
            kandidati.append(obraz.cesta)
    if kandidati:
        smaz_osirele_obrazky(kandidati)


@app.route('/api/pisen/<song_id>/strany')
@login_required
def strany_pisne_pro_editor(song_id):
    """Strany jedné písně ve tvaru pro editor, jako nové strany (bez id).

    Pro „Přidat píseň → Nový zpěvník“: nový zpěvník se otevře rovnou s touhle písní.
    Bere se ze zpěvníku, který uživatel vidí; píseň je zamčená jako každá cizí.
    """
    song = db.session.get(Song, song_id)
    if song is None:
        return jsonify({'ok': False, 'error': 'Píseň nenalezena.'}), 404
    zdroj = None
    for (sb_id,) in (db.session.query(Strana.songbook_id)
                     .join(PisenNaStrane, PisenNaStrane.strana_id == Strana.id)
                     .filter(PisenNaStrane.song_id == song_id).distinct()
                     .order_by(Strana.songbook_id)):
        kandidat = db.session.get(Songbook, sb_id)
        if kandidat is not None and can_view_songbook(current_user, kandidat):
            zdroj = kandidat
            break
    if zdroj is None:
        return jsonify({'ok': False, 'error': 'Píseň nenalezena.'}), 404
    strany = []
    for poradi, strana in enumerate(strany_pisne(song_id, zdroj.id)):
        strany.append({
            'id': None,
            'image_id': strana.image_id,
            'navrzena_id': strana.navrzena_id,
            'nahled_navrhu': url_nahledu_navrhu(strana.navrzena),
            'nahled': url_strany(strana.image_path) if strana.image_path else None,
            'obrazek': (url_for('serve_songbook_image', filename=strana.image_path)
                        if strana.image_path else None),
            'typ': 'pisen' if poradi == 0 else 'pokracovani',
            'popisek': '',
            'pisne': [] if poradi else [{
                'song_id': song.id, 'nazev': song.title,
                'autor': (song.author.name if song.author else '') or '', 'zamcena': True}],
        })
    return jsonify({'ok': True, 'nazev': song.title, 'strany': strany})


@app.route('/api/autori')
@login_required
def seznam_autoru():
    """Jména autorů pro našeptávání v editoru. Jen ti, kdo mají aspoň jednu píseň."""
    jmena = (db.session.query(Author.name).filter(Author.songs.any())
             .order_by(Author.name).all())
    return jsonify({'ok': True, 'autori': [j for (j,) in jmena if j and j != '-']})


@app.route('/api/strany/nahrat', methods=['POST'])
@login_required
def nahraj_stranu():
    """Nahraje jeden obrázek strany. Do zpěvníku se dostane až uložením editoru.

    Strana nového zpěvníku (ten ještě nemá id) leží v kořeni toho, kdo ji nahrál,
    případně ve veřejném, když admin zakládá veřejný zpěvník.
    """
    if is_guest(current_user) or not smi_tvorit(current_user):
        return jsonify({'ok': False, 'error': 'Nahrávat může jen ověřený účet.'}), 403
    soubor = request.files.get('soubor')
    if not soubor:
        return jsonify({'ok': False, 'error': 'Chybí soubor.'}), 400
    zpevnik_id = request.form.get('zpevnik_id')
    if zpevnik_id:
        sb = db.session.get(Songbook, zpevnik_id)
        if sb is None or not can_edit_songbook(current_user, sb):
            return jsonify({'ok': False, 'error': 'Zpěvník nenalezen.'}), 404
        koren = _koren_pro_zpevnik(sb)
    elif request.form.get('verejny') == '1':
        if not is_admin(current_user):
            return jsonify({'ok': False, 'error': 'Veřejný zpěvník zakládá jen admin.'}), 403
        koren = 'verejne'
    else:
        koren = f'uzivatele/{current_user.id}'

    _uklid_neulozenych_stran()
    pripona = Path(secure_filename(soubor.filename or '') or '').suffix.lower() or '.png'
    if pripona not in ('.png', '.jpg', '.jpeg', '.webp'):
        pripona = '.png'
    rel = _nova_cesta_strany(koren, pripona)
    abs_path = IMAGES_DIR / rel
    try:
        _save_image_with_limit(soubor, abs_path, ext_hint=pripona)
    except Exception:
        abs_path.unlink(missing_ok=True)     # zarezervované číslo, nic v něm není
        raise
    obraz = Obrazek.ziskej(rel)
    db.session.commit()
    return jsonify({'ok': True, 'image_id': obraz.id})


# ---------- Navržené strany (editor stran, TODO bod 11) ----------
# Strana navržená v editoru: zdroj (JSON) + vektorové PDF, které vyrobí prohlížeč autora
# (static/js/strana/pdf-strany.js), + obrázky vložené do strany. Každé uložení je nová
# neměnná verze (NavrzenaStrana); do zpěvníku se dostane uložením editoru zpěvníku
# (strany.navrzena_id), do té doby ji úklid po dni smaže.

NAVRH_MAX_ZDROJ = 2 * 1024 * 1024
NAVRH_MAX_PDF = 5 * 1024 * 1024
NAVRH_MAX_OBRAZEK = 8 * 1024 * 1024
NAVRH_MAX_STYLY = 256 * 1024
NAVRH_MAX_SABLON = 10           # vlastních šablon na účet (Aleš 27. 11.: bývá jedna na zpěvník)
NAVRH_MAX_NAHLED = 1024 * 1024
NAVRH_VERZE_ZDROJE = {2, 3}    # 3: vrstvy v `z`, sken jako podklad (2 převede editor)
RE_OBRAZEK_NAVRHU = re.compile(r'^/navrh/obrazek/(\d+)$')
# Obrázky ukázky (logo v ukázkové šabloně) - statické, pro všechny, do místa se nepočítají.
RE_OBRAZEK_UKAZKY = re.compile(r'^/static/img/ukazka/[\w.-]+\.png$')
UKAZKOVA_SABLONA = Path(__file__).parent / 'ukazkova_sablona.json'


def smi_navrhovat(user) -> bool:
    """Navrhovat strany smí jen prémiový účet (a admin) - rozhodnuto 4. 11."""
    return (getattr(user, 'is_authenticated', False) and not is_guest(user)
            and smi_tvorit(user) and ma_premium(user))


def smi_videt_navrh(user, navrh) -> bool:
    """Vidí uživatel verzi navržené strany? Autor vždy, jinak když je ve zpěvníku,
    který vidí."""
    if navrh is None or not getattr(user, 'is_authenticated', False):
        return False
    if navrh.vlastnik_id == user.id or is_admin(user):
        return True
    for (sb_id,) in db.session.query(Strana.songbook_id).filter_by(navrzena_id=navrh.id).distinct():
        sb = db.session.get(Songbook, sb_id)
        if sb is not None and can_view_songbook(user, sb):
            return True
    return False


def _smi_videt_obrazek_navrhu(user, obraz) -> bool:
    """Obrázek vložený do navržené strany: autorův, dokud není v žádné verzi; pak ho
    vidí ten, kdo vidí některou verzi, která ho používá."""
    if obraz is None or not getattr(user, 'is_authenticated', False):
        return False
    if obraz.cesta.startswith(f'uzivatele/{user.id}/navrh/'):
        return True
    # Obrázek strany zpěvníku (sken) jako podklad navržené strany: vidí ho, kdo vidí zpěvník.
    if smi_videt_obrazek(user, obraz.cesta):
        return True
    verze = (NavrzenaStrana.query.join(navrh_obrazky, navrh_obrazky.c.navrzena_id == NavrzenaStrana.id)
             .filter(navrh_obrazky.c.image_id == obraz.id).all())
    return any(smi_videt_navrh(user, n) for n in verze)


def _uloz_soubor_navrhu(data: bytes, pripona: str) -> Obrazek:
    """Zapíše soubor navržené strany do kořene toho, kdo ukládá (nové jméno - nikdy se
    nepřepisuje), s kontrolou limitu místa. Necommituje."""
    uid = current_user.id
    rel = f'uzivatele/{uid}/navrh/{uuid.uuid4().hex}{pripona}'
    cesta = IMAGES_DIR / rel
    zbyva = _zbyva_uzivateli(uid)
    if max(len(data), MIN_CENA_STRANY) > zbyva:
        raise KvotaPrekrocena(limit_uzivatele(uid) - zbyva, len(data))
    cesta.parent.mkdir(parents=True, exist_ok=True)
    with open(cesta, 'wb') as fh:
        fh.write(data)
    _zapocti(uid, max(len(data), MIN_CENA_STRANY), cesta)
    obraz = Obrazek.ziskej(rel)
    obraz.velikost = len(data)
    return obraz


app.jinja_env.globals['smi_navrhovat'] = smi_navrhovat


@app.route('/api/navrh/obrazek', methods=['POST'])
@login_required
def nahraj_obrazek_navrhu():
    """Obrázek (grafika) do navržené strany. PDF strany umí vložit jen PNG a JPEG, takže
    ostatní formáty se převedou na PNG."""
    if not smi_navrhovat(current_user):
        return jsonify({'ok': False, 'error': 'Editor stran je pro prémiové účty.'}), 403
    soubor = request.files.get('soubor')
    if not soubor:
        return jsonify({'ok': False, 'error': 'Chybí soubor.'}), 400
    data = soubor.read(NAVRH_MAX_OBRAZEK + 1)
    if len(data) > NAVRH_MAX_OBRAZEK:
        return jsonify({'ok': False, 'error': 'Obrázek je větší než 8 MB.'}), 413
    fmt = zkontroluj_format(data)
    if fmt not in ('PNG', 'JPEG'):
        with Image.open(BytesIO(data)) as im:
            vystup = BytesIO()
            im.convert('RGBA').save(vystup, 'PNG', optimize=True)
            data, fmt = vystup.getvalue(), 'PNG'
    _uklid_neulozenych_stran()
    obraz = _uloz_soubor_navrhu(data, '.png' if fmt == 'PNG' else '.jpg')
    db.session.commit()
    return jsonify({'ok': True, 'id': obraz.id, 'url': url_for('obrazek_navrhu', obraz_id=obraz.id)})


@app.route('/navrh/obrazek/<int:obraz_id>')
@login_required
def obrazek_navrhu(obraz_id):
    obraz = db.session.get(Obrazek, obraz_id)
    if obraz is None or not _smi_videt_obrazek_navrhu(current_user, obraz):
        return ("Not Found", 404)
    return send_from_directory(str(IMAGES_DIR), obraz.cesta)


def _obrazky_ve_zdroji(uzel, ids):
    """Id obrázků navržené strany, na které zdroj odkazuje (uzly `obrazek`)."""
    if isinstance(uzel, dict):
        if uzel.get('type') == 'obrazek':
            src = str((uzel.get('attrs') or {}).get('src', ''))
            m = RE_OBRAZEK_NAVRHU.match(src)
            if not m and RE_OBRAZEK_UKAZKY.match(src):
                return ids
            if not m:
                raise ValueError('Obrázek ve straně musí být nahraný přes /api/navrh/obrazek.')
            ids.add(int(m.group(1)))
        for dite in uzel.get('content') or []:
            _obrazky_ve_zdroji(dite, ids)
    return ids


@app.route('/api/navrh/strana', methods=['POST'])
@login_required
def uloz_navrzenou_stranu():
    """Nová verze navržené strany: `zdroj` (JSON z editoru) a `pdf` (PDF strany z
    prohlížeče). Do zpěvníku se dostane až uložením editoru zpěvníku."""
    if not smi_navrhovat(current_user):
        return jsonify({'ok': False, 'error': 'Editor stran je pro prémiové účty.'}), 403
    zdroj_text = request.form.get('zdroj') or ''
    pdf = request.files.get('pdf')
    if not zdroj_text or not pdf:
        return jsonify({'ok': False, 'error': 'Chybí zdroj nebo PDF strany.'}), 400
    if len(zdroj_text.encode('utf-8')) > NAVRH_MAX_ZDROJ:
        return jsonify({'ok': False, 'error': 'Strana je příliš velká.'}), 413
    try:
        zdroj = json.loads(zdroj_text)
        if not isinstance(zdroj, dict) or zdroj.get('verze') not in NAVRH_VERZE_ZDROJE:
            raise ValueError('Neznámá verze zdroje strany.')
        obsah = zdroj.get('obsah')
        if not isinstance(obsah, dict) or obsah.get('type') != 'doc' or not isinstance(zdroj.get('nastaveni'), dict):
            raise ValueError('Zdroj strany nemá obsah.')
        ids = _obrazky_ve_zdroji(obsah, set())
    except (ValueError, TypeError) as chyba:
        return jsonify({'ok': False, 'error': f'Neplatná strana: {chyba}'}), 400
    data_pdf = pdf.read(NAVRH_MAX_PDF + 1)
    if len(data_pdf) > NAVRH_MAX_PDF:
        return jsonify({'ok': False, 'error': 'PDF strany je větší než 5 MB.'}), 413
    if not data_pdf.startswith(b'%PDF-'):
        return jsonify({'ok': False, 'error': 'Soubor strany není PDF.'}), 400
    obrazky = []
    for oid in sorted(ids):
        obraz = db.session.get(Obrazek, oid)
        if obraz is None or not _smi_videt_obrazek_navrhu(current_user, obraz):
            return jsonify({'ok': False, 'error': 'Strana odkazuje na obrázek, který není dostupný.'}), 400
        obrazky.append(obraz)
    data_nahledu = None
    nahled = request.files.get('nahled')
    if nahled:
        data_nahledu = nahled.read(NAVRH_MAX_NAHLED + 1)
        if len(data_nahledu) > NAVRH_MAX_NAHLED or zkontroluj_format(data_nahledu) != 'PNG':
            return jsonify({'ok': False, 'error': 'Náhled strany musí být PNG do 1 MB.'}), 400
    # Strana zpěvníku (editor stran nad zpěvníkem): verze se rovnou připojí na místo -
    # buď existující strana (`strana_id`), nebo nová za stranou `za` ve zpěvníku `zpevnik`.
    strana = sb = za = puvodni_obrazek = None
    smazane_soubory = []
    if request.form.get('strana_id') or request.form.get('zpevnik'):
        if request.form.get('strana_id'):
            strana = db.session.get(Strana, request.form.get('strana_id', type=int))
            sb = strana.songbook if strana else None
            if strana is None:
                return jsonify({'ok': False, 'error': 'Strana už ve zpěvníku není.'}), 404
        else:
            sb = db.session.get(Songbook, request.form.get('zpevnik'))
        if not _smi_navrhovat_ve_zpevniku(sb):
            return jsonify({'ok': False, 'error': 'Zpěvník nenalezen.'}), 404
        # Souběžná úprava (dvě záložky, dva spoluautoři): editor posílá verzi, ze které
        # vycházel (`puvodni`, id navržené verze, '' = strana bez ní). Když ji mezitím
        # někdo přepsal, neuložit naslepo - dřív vyhrál, kdo uložil poslední, a práce
        # druhého tiše zmizela. `prepsat` = autor po dotazu výslovně přepisuje.
        if (strana is not None and 'puvodni' in request.form and not request.form.get('prepsat')
                and request.form.get('puvodni') != str(strana.navrzena_id or '')):
            novejsi = strana.navrzena
            kdo = db.session.get(User, novejsi.vlastnik_id) if novejsi and novejsi.vlastnik_id else None
            kdy = novejsi.vytvoreno.strftime('%-d. %-m. v %H:%M') if novejsi else ''
            if kdo is not None and kdo.id == current_user.id:
                popis = f'Strana {cislo_strany(sb, strana)} se mezitím uložila z jiné záložky nebo okna ({kdy}).'
            elif kdo is not None:
                popis = f'Strana {cislo_strany(sb, strana)} mezitím dostala novou verzi od uživatele {jmeno_uzivatele(kdo)} ({kdy}).'
            else:
                popis = f'Strana {cislo_strany(sb, strana)} se mezitím změnila.'
            return jsonify({'ok': False, 'konflikt': True, 'error': popis}), 409
        if strana is None:
            za, chyba = _za_stranou(sb, request.form.get('za', type=int) or 0)
            if chyba:
                return jsonify({'ok': False, 'error': chyba}), 409
    pred = zjisti_mista(kontrolovani_pri_uprave(sb)) if sb is not None else None
    _uklid_neulozenych_stran()
    soubor_pdf = _uloz_soubor_navrhu(data_pdf, '.pdf')
    soubor_nahledu = _uloz_soubor_navrhu(data_nahledu, '.png') if data_nahledu else None
    # PDF strany obrázky (i sken) obsahuje - počítají se jen jednou: obrázky samy,
    # z PDF jen to, co je nad nimi (text, akordy, náplasti).
    velikost_obrazku = sum(o.velikost or 0 for o in obrazky)
    velikost = (len(zdroj_text.encode('utf-8')) + max(len(data_pdf) - velikost_obrazku, 0)
                + len(data_nahledu or b'') + velikost_obrazku)
    navrh = NavrzenaStrana(vlastnik_id=current_user.id, vytvoreno=datetime.now(),
                           zdroj=json.dumps(zdroj, ensure_ascii=False, separators=(',', ':')),
                           pdf=soubor_pdf, nahled=soubor_nahledu, velikost=velikost)
    navrh.obrazky = obrazky
    db.session.add(navrh)
    if sb is not None:
        if strana is None:
            strany = list(sb.strany)
            strana = Strana(songbook_id=sb.id, poradi=-1)
            db.session.add(strana)
            strany.insert(za.poradi + 1 if za is not None else 0, strana)
            prerovnej_strany(sb, strany)
        stara_verze = strana.navrzena
        strana.navrzena = navrh
        # Nahrazená verze, na kterou už žádná strana neukazuje, pryč hned - jinak by se
        # do úklidu (den) počítala do místa jako neuložená a každé uložení by stálo
        # celou stranu znovu.
        if stara_verze is not None:
            db.session.flush()
            if not Strana.query.filter_by(navrzena_id=stara_verze.id).count():
                smazane_soubory += _smaz_verzi_navrhu(stara_verze)
        # Ze strany s obrázkem je navržená; obrázek zůstává jejím podkladem (navrh_obrazky),
        # takže ho úklid nesmaže. Když ho v editoru smazali, po commitu se uklidí.
        if strana.image_path:
            puvodni_obrazek = strana.image_path
        strana.image = None
        db.session.flush()
        zkontroluj_limity(pred)
    db.session.commit()
    if puvodni_obrazek or smazane_soubory:
        smaz_osirele_obrazky({puvodni_obrazek, *smazane_soubory} - {None})
    if sb is not None:
        dopocitej_nahledy(sb.id)
        schedule_export_warm(sb.id)
    return jsonify({'ok': True, 'id': navrh.id, 'velikost': velikost,
                    'nahled': url_nahledu_navrhu(navrh),
                    'strana': strana.id if strana is not None else None})


@app.route('/api/navrh/strana/<int:navrh_id>')
@login_required
def nacti_navrzenou_stranu(navrh_id):
    navrh = db.session.get(NavrzenaStrana, navrh_id)
    if not smi_videt_navrh(current_user, navrh):
        return jsonify({'ok': False, 'error': 'Strana nenalezena.'}), 404
    return jsonify({'ok': True, 'id': navrh.id, 'zdroj': json.loads(navrh.zdroj),
                    'pdf': url_for('pdf_navrzene_strany', navrh_id=navrh.id)})


@app.route('/navrh/strana/<int:navrh_id>.pdf')
@login_required
def pdf_navrzene_strany(navrh_id):
    navrh = db.session.get(NavrzenaStrana, navrh_id)
    if not smi_videt_navrh(current_user, navrh):
        return ("Not Found", 404)
    return send_from_directory(str(IMAGES_DIR), navrh.pdf.cesta, mimetype='application/pdf')


def url_nahledu_navrhu(navrh):
    return url_for('nahled_navrzene_strany', navrh_id=navrh.id) if navrh and navrh.nahled_id else None


@app.route('/navrh/strana/<int:navrh_id>/nahled.png')
@login_required
def nahled_navrzene_strany(navrh_id):
    navrh = db.session.get(NavrzenaStrana, navrh_id)
    if not smi_videt_navrh(current_user, navrh) or navrh.nahled is None:
        return ("Not Found", 404)
    return send_from_directory(str(IMAGES_DIR), navrh.nahled.cesta, mimetype='image/png')


@app.route('/api/navrh/styly', methods=['GET', 'PUT'])
@login_required
def styly_uctu():
    """Knihovna stylů účtu (štětce editoru stran)."""
    if request.method == 'GET':
        k = db.session.get(KnihovnaStylu, current_user.id)
        return jsonify({'ok': True, 'styly': json.loads(k.data) if k else None})
    if not smi_navrhovat(current_user):
        return jsonify({'ok': False, 'error': 'Editor stran je pro prémiové účty.'}), 403
    styly = (request.get_json(silent=True) or {}).get('styly')
    text_stylu = json.dumps(styly, ensure_ascii=False, separators=(',', ':')) if isinstance(styly, dict) else None
    if text_stylu is None or len(text_stylu.encode('utf-8')) > NAVRH_MAX_STYLY:
        return jsonify({'ok': False, 'error': 'Neplatná knihovna stylů.'}), 400
    k = db.session.get(KnihovnaStylu, current_user.id)
    if k is None:
        k = KnihovnaStylu(user_id=current_user.id, data=text_stylu, zmeneno=datetime.now())
        db.session.add(k)
    else:
        k.data, k.zmeneno = text_stylu, datetime.now()
    db.session.commit()
    return jsonify({'ok': True})


def _pridej_ukazkovou_sablonu(user):
    """Ukázková strana (obrázek, náplasti, akordy) jako vlastní šablona - jednou za život
    účtu; smazaná se nevrátí (Aleš 2. 12.: méně praktická, ale ukáže, co šablona unese)."""
    if user.sablona_ukazky:
        return
    user.sablona_ukazky = True
    try:
        zdroj = UKAZKOVA_SABLONA.read_text(encoding='utf-8')
        if Sablona.query.filter_by(user_id=user.id).count() < NAVRH_MAX_SABLON:
            db.session.add(Sablona(user_id=user.id, nazev='Ukázková strana', vytvoreno=datetime.now(),
                                   zdroj=json.dumps(json.loads(zdroj), ensure_ascii=False, separators=(',', ':'))))
    except (OSError, ValueError):
        app.logger.exception('Ukázková šablona se nenačetla')
    db.session.commit()


def _sablona_json(s):
    return {'id': s.id, 'nazev': s.nazev, 'zdroj': json.loads(s.zdroj)}


def _vycisti_zdroj_sablony(zdroj):
    """Zkontroluje zdroj šablony a vrátí (zdroj, obrázky, vynecháno). Šablona smí nést
    jen vlastní obrázky účtu (logo, ozdoba) - sken strany ani cizí obrázek ne: patří
    stránce, a kdyby zmizel, šablona by se rozbila. Takové prvky se vynechají."""
    if not isinstance(zdroj, dict) or zdroj.get('verze') not in NAVRH_VERZE_ZDROJE:
        raise ValueError('Neznámá verze zdroje strany.')
    obsah = zdroj.get('obsah')
    if not isinstance(obsah, dict) or obsah.get('type') != 'doc' or not isinstance(zdroj.get('nastaveni'), dict):
        raise ValueError('Zdroj strany nemá obsah.')
    obrazky, ponechane, vynechano = {}, [], 0
    for uzel in obsah.get('content') or []:
        if isinstance(uzel, dict) and uzel.get('type') == 'obrazek':
            src = str((uzel.get('attrs') or {}).get('src', ''))
            if RE_OBRAZEK_UKAZKY.match(src) and not (uzel.get('attrs') or {}).get('podklad'):
                ponechane.append(uzel)
                continue
            m = RE_OBRAZEK_NAVRHU.match(src)
            obraz = db.session.get(Obrazek, int(m.group(1))) if m else None
            if (obraz is None or (uzel.get('attrs') or {}).get('podklad')
                    or not obraz.cesta.startswith(f'uzivatele/{current_user.id}/navrh/')):
                vynechano += 1
                continue
            obrazky[obraz.id] = obraz
        ponechane.append(uzel)
    zdroj = dict(zdroj, obsah=dict(obsah, content=ponechane))
    return zdroj, list(obrazky.values()), vynechano


@app.route('/api/navrh/sablony', methods=['GET', 'POST'])
@login_required
def sablony_uctu():
    """Vlastní šablony stran účtu: seznam, nebo uložení nové (nazev, zdroj)."""
    if not smi_navrhovat(current_user):
        return jsonify({'ok': False, 'error': 'Editor stran je pro prémiové účty.'}), 403
    if request.method == 'GET':
        _pridej_ukazkovou_sablonu(current_user)
        return jsonify({'ok': True, 'max': NAVRH_MAX_SABLON, 'sablony': [
            _sablona_json(s) for s in Sablona.query.filter_by(user_id=current_user.id).order_by(Sablona.vytvoreno)]})
    data = request.get_json(silent=True) or {}
    nazev = str(data.get('nazev') or '').strip()[:80]
    if not nazev:
        return jsonify({'ok': False, 'error': 'Šablona potřebuje název.'}), 400
    if Sablona.query.filter_by(user_id=current_user.id).count() >= NAVRH_MAX_SABLON:
        return jsonify({'ok': False, 'error': f'Vlastních šablon může být nejvýš {NAVRH_MAX_SABLON}. '
                                              'Nejdřív nějakou smažte.'}), 409
    try:
        zdroj, obrazky, vynechano = _vycisti_zdroj_sablony(data.get('zdroj'))
    except (ValueError, TypeError) as chyba:
        return jsonify({'ok': False, 'error': f'Neplatná strana: {chyba}'}), 400
    text_zdroje = json.dumps(zdroj, ensure_ascii=False, separators=(',', ':'))
    if len(text_zdroje.encode('utf-8')) > NAVRH_MAX_ZDROJ:
        return jsonify({'ok': False, 'error': 'Strana je na šablonu příliš velká.'}), 413
    s = Sablona(user_id=current_user.id, nazev=nazev, zdroj=text_zdroje, vytvoreno=datetime.now())
    s.obrazky = obrazky
    db.session.add(s)
    db.session.commit()
    return jsonify({'ok': True, 'sablona': _sablona_json(s), 'vynechano': vynechano}), 201


@app.route('/api/navrh/sablony/<int:sablona_id>', methods=['PUT', 'DELETE'])
@login_required
def sablona_uctu(sablona_id):
    """Přejmenování (PUT nazev) a smazání vlastní šablony."""
    s = db.session.get(Sablona, sablona_id)
    if s is None or s.user_id != current_user.id:
        return jsonify({'ok': False, 'error': 'Šablona nenalezena.'}), 404
    if request.method == 'PUT':
        nazev = str((request.get_json(silent=True) or {}).get('nazev') or '').strip()[:80]
        if not nazev:
            return jsonify({'ok': False, 'error': 'Šablona potřebuje název.'}), 400
        s.nazev = nazev
        db.session.commit()
        return jsonify({'ok': True, 'sablona': _sablona_json(s)})
    # Obrázky hned nemazat - může je používat rozpracovaná (neuložená) strana. Nepoužité
    # smaže denní úklid (_uklid_neulozenych_stran), do té doby se počítají do místa.
    s.obrazky = []
    db.session.delete(s)
    db.session.commit()
    return jsonify({'ok': True})


def _smi_pouzit_obrazek(image_id, sb, koren):
    """Smí editor dát tenhle obrázek na stranu? Brání tomu, aby si někdo podle čísla
    vložil cizí soukromou stranu do svého zpěvníku.

    Smí, když obrázek už ve zpěvníku je, když ho uživatel vidí v některém zpěvníku
    (třeba veřejném), nebo když je čerstvě nahraný (bez odkazu) v kořeni tohohle
    zpěvníku.
    """
    obraz = db.session.get(Obrazek, image_id)
    if obraz is None:
        return None
    if sb is not None and db.session.query(Strana.id).filter_by(
            songbook_id=sb.id, image_id=obraz.id).first():
        return obraz
    if smi_videt_obrazek(current_user, obraz.cesta):
        return obraz
    neulozeny = not db.session.query(Strana.id).filter_by(image_id=obraz.id).first()
    if neulozeny and obraz.cesta.startswith(koren + '/'):
        return obraz
    return None


def _uloz_obalky(sb, ke_smazani):
    """Obálky z formuláře: nový soubor nahradí starý, příznak remove_<role> ho odebere.

    Odebrání platí jen tehdy, když ve stejném slotu nepřišel nový soubor. Dřív se
    zpracovávalo až po nahrání, takže „odebrat a nahrát jinou“ novou obálku zase smazalo.
    """
    for role, jmeno in ROLE_OBALEK_PODLE_SLOTU.items():
        sloupec = f'img_path_cover_{role}'
        stara = getattr(sb, sloupec)
        soubor = request.files.get(role)
        if soubor:
            # Jméno se z uploadu nebere: obálky jsou čtyři a každá má pevné jméno podle role.
            ext = (Path(soubor.filename or '').suffix or '.png').lower()
            if ext not in ('.png', '.jpg', '.jpeg', '.webp', '.gif'):
                ext = '.png'
            rel = _cesta_obalky(sb, jmeno, ext)
            abs_path = IMAGES_DIR / rel
            abs_path.parent.mkdir(parents=True, exist_ok=True)
            _save_image_with_limit(soubor, abs_path, ext_hint=ext)
            if stara and stara != rel:
                ke_smazani.add(stara)
            setattr(sb, sloupec, rel)
            if role == 'front_outer':
                sb.img_path_cover_preview = rel
        elif request.form.get(f'remove_{role}') == '1' and stara:
            ke_smazani.add(stara)
            setattr(sb, sloupec, None)
            if role == 'front_outer':
                sb.img_path_cover_preview = None


class ChybaEditoru(ValueError):
    """Nesmyslná struktura z editoru. Hláška smí ven k uživateli."""


def _uloz_strany(sb, data, koren, ke_smazani):
    """Zapíše strany zpěvníku podle editoru. Necommituje.

    Strana, která v seznamu není, ze zpěvníku odchází. Písně, které pak nejsou v žádném
    zpěvníku, se smažou; obrázky bez odkazu po commitu smaz_osirele_obrazky.
    """
    if not isinstance(data, list):
        raise ChybaEditoru('Neplatný seznam stran.')
    if len(data) > MAX_STRAN_V_ZPEVNIKU:
        raise ChybaEditoru(f'Zpěvník může mít nejvýš {MAX_STRAN_V_ZPEVNIKU} stran.')

    puvodni = {st.id: st for st in sb.strany}
    dotcene_pisne = {v.song_id for st in puvodni.values() for v in st.pisne}
    jinde = _pisne_jinde(sb.id, dotcene_pisne)
    nova_rada, pouzite = [], set()
    docasne = -1_000_000
    autori = {}

    def autor_id(jmeno):
        jmeno = (jmeno or '').strip() or '-'
        if jmeno not in autori:
            a = Author.query.filter_by(name=jmeno).first()
            if a is None:
                a = Author(name=jmeno)
                db.session.add(a)
                db.session.flush()
            autori[jmeno] = a.id
        return autori[jmeno]

    predchozi_pisen = None      # píseň, která smí pokračovat na další stranu
    poradi_predchozi = 0
    for i, polozka in enumerate(data, start=1):
        if not isinstance(polozka, dict):
            raise ChybaEditoru(f'Strana {i} je neplatná.')
        typ = polozka.get('typ')
        if typ not in TYPY_STRAN:
            raise ChybaEditoru(f'Strana {i} má neznámý typ.')

        strana_id = polozka.get('id')
        if strana_id is not None:
            strana = puvodni.get(strana_id)
            if strana is None or strana_id in pouzite:
                raise ChybaEditoru(f'Strana {i} do zpěvníku nepatří.')
            pouzite.add(strana_id)
        else:
            docasne -= 1
            strana = Strana(songbook_id=sb.id, poradi=docasne)
            db.session.add(strana)

        # Obrázek, nebo navržená strana (editor stran). Pojistka: obsah strany, který
        # klient neměnil (pošle stejný, jaký načetl), se nepřepisuje - mezitím ho mohl
        # uložit editor stran nebo jiný člen společného zpěvníku a uložení zbytku
        # zpěvníku by ho tiše vrátilo.
        poslano = ((polozka.get('image_id') or None, polozka.get('navrzena_id') or None)
                   if typ != 'prazdna' else (None, None))
        nacteno = polozka.get('nacteno')
        neprepisovat = (strana_id is not None and isinstance(nacteno, list) and len(nacteno) == 2
                        and (nacteno[0] or None, nacteno[1] or None) == poslano
                        and (strana.image_id, strana.navrzena_id) != poslano)
        novy_obrazek = novy_navrh = None
        if neprepisovat:
            novy_obrazek, novy_navrh = strana.image, strana.navrzena
        elif typ != 'prazdna':
            image_id = polozka.get('image_id')
            navrzena_id = polozka.get('navrzena_id')
            if navrzena_id:
                if navrzena_id == strana.navrzena_id:
                    novy_navrh = strana.navrzena
                else:
                    novy_navrh = db.session.get(NavrzenaStrana, navrzena_id)
                    if novy_navrh is None or not smi_videt_navrh(current_user, novy_navrh):
                        raise ChybaEditoru(f'Navržená strana {i} nejde použít.')
            elif not image_id:
                raise ChybaEditoru(f'Strana {i} nemá obrázek.')
            elif image_id == strana.image_id:
                novy_obrazek = strana.image
            else:
                novy_obrazek = _smi_pouzit_obrazek(image_id, sb, koren)
                if novy_obrazek is None:
                    raise ChybaEditoru(f'Obrázek strany {i} nejde použít.')
        if strana.image_path and (novy_obrazek is None or novy_obrazek.id != strana.image_id):
            ke_smazani.add(strana.image_path)
        strana.image = novy_obrazek
        strana.navrzena = novy_navrh
        # Popisek má strana bez písně, s obrázkem i bez něj („Rejstřík“, „Poznámky“).
        strana.popisek = (((polozka.get('popisek') or '').strip() or None)
                          if typ in ('bez', 'prazdna') else None)

        # Písně: nejdřív pokračování z předchozí strany, pak ty, které tu začínají
        vazby = []
        if typ == 'pokracovani':
            if predchozi_pisen is None:
                raise ChybaEditoru(f'Strana {i} je pokračování, ale předchozí strana '
                                   f'žádnou píseň nemá.')
            vazby.append((predchozi_pisen, poradi_predchozi + 1))
        zacinajici = (polozka.get('pisne') or []) if typ in ('pisen', 'pokracovani') else []
        if typ == 'pisen' and not zacinajici:
            raise ChybaEditoru(f'Strana {i} je označená jako píseň, ale nemá žádnou.')
        for pisen in zacinajici:
            if not isinstance(pisen, dict):
                raise ChybaEditoru(f'Strana {i}: neplatná píseň.')
            nazev = (pisen.get('nazev') or '').strip()
            song_id = pisen.get('song_id')
            if song_id:
                song = db.session.get(Song, song_id)
                if song is None or (song_id not in dotcene_pisne
                                    and not _smi_videt_pisen(song_id)):
                    raise ChybaEditoru(f'Strana {i}: píseň nenalezena.')
                # Upravit jde jen píseň, která je tady a nikde jinde - přejmenování by se
                # jinak projevilo i v cizích zpěvnících.
                if song_id in dotcene_pisne and song_id not in jinde:
                    if not nazev:
                        raise ChybaEditoru(f'Strana {i}: píseň nemá název.')
                    song.title = nazev
                    song.author_id = autor_id(pisen.get('autor'))
            else:
                if not nazev:
                    raise ChybaEditoru(f'Strana {i}: píseň nemá název.')
                song = Song(id=f"custom_{uuid4().hex[:12]}", title=nazev,
                            author_id=autor_id(pisen.get('autor')))
                db.session.add(song)
            vazby.append((song.id, 1))
        if len({sid for sid, _ in vazby}) != len(vazby):
            raise ChybaEditoru(f'Strana {i}: táž píseň je na straně dvakrát.')

        stare = {v.song_id: v for v in strana.pisne}
        strana.pisne = [stare[sid] if sid in stare else PisenNaStrane(song_id=sid)
                        for sid, _ in vazby]
        for vazba, (sid, por) in zip(strana.pisne, vazby):
            vazba.poradi_v_pisni = por
        dotcene_pisne |= stare.keys()

        if vazby:
            predchozi_pisen, poradi_predchozi = vazby[-1]
        else:
            predchozi_pisen, poradi_predchozi = None, 0
        nova_rada.append(strana)

    for strana_id, strana in puvodni.items():
        if strana_id not in pouzite:
            if strana.image_path:
                ke_smazani.add(strana.image_path)
            dotcene_pisne.update(v.song_id for v in strana.pisne)
            sb.strany.remove(strana)
    db.session.flush()
    prerovnej_strany(sb, nova_rada)
    db.session.expire(sb, ['strany'])
    smaz_pisne_mimo_zpevniky(dotcene_pisne)


def _pisne_strany(strana):
    """Písně na straně pro panel Píseň v editoru stran: `pokracuje` - písně z předchozí
    strany (jen k vidění), `zacinajici` - písně, které tu začínají. U začínající
    `zamcena` (je i v jiném zpěvníku, přejmenování by se projevilo tam) a `pokracuje_dal`
    (pokračuje na další stranu - odebrat jde jen v editoru zpěvníku)."""
    if strana is None:
        return {'pokracuje': [], 'zacinajici': []}
    sb = strana.songbook
    dalsi = Strana.query.filter_by(songbook_id=sb.id, poradi=strana.poradi + 1).first()
    dal = {v.song_id for v in dalsi.pisne if v.poradi_v_pisni > 1} if dalsi else set()
    zacinajici = [v for v in strana.pisne if v.poradi_v_pisni == 1]
    jinde = _pisne_jinde(sb.id, {v.song_id for v in zacinajici})
    return {
        'pokracuje': [v.song.title for v in strana.pisne if v.poradi_v_pisni > 1],
        'zacinajici': [{
            'song_id': v.song_id, 'nazev': v.song.title,
            'autor': (v.song.author.name if v.song.author else '') or '',
            'zamcena': v.song_id in jinde, 'pokracuje_dal': v.song_id in dal,
        } for v in zacinajici],
    }


def _id_autora(jmeno):
    jmeno = (jmeno or '').strip() or '-'
    a = Author.query.filter_by(name=jmeno).first()
    if a is None:
        a = Author(name=jmeno)
        db.session.add(a)
        db.session.flush()
    return a.id


@app.route('/api/navrh/strana/<int:strana_id>/pisne', methods=['POST'])
@login_required
def uloz_pisne_strany(strana_id):
    """Písně, které na straně začínají (panel Píseň v editoru stran). Pokračování z
    předchozí strany zůstává; píseň, která pokračuje na další stranu, odebrat nejde.
    Nová píseň se založí, přejmenovat jde jen píseň, která není v jiném zpěvníku."""
    strana = db.session.get(Strana, strana_id)
    sb = strana.songbook if strana else None
    if strana is None or not _smi_navrhovat_ve_zpevniku(sb):
        return jsonify({'ok': False, 'error': 'Strana nenalezena.'}), 404
    data = request.get_json(silent=True) or {}
    seznam = data.get('zacinajici')
    if not isinstance(seznam, list) or len(seznam) > 20:
        return jsonify({'ok': False, 'error': 'Neplatný seznam písní.'}), 400
    pred = _pisne_strany(strana)
    puvodni = {p['song_id']: p for p in pred['zacinajici']}
    vazby_pokracovani = [v for v in strana.pisne if v.poradi_v_pisni > 1]
    nove_ids = []
    for pisen in seznam:
        if not isinstance(pisen, dict):
            return jsonify({'ok': False, 'error': 'Neplatná píseň.'}), 400
        nazev = str(pisen.get('nazev') or '').strip()[:200]
        autor = str(pisen.get('autor') or '').strip()[:200]
        song_id = pisen.get('song_id')
        if song_id:
            if song_id not in puvodni:
                return jsonify({'ok': False, 'error': 'Píseň na straně není.'}), 400
            if not puvodni[song_id]['zamcena']:
                if not nazev:
                    return jsonify({'ok': False, 'error': 'Píseň nemá název.'}), 400
                song = db.session.get(Song, song_id)
                song.title = nazev
                song.author_id = _id_autora(autor)
        else:
            if not nazev:
                return jsonify({'ok': False, 'error': 'Píseň nemá název.'}), 400
            song = Song(id=f"custom_{uuid4().hex[:12]}", title=nazev, author_id=_id_autora(autor))
            db.session.add(song)
            song_id = song.id
        if song_id in nove_ids:
            return jsonify({'ok': False, 'error': 'Táž píseň je na straně dvakrát.'}), 400
        nove_ids.append(song_id)
    odebrane = [p for sid, p in puvodni.items() if sid not in nove_ids]
    for p in odebrane:
        if p['pokracuje_dal']:
            return jsonify({'ok': False, 'error': f'Píseň „{p["nazev"]}“ pokračuje na další stranu - '
                                                  'odebrat ji jde v editoru zpěvníku.'}), 409
    stare = {v.song_id: v for v in strana.pisne if v.poradi_v_pisni == 1}
    strana.pisne = vazby_pokracovani + [stare.get(sid) or PisenNaStrane(song_id=sid, poradi_v_pisni=1)
                                        for sid in nove_ids]
    if strana.pisne:
        strana.popisek = None       # popisek má jen strana bez písně (jako editor zpěvníku)
    db.session.flush()
    smaz_pisne_mimo_zpevniky({p['song_id'] for p in odebrane})
    db.session.commit()
    schedule_export_warm(sb.id)
    return jsonify({'ok': True, 'pisne': _pisne_strany(strana)})


def _smi_videt_pisen(song_id):
    """Píseň z jiného zpěvníku smí editor použít, jen když ten zpěvník uživatel vidí."""
    for (sb_id,) in (db.session.query(Strana.songbook_id)
                     .join(PisenNaStrane, PisenNaStrane.strana_id == Strana.id)
                     .filter(PisenNaStrane.song_id == song_id).distinct()):
        jiny = db.session.get(Songbook, sb_id)
        if jiny is not None and can_view_songbook(current_user, jiny):
            return True
    return False


@app.route('/api/zpevnik', methods=['POST'])
@app.route('/api/zpevnik/<songbook_id>', methods=['POST'])
@login_required
def uloz_zpevnik(songbook_id=None):
    """Založí nový zpěvník, nebo uloží existující - obojí stejně, z jednoho editoru.

    Formulář: nazev, barva, prvni_cislo, strany (JSON), obálky front_outer… jako
    soubory a remove_<role>=1 pro odebrání; u nového zpěvníku verejny=1 (jen admin).
    """
    import json as _json
    if songbook_id is None:
        if is_guest(current_user) or not smi_tvorit(current_user):
            return jsonify({'ok': False, 'error': 'Nejdřív je potřeba ověřit e-mailovou adresu.'}), 403
        verejny = request.form.get('verejny') == '1'
        if verejny and not is_admin(current_user):
            return jsonify({'ok': False, 'error': 'Veřejný zpěvník může vytvořit jen admin.'}), 403
        sb = Songbook(
            id=_next_public_songbook_id() if verejny else _nove_id_zpevniku(current_user.id),
            title='Nový zpěvník', owner_id=None if verejny else current_user.id,
            is_public=1 if verejny else 0, first_page_side='right', color='#FFFFFF',
            prvni_cislo_strany=1)
        db.session.add(sb)
        db.session.flush()
    else:
        sb = db.session.get(Songbook, songbook_id)
        if sb is None or not can_edit_songbook(current_user, sb):
            return jsonify({'ok': False, 'error': 'Zpěvník nenalezen.'}), 404

    koren = _koren_pro_zpevnik(sb)
    ke_smazani = set()
    # Místo toho, kdo upravuje, a vlastníka před změnou - u nového jen zakladatel.
    pred = zjisti_mista(kontrolovani_pri_uprave(sb))
    try:
        # Vícenásobné mezery pryč (jinak „Název  (kopie)“ v PDF i hledání), délka do 100.
        nazev = re.sub(r'\s+', ' ', request.form.get('nazev') or '').strip()[:MAX_NAZEV_ZPEVNIKU]
        if nazev:
            sb.title = nazev
        elif songbook_id is None:
            # Bez názvu výchozí, ale ne podruhé stejný (dva „Můj zpěvník“ nejdou rozlišit).
            zaklad = 'Nový zpěvník' if sb.is_public else 'Můj zpěvník'
            obsazene = {t for (t,) in db.session.query(Songbook.title).filter_by(owner_id=sb.owner_id)} if sb.owner_id else set()
            sb.title, n = zaklad, 2
            while sb.title in obsazene:
                sb.title, n = f"{zaklad} {n}", n + 1
        barva = (request.form.get('barva') or '').strip()
        if re.fullmatch(r'#[0-9a-fA-F]{6}', barva):
            sb.color = barva
        try:
            sb.prvni_cislo_strany = max(1, min(9999, int(request.form.get('prvni_cislo'))))
        except (TypeError, ValueError):
            pass
        _uloz_obalky(sb, ke_smazani)
        if request.form.get('strany') is not None:
            try:
                strany = _json.loads(request.form.get('strany'))
            except ValueError:
                raise ChybaEditoru('Neplatný seznam stran.')
            _uloz_strany(sb, strany, koren, ke_smazani)
        if (songbook_id is not None and is_admin(current_user) and not sb.is_public
                and sb.owner_id != current_user.id
                and not UserSongbookAccess.query.filter_by(user_id=current_user.id,
                                                           songbook_id=sb.id).first()):
            # Úprava cizího zpěvníku ze Správy (Upravit) je zásah jako každý jiný.
            zapis_zasah('upravil zpěvník', komu=db.session.get(User, sb.owner_id), zpevnik=sb)
        zkontroluj_limity(pred)
        db.session.commit()
    except ChybaEditoru as chyba:
        db.session.rollback()
        _uklid_zapsane()
        return jsonify({'ok': False, 'error': str(chyba)}), 400

    smaz_osirele_obrazky(ke_smazani)
    dopocitej_nahledy(sb.id)
    schedule_export_warm(sb.id)
    return jsonify({'ok': True, 'id': sb.id})


def _drop_stale_exports(songbook):
    """Delete every download of this songbook that no longer matches its content.

    The cache key already makes a stale file unreachable, so this is not needed for
    correctness - but leaving old builds around until the size cap sweeps them means
    paying disk for versions nobody can ever ask for again.

    Smaže i hotové exporty vlastních receptů, a je to tak správně: tohle běží po uložení
    zpěvníku, takže se změnil obsah a neplatí po něm žádný z nich. Recept se z tokenu
    zpátky nesloží (je to otisk), takže se jejich nový klíč nedá spočítat a nechat je
    ležet by znamenalo držet soubory, o které si už nikdo neřekne.
    """
    safe_id = re.sub(r'[^A-Za-z0-9_]', '_', songbook.id)
    platne = set()
    for jmeno, predvolba in PREDVOLBY.items():
        recept = normalizuj_recept(**predvolba)
        seq = build_songbook_export_sequence(songbook, recept)
        platne.add(_export_paths(songbook.id, jmeno, recept['format'],
                                 songbook_export_key(seq, jmeno))['final'].name)
    try:
        for path in EXPORTS_DIR.glob(f"{safe_id}-*"):
            if path.is_file() and path.suffix in ('.pdf', '.zip') and path.name not in platne:
                path.unlink(missing_ok=True)
    except OSError:
        pass


def schedule_export_warm(book_id):
    """Rebuild the downloadable PDF for a songbook in the background.

    Called after a save, so it must never make saving fail or wait: the whole thing is
    wrapped in a thread and swallows its own errors. If the rebuild does not happen, the
    next download simply builds it the usual way - nothing breaks, it is just slower.

    The stale file needs no deleting: the cache key is derived from the page list and the
    files' mtimes, so an edited songbook resolves to a different name and the old build is
    pruned as a superseded sibling.

    Samostatný proces s nejnižší prioritou, ne vlákno. Vlákno v gunicorn workeru drželo
    jediné slabé jádro serveru: worker pak nestihl hlásit, že žije, a po 60 s ho
    gunicorn zabil - i s rozpracovaným PDF a s požadavkem, který zrovna vyřizoval
    (13. 10.: po duplikování se 1+ minutu točila stránka). Proces s `nice 19` dostane
    procesor, jen když ho požadavky nepotřebují, a skládá přes `flask export-warm`,
    tedy i se zámkem a postupem, které vidí okno stahování.
    """
    def prace():
        try:
            proces = subprocess.Popen(
                ['nice', '-n', '19', sys.executable, '-m', 'flask', '--app', 'backend.app',
                 'export-warm', '--variant', PREDGENEROVANA_VARIANTA, '--all',
                 '--songbook', book_id],
                cwd=str(Path(__file__).resolve().parent.parent),
                stdout=subprocess.DEVNULL, start_new_session=True)
            proces.wait()   # jen ať nezůstane zombie; vlákno přitom nic nepočítá
        except Exception:  # noqa: BLE001 - uložení zpěvníku tím nesmí být dotčené
            pass

    threading.Thread(target=prace, daemon=False).start()


def build_songbook_content_pages(book_id):
    """Strany obsahu zpěvníku v pořadí: [{"file", "page_number", "kind"}].

    Jediný zdroj pořadí stran pro čtečku i export, ať se nerozejdou. Strana bez
    obrázku je doslovné "blank". Navržená strana (editor stran) je pro export zatím taky
    "blank", navíc nese "navrh" (id verze) a "ma_nahled" - čtečka ji podle nich kreslí
    z textu. Adresy tu nejsou: export obsah skládá i na pozadí, mimo požadavek.
    """
    sb = db.session.get(Songbook, book_id)
    if sb is None:
        return []
    strany = []
    for strana in sb.strany:
        polozka = {"file": strana.image_path or "blank", "page_number": cislo_strany(sb, strana),
                   "kind": "content"}
        if not strana.image_path and strana.navrzena_id:
            polozka["navrh"] = strana.navrzena_id
            polozka["ma_nahled"] = bool(strana.navrzena and strana.navrzena.nahled_id)
            # Vektorové PDF strany pro export (cesta pod IMAGES_DIR) - export běží i mimo
            # databázi, tak ji dostane rovnou.
            polozka["navrh_pdf"] = strana.navrzena.pdf.cesta if strana.navrzena and strana.navrzena.pdf else None
        strany.append(polozka)
    return strany


class ReceptChyba(ValueError):
    """Nesmyslný recept. Nese hlášku, která smí ven k uživateli."""


def useky_rozsahu(zapis):
    """Z „1, 3, 13-45, 50-“ udělá seřazené a slepené úseky [(od, do)], kde do=None
    znamená „a dál až do konce“.

    Čísla jsou ta, která zpěvník ukazuje ve čtečce a v obsahu, ne pořadí v souboru:
    zpěvník složený z cizích písní má vlastní číslování a uživatel vidí to svoje.
    Úseky se drží místo množiny čísel právě kvůli otevřenému konci - ten se na čísla
    dá rozepsat teprve u konkrétního zpěvníku, kde se ví, kde končí.
    """
    useky, chyby = [], []
    # Všechny chyby naráz, ne jen první - jinak se druhá ukáže až po opravě první.
    for kus in str(zapis).replace(';', ',').replace('–', '-').split(','):
        kus = kus.strip()
        if not kus:
            continue
        casti = [c.strip() for c in kus.split('-')]
        if len(casti) > 2 or not casti[0].isdigit() or (len(casti) == 2 and casti[1] and not casti[1].isdigit()):
            chyby.append(f"„{kus}“ není číslo strany ani rozsah")
            continue
        od = int(casti[0])
        if len(casti) == 1:
            do = od
        elif casti[1] == '':
            do = None            # „50-“ = od padesáté dál
        else:
            do = int(casti[1])
        if od < 1 or od > 99999 or (do is not None and (do < 1 or do > 99999)):
            chyby.append(f"„{kus}“: čísla stran začínají od 1")
            continue
        if do is not None and do < od:
            chyby.append(f"rozsah „{kus}“ je pozpátku")
            continue
        useky.append((od, do))
    if chyby:
        raise ReceptChyba('. '.join(c[0].upper() + c[1:] for c in chyby) + '.')

    useky.sort(key=lambda u: (u[0], u[1] is None, u[1] or 0))
    slepene = []
    for od, do in useky:
        if slepene and (slepene[-1][1] is None or od <= slepene[-1][1] + 1):
            predchozi_od, predchozi_do = slepene[-1]
            slepene[-1] = (predchozi_od,
                           None if (predchozi_do is None or do is None)
                           else max(predchozi_do, do))
        else:
            slepene.append((od, do))
    return slepene


def cisla_rozsahu(zapis, posledni_strana=None):
    """Úseky rozepsané na čísla. Otevřený konec potřebuje vědět, kde zpěvník končí."""
    cisla = set()
    for od, do in useky_rozsahu(zapis):
        konec = do if do is not None else posledni_strana
        if konec is None:
            continue  # bez zpěvníku se „50-“ rozepsat nedá; k ověření zápisu to stačí
        if konec - od > EXPORT_MAX_PAGES:
            raise ReceptChyba("rozsah je příliš dlouhý")
        cisla.update(range(od, konec + 1))
        if len(cisla) > EXPORT_MAX_PAGES:
            raise ReceptChyba("vybráno je příliš mnoho stran")
    return cisla


def zapis_rozsahu(useky):
    """Zpátky do kanonického „1,3,13-45,50-“.

    Kanonický tvar je podmínka, ne kosmetika: z receptu se počítá token a z něj název
    souboru v cache. „50, 12, 24-31“ a „12,24-31,50“ je totéž přání a musí dát tentýž
    soubor, ne dva.
    """
    kusy = []
    for od, do in useky:
        if do is None:
            kusy.append(f"{od}-")
        elif od == do:
            kusy.append(str(od))
        else:
            kusy.append(f"{od}-{do}")
    return ','.join(kusy)


def normalizuj_recept(**volby):
    """Doplní výchozí hodnoty, ověří je a srovná recept do kanonického tvaru.

    Kanonický tvar je důležitý: z receptu se počítá token, ze kterého je název souboru
    v cache. Dva zápisy téhož přání musí dát tentýž token, jinak by se tentýž soubor
    skládal dvakrát a ležel v cache dvakrát.
    """
    recept = dict(RECEPT_VYCHOZI)
    for klic, hodnota in volby.items():
        if hodnota is None:
            continue
        if klic not in RECEPT_VYCHOZI:
            raise ReceptChyba(f"neznámá volba „{klic}“")
        recept[klic] = hodnota

    if recept['format'] not in ('pdf', 'zip'):
        raise ReceptChyba("formát musí být pdf nebo zip")
    if recept['obsah'] not in ('vse', 'jen-obsah', 'jen-obalka'):
        raise ReceptChyba("neznámá volba obsahu")
    recept['prazdne'] = bool(recept['prazdne'])
    recept['cernobile'] = bool(recept['cernobile'])
    recept['brozura'] = bool(recept['brozura'])
    recept['vodoznak'] = bool(recept['vodoznak'])
    recept['strany'] = zapis_rozsahu(useky_rozsahu(recept['strany'])) if recept['strany'] else ''

    if recept['format'] == 'zip':
        # ZIP balí originály, takže kvalita, černobílá ani brožura pro něj neznamenají
        # nic. Srovnat je na jednu hodnotu, ať se cache netříští o volby bez účinku.
        recept['kvalita'] = 'originaly'
        recept['cernobile'] = False
        recept['brozura'] = False
        recept['vodoznak'] = False
    elif recept['kvalita'] not in ('small', 'high'):
        raise ReceptChyba("kvalita musí být small nebo high")

    return recept


def token_receptu(recept):
    """Krátký název receptu do jména souboru v cache.

    U předvoleb je to jejich jméno („small“), aby šly soubory v `data/exports` přečíst
    očima a aby chráněná předgenerovaná varianta zůstala poznatelná. Cokoliv jiného
    dostane „c“ a otisk - recept se z něj zpátky nesloží, a nemusí.
    """
    for jmeno, predvolba in PREDVOLBY.items():
        if recept == normalizuj_recept(**predvolba):
            return jmeno
    kanonicky = json.dumps(recept, sort_keys=True, ensure_ascii=False)
    return 'c' + hashlib.sha256(kanonicky.encode()).hexdigest()[:12]


def recept_z_parametru(args, kind=None):
    """Recept z parametrů adresy.

    Samotné `q=<předvolba>` je celý dosavadní tvar adresy a musí dál fungovat beze
    změny. Jakmile přijde kterákoliv jiná volba, skládá se recept z ní.

    `kind` dává routa se stahováním z přípony v adrese. Kde přípona není (dotaz na to,
    co už leží v cache), se formát bere z parametrů.
    """
    # Neznámý parametr je chyba, ne něco k přehlédnutí. Kdyby se ignoroval, dostal by
    # člověk s překlepem v `?prazdn=0` výchozí nastavení a soubor, o který nežádal,
    # a nic by mu to neřeklo.
    # `tisk` recept nemění, jen to, jestli se hotové PDF stáhne, nebo zobrazí (tisk).
    povolene = {'q', 'tisk'} | set(RECEPT_VYCHOZI)
    if kind is not None:
        povolene.discard('format')   # ten je v příponě, v dotazu by si mohly odporovat
    for klic in args.keys():
        if klic not in povolene:
            raise ReceptChyba(f"neznámá volba „{klic}“")

    if kind is None:
        kind = args.get('format') or 'pdf'
    zaklad = {'format': 'pdf' if kind == 'pdf' else 'zip'}
    if args.get('format') not in (None, 'pdf', 'zip'):
        raise ReceptChyba("formát musí být pdf nebo zip")
    vlastni = {k: args.get(k) for k in ('kvalita', 'obsah', 'strany')
               if args.get(k) is not None}
    for k in ('prazdne', 'cernobile', 'brozura', 'vodoznak'):
        if args.get(k) is not None:
            vlastni[k] = args.get(k) not in ('0', 'false', 'ne', '')

    if not vlastni:
        jmeno = args.get('q') or ('small' if kind == 'pdf' else 'orig')
        if jmeno not in PREDVOLBY:
            raise ReceptChyba("neznámá varianta")
        zaklad.update(PREDVOLBY[jmeno])
        return normalizuj_recept(**zaklad)

    zaklad.update(vlastni)
    return normalizuj_recept(**zaklad)


def build_songbook_export_sequence(songbook, recept=None):
    """Physical pages of a songbook in print order, for PDF and ZIP export.

    Deliberately different from what the reader renders:
      - no double-page pairing and no first_page_side offset. Which page falls on the
        left is a property of the viewer, not of the document.
      - "blank" inside the content is kept and drawn as an empty page, so printed page
        numbers still line up.

    Chybějící část obálky se doplní prázdnou stranou v barvě zpěvníku, stejně jako to
    dělá čtečka. Dřív se přeskakovala, jenže obálka je složený list: vynechat jednu její
    stranu znamená posunout všechny dvoustrany a vytisknout něco, co se nedá složit.
    Prázdná vnitřní strana obálky navíc nemusí být soubor - jednolitá barevná plocha se
    dá nakreslit, a na rozdíl od obrázku se přebarví spolu se zpěvníkem.

    This is the only place the export learns where pages come from. When PDF import
    lands, "use the archived source page instead of the image" belongs here and the
    renderer will not have to change.
    """
    sequence = []
    # Obálka smí být průhledná, aby šla barva zpěvníku měnit bez překreslování obrázku.
    # Musí ji tedy sem dostat i export, jinak PDF složí alfu na bílou a obálka zbělá.
    barva_obalky = getattr(songbook, 'color', None) or '#FFFFFF'

    # Stejné pravidlo jako ve čtečce: buď zpěvník obálku má a pak má všechny čtyři její
    # strany, nebo ji nemá vůbec a nedoplňuje se nic.
    ma_obalku = any([
        songbook.img_path_cover_front_outer, songbook.img_path_cover_front_inner,
        songbook.img_path_cover_back_inner, songbook.img_path_cover_back_outer,
    ])

    def add(rel_path, kind):
        if kind == "cover":
            if not ma_obalku:
                return
            sequence.append({"file": rel_path or "blank", "kind": kind, "bg": barva_obalky})
        elif rel_path:
            sequence.append({"file": rel_path, "kind": kind})

    add(songbook.img_path_cover_front_outer, "cover")
    add(songbook.img_path_cover_front_inner, "cover")

    for i, page in enumerate(build_songbook_content_pages(songbook.id)):
        polozka = {"file": page["file"], "kind": "content", "page_number": page["page_number"]}
        if page.get("navrh"):
            # Číslo strany na navržené straně dokreslí export (v PDF strany není): jeho
            # nastavení ze zdroje verze a levá/pravá podle pozice ve zpěvníku.
            navrh = db.session.get(NavrzenaStrana, page["navrh"])
            try:
                nastaveni = json.loads(navrh.zdroj).get("nastaveni") or {}
            except (ValueError, AttributeError):
                nastaveni = {}
            polozka.update(navrh=page["navrh"], navrh_pdf=page["navrh_pdf"], navrh_lp=strana_lp(songbook, i),
                           navrh_cislo=nastaveni.get("cislo") or {}, navrh_cislo_skryte=bool(nastaveni.get("cisloSkryte")))
        sequence.append(polozka)

    add(songbook.img_path_cover_back_inner, "cover")
    add(songbook.img_path_cover_back_outer, "cover")

    return _uprav_sekvenci(sequence, recept)


def _uprav_sekvenci(sequence, recept):
    """Vyřízne ze sekvence to, co si recept nepřeje.

    Obojí je volba pro čtení na displeji, ne pro tisk: prázdné strany a všechny čtyři
    strany obálky tam jsou schválně, protože obálka je složený list a vynechaná strana
    posune všechny dvoustrany. Proto to není zaškrtávátko u tiskové předvolby.
    """
    if not recept:
        return sequence
    if recept['obsah'] == 'jen-obsah':
        sequence = [p for p in sequence if p['kind'] != 'cover']
    elif recept['obsah'] == 'jen-obalka':
        sequence = [p for p in sequence if p['kind'] == 'cover']
    if not recept['prazdne']:
        # Navržená strana má file "blank" taky, ale prázdná není.
        sequence = [p for p in sequence if p['file'] != 'blank' or p.get('navrh')]
    if recept['strany']:
        # Rozsah vybírá z obsahu, obálku řídí volba `obsah`. Držet to odděleně je
        # předvídatelnější než hádat, jestli „strany 22-23“ znamená i bez obálky.
        # Poslední strana se bere ze sekvence, aby šlo napsat „50-“ a myslet tím konec.
        cisla_stran = [p.get('page_number') for p in sequence
                       if p['kind'] == 'content' and p.get('page_number')]
        cisla = cisla_rozsahu(recept['strany'], max(cisla_stran) if cisla_stran else None)
        sequence = [p for p in sequence
                    if p['kind'] != 'content' or p.get('page_number') in cisla]
    return sequence


def _hex_to_rgb(hex_color, default=(255, 255, 255)):
    """#rgb nebo #rrggbb na trojici. Cokoliv nečitelného vrací default."""
    h = (hex_color or '').strip().lstrip('#')
    if len(h) == 3:
        h = ''.join(c * 2 for c in h)
    if len(h) != 6:
        return default
    try:
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return default


def _flatten_to_rgb(image, background=(255, 255, 255)):
    """Drop the alpha channel onto a solid background.

    Every scanned page is stored as RGBA and PDF has no plain alpha: left as it is, the
    pages come out on a black background. A solid fill rather than a transparency mask,
    because an SMask inflates the file and prints unpredictably.

    Bílá platí pro vnitřní strany. Obálka dostane barvu zpěvníku - ta je u průhledné
    obálky jediné, co ji odlišuje, a čtečka ji pod obálku kreslí taky.
    """
    if image.mode == 'RGB':
        return image
    if image.mode not in ('RGBA', 'LA', 'PA'):
        image = image.convert('RGBA')
    canvas = Image.new('RGB', image.size, background)
    canvas.paste(image, mask=image.split()[-1])
    return canvas


def songbook_export_key(sequence, token):
    """Cache key derived from what the export actually reads.

    Content-addressed on purpose: no invalidation hook anywhere in the editor, nothing
    to forget to call. Any edit changes the order or a file's mtime, which changes the
    key, which means a different file. The old one is simply never asked for again.
    """
    digest = hashlib.sha256()
    digest.update(EXPORT_GENERATOR_VERSION)
    # Token, ne celý recept: u předvoleb je to jejich jméno, takže se klíč nezměnil
    # zavedením receptů a hotová cache zůstala platná.
    digest.update(token.encode())
    if token == 'orig':
        # ZIP podkládá obálky barvou (render_songbook_zip); starší ZIPy v cache ji nemají.
        digest.update(b'|zip-obalky-v2')
    for item in sequence:
        rel = item['file']
        digest.update(rel.encode())
        abs_path = _abs_image_path(rel) if rel != 'blank' else None
        try:
            stat = abs_path.stat() if abs_path else None
        except OSError:
            stat = None
        # Celé sekundy, ne nanosekundy - tatáž lekce jako u náhledů (nahledy.klic).
        # Nanosekundy nepřežijí rsync ani obnovu ze zálohy, takže by tentýž obrázek dal
        # na Macu a na serveru jiný klíč a předpřipravené PDF by se nedalo nahrát.
        # Na rozlišení verzí souboru sekundy stačí, zvlášť když je v podpisu i velikost.
        digest.update(f"|{int(stat.st_mtime) if stat else 0}|{stat.st_size if stat else 0}\n".encode())
        # Barva se propisuje do pixelů průhledné obálky, takže její změna musí dát jiný
        # klíč. Bez tohohle by po přebarvení zpěvníku zůstalo viset staré PDF.
        digest.update(f"|{item.get('bg') or ''}\n".encode())
        # Navržená strana: verze je neměnná, takže stačí její id; číslo strany dokresluje
        # export, takže změna čísla (přečíslování, jiná první strana) dá jiný soubor.
        if item.get('navrh'):
            digest.update(f"|navrh:{item['navrh']}|{item.get('page_number')}|{item.get('navrh_lp')}|v2\n".encode())
    return digest.hexdigest()[:16]


def _pozadi_strany(item, recept=None):
    """Barva, na kterou se skládá průhledná strana.

    U černobílého exportu bílá, ne barva zpěvníku: z červené obálky by jinak byla
    celoplošná tmavá šedá přes celou stránku. U neprůhledných obálek se s tím nedá
    dělat nic, ta barva je natištěná v pixelech.
    """
    if recept and recept.get('cernobile'):
        return (255, 255, 255)
    return _hex_to_rgb(item.get('bg'))


def _open_export_page(item, recept=None):
    """One page as an RGB image. A missing file must not sink the whole export."""
    rel_path = item['file']
    pozadi = _pozadi_strany(item, recept)
    abs_path = None if rel_path == 'blank' else _abs_image_path(rel_path)
    if abs_path is None or not abs_path.exists():
        return Image.new('RGB', PAGE_PX, pozadi)
    with Image.open(abs_path) as raw:
        # Načíst pixely, dokud je soubor otevřený. U stran s alfou je stáhne až
        # skládání na pozadí, ale strana, která je rovnou RGB, se vrací tak jak je -
        # a po zavření souboru by z ní nešlo číst.
        raw.load()
        return _flatten_to_rgb(raw, pozadi)


# Pod tolik pixelů se strana nedoplňuje. Skeny jsou 1748x2480, což je proti A4 o 0,3 %
# vedle, tedy tři pixely na stranu - nepoznatelné v tisku a nestojí za to sahat na
# jedenáct set stran. Čtvercová obálka, která se roztahovala o 41 %, je nad tím řádově.
A4_PADDING_TOLERANCE_PX = 8


def _fit_to_a4(page, pozadi):
    """Doplnit stranu na poměr A4 beze změny poměru jejích vlastních pixelů.

    PDF se ukládá tak, že se DPI odvodí zvlášť pro šířku a zvlášť pro výšku, takže
    strana vyjde přesně na A4 - ale co nemělo poměr A4, se na ni natáhlo. Čtvercová
    obálka 1536x1536 se tím roztáhla o 41 % do výšky. Doplněním okrajů vyjde strana na
    A4 taky, jen bez deformace.

    Doplňuje se barvou strany: u obálky barvou zpěvníku, u vnitřní strany bílou. Pruh
    tak splyne s tím, co kolem něj je, místo aby vypadal jako chyba.
    """
    sirka, vyska = page.size
    cil = A4_INCHES[0] / A4_INCHES[1]
    if sirka / vyska > cil:
        nova = (sirka, round(sirka / cil))     # širší než A4, přidat nahoru a dolů
    else:
        nova = (round(vyska * cil), vyska)     # užší, přidat po stranách
    if (nova[0] - sirka <= A4_PADDING_TOLERANCE_PX
            and nova[1] - vyska <= A4_PADDING_TOLERANCE_PX):
        return page
    platno = Image.new('RGB', nova, pozadi)
    platno.paste(page, ((nova[0] - sirka) // 2, (nova[1] - vyska) // 2))
    page.close()
    return platno


def poradi_brozury(pocet):
    """Pořadí stran na listech sešité brožury, po dvojicích (levá, pravá).

    Sešitá vazba: listy se položí na sebe, přeloží napůl a sešijí středem. Vnější list
    tedy nese poslední a první stranu, další druhou a předposlední a tak dál. Počet se
    doplní na násobek čtyř, protože jeden list dá čtyři strany; čísla nad `pocet`
    znamenají prázdnou stranu.

    Vrací dvojice v pořadí tisku: líc listu, rub listu, líc dalšího listu...
    """
    celkem = (pocet + 3) // 4 * 4
    dvojice = []
    vlevo, vpravo = celkem, 1
    while vpravo < vlevo:
        dvojice.append((vlevo, vpravo))          # líc
        dvojice.append((vpravo + 1, vlevo - 1))  # rub
        vpravo += 2
        vlevo -= 2
    return dvojice


def _render_brozura(sequence, out_path, recept, on_page=None):
    """Zpěvník jako sešitá brožura: dvě strany na list A4 na šířku.

    Nejdřív se složí běžné PDF (stejně jako bez brožury - i s vektorovými navrženými
    stranami, vodoznakem a černobíle), pak ho pypdf vyskládá: každá strana se zmenší do
    poloviny listu v pořadí poradi_brozury. Strany se neodkládají jako JPEG a nic se
    nepřevádí na pixely, takže navržená strana zůstane textem. Paměť: pypdf čte strany
    z disku postupně.
    """
    from pypdf import PdfReader, PdfWriter, PageObject, Transformation
    strany = Path(str(out_path) + '.strany')
    try:
        render_songbook_pdf(sequence, strany, {**recept, 'brozura': False}, on_page)
        ctenar = PdfReader(str(strany))
        pocet = len(ctenar.pages)
        zapis = PdfWriter()
        # A4 na šířku v bodech (stejně jako dřív z A4_INCHES).
        sirka, vyska = A4_INCHES[1] * 72, A4_INCHES[0] * 72
        for leva, prava in poradi_brozury(pocet):
            list_papiru = PageObject.create_blank_page(width=sirka, height=vyska)
            for cislo, posun in ((leva, 0), (prava, sirka / 2)):
                if cislo > pocet:
                    continue        # doplněná strana vazby zůstane bílá
                strana = ctenar.pages[cislo - 1]
                sw, sv = float(strana.mediabox.width), float(strana.mediabox.height)
                k = min((sirka / 2) / sw, vyska / sv)
                list_papiru.merge_transformed_page(strana, Transformation().scale(k).translate(
                    posun + (sirka / 2 - sw * k) / 2, (vyska - sv * k) / 2))
            zapis.add_page(list_papiru)
        if not pocet:
            zapis.add_blank_page(width=sirka, height=vyska)
        with open(out_path, 'wb') as f:
            zapis.write(f)
    finally:
        strany.unlink(missing_ok=True)


_PISMA_VODOZNAKU = ('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
                    '/System/Library/Fonts/Supplemental/Arial.ttf')


def _vodoznak(page):
    """Vypálí do strany VODOZNAK_TEXT vpravo dole: šedý text na poloprůhledném bílém
    podkladu, výška písma 1,3 % strany. Malý, aby nezakryl akordy u okraje."""
    w, h = page.size
    velikost = max(10, round(h * 0.013))
    pismo = None
    for cesta in _PISMA_VODOZNAKU:
        try:
            pismo = ImageFont.truetype(cesta, velikost)
            break
        except OSError:
            continue
    if pismo is None:
        pismo = ImageFont.load_default(size=velikost)
    vrstva = Image.new('RGBA', page.size, (0, 0, 0, 0))
    kresli = ImageDraw.Draw(vrstva)
    l, t, r, b = kresli.textbbox((0, 0), VODOZNAK_TEXT, font=pismo)
    okraj, odsazeni = round(velikost * 0.4), round(h * 0.012)
    x = w - (r - l) - okraj - odsazeni
    y = h - (b - t) - okraj - odsazeni
    kresli.rounded_rectangle((x - okraj, y - okraj, x + (r - l) + okraj, y + (b - t) + okraj),
                             radius=okraj, fill=(255, 255, 255, 170))
    kresli.text((x - l, y - t), VODOZNAK_TEXT, font=pismo, fill=(90, 90, 90, 230))
    vysledek = Image.alpha_composite(page.convert('RGBA'), vrstva).convert(page.mode if page.mode != 'P' else 'RGB')
    page.close()
    return vysledek


def render_songbook_pdf(sequence, out_path, recept, on_page=None):
    """Write the songbook to a PDF, one page at a time.

    Streamed deliberately. Pillow's save_all with append_images holds every page decoded
    at once, and a 123-page book at 1748x2480 RGBA is over 2 GB - instant OOM on a 1 GB
    box. Appending page by page keeps memory flat: measured 170-250 MB peak regardless
    of whether the book has 26 pages or 123.

    The physical size is pinned to A4 by deriving DPI from each page's own pixel size,
    so scans at other resolutions still come out A4 and no bitmap is rescaled unless the
    variant asks for it. Strana, která poměr A4 nemá, se předtím doplní okraji - jinak
    by ji to odvození DPI na A4 natáhlo.
    """
    if recept['brozura']:
        _render_brozura(sequence, out_path, recept, on_page)
        return

    settings = EXPORT_KVALITY[recept['kvalita']]
    quality, max_edge = settings['quality'], settings['max_edge']

    first = True
    navrzene = {}   # pořadí strany v PDF -> vektorové PDF navržené strany
    for poradi, item in enumerate(sequence):
        if item.get('navrh_pdf'):
            navrzene[poradi] = item
        started = time.time()
        page = _open_export_page(item, recept)
        # Doplnit dřív než zmenšit, ať doplněná strana skončí na téže výšce jako
        # ostatní. Obráceně by se přes max_edge přetáhla o výšku doplněných okrajů.
        page = _fit_to_a4(page, _pozadi_strany(item, recept))
        if recept.get('vodoznak'):
            page = _vodoznak(page)
        if max_edge and max(page.size) > max_edge:
            page.thumbnail((max_edge, max_edge), Image.LANCZOS)
        if recept['cernobile']:
            # Až teď, po doplnění okrajů: ty se skládají v RGB na barvu strany.
            page = page.convert('L')
        width, height = page.size
        page.save(
            out_path,
            'PDF',
            dpi=(width / A4_INCHES[0], height / A4_INCHES[1]),
            quality=quality,
            append=not first,
        )
        page.close()
        first = False
        if on_page:
            on_page(time.time() - started)

    if first:
        # Prázdný zpěvník: PDF bez jediné strany uložit nejde, tak aspoň jednu bílou
        Image.new('RGB', PAGE_PX, (255, 255, 255)).save(out_path, 'PDF')
    elif navrzene:
        _vloz_navrzene_strany(out_path, navrzene, recept)


PT_NA_MM = 72 / 25.4
PISMA_STRANY_DIR = Path(__file__).resolve().parent.parent / 'frontend' / 'static' / 'fonts' / 'strana' / 'ttf'


class _PismaPdf:
    """Písma navržené strany (TTF z fonts/strana/ttf) vložená do exportu přes pypdf - pro
    číslo strany a vodoznak, které dokresluje server. Jednoduché písmo TrueType
    s kódováním WinAnsi (stačí na číslice a text vodoznaku); šířky znaků změří Pillow.
    Každé písmo se do PDF vloží jednou."""

    def __init__(self, zapis):
        self.zapis = zapis
        self.cache = {}

    def soubor(self, rodina, tucne):
        jmeno = f"{(rodina or 'Noto Sans').lower().replace(' ', '-')}-{700 if tucne else 400}-normal.ttf"
        cesta = PISMA_STRANY_DIR / jmeno
        return cesta if cesta.is_file() else PISMA_STRANY_DIR / f"noto-sans-{700 if tucne else 400}-normal.ttf"

    def ziskej(self, rodina, tucne=False):
        """(odkaz na písmo, šířky 32-126 v tisícinách em, ascent, descent v em)."""
        from pypdf.generic import (ArrayObject, DecodedStreamObject, DictionaryObject, FloatObject,
                                   NameObject, NumberObject)
        cesta = self.soubor(rodina, tucne)
        if cesta in self.cache:
            return self.cache[cesta]
        data = cesta.read_bytes()
        f = ImageFont.truetype(str(cesta), 1000)
        sirky = [round(f.getlength(chr(c))) for c in range(32, 127)]
        asc, desc = f.getmetrics()
        jmeno = NameObject('/' + cesta.stem.replace('-', ''))
        soubor = DecodedStreamObject()
        soubor.set_data(data)
        soubor[NameObject('/Length1')] = NumberObject(len(data))
        soubor = soubor.flate_encode()
        popis = DictionaryObject({
            NameObject('/Type'): NameObject('/FontDescriptor'), NameObject('/FontName'): jmeno,
            NameObject('/Flags'): NumberObject(32),
            NameObject('/FontBBox'): ArrayObject([NumberObject(v) for v in (-600, -400, 2000, 1200)]),
            NameObject('/ItalicAngle'): NumberObject(0), NameObject('/Ascent'): NumberObject(asc),
            NameObject('/Descent'): NumberObject(-desc), NameObject('/CapHeight'): NumberObject(700),
            NameObject('/StemV'): NumberObject(80), NameObject('/FontFile2'): self.zapis._add_object(soubor),
        })
        pismo = DictionaryObject({
            NameObject('/Type'): NameObject('/Font'), NameObject('/Subtype'): NameObject('/TrueType'),
            NameObject('/BaseFont'): jmeno, NameObject('/FirstChar'): NumberObject(32),
            NameObject('/LastChar'): NumberObject(126),
            NameObject('/Widths'): ArrayObject([NumberObject(w) for w in sirky]),
            NameObject('/Encoding'): NameObject('/WinAnsiEncoding'),
            NameObject('/FontDescriptor'): self.zapis._add_object(popis),
        })
        vysledek = (self.zapis._add_object(pismo), sirky, asc / 1000, desc / 1000)
        self.cache[cesta] = vysledek
        return vysledek


def _barva_pdf(hexa, vychozi=(0, 0, 0)):
    r, g, b = _hex_to_rgb(hexa, tuple(int(x * 255) for x in vychozi))
    return r / 255, g / 255, b / 255


def _text_pdf(text):
    return text.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')


def _prekryti_strany(zapis, pisma, sirka, vyska, kresby):
    """Stránka jen s vrstvou `kresby` (seznam (rodina, tučně, operátory)), která se
    sloučí přes navrženou stranu. Písma se v ní jmenují /F0, /F1… podle pořadí."""
    from pypdf import PageObject
    from pypdf.generic import DecodedStreamObject, DictionaryObject, FloatObject, NameObject
    prekryti = PageObject.create_blank_page(width=sirka, height=vyska)
    fonty = DictionaryObject()
    operatory = []
    for i, (rodina, tucne, ops) in enumerate(kresby):
        odkaz, _, _, _ = pisma.ziskej(rodina, tucne)
        fonty[NameObject(f'/F{i}')] = odkaz
        operatory.append(ops.replace('/FONT', f'/F{i}'))
    prekryti[NameObject('/Resources')] = DictionaryObject({
        NameObject('/Font'): fonty,
        NameObject('/ExtGState'): DictionaryObject({NameObject('/Pruhl'): DictionaryObject({
            NameObject('/Type'): NameObject('/ExtGState'), NameObject('/ca'): FloatObject(170 / 255),
            NameObject('/CA'): FloatObject(170 / 255)})}),
    })
    obsah = DecodedStreamObject()
    obsah.set_data('\n'.join(operatory).encode('latin-1'))
    prekryti[NameObject('/Contents')] = zapis._add_object(obsah)
    return prekryti


def _cislo_navrzene_strany(pisma, item, vs, vv):
    """Operátory čísla strany ve vlastních souřadnicích navržené strany (pt), nebo None.
    Stejně jako editor a čtečka (vykresleni.js, CisloStrany.poloha): poloha středu v mm
    pro pravou stranu, na levé zrcadlově; číslo vycentrované i svisle (line-height 1)."""
    c = item.get('navrh_cislo') or {}
    cislo = item.get('page_number')
    if not c.get('zobrazit') or item.get('navrh_cislo_skryte') or cislo is None:
        return None
    sirka_mm = vs / PT_NA_MM
    x_mm = sirka_mm - float(c.get('x', 0)) if item.get('navrh_lp') == 'L' and c.get('zrcadlit') else float(c.get('x', 0))
    y_mm = float(c.get('y', 0))
    velikost = float(c.get('velikost') or 9)
    text = str(cislo)
    _, sirky, asc, desc = pisma.ziskej(c.get('pismo'), c.get('tucne'))
    sirka = sum(sirky[ord(z) - 32] for z in text if 32 <= ord(z) < 127) * velikost / 1000
    x = x_mm * PT_NA_MM - sirka / 2
    uctari = y_mm * PT_NA_MM + velikost * (asc - desc) / 2
    r, g, b = _barva_pdf(c.get('barva') or '#000000')
    ops = (f'q BT /FONT {velikost:.3f} Tf {r:.3f} {g:.3f} {b:.3f} rg {x:.3f} {vv - uctari:.3f} Td '
           f'({_text_pdf(text)}) Tj ET Q')
    return (c.get('pismo'), bool(c.get('tucne')), ops)


def _vodoznak_pdf(pisma, sirka, vyska):
    """Vodoznak jako u stran z obrázků (_vodoznak): šedý text vpravo dole na poloprůhledném
    bílém podkladu, výška písma 1,3 % strany."""
    velikost = max(7.0, vyska * 0.013)
    _, sirky, asc, desc = pisma.ziskej('Noto Sans', False)
    w = sum(sirky[ord(z) - 32] for z in VODOZNAK_TEXT if 32 <= ord(z) < 127) * velikost / 1000
    h = velikost * (asc + desc)
    okraj, odsazeni = velikost * 0.4, vyska * 0.012
    x = sirka - w - okraj - odsazeni
    y = odsazeni + okraj
    ops = (f'q /Pruhl gs 1 1 1 rg {x - okraj:.3f} {y - okraj:.3f} {w + 2 * okraj:.3f} {h + 2 * okraj:.3f} re f Q '
           f'q BT /FONT {velikost:.3f} Tf 0.353 0.353 0.353 rg {x:.3f} {y + desc * velikost:.3f} Td '
           f'({_text_pdf(VODOZNAK_TEXT)}) Tj ET Q')
    return ('Noto Sans', False, ops)


def _na_sedou(stranka):
    """Černobílý export: barvy textu a tvarů (rg/RG) na šedou a obrázky ve straně na
    odstíny šedi. Strany z obrázků převádí na šedou už Pillow."""
    from pypdf.generic import ContentStream, FloatObject
    obsah = stranka.get_contents()
    if obsah is not None:
        cs = ContentStream(obsah, stranka.pdf)
        for i, (operandy, operator) in enumerate(cs.operations):
            if operator in (b'rg', b'RG') and len(operandy) == 3:
                r, g, b = (float(v) for v in operandy)
                cs.operations[i] = ([FloatObject(round(0.3 * r + 0.59 * g + 0.11 * b, 4))],
                                    b'g' if operator == b'rg' else b'G')
        stranka.replace_contents(cs)
    for obrazek in stranka.images:
        try:
            obrazek.replace(obrazek.image.convert('L'))
        except Exception:  # noqa: BLE001 - obrázek, který nejde převést, zůstane barevný
            app.logger.warning("Obrázek navržené strany se nepřevedl na šedou")


def _vloz_navrzene_strany(out_path, navrzene, recept=None):
    """Na místo navržených stran (zatím bílé) dá jejich vektorové PDF z editoru stran.

    Strana se zvětší na rozměr strany exportu (A5 → A4) a vycentruje; text zůstane
    textem. Číslo strany (podle pozice ve zpěvníku, písmem a polohou z nastavení strany)
    a vodoznak dokreslí server - v PDF strany z prohlížeče nejsou. Černobílý export je
    převede na šedou. Chybějící nebo poškozené PDF strany nechá stranu bílou, export
    kvůli němu nespadne.
    """
    from pypdf import PdfReader, PdfWriter, PageObject, Transformation
    recept = recept or {}
    ctenar = PdfReader(str(out_path))
    zapis = PdfWriter()
    pisma = _PismaPdf(zapis)
    cache = {}
    for poradi, strana in enumerate(ctenar.pages):
        item = navrzene.get(poradi)
        vektor = None
        if item is not None:
            cesta = IMAGES_DIR / item['navrh_pdf']
            try:
                if cesta not in cache:
                    cache[cesta] = PdfReader(str(cesta)).pages[0]
                vektor = cache[cesta]
            except Exception:  # noqa: BLE001 - jedna strana nesmí shodit export
                app.logger.warning("Navržená strana %s se do exportu nedostala", cesta)
        if vektor is None:
            zapis.add_page(strana)
            continue
        sirka, vyska = float(strana.mediabox.width), float(strana.mediabox.height)
        vs, vv = float(vektor.mediabox.width), float(vektor.mediabox.height)
        k = min(sirka / vs, vyska / vv)
        posun = Transformation().scale(k).translate((sirka - vs * k) / 2, (vyska - vv * k) / 2)
        nova = PageObject.create_blank_page(width=sirka, height=vyska)
        nova.merge_transformed_page(vektor, posun)
        cislo = _cislo_navrzene_strany(pisma, item, vs, vv)
        if cislo:
            nova.merge_transformed_page(_prekryti_strany(zapis, pisma, vs, vv, [cislo]), posun)
        if recept.get('vodoznak'):
            nova.merge_page(_prekryti_strany(zapis, pisma, sirka, vyska, [_vodoznak_pdf(pisma, sirka, vyska)]))
        pridana = zapis.add_page(nova)
        if recept.get('cernobile'):
            _na_sedou(pridana)
    docasny = Path(str(out_path) + '.vektor')
    with open(docasny, 'wb') as f:
        zapis.write(f)
    os.replace(docasny, out_path)


def render_songbook_zip(sequence, out_path, on_page=None):
    """Pack the original page files, without touching the pixels.

    This is the lossless route: the PDF re-encodes to JPEG, the ZIP does not.

    Names lead with a zero-padded sequence number so the archive always opens in reading
    order, and then say what the page is. A bare number would sort right but lose which
    file is a cover and which printed page a scan actually is - and the two do not match,
    because a songbook can start numbering at 3.

    Výjimkou jsou obálky. Průhledná obálka dostává barvu až od zpěvníku, takže holý
    originál byl v ZIPu bez barvy; teď se podloží barvou a uloží jako PNG (pořád
    bezztrátově). Chybějící strana obálky je barevná plocha jako v PDF - jinak by
    se posunulo skládání listů.
    """
    with zipfile.ZipFile(out_path, 'w', compression=zipfile.ZIP_STORED) as archive:
        # ZIP_STORED, ne DEFLATE: PNG i JPEG jsou už komprimované, takže by se procesor
        # spálil za setiny procenta.
        for index, item in enumerate(sequence, start=1):
            abs_path = None if item['file'] == 'blank' else _abs_image_path(item['file'])
            if item.get('navrh_pdf'):
                # Navržená strana jde do ZIPu jako své vektorové PDF.
                abs_path = IMAGES_DIR / item['navrh_pdf']
            if item['kind'] == 'content' and item.get('page_number') is not None:
                popis = f"strana-{item['page_number']}"
            else:
                popis = {'cover': 'obalka', 'intro': 'uvod', 'outro': 'zaver'}.get(
                    item['kind'], item['kind'])
            jmeno = f"{index:04d}-{popis}"
            if item['kind'] == 'cover' and 'bg' in item:
                obrazek = _obalka_s_barvou(abs_path, _hex_to_rgb(item['bg']))
                if obrazek is not None:
                    buf = BytesIO()
                    obrazek.save(buf, 'PNG')
                    archive.writestr(jmeno + '.png', buf.getvalue())
                    if on_page:
                        on_page(index)
                    continue
            if abs_path is None or not abs_path.exists():
                continue
            archive.write(abs_path, jmeno + abs_path.suffix.lower())
            if on_page:
                on_page(index)


def _obalka_s_barvou(abs_path, pozadi):
    """Obálka podložená barvou zpěvníku, nebo None, když se dá zabalit originál
    (nemá průhlednost). Chybějící soubor je prázdná strana v barvě."""
    if abs_path is None or not abs_path.exists():
        return Image.new('RGB', PAGE_PX, pozadi)
    with Image.open(abs_path) as raw:
        if raw.mode not in ('RGBA', 'LA', 'PA') and 'transparency' not in raw.info:
            return None
        raw.load()
        return _flatten_to_rgb(raw, pozadi)


def _prune_exports(keep_path, sibling_glob):
    """Keep the exports directory from growing without bound.

    sibling_glob matches only *older builds of the same songbook in the same variant and
    format* - superseded the moment the key changed. It must not be widened to the whole
    songbook: doing that made a request for the full-resolution PDF delete the smaller one
    somebody was still waiting for, and their tab then polled a file that would never come.
    """
    try:
        for path in EXPORTS_DIR.glob(sibling_glob):
            if path.is_file() and path != keep_path:
                path.unlink(missing_ok=True)
    except OSError:
        return

    files = [p for p in EXPORTS_DIR.glob('*') if p.is_file() and p.suffix in ('.pdf', '.zip')]

    # Exporty veřejných zpěvníků se z cache nevyhazují. Stažení veřejného zpěvníku má být
    # vždycky hned a aktuální; nahrazuje je jedině změna v samotném zpěvníku, kdy se změní
    # klíč a starou verzi smaže glob výš. Kdyby je vytlačil někdo, kdo si vyexportoval
    # hodně svých, čekal by další návštěvník 12-25 s na přegenerování.
    try:
        verejne = {re.sub(r'[^A-Za-z0-9_]', '_', sid) for (sid,) in
                   db.session.query(Songbook.id).filter(Songbook.is_public == 1).all()}
    except Exception:  # noqa: BLE001 - úklid nesmí shodit export
        verejne = set()

    def je_chraneny(path: Path) -> bool:
        """Předgenerovaný export veřejného zpěvníku - jediné, co se z cache nevyhazuje.

        Ne všechno veřejné. Slib zní, že stažení veřejného zpěvníku je hned, a ten drží
        jen ta varianta, která se po každé úpravě předgeneruje. Plné rozlišení ani ZIP
        se nepředgenerovávají, takže první stažení na ně čeká tak jako tak - držet je
        pak navždycky nic nešetří, jen hromadí. U ZIPu nejvíc: skládá se pod sekundu,
        ale u třiceti veřejných zpěvníků by zabral 470 MB, které by už nikdy nic
        neuvolnilo. Naměřený strop toho hromadění byl 977 MB.

        Jméno je "<id>-<varianta>-<klíč>", a id samo může obsahovat pomlčky, takže se
        porovnává prefix i s variantou, ne první díl.
        """
        if path.suffix != '.pdf':
            return False
        return any(path.name.startswith(f"{v}-{PREDGENEROVANA_VARIANTA}-") for v in verejne)

    vyhoditelne = [p for p in files if not je_chraneny(p)]
    total = sum(p.stat().st_size for p in vyhoditelne if p.exists())
    # Od nejstaršího, a mtime je čas posledního vydání (viz os.utime v songbook_export),
    # takže „nejstarší" znamená „nejdéle nikoho nezajímal", ne „nejdřív postavený".
    for path in sorted(vyhoditelne, key=lambda p: p.stat().st_mtime if p.exists() else 0):
        if total <= EXPORTS_CACHE_LIMIT_BYTES:
            break
        if path == keep_path:
            continue
        try:
            total -= path.stat().st_size
            path.unlink(missing_ok=True)
        except OSError:
            pass


def _export_paths(book_id, variant, kind, key):
    """Files for one build. Everything hangs off one name, so nothing can drift apart."""
    safe_id = re.sub(r'[^A-Za-z0-9_]', '_', book_id)
    stem = EXPORTS_DIR / f"{safe_id}-{variant}-{key}"
    return {
        'final': Path(f"{stem}.{kind}"),
        'part': Path(f"{stem}.{kind}.part"),
        'lock': Path(f"{stem}.{kind}.lock"),
        'err': Path(f"{stem}.{kind}.err"),
        # Jen starší buildy TÉŽE varianty a formátu. Širší vzor by mazal soubory,
        # na které někdo jiný zrovna čeká.
        'siblings': f"{safe_id}-{variant}-*.{kind}",
    }


def _zapis_postup(lock_path: Path, hotovo: int, celkem: int, zacatek: float) -> None:
    """Kolik stran je hotových, do zámku.

    Do zámku schválně: workerů jsou čtyři a nesdílejí paměť, takže na stav se ptá jiný
    proces, než ten, co soubor staví - proměnná by mu byla k ničemu. Zámek už existuje,
    je per build a mizí s ním, takže se nemá jak rozejít.
    """
    try:
        lock_path.write_text(f"{hotovo}|{celkem}|{zacatek:.0f}")
    except OSError:
        pass  # postup je pohodlí, ne podmínka


def _precti_postup(lock_path: Path):
    try:
        hotovo, celkem, zacatek = lock_path.read_text().split('|')
        return int(hotovo), int(celkem), float(zacatek)
    except (OSError, ValueError):
        return None


def _build_export_file(book_id, recept, paths):
    """Run one export to completion. Runs in a thread, so it must not raise."""
    kind = recept['format']
    try:
        with app.app_context():
            songbook = Songbook.query.get(book_id)
            if songbook is None:
                raise RuntimeError(f"zpěvník {book_id} mezitím zmizel")
            sequence = build_songbook_export_sequence(songbook, recept)
            celkem = len(sequence)
            zacatek = time.time()
            hotovo = [0]

            def krok(*_):
                hotovo[0] += 1
                _zapis_postup(paths['lock'], hotovo[0], celkem, zacatek)

            _zapis_postup(paths['lock'], 0, celkem, zacatek)
            if kind == 'pdf':
                render_songbook_pdf(sequence, paths['part'], recept, on_page=krok)
            else:
                render_songbook_zip(sequence, paths['part'], on_page=krok)
        # Až tady je soubor hotový. Přejmenování je atomické, takže hotový export se
        # nikdy neobjeví rozepsaný - kdo ho najde, najde ho celý.
        os.replace(paths['part'], paths['final'])
        paths['err'].unlink(missing_ok=True)
        _prune_exports(paths['final'], paths['siblings'])
    except Exception as exc:  # noqa: BLE001 - vlákno nesmí spadnout potichu
        paths['part'].unlink(missing_ok=True)
        try:
            paths['err'].write_text(str(exc)[:500], encoding='utf-8')
        except OSError:
            pass
    finally:
        paths['lock'].unlink(missing_ok=True)


def _dnesni_den():
    return datetime.now().strftime('%Y-%m-%d')


def zbyva_skladani(user):
    """Kolik skládání účtu dnes ještě zbývá. None = bez limitu."""
    if not MAX_EXPORT_BUILDS_PER_DAY or not getattr(user, 'is_authenticated', False):
        return None
    # Admin zakládá a přestavuje veřejné zpěvníky, kde je skládání součástí práce.
    if is_admin(user):
        return None
    radek = ExportPokus.query.filter_by(user_id=user.id, den=_dnesni_den()).first()
    return max(0, MAX_EXPORT_BUILDS_PER_DAY - (radek.pocet if radek else 0))


def zapocitej_skladani(user):
    """Přičte jedno skládání. Musí být atomické: workerů je víc a nesdílejí paměť."""
    if not MAX_EXPORT_BUILDS_PER_DAY or not getattr(user, 'is_authenticated', False):
        return
    if is_admin(user):
        return
    den = _dnesni_den()
    try:
        db.session.execute(text(
            "INSERT INTO export_pokusy (user_id, den, pocet) VALUES (:u, :d, 1) "
            "ON CONFLICT(user_id, den) DO UPDATE SET pocet = pocet + 1"),
            {'u': user.id, 'd': den})
        # Starší dny už nikdo nečte. Je to pár řádků, takže úklid při zápisu stačí.
        db.session.execute(text("DELETE FROM export_pokusy WHERE den < :hranice"),
                           {'hranice': (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')})
        db.session.commit()
    except Exception:  # noqa: BLE001 - počítadlo nesmí shodit stahování
        db.session.rollback()


def _start_export_build(book_id, recept, paths):
    """Claim the build and start it. Returns the state to report back."""
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)

    if paths['lock'].exists():
        # Po zabitém workeru by tu zámek zůstal navěky a export by už nikdy nevznikl
        try:
            stale = time.time() - paths['lock'].stat().st_mtime > EXPORT_LOCK_STALE_SECONDS
        except OSError:
            stale = False
        if not stale:
            return 'building'   # staví to někdo jiný, tenhle požadavek nic nespustil
        paths['lock'].unlink(missing_ok=True)

    try:
        # O_EXCL je atomické napříč procesy. Workerů jsou čtyři a nesdílejí paměť,
        # takže zámek nemůže být v proměnné - musí být na disku.
        fd = os.open(str(paths['lock']), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return 'building'   # zámek stihl vzít někdo jiný mezi kontrolou a otevřením
    os.close(fd)

    if len(list(EXPORTS_DIR.glob('*.lock'))) > MAX_CONCURRENT_EXPORTS:
        paths['lock'].unlink(missing_ok=True)
        return 'busy'

    threading.Thread(
        target=_build_export_file, args=(book_id, recept, paths), daemon=False
    ).start()
    return 'started'


def pisne_na_stranach(book_id, cisla):
    """Co je na vybraných stranách: seznam písní a počet stran bez písně.

    Bez tohohle člověk netuší, co si to vlastně navolil. Strana, na které začíná další
    píseň, patří oběma - proto se počítá průnik, ne rozsah od-do. „Nekompletní“ znamená,
    že píseň má i strany, které vybrané nejsou; typicky když někdo vezme 22-23 a píseň
    pokračuje na 24.

    Strany bez písně (prázdné, osmisměrky, předěly) do seznamu písní nepatří -
    „Vyjde na 2 strany. <Prázdná strana>, <Prázdná strana>.“ není seznam písní.
    Počítají se zvlášť.
    """
    sb = db.session.get(Songbook, book_id)
    strany_pisne_ = {}
    bez_pisne = set()
    for strana in (sb.strany if sb else []):
        cislo = cislo_strany(sb, strana)
        if not strana.pisne and cislo in cisla:
            bez_pisne.add(cislo)
        for vazba in strana.pisne:
            strany_pisne_.setdefault(vazba.song_id, (vazba.song, set()))[1].add(cislo)

    vybrane = []
    for song_id, (pisen, strany) in strany_pisne_.items():
        prunik = strany & cisla
        if not prunik:
            continue
        vybrane.append({
            'od': min(prunik),
            'nazev': (pisen.title if pisen else '') or 'Bez názvu',
            'nekompletni': prunik != strany,
        })
    vybrane.sort(key=lambda p: (p['od'], p['nazev']))
    return {
        'pisne': [{'nazev': p['nazev'], 'nekompletni': p['nekompletni']} for p in vybrane],
        'bez_pisne': len(bez_pisne),
    }


def _resolve_export_request(book_id, kind, recept=None):
    """Shared by the download and the status route: authorise, then locate the file.

    `recept` se dá předat natvrdo; jinak se poskládá z adresy. Potřebuje to routa, která
    se ptá na všechny předvolby naráz.
    """
    songbook = Songbook.query.get_or_404(book_id)
    if not can_view_songbook(current_user, songbook):
        return None, ("Access denied", 403)
    # Skládání PDF je nejdražší operace, kterou umí návštěvník spustit, a na stroji s 1 GB
    # paměti trvá desítky sekund. Hostům proto stahování nepatří - ať si založí účet.
    if not smi_tvorit(current_user):
        # Skládání PDF je nejdražší operace, kterou umí návštěvník spustit, a na stroji
        # s 1 GB paměti trvá desítky sekund. Hostům a neověřeným účtům proto nepatří.
        zprava = ('Stahování je jen pro přihlášené uživatele' if is_guest(current_user)
                  else 'Stahování bude dostupné po ověření e-mailové adresy')
        return None, (jsonify({'error': zprava}), 403)

    if recept is None:
        try:
            recept = recept_z_parametru(request.args, kind)
        except ReceptChyba as chyba:
            return None, (jsonify({'error': str(chyba)}), 400)
    if recept['format'] != kind:
        return None, (jsonify({'error': 'formát v adrese nesedí na recept'}), 400)
    if PAYWALL and not ma_premium(current_user):
        if kind != 'pdf':
            return None, (jsonify({'error': 'Obrázky v ZIP jsou pro prémiové účty.'}), 403)
        recept = normalizuj_recept(**PREDVOLBY['small'], vodoznak=True)

    token = token_receptu(recept)
    sequence = build_songbook_export_sequence(songbook, recept)
    if len(sequence) > EXPORT_MAX_PAGES:
        return None, (jsonify({'error': 'zpěvník je příliš velký'}), 413)
    if not sequence:
        # Dá se nastavit tak, že nezbude jediná strana (jen obálka u zpěvníku bez
        # obálky). Prázdné PDF je matoucí odpověď na „stáhni mi tohle".
        return None, (jsonify({'error': 'z tohohle nastavení nevyjde ani jedna strana'}), 400)

    key = songbook_export_key(sequence, token)
    return {
        'songbook': songbook,
        'recept': recept,
        'token': token,
        'kind': kind,
        'paths': _export_paths(book_id, token, kind, key),
    }, None


@app.route('/songbook/<book_id>/export.<kind>')
@login_required
def songbook_export(book_id, kind):
    """Download the songbook, building it in the background on first ask.

    Not synchronous: a gunicorn sync worker only reports liveness between requests, so
    even a streamed response would not survive the 30s timeout on a long book. The
    client gets 202 and polls instead.
    """
    if kind not in ('pdf', 'zip'):
        return jsonify({'error': 'neznámý formát'}), 404

    resolved, error = _resolve_export_request(book_id, kind)
    if error:
        return error

    paths, songbook = resolved['paths'], resolved['songbook']
    if paths['final'].exists():
        # Sáhnout na čas souboru při každém vydání. Úklid řadí podle mtime, a to byl
        # dosud čas postavení, ne posledního použití - soubor stahovaný každý týden pět
        # let vypadal jako nejstarší v adresáři a odešel dřív než něco, co si nikdo
        # nevyžádal podruhé. Takhle je z toho poctivé LRU a nepotřebuje to dělit soubory
        # na skupiny podle toho, z jaké předvolby vznikly.
        try:
            os.utime(paths['final'])
        except OSError:
            pass  # pořadí úklidu je pohodlí, ne podmínka
        # Při tisku se PDF otevírá ve skrytém rámu stránky, takže musí přijít k zobrazení.
        return send_file(
            paths['final'],
            as_attachment=request.args.get('tisk') != '1',
            download_name=f"{slugify(songbook.title) or songbook.id}.{kind}",
            mimetype='application/pdf' if kind == 'pdf' else 'application/zip',
            conditional=True,
        )

    zbyva = zbyva_skladani(current_user)
    if zbyva is not None and zbyva <= 0:
        return jsonify({
            'state': 'limit',
            'error': f"Denní limit skládání souborů je vyčerpaný "
                     f"({MAX_EXPORT_BUILDS_PER_DAY} za den). Varianty, které už jsou "
                     f"připravené, jdou stáhnout dál.",
        }), 429

    state = _start_export_build(book_id, resolved['recept'], paths)
    # Počítá se jen skutečně spuštěné skládání. Kdo se přidal k běžícímu, nebo koho
    # odmítlo „server je zaneprázdněn", nic nespustil a nemá se mu to účtovat.
    if state == 'started':
        zapocitej_skladani(current_user)
    return jsonify({'state': state}), 429 if state == 'busy' else 202


@app.route('/songbook/<book_id>/export-status/<kind>')
@login_required
def songbook_export_status(book_id, kind):
    if kind not in ('pdf', 'zip'):
        return jsonify({'error': 'neznámý formát'}), 404

    resolved, error = _resolve_export_request(book_id, kind)
    if error:
        return error

    paths = resolved['paths']
    if paths['final'].exists():
        return jsonify({'state': 'ready'})
    if paths['err'].exists():
        return jsonify({'state': 'error'})
    if paths['lock'].exists():
        odpoved = {'state': 'building'}
        postup = _precti_postup(paths['lock'])
        if postup:
            hotovo, celkem, zacatek = postup
            odpoved.update(hotovo=hotovo, celkem=celkem)
            uplynulo = time.time() - zacatek
            if hotovo > 0 and celkem > hotovo:
                # Odhad z průměru dosud hotových stran. Zaokrouhluje se nahoru na pět
                # vteřin, ať číslo neposkakuje o jednotky při každém dotazu.
                zbyva = uplynulo / hotovo * (celkem - hotovo)
                odpoved['zbyva_s'] = max(5, int(round(zbyva / 5.0)) * 5)
        return jsonify(odpoved)
    return jsonify({'state': 'idle'})


@app.route('/songbook/<book_id>/export-hotove')
@login_required
def songbook_export_hotove(book_id):
    """Které varianty už leží v cache, aby nabídka mohla říct 'stáhne se hned'.

    Ptá se to jedním dotazem za všechny tři, ne třemi - nabídka je jedna a otevře se
    naráz celá.
    """
    songbook = Songbook.query.get_or_404(book_id)
    if not can_view_songbook(current_user, songbook) or not smi_tvorit(current_user):
        return jsonify({})

    # Sekvence je ta dražší část, tak jednou na každou podobu, ne jednou na předvolbu.
    # Dnes všechny tři předvolby berou celý zpěvník, takže se staví jedna jediná; až
    # budou předvolby s jiným obsahem, přibude jich přesně tolik, kolik jich je potřeba.
    # S volbami v dotazu je otázka jiná: „je hotový tenhle jeden recept?" Okno se tak
    # ptá na vlastní nastavení, které si člověk poskládal, a rovnou se dozví i to,
    # na kolik stran vyjde - to jde říct bez skládání.
    if any(k in request.args for k in (set(RECEPT_VYCHOZI) | {'q'})):
        try:
            recept = recept_z_parametru(request.args)
        except ReceptChyba as chyba:
            # Okno se ptá při psaní, takže rozepsaný rozsah („3-“, „abc“) je běžná
            # odpověď, ne chyba požadavku - 200, ať se v logu neplete s pády.
            return jsonify({'error': str(chyba)})
        sekvence = build_songbook_export_sequence(songbook, recept)
        odpoved = {'hotovo': False, 'stran': len(sekvence)}
        # Souhrn písní vždycky, ne jen u rozsahu: „co v tom vlastně bude“ zajímá
        # člověka pokaždé. Bere se z výsledné sekvence, takže sedí na cokoliv, co ji
        # zúžilo - rozsah, vynechané prázdné strany i vypuštěnou obálku.
        cisla_vybranych = {p['page_number'] for p in sekvence
                           if p['kind'] == 'content' and p.get('page_number')}
        souhrn = pisne_na_stranach(book_id, cisla_vybranych)
        odpoved['pisne'] = souhrn['pisne']
        odpoved['bez_pisne'] = souhrn['bez_pisne']
        odpoved['obalek'] = sum(1 for p in sekvence if p['kind'] == 'cover')
        if recept['strany']:
            # Čísla za koncem zpěvníku se tiše vynechají - říct, kde zpěvník končí.
            vsechna = [p.get('page_number') for p in build_songbook_export_sequence(songbook, None)
                       if p['kind'] == 'content' and p.get('page_number')]
            posledni = max(vsechna) if vsechna else 0
            if any(od > posledni or (do or 0) > posledni for od, do in useky_rozsahu(recept['strany'])):
                odpoved['posledni'] = posledni
        if recept['brozura']:
            # Listy papíru, ne strany: na tisk je to to číslo, které člověk potřebuje.
            # List A4 nese oboustranně čtyři strany brožury (poradi_brozury); počet stran
            # se doplní prázdnými na násobek čtyř. Dřív tu bylo ×2 - strany A4, ne listy.
            odpoved['listu'] = (len(sekvence) + 3) // 4
            odpoved['doplneno'] = (len(sekvence) + 3) // 4 * 4 - len(sekvence)
        if not sekvence or len(sekvence) > EXPORT_MAX_PAGES:
            return jsonify(odpoved)
        cesty = _export_paths(book_id, token_receptu(recept), recept['format'],
                              songbook_export_key(sekvence, token_receptu(recept)))
        odpoved['hotovo'] = cesty['final'].exists()
        return jsonify(odpoved)

    sekvence_podle_tvaru = {}
    hotove = {}
    for jmeno, predvolba in PREDVOLBY.items():
        recept = normalizuj_recept(**predvolba)
        tvar = (recept['obsah'], recept['prazdne'])
        if tvar not in sekvence_podle_tvaru:
            sekvence_podle_tvaru[tvar] = build_songbook_export_sequence(songbook, recept)
        sequence = sekvence_podle_tvaru[tvar]
        paths = _export_paths(book_id, jmeno, recept['format'],
                              songbook_export_key(sequence, jmeno))
        hotove[f"{recept['format']}-{jmeno}"] = paths['final'].exists()
    return jsonify(hotove)


@app.route('/songbook/<book_id>')
@login_required
def songbook_detail(book_id):
    songbook = Songbook.query.get_or_404(book_id)

    # Permission check: can current user view this songbook?
    if not can_view_songbook(current_user, songbook):
        if je_zamceny(current_user, songbook):
            flash(f"Zpěvník „{songbook.title}“ je zamčený: účet je přes limit místa. "
                  "Odemkne se po uvolnění místa.", 'error')
            return redirect(url_for('my_songbooks'))
        return "Access denied", 403

    # Determine first_page_side from songbook attribute or default
    first_page_side = getattr(songbook, 'first_page_side', 'left')

    pages = build_songbook_content_pages(book_id)
    # Navržená strana má ve čtečce vlastní klíč místo "blank": čtečka strany hledá podle
    # `file` (přechod mezi režimy, poloha ve svitku). Klíč nese i pozici - tatáž verze
    # může být ve zpěvníku víckrát.
    pages = [{**p, "file": f"navrh-{p['navrh']}-{i}",
              "nahled": url_for('nahled_navrzene_strany', navrh_id=p['navrh']) if p['ma_nahled'] else None}
             if p.get("navrh") else p for i, p in enumerate(pages)]
    ma_navrhy = any(p.get("navrh") for p in pages)

    def pair_pages(pages, first_side, cover_front_outer, cover_front_inner, cover_back_inner, cover_back_outer):
        """Build double-page spreads according to simplified print-like rules.

        - With any cover provided: auto-complete missing cover parts with 'blank' and render:
          none|CFO, then CFI|offset(or content), then pages, then ensure CBI on right,
          then CBO|none.
        - Without cover: optionally offset start if first page should be right, then content,
          and if total pages end on left, add a trailing blank to show full last spread.
        """
        list_of_pages = []

        has_any_cover = any([cover_front_outer, cover_front_inner, cover_back_inner, cover_back_outer])

        if has_any_cover:
            # Auto-complete missing parts with 'blank'
            cfo = {"file": cover_front_outer or "blank", "page_number": None, "kind": "cover"}
            cfi = {"file": cover_front_inner or "blank", "page_number": None, "kind": "cover"}
            cbi = {"file": cover_back_inner or "blank", "page_number": None, "kind": "cover"}
            cbo = {"file": cover_back_outer or "blank", "page_number": None, "kind": "cover"}

            # Closed front cover
            list_of_pages.append({"file": "none", "page_number": None, "kind": "cover"})
            list_of_pages.append(cfo)

            # Open inner front
            list_of_pages.append(cfi)
            if first_side == "left":
                # Offset so first intro/content starts on left on the next spread
                # This is not part of cover; keep it white
                list_of_pages.append({"file": "blank", "page_number": None, "kind": "content"})

            # Main content
            list_of_pages.extend([{**p, "kind": p.get("kind", "content")} for p in pages])

            # Ensure back inner cover (CBI) lands on right page
            if len(list_of_pages) % 2 == 0:
                # Next slot would be left -> insert a white blank to shift (not a cover)
                list_of_pages.append({"file": "blank", "page_number": None, "kind": "content"})
            list_of_pages.append(cbi)

            # Closed back cover
            list_of_pages.append(cbo)
            list_of_pages.append({"file": "none", "page_number": None, "kind": "cover"})

        else:
            # Bez obálky se nedoplňuje bílá strana, ale „žádná“ (none) - stejně jako
            # u zavřené knihy s obálkou. Bílá strana vlevo od první stránky vypadala jako
            # vnitřní obálka, a to jen jedna, bez vnější (Aleš 14. 10.).
            if first_side == "right":
                list_of_pages.append({"file": "none", "page_number": None, "kind": "content"})

            list_of_pages.extend([{**p, "kind": p.get("kind", "content")} for p in pages])

            # Končí-li kniha na levé straně, vpravo od ní nic není.
            if len(list_of_pages) % 2 != 0:
                list_of_pages.append({"file": "none", "page_number": None, "kind": "content"})

        return list(zip(list_of_pages[::2], list_of_pages[1::2]))

    # Sestav page_files přes pomocnou funkci
    page_files = pair_pages(
        pages,
        first_page_side,
        getattr(songbook, 'img_path_cover_front_outer', None),
        getattr(songbook, 'img_path_cover_front_inner', None),
        getattr(songbook, 'img_path_cover_back_inner', None),
        getattr(songbook, 'img_path_cover_back_outer', None)
    )


    # Default color fallback
    book_color = getattr(songbook, 'color', '#FFFFFF') or '#FFFFFF'

    # Derive songbook type and edit capabilities for the viewer
    is_public = bool(getattr(songbook, 'is_public', 0))
    is_owner = current_user.is_authenticated and songbook.owner_id == current_user.id
    book_type = 'public' if is_public else ('private' if is_owner else 'shared')
    can_manage = can_edit_songbook(current_user, songbook)

    html = render_template(
        'songbook_view.html',
        book_id=book_id,
        songbook_title=songbook.title or '',
        page_files=page_files,
        first_page_side=first_page_side,
        book_color=book_color,
        songbook_type=book_type,
        songbook_is_private=(not is_public),
        can_manage_songbook=can_manage,
        smi_stahovat=smi_tvorit(current_user),
        ma_navrhy=ma_navrhy
    )
    # Některá strana neměla náhled a šel místo ní originál - dopočítat na pozadí.
    if g.get('chybi_nahled'):
        dopocitej_nahledy(book_id)
    return html

@app.context_processor
def inject_user_status():
    return dict(
        guest=is_guest(current_user),
        logged_in=current_user.is_authenticated,
        # Motiv uložený u účtu. Šablona ho vloží do stránky, takže se použije hned při
        # vykreslení - kdyby se dotahoval až skriptem, blikla by na okamžik cizí barva.
        tema_uctu=(getattr(current_user, 'theme', None)
                   if current_user.is_authenticated else None),
    )

# ---------- CLI PŘÍKAZY ----------

@app.cli.command("migrace-overeni")
@click.option("--overit-stavajici/--neoverovat", default=True,
              help="označit stávající účty za ověřené (výchozí)")
@with_appcontext
def migrace_overeni(overit_stavajici):
    """Přidá sloupec email_verified a označí stávající účty za ověřené.

    Lidé, kteří už účet mají, za nic nemůžou - nutit je zpětně k ověření by znamenalo
    otravovat je kvůli něčemu, co v době jejich registrace neexistovalo.
    """
    from sqlalchemy import text
    sloupce = [r[1] for r in db.session.execute(text("PRAGMA table_info(users)"))]
    if 'email_verified' not in sloupce:
        db.session.execute(text(
            "ALTER TABLE users ADD COLUMN email_verified BOOLEAN NOT NULL DEFAULT 0"))
        db.session.commit()
        click.echo("sloupec email_verified přidán")
    else:
        click.echo("sloupec email_verified už existoval")

    if overit_stavajici:
        pocet = db.session.query(User).filter(
            (User.email_verified == False) | (User.email_verified.is_(None))  # noqa: E712
        ).update({User.email_verified: True}, synchronize_session=False)
        db.session.commit()
        click.echo(f"označeno jako ověřených: {pocet} účtů")

    if 'theme' not in [r[1] for r in db.session.execute(text("PRAGMA table_info(users)"))]:
        db.session.execute(text("ALTER TABLE users ADD COLUMN theme VARCHAR"))
        db.session.commit()
        click.echo("sloupec theme přidán")

    for u in User.query.order_by(User.id).all():
        click.echo(f"  {u.id:3} {u.email:34} role={u.role:6} ověřen={bool(u.email_verified)}")


@app.cli.command("nahledy-warm")
@click.option("--jen", type=click.Choice(['obalky', 'strany']), default=None,
              help="udělat jen jednu skupinu (výchozí obě)")
@click.option("--zpevnik", "zpevnik_id", default=None,
              help="jen tenhle zpěvník (tak ho spouští dopocitej_nahledy po změně)")
@with_appcontext
def nahledy_warm(jen, zpevnik_id):
    """Předpřipraví náhledy obálek a stran, ať na ně první návštěvník nečeká."""
    n = _nahledy()
    zpevniky = (Songbook.query.filter_by(id=zpevnik_id).all() if zpevnik_id
                else Songbook.query.all())

    if jen != 'strany':
        hotovo = preskoceno = chyb = 0
        for sb in zpevniky:
            rel = sb.img_path_cover_preview
            zdroj = _abs_image_path(rel) if rel else None
            k = n.klic(zdroj, n.OBALKA) if zdroj else None
            if not k:
                preskoceno += 1
                continue
            cil = n.soubor_nahledu(NAHLEDY_DIR, sb.id, k)
            if cil.exists() or n.vyrob(zdroj, cil, n.OBALKA):
                hotovo += 1
            else:
                chyb += 1
            n.uklid_starych(NAHLEDY_DIR, sb.id, k)
        velikost = sum(f.stat().st_size for f in NAHLEDY_DIR.glob('*.webp')) if NAHLEDY_DIR.exists() else 0
        click.echo(f"obálky: {hotovo} hotovo, {preskoceno} bez obálky, {chyb} chyb, "
                   f"celkem {velikost / 1e6:.2f} MB")

    if jen != 'obalky':
        # Tatáž písnička může být ve dvou zpěvnících, takže se cesty opakují; množina
        # zařídí, že se obrázek zmenšuje jednou.
        strany = (Strana.query.filter_by(songbook_id=zpevnik_id) if zpevnik_id
                  else Strana.query)
        cesty = {r.image_path for r in strany.all() if r.image_path}
        # Obálky patří do obou skupin. Nahoře dostaly malý náhled do přehledů, ale čtečka
        # je ukazuje jako běžné strany, takže potřebují i variantu v šířce strany. Bez
        # tohohle se čtyři obálky každého zpěvníku dogenerovávaly až za provozu.
        for sb in zpevniky:
            cesty |= {c for c in (sb.img_path_cover_front_outer, sb.img_path_cover_front_inner,
                                  sb.img_path_cover_back_inner, sb.img_path_cover_back_outer) if c}
        hotovo = preskoceno = chyb = 0
        for i, rel in enumerate(sorted(cesty), 1):
            zdroj = _abs_image_path(rel)
            k = n.klic(zdroj, n.STRANA) if zdroj else None
            if not k:
                preskoceno += 1
                continue
            cil = n.soubor_strany(NAHLEDY_DIR, n.otisk_cesty(rel), k)
            if cil.exists() or n.vyrob(zdroj, cil, n.STRANA):
                hotovo += 1
            else:
                chyb += 1
            n.uklid_starych_stran(NAHLEDY_DIR, n.otisk_cesty(rel), k)
            if i % 100 == 0:
                click.echo(f"  ... {i}/{len(cesty)}")
        strany_dir = NAHLEDY_DIR / 'strany'
        velikost = sum(f.stat().st_size for f in strany_dir.glob('*.webp')) if strany_dir.exists() else 0
        click.echo(f"strany: {hotovo} hotovo, {preskoceno} bez souboru, {chyb} chyb, "
                   f"celkem {velikost / 1e6:.2f} MB")


ZAMEK_ODLEZET = timedelta(hours=1)    # zamyká a odemyká se při práci; e-mail až po ustálení
ZAMEK_EMAIL_NEJDRIV = timedelta(days=7)


def upozorni_na_zamky(ted=None, posli=None) -> list:
    """Projde účty a tomu, komu se zamkly zpěvníky, pošle jeden e-mail. Commituje.

    Pravidla (Aleš 2. 11. 2026), aby to nešlo použít ke spamu:
    - e-mail až po hodině souvislého zámku - při práci na společném zpěvníku se může
      zamykat a odemykat pořád dokola;
    - jeden e-mail na každé zamčení (`zamceno_od` se při odemčení maže) a nejvýš jeden
      za 7 dní;
    - jen na ověřenou adresu a jen majiteli účtu;
    - bez názvů zpěvníků: název si volí kdokoli, kdo zpěvník založí, a nesmí se jím
      dát rozesílat cizí text.
    Vrací e-maily, kterým se poslalo. S `posli` None jen vypíše, komu by se poslalo,
    a nic neuloží.
    """
    ted = ted or datetime.now()
    komu = []
    for u in User.query.filter(User.role.notin_(['admin', 'guest'])):
        zamcene = zamcene_zpevniky(u)
        if not zamcene:
            u.zamceno_od = None
            continue
        if u.zamceno_od is None:
            u.zamceno_od = ted
            continue
        if (ted - u.zamceno_od < ZAMEK_ODLEZET or not u.email_verified or u.zablokovan
                or (u.zamky_email and (u.zamky_email >= u.zamceno_od
                                       or ted - u.zamky_email < ZAMEK_EMAIL_NEJDRIV))):
            continue
        pocet = len(zamcene)
        zamkl, slovo = (('zamkl', 'zpěvník') if pocet == 1 else
                        ('zamkly', 'zpěvníky') if pocet < 5 else ('zamklo', 'zpěvníků'))
        if posli is not None:
            posli(
                u.email,
                "Zamčené zpěvníky - Digi zpěvník",
                "Dobrý den,\n\n"
                f"účet {u.email} na webu Digi zpěvník je přes limit místa, a proto se {zamkl} "
                f"{pocet} {slovo}. Zamčený zpěvník nejde otevřít ani stáhnout, nic se z něj "
                "ale nemaže.\n\n"
                "Zamčené zpěvníky jsou v Mých zpěvnících:\n"
                "https://digizpevnik.cz/my-songbooks\n\n"
                "Odemknou se samy, jakmile se účet do limitu zase vejde - po smazání nebo "
                "opuštění některého zpěvníku, nebo po ubrání stran z vlastního zpěvníku "
                "v editoru. Limit se mohl překročit i bez zásahu majitele, například když "
                "někdo přidal strany do společného zpěvníku.\n\n"
                "Tato zpráva byla vygenerována automaticky, odpovědi na ni se nečtou.\n",
                "<p>Dobrý den,</p>"
                f"<p>účet {escape(u.email)} na webu <strong>Digi zpěvník</strong> je přes limit "
                f"místa, a proto se {zamkl} {pocet} {slovo}. Zamčený zpěvník nejde otevřít ani "
                "stáhnout, nic se z něj ale nemaže.</p>"
                '<p><a href="https://digizpevnik.cz/my-songbooks">Zamčené zpěvníky jsou '
                "v Mých zpěvnících</a></p>"
                "<p>Odemknou se samy, jakmile se účet do limitu zase vejde - po smazání nebo "
                "opuštění některého zpěvníku, nebo po ubrání stran z vlastního zpěvníku "
                "v editoru. Limit se mohl překročit i bez zásahu majitele, například když "
                "někdo přidal strany do společného zpěvníku.</p>"
                "<p>Tato zpráva byla vygenerována automaticky, odpovědi na ni se nečtou.</p>")
            u.zamky_email = ted
        komu.append(u.email)
    if posli is not None:
        db.session.commit()     # jen výpis (posli=None) nesmí nic uložit
    else:
        db.session.rollback()
    return komu


@app.cli.command("zamky-upozorni")
@click.option("--jen-vypsat", is_flag=True, help="nic neposílat ani neukládat, jen ukázat komu")
def zamky_upozorni_command(jen_vypsat):
    """Upozornění na zamčené zpěvníky e-mailem. Spouští cron každou hodinu
    (scripts/zamky-upozorni.sh)."""
    if jen_vypsat:
        komu = upozorni_na_zamky()
    else:
        try:
            from .mail import posli_email
        except ImportError:
            from mail import posli_email
        komu = upozorni_na_zamky(posli=posli_email)
    print(f"{'Poslalo by se' if jen_vypsat else 'Posláno'}: {len(komu)}", *komu, sep="\n  ")


NEAKTIVNI_PO = timedelta(days=365)       # bez aktivity tak dlouho -> upozornění
NEAKTIVNI_LHUTA = timedelta(days=30)     # od upozornění do smazání


def neaktivni_ucty(ted=None, posli=None) -> dict:
    """Upozorní a po lhůtě smaže účty, které rok nikdo nepoužil (Aleš 2. 11. 2026).

    - Ověřený účet: po roce bez aktivity e-mail, že se za 30 dní smaže; stačí se
      přihlásit (nebo jen otevřít web přihlášený). Bez reakce se pak smaže stejně,
      jako by si ho zrušil sám (zrus_ucet) - členové společných zpěvníků dostanou kopii.
    - Neověřený účet se smaže po roce a 30 dnech bez upozornění: adresa není prokázaná,
      není koho upozornit.
    - Nikdy: správce, host, zablokovaný účet (o tom rozhoduje admin) a účet s výjimkou
      `nemazat` (testovací účty, nastavuje se ve správě).
    - Účet bez záznamu o aktivitě (z doby před sledováním) se počítá od prvního běhu.
    S `posli` None jen vypíše, co by udělal, a nic neuloží ani nesmaže.
    """
    ted = ted or datetime.now()
    vysledek = {'upozornit': [], 'smazat': []}
    kandidati = User.query.filter(User.role.notin_(['admin', 'guest']),
                                  User.nemazat.is_(False), User.zablokovan.is_(False)).all()
    ke_smazani = []
    for u in kandidati:
        if u.posledni_prihlaseni is None:
            u.posledni_prihlaseni = ted
            continue
        if u.neaktivita_email and u.posledni_prihlaseni > u.neaktivita_email:
            u.neaktivita_email = None       # po upozornění se ozval
        neaktivni = ted - u.posledni_prihlaseni
        if neaktivni < NEAKTIVNI_PO:
            continue
        if not u.email_verified:
            if neaktivni >= NEAKTIVNI_PO + NEAKTIVNI_LHUTA:
                ke_smazani.append(u)
        elif u.neaktivita_email is None:
            vysledek['upozornit'].append(u.email)
            if posli is not None:
                do = (ted + NEAKTIVNI_LHUTA).strftime('%-d. %-m. %Y')
                posli(
                    u.email,
                    "Účet bude smazán - Digi zpěvník",
                    "Dobrý den,\n\n"
                    f"účet {u.email} na webu Digi zpěvník nikdo nepoužil déle než rok. "
                    f"Zachovat ho jde přihlášením do {do}:\n"
                    "https://digizpevnik.cz/login\n\n"
                    "Jinak bude účet smazán i s vlastními zpěvníky. Kdo s tímto účtem upravoval "
                    "společný zpěvník, dostane jeho kopii.\n\n"
                    "Tato zpráva byla vygenerována automaticky, odpovědi na ni se nečtou.\n",
                    "<p>Dobrý den,</p>"
                    f"<p>účet {escape(u.email)} na webu <strong>Digi zpěvník</strong> nikdo "
                    f"nepoužil déle než rok. Zachovat ho jde přihlášením do {do}: "
                    '<a href="https://digizpevnik.cz/login">digizpevnik.cz</a></p>'
                    "<p>Jinak bude účet smazán i s vlastními zpěvníky. Kdo s tímto účtem upravoval "
                    "společný zpěvník, dostane jeho kopii.</p>"
                    "<p>Tato zpráva byla vygenerována automaticky, odpovědi na ni se nečtou.</p>")
                u.neaktivita_email = ted
        elif ted - u.neaktivita_email >= NEAKTIVNI_LHUTA:
            ke_smazani.append(u)
    vysledek['smazat'] = [u.email for u in ke_smazani]
    if posli is None:
        db.session.rollback()
        return vysledek
    db.session.commit()
    for u in ke_smazani:
        db.session.add(ZasahAdmina(
            cas=ted, admin_id=None, admin='automaticky', akce='smazal neaktivní účet',
            komu_id=u.id, komu=u.email,
            podrobnosti=(f"naposledy aktivní {u.posledni_prihlaseni.strftime('%-d. %-m. %Y')}, "
                         + ("ověřený, upozorněn " + u.neaktivita_email.strftime('%-d. %-m. %Y')
                            if u.neaktivita_email else "neověřený, bez upozornění")
                         + f"; zpěvníků: {Songbook.query.filter_by(owner_id=u.id).count()}")))
        zrus_ucet(u, f"Účet vlastníka ({u.email}) byl pro neaktivitu zrušen i se společným "
                     "zpěvníkem „{nazev}“.")
    return vysledek


@app.cli.command("neaktivni-ucty")
@click.option("--jen-vypsat", is_flag=True, help="nic neposílat ani nemazat, jen ukázat")
def neaktivni_ucty_command(jen_vypsat):
    """Upozornění a mazání neaktivních účtů. Spouští cron (scripts/zamky-upozorni.sh)."""
    if jen_vypsat:
        v = neaktivni_ucty()
    else:
        try:
            from .mail import posli_email
        except ImportError:
            from mail import posli_email
        v = neaktivni_ucty(posli=posli_email)
    print(f"Upozornit: {len(v['upozornit'])}", *v['upozornit'], sep="\n  ")
    print(f"Smazat: {len(v['smazat'])}", *v['smazat'], sep="\n  ")


@app.cli.command("mesicni-hlaseni")
@click.option("--komu", default=None, help="kam poslat (výchozí MAIL_REPLY_TO nebo MAIL_FROM)")
@click.option("--jen-vypsat", is_flag=True, help="nic neposílat, jen ukázat obsah")
@with_appcontext
def mesicni_hlaseni(komu, jen_vypsat):
    """Krátký přehled o stavu, posílaný jednou měsíčně.

    Má dva úkoly zároveň. Za prvé udrží živý SMTP klíč - Brevo ho ruší po 90 dnech
    nečinnosti a naše jediné zprávy jsou registrace a obnova hesla, takže čtvrt roku ticha
    je běžný stav. Za druhé je to kontrolka: když zpráva nepřijde, něco je rozbité.

    Proto se posílá bez ohledu na to, jestli se něco změnilo. Zpráva "vše v pořádku" nese
    informaci právě tím, že dorazila.
    """
    import shutil
    from datetime import datetime

    uzivatelu = User.query.count()
    neovereni = User.query.filter_by(email_verified=False).count()
    verejnych = Songbook.query.filter_by(is_public=1).count()
    soukromych = Songbook.query.filter(Songbook.is_public != 1).count()
    pisnicek = Song.query.count()

    koren = Path(app.root_path).parent
    velikost = sum(f.stat().st_size for f in (koren / 'data').rglob('*') if f.is_file())
    volno = shutil.disk_usage(str(koren)).free

    # Značku píše zálohovací skript na Macu po úspěšném běhu. Když zestárne, znamená to,
    # že zálohy tiše přestaly chodit - a to je jediná kopie dat mimo tenhle server.
    znacka = Path.home() / '.posledni-zaloha'
    if znacka.exists():
        stari_dnu = (datetime.now() - datetime.fromtimestamp(znacka.stat().st_mtime)).days
        zaloha = f"před {stari_dnu} dny" if stari_dnu else "dnes"
    else:
        stari_dnu, zaloha = None, "neznámo (značka chybí)"

    varovani = []
    if stari_dnu is None or stari_dnu > 3:
        varovani.append(f"Poslední záloha: {zaloha}. Zálohy zřejmě nechodí.")
    if volno < 5 * 1024**3:
        varovani.append(f"Na disku zbývá jen {volno / 1024**3:.1f} GB.")

    radky = [
        "Měsíční přehled Digi zpěvníku.",
        "",
        f"Uživatelé:       {uzivatelu} (z toho {neovereni} neověřených)",
        f"Zpěvníky:        {verejnych} veřejných, {soukromych} soukromých",
        f"Písničky:        {pisnicek}",
        f"Data na disku:   {velikost / 1e6:.0f} MB",
        f"Volné místo:     {volno / 1024**3:.1f} GB",
        f"Poslední záloha: {zaloha}",
        "",
    ]
    if varovani:
        radky += ["POZOR:"] + [f"  - {v}" for v in varovani] + [""]
    else:
        radky += ["Nic k řešení.", ""]
    radky += [
        "Tahle zpráva chodí jednou měsíčně schválně i když je všechno v pořádku:",
        "udržuje živý přístup k odesílání pošty, který by jinak po 90 dnech nečinnosti",
        "vypršel a shodil registrace. Když nedorazí, něco se pokazilo.",
        "",
        "https://digizpevnik.cz",
    ]
    text = "\n".join(radky)

    if jen_vypsat:
        click.echo(text)
        return

    # Vlastní proměnná, ne MAIL_REPLY_TO: ta je schválně prázdná, protože Reply-To na
    # freemail stojí 2,5 bodu u antispamových filtrů. A MAIL_FROM je noreply adresa, kam
    # se nic nedoručí - hlášení by tiše mizelo.
    cil = komu or os.getenv("HLASENI_KOMU")
    if not cil:
        raise click.ClickException(
            "Chybí HLASENI_KOMU v prostředí - není kam přehled poslat.")
    predmet = "Digi zpěvník - měsíční přehled"
    if varovani:
        predmet += " (něco vyžaduje pozornost)"
    try:
        from .mail import posli_email
    except ImportError:
        from mail import posli_email
    posli_email(cil, predmet, text,
                "<pre style=\"font-family:monospace;font-size:14px\">"
                + text.replace('&', '&amp;').replace('<', '&lt;') + "</pre>")
    click.echo(f"odesláno na {cil}")


@app.cli.command("posli-test")
@click.argument("adresa")
def posli_test(adresa):
    """Pošle testovací zprávu. Slouží k ověření doručitelnosti přes mail-tester.com."""
    try:
        from .mail import posli_email
    except ImportError:
        from mail import posli_email
    posli_email(
        adresa,
        "Testovací zpráva z Digi zpěvníku",
        "Dobrý den,\n\n"
        "tohle je testovací zpráva z aplikace Digi zpěvník, která spravuje naskenované "
        "zpěvníky letního tábora. Posíláme ji proto, abychom si ověřili, že odesílání "
        "e-mailů funguje správně a že zprávy procházejí kontrolou pravosti odesílatele.\n\n"
        "Aplikace posílá jen dva druhy zpráv: potvrzení e-mailové adresy při registraci "
        "a odkaz na obnovu zapomenutého hesla. Žádné novinky ani nabídky rozesílat "
        "nebudeme.\n\n"
        "Zprávu, která přišla omylem, stačí smazat. Nikdo na jejím základě "
        "nikam nepřihlásil ani neregistroval.\n\n"
        "Zpěvníky jsou na https://digizpevnik.cz\n\n"
        "Tato zpráva byla vygenerována automaticky.\n",
        "<p>Dobrý den,</p>"
        "<p>tohle je testovací zpráva z aplikace <strong>Digi zpěvník</strong>, která "
        "spravuje naskenované zpěvníky letního tábora. Posíláme ji proto, abychom si "
        "ověřili, že odesílání e-mailů funguje správně a že zprávy procházejí kontrolou "
        "pravosti odesílatele.</p>"
        "<p>Aplikace posílá jen dva druhy zpráv: potvrzení e-mailové adresy při registraci "
        "a odkaz na obnovu zapomenutého hesla. Žádné novinky ani nabídky rozesílat "
        "nebudeme.</p>"
        "<p>Zprávu, která přišla omylem, stačí smazat. Nikdo na jejím základě "
        "nikam nepřihlásil ani neregistroval.</p>"
        "<p>Zpěvníky jsou na <a href=\"https://digizpevnik.cz\">digizpevnik.cz</a></p>"
        "<p>Tato zpráva byla vygenerována automaticky.</p>",
    )
    click.echo(f"Odesláno na {adresa}")


@app.cli.command("export-bench")
@click.argument("book_id")
@click.option("--variant", default="small", type=click.Choice(PREDVOLBY_PDF))
@click.option("--keep", is_flag=True, help="nechat vygenerovaný soubor na disku")
@with_appcontext
def export_bench(book_id, variant, keep):
    """Změří generování PDF: čas na stranu, celkový čas, velikost a špičku paměti.

    Existuje proto, aby se o kvalitě a případném zmenšování rozhodovalo z čísel a hlavně
    aby se to samé dalo spustit na serveru, kde to poběží - tam rozhoduje špička paměti,
    ne rychlost Macu.
    """
    import resource

    songbook = Songbook.query.get(book_id)
    if not songbook:
        raise SystemExit(f"❌ zpěvník {book_id} neexistuje")

    recept = normalizuj_recept(**PREDVOLBY[variant])
    sequence = build_songbook_export_sequence(songbook, recept)
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = EXPORTS_DIR / f"bench-{book_id}-{variant}.pdf"
    out_path.unlink(missing_ok=True)

    # Měří se ta samá funkce, která poběží v provozu - vlastní kopie smyčky by se s ní
    # dřív nebo později rozešla a měřilo by se něco jiného, než co dělá server.
    casy = []
    zacatek = time.time()
    render_songbook_pdf(sequence, out_path, recept, on_page=casy.append)
    celkem = time.time() - zacatek
    casy_ms = sorted(round(c * 1000) for c in casy)
    velikost = out_path.stat().st_size
    # ru_maxrss je na Linuxu v kB, na macOS v bajtech
    maxrss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    maxrss_mb = maxrss / 1024 / 1024 if sys.platform == 'darwin' else maxrss / 1024

    nastaveni = EXPORT_KVALITY[recept['kvalita']]
    print(f"zpěvník {book_id}: {len(sequence)} stran, varianta {variant} "
          f"(q{nastaveni['quality']}, delší hrana "
          f"{nastaveni['max_edge'] or 'beze změny'})")
    print(f"  celkem      {celkem:.1f} s")
    if casy_ms:
        print(f"  na stranu   min {casy_ms[0]} ms, medián {casy_ms[len(casy_ms) // 2]} ms, "
              f"max {casy_ms[-1]} ms")
        # Linearita: kdyby append přepisoval celý soubor, posledních pět stran bude
        # výrazně pomalejších než prvních pět
        prvnich5 = sum(casy[:5]) / max(1, len(casy[:5]))
        poslednich5 = sum(casy[-5:]) / max(1, len(casy[-5:]))
        print(f"  linearita   prvních 5 {prvnich5 * 1000:.0f} ms, "
              f"posledních 5 {poslednich5 * 1000:.0f} ms "
              f"({'lineární' if poslednich5 < prvnich5 * 3 else '⚠️ ROSTE, nejspíš O(n²)'})")
    print(f"  PDF         {velikost / 1024 / 1024:.1f} MB")
    print(f"  špička RAM  {maxrss_mb:.0f} MB")

    if not keep:
        out_path.unlink(missing_ok=True)


@app.cli.command("export-warm")
@click.option("--variant", default="small", type=click.Choice(PREDVOLBY_PDF))
@click.option("--public-only/--all", default=True,
              help="jen naše veřejné zpěvníky, nebo i uživatelské")
@click.option("--songbook", "songbook_ids", multiple=True,
              help="jen tyhle zpěvníky podle id, dá se opakovat")
@with_appcontext
def export_warm(variant, public_only, songbook_ids):
    """Předpřipraví PDF, aby první stažení nečekalo na skládání.

    Cache je klíčovaná obsahem, takže tenhle příkaz nedělá nic zvláštního - postaví
    přesně ty soubory, které by jinak vznikly při prvním stažení. Když se zpěvník změní,
    klíč se změní taky a soubor se prostě přestane používat; stačí příkaz spustit znovu.

    Hodí se po nasazení a po hromadné úpravě veřejných zpěvníků. ZIP se schválně
    nepředpřipravuje: jeho složení je jen zabalení hotových souborů (naměřeno pod
    sekundu), zatímco uložený by zabral tolik místa jako všechny obrázky dohromady.
    """
    query = Songbook.query
    if songbook_ids:
        # Vyjmenované zpěvníky se berou tak, jak jsou: kdo si řekne o konkrétní id,
        # nechce ho ztratit na tom, že není veřejné.
        query = query.filter(Songbook.id.in_(songbook_ids))
    elif public_only:
        query = query.filter(Songbook.is_public == 1)
    songbooks = query.order_by(Songbook.id.asc()).all()
    if songbook_ids:
        chybi = set(songbook_ids) - {s.id for s in songbooks}
        if chybi:
            print(f"  ⚠️  neznámé zpěvníky: {sorted(chybi)}")

    recept = normalizuj_recept(**PREDVOLBY[variant])
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    zacatek = time.time()
    postaveno = preskoceno = 0
    celkem_bytu = 0

    for songbook in songbooks:
        sequence = build_songbook_export_sequence(songbook, recept)
        if not sequence or len(sequence) > EXPORT_MAX_PAGES:
            print(f"  {songbook.id}  přeskočeno ({len(sequence)} stran)")
            continue
        key = songbook_export_key(sequence, variant)
        paths = _export_paths(songbook.id, variant, recept['format'], key)
        if paths['final'].exists():
            preskoceno += 1
            celkem_bytu += paths['final'].stat().st_size
            print(f"  {songbook.id}  už hotové")
            continue

        # Zámek, stejný jako u stažení z webu. Bez něj se dal tenhle příkaz potkat
        # s návštěvníkem, který si o týž zpěvník řekl přes web: webová cesta nenašla
        # hotový soubor ani zámek, spustila druhé skládání, a obě se pak prokládala
        # ve stejném `.part` souboru. Výsledkem bylo rozbité PDF, které se přejmenovalo
        # na hotové - a u veřejného zpěvníku by tam zůstalo, protože ty se z cache
        # nevyhazují.
        try:
            fd = os.open(str(paths['lock']), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            preskoceno += 1
            print(f"  {songbook.id}  staví ho zrovna někdo jiný, přeskočeno")
            continue
        os.close(fd)

        t0 = time.time()
        try:
            # Postup do zámku, aby ho viděl i ten, kdo na týž soubor čeká v prohlížeči.
            # Jinak by u zpěvníku, který zrovna staví tenhle příkaz, koukal na okno bez
            # jediného čísla.
            hotovo = [0]
            _zapis_postup(paths['lock'], 0, len(sequence), t0)

            def krok(*_, _paths=paths, _celkem=len(sequence), _t0=t0, _hotovo=hotovo):
                _hotovo[0] += 1
                _zapis_postup(_paths['lock'], _hotovo[0], _celkem, _t0)

            render_songbook_pdf(sequence, paths['part'], recept, on_page=krok)
            os.replace(paths['part'], paths['final'])
        except BaseException:
            paths['part'].unlink(missing_ok=True)
            raise
        finally:
            paths['lock'].unlink(missing_ok=True)

        _prune_exports(paths['final'], paths['siblings'])
        if songbook_ids:
            _drop_stale_exports(songbook)
        velikost = paths['final'].stat().st_size
        celkem_bytu += velikost
        postaveno += 1
        print(f"  {songbook.id}  {len(sequence):>3} stran  "
              f"{velikost / 1024 / 1024:5.1f} MB  za {time.time() - t0:4.1f} s")

    print(f"\npostaveno {postaveno}, už bylo {preskoceno}, "
          f"celkem {celkem_bytu / 1024 / 1024:.0f} MB, "
          f"trvalo {time.time() - zacatek:.0f} s")


@app.cli.command("init-db")
@with_appcontext
def init_db_command():
    """Vytvoří tabulky podle aktuálních SQLAlchemy modelů."""
    db.create_all()
    click.echo("✅ Databáze inicializována.")


@app.cli.command("create-admin")
@click.option("--email", prompt=True, help="E-mail účtu, který bude vytvořen nebo povýšen na admina.")
@click.option(
    "--password",
    prompt=True,
    hide_input=True,
    confirmation_prompt=True,
    help="Heslo nového admina.",
)
@click.option(
    "--role",
    default="admin",
    show_default=True,
    help="Role přiřazená uživateli (typicky admin).",
)
@with_appcontext
def create_admin_command(email, password, role):
    """Vytvoří nového uživatele s admin právy."""
    user = User.query.filter_by(email=email).first()
    if user:
        click.echo(f"❌ Uživatel {email} už existuje, nic se nezměnilo.")
        return

    hashed_password = generate_password_hash(password, method='pbkdf2:sha256', salt_length=16)
    new_admin = User(email=email, password=hashed_password, role=role)
    db.session.add(new_admin)
    db.session.commit()
    click.echo(f"✅ Admin účet vytvořen: {email} (role: {role})")

# ---------- START ----------
if __name__ == '__main__':
    with app.app_context():
        db.create_all()

    app.run(debug=app.config.get('DEBUG', False))
