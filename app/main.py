"""SharePint / Lønningssaft – sosiale kvelder med gjengen.

Webapp for fredagspils og lignende: påmelding, avstemning om sted, pilsregnskap.
Hvem som helst kan lage en gruppe. Andre blir med via invitasjonslenke og navn, og ser bare sin egen gruppe. Passkey (WebAuthn) er valgfritt. Ingen passord.
"""
from __future__ import annotations

import hashlib
import hmac
import html
import ipaddress
import json
import os
import re
import secrets
import sqlite3
import threading
import time
import unicodedata
from contextlib import asynccontextmanager, contextmanager
import asyncio
import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from typing import Literal, Optional
from urllib.parse import urlencode, urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url

from geo import MAP_BOUNDS, GeoFilter, in_norway
from steder import PlaceIndex
import lekesider
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

# ---------------------------------------------------------------- konfig
BRANDS = {
    # Brukerne kan selv bytte tema i appen; dette er bare standardvalget.
    "sharepint": {"name": "SharePint"},
    "lonningssaft": {"name": "Lønningssaft"},
}
# Samme rytme uansett tema: en gang i måneden, på lønningsdagen. Overstyres med CADENCE.
DEFAULT_CADENCE = "monthly:20"
# Steder som serverer alkohol (ikke butikker). Kafeer tas med bare når OSM sier at de serverer alkohol.
DEFAULT_PLACES = "bar,pub,biergarten,nightclub,restaurant"
BRAND = os.environ.get("BRAND", "sharepint").strip().lower()
if BRAND not in BRANDS:
    raise SystemExit(f"BRAND må være en av: {', '.join(BRANDS)}")
_B = BRANDS[BRAND]
DOMAIN = os.environ.get("DOMAIN", "localhost")
ORIGIN = os.environ.get("ORIGIN", f"https://{DOMAIN}")
RP_NAME = os.environ.get("RP_NAME", _B["name"])
PLACE_TYPES = [t.strip() for t in os.environ.get("PLACE_TYPES", DEFAULT_PLACES).split(",") if t.strip()]
if not PLACE_TYPES or not all(t.replace("_", "").isalnum() for t in PLACE_TYPES):
    raise SystemExit("PLACE_TYPES må være en kommaseparert liste som bar,pub,cafe")


def parse_cadence(s: str) -> Optional[int]:
    """«weekly» gir None (hver fredag), «monthly:20» gir 20."""
    if s == "weekly":
        return None
    if s.startswith("monthly:") and s[8:].isascii() and s[8:].isdigit() and 1 <= int(s[8:]) <= 28:
        return int(s[8:])
    raise ValueError(s)


# Fast rytme er valgfritt. En gruppe uten setter opp hver kveld selv: den første foreslås til førstkommende fredag,
# og etter at en kveld er avsluttet, står neste uten dato (tom day) til noen velger en.
NO_RHYTHM = "none"
# Rytmen som er forhåndsvalgt for grupper som velger fast rytme, og den forsiden omtaler
CADENCE = os.environ.get("CADENCE", DEFAULT_CADENCE).strip().lower()
try:
    PAYDAY = parse_cadence(CADENCE)
except ValueError:
    raise SystemExit("CADENCE må være weekly eller monthly:<dag 1–28>, for eksempel monthly:20")
# Valgfri: den som åpner /admin#<ADMIN_TOKEN> mens hen er logget inn, blir administrator.
# Uten denne kan ingen bli administrator over nett; da gjøres det lokalt med manage.py.
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "")
# Bak Cloudflare Tunnel: sett til CF-Connecting-IP, så ser appen klientens ekte adresse.
# Sett den bare når appen ikke kan nås utenom tunnelen, ellers kan adressen forfalskes.
CLIENT_IP_HEADER = os.environ.get("CLIENT_IP_HEADER", "").strip().lower()
DB_PATH = os.environ.get("DB_PATH", "/data/sharepint.db")
GEO_BLOCK = os.environ.get("GEO_BLOCK", "true").lower() != "false"
GEO_ALLOW = os.environ.get("GEO_ALLOW", "")          # ekstra nett som alltid slipper inn, f.eks. VPN
GEO_FAIL_CLOSED = os.environ.get("GEO_FAIL_CLOSED", "false").lower() == "true"
# Slipp inn iCloud Privat trafikkformidling når Apple har merket utgangsadressen med Norge
GEO_PRIVATE_RELAY = os.environ.get("GEO_PRIVATE_RELAY", "true").lower() != "false"
OSLO = ZoneInfo("Europe/Oslo")
log = logging.getLogger("sharepint")


def today() -> date:
    # Norsk dato uansett hvilken tidssone serveren står i
    return datetime.now(OSLO).date()
REQUIRE_UV = os.environ.get("REQUIRE_UV", "true").lower() != "false"
# Nettleseren får beskjed om det samme som kreves når svaret sjekkes. Ellers kan en sikkerhetsnøkkel uten PIN
# svare uten å bekrefte brukeren, og så bli avvist uten forklaring.
USER_VERIFICATION = UserVerificationRequirement.REQUIRED if REQUIRE_UV else UserVerificationRequirement.PREFERRED
SECURE_COOKIES = ORIGIN.startswith("https://")
CONTACT = os.environ.get("CONTACT_EMAIL", "")
# Flere Overpass-tjenere, prøvd i rekkefølge. Den som svarte sist, prøves først neste gang.
OVERPASS_URLS = [u.strip() for u in os.environ.get("OVERPASS_URL", (
    "https://overpass-api.de/api/interpreter,"
    "https://overpass.openstreetmap.fr/api/interpreter,"
    "https://overpass.private.coffee/api/interpreter")).split(",") if u.strip()]
if not OVERPASS_URLS or not all(u.startswith("https://") or u.startswith("http://") for u in OVERPASS_URLS):
    raise SystemExit("OVERPASS_URL må være en eller flere adresser, skilt med komma")
PLACE_SYNC = os.environ.get("PLACE_SYNC", "true").lower() != "false"   # hent stedsregisteret fra Overpass hver uke
# Kartflisene hentes av nettleseren direkte fra denne adressen. Byttes hvis trafikken blir for stor for OpenStreetMap.
TILE_URL = os.environ.get("TILE_URL", "https://tile.openstreetmap.org/{z}/{x}/{y}.png").strip()
TILE_ATTRIBUTION = os.environ.get("TILE_ATTRIBUTION", "© OpenStreetMap-bidragsytere").strip()
_tile = urlsplit(TILE_URL)
TILE_HOST = f"https://{_tile.netloc}"
if _tile.scheme != "https" or not re.fullmatch(r"[A-Za-z0-9.-]+(:\d+)?", _tile.netloc) or "{z}" not in TILE_URL:
    raise SystemExit("TILE_URL må være en https-adresse med {z}, {x} og {y}, uten {s}")
# Den som er ansvarlig for personopplysningene. Vises på /personvern.
PRIVACY_NAME = os.environ.get("PRIVACY_NAME", "").strip()
PRIVACY_EMAIL = os.environ.get("PRIVACY_EMAIL", "").strip()
# Linja nederst på forsiden. Sett ABOUT_NOTE til tom tekst for å skjule den.
# «Gratis, uten reklame» står allerede ved knappene og i spørsmålene, så det gjentas ikke her.
ABOUT_NOTE = os.environ.get("ABOUT_NOTE", "Går på en liten maskin som står og surrer i en krok, med åpne kartdata "
                            "fra OpenStreetMap.").strip()
DONATE_URL = os.environ.get("DONATE_URL", "").strip()   # valgfri lenke, f.eks. til Vipps eller Buy Me a Coffee
if DONATE_URL and not DONATE_URL.startswith("https://"):
    raise SystemExit("DONATE_URL må begynne med https://")
SOURCE_URL = os.environ.get("SOURCE_URL", "").strip()   # valgfri lenke til kildekoden, vises nederst på forsiden
if SOURCE_URL and not SOURCE_URL.startswith("https://"):
    raise SystemExit("SOURCE_URL må begynne med https://")
# Hvor sikkerhetsfeil meldes, til /.well-known/security.txt. Ligger kildekoden på GitHub, brukes GitHubs private
# skjema for sårbarheter, så ingen e-postadresse står i klartekst. Uten kontakt finnes ingen security.txt.
SECURITY_CONTACT = os.environ.get("SECURITY_CONTACT", "").strip()
if SECURITY_CONTACT and not SECURITY_CONTACT.startswith(("https://", "mailto:")):
    raise SystemExit("SECURITY_CONTACT må begynne med https:// eller mailto:")
SESSION_DAYS = 90
MAX_AHEAD_DAYS = 365          # en kveld kan settes høyst ett år fram i tid
# Kvelder, påmeldinger, stemmer og runder slettes når de er eldre enn dette.
# Kontoer som ikke er brukt på like lenge, slettes også.
RETENTION_DAYS = int(os.environ.get("RETENTION_DAYS", "365"))
if RETENTION_DAYS < SESSION_DAYS:
    raise SystemExit(f"RETENTION_DAYS må være minst {SESSION_DAYS}")
# Takene verner maskinen mot masseregistrering. Øk dem når tjenesten vokser.
MAX_USERS = int(os.environ.get("MAX_USERS", "20000"))
MAX_NEW_PER_DAY = int(os.environ.get("MAX_NEW_PER_DAY", "1000"))
MAX_GANGS = int(os.environ.get("MAX_GANGS", "5000"))
MAX_NEW_GANGS_PER_DAY = int(os.environ.get("MAX_NEW_GANGS_PER_DAY", "200"))
# Hver adresse kan bare bruke en tidel av dagstakene, så én robot ikke kan stenge ute alle andre resten av døgnet.
# Romslig nok til at mange på samme mobilnett eller kontor kan bli med samme dag.
MAX_NEW_PER_IP_DAY = int(os.environ.get("MAX_NEW_PER_IP_DAY", "100"))
MAX_NEW_GANGS_PER_IP_DAY = int(os.environ.get("MAX_NEW_GANGS_PER_IP_DAY", "20"))
MAX_MEMBERS = int(os.environ.get("MAX_MEMBERS", "100"))   # per gruppe
MAX_GANGS_PER_USER = 20
MAX_PLACES = 100                                          # per gruppe
MAX_KEYS = 10                                             # passkeys per konto
MAX_SESSIONS = 20                                         # innlogginger per konto; den eldste logges ut
# Grupper der bare én er med, og kontoer som ikke er med i noen gruppe, slettes etter så mange dager uten bruk.
# Ellers ville tomme grupper fra roboter fylle takene i et helt år.
SOLO_DAYS = 14
# Prøvetid: de første timene kan et nytt medlem i en gruppe melde seg på, stemme og foreslå noen få steder,
# men ikke flytte eller avslutte kvelden eller logge runder på andre. 0 slår prøvetiden av.
NEW_MEMBER_HOURS = int(os.environ.get("NEW_MEMBER_HOURS", "24"))
NEW_PLACES = 3
# Hva ett medlem kan gjøre i døgnet i en gruppe. Vanlig bruk kommer aldri i nærheten.
DAY_LIMITS = {"place": 20, "move": 20, "close": 2, "round": 20}
# Verten får mer, men ikke ubegrenset, så en robot som lager sin egen gruppe ikke kan fylle databasen.
HOST_DAY_LIMITS = {"place": 100, "move": 100, "close": 10, "round": 100}
STATIC = Path(__file__).parent / "static"

if ADMIN_TOKEN and len(ADMIN_TOKEN) < 16:
    raise SystemExit("ADMIN_TOKEN må ha minst 16 tegn.")

# ---------------------------------------------------------------- database
# Alt innhold hører til en gruppe. Navnet en person bruker, ligger på medlemskapet, så to «Kari» i hver sin
# gruppe ikke er i veien for hverandre. users.name er bare navnet som står på passkeyen.
SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, handle BLOB UNIQUE NOT NULL, name TEXT NOT NULL, created INTEGER NOT NULL, last_seen INTEGER, is_admin INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS credentials(id BLOB PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), public_key BLOB NOT NULL, sign_count INTEGER NOT NULL, created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS device_links(token TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS gangs(id INTEGER PRIMARY KEY, name TEXT NOT NULL, area TEXT NOT NULL, lat REAL NOT NULL, lon REAL NOT NULL, cadence TEXT NOT NULL, invite TEXT UNIQUE NOT NULL, invite_open INTEGER NOT NULL DEFAULT 1, created INTEGER NOT NULL, last_active INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS members(gang_id INTEGER NOT NULL REFERENCES gangs(id), user_id INTEGER NOT NULL REFERENCES users(id), name TEXT NOT NULL, host INTEGER NOT NULL DEFAULT 0, joined INTEGER NOT NULL, PRIMARY KEY(gang_id,user_id));
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, gang_id INTEGER NOT NULL REFERENCES gangs(id), day TEXT NOT NULL, time TEXT NOT NULL, closed INTEGER NOT NULL DEFAULT 0, place_name TEXT);
CREATE TABLE IF NOT EXISTS rsvps(event_id INTEGER NOT NULL, user_id INTEGER NOT NULL, status TEXT NOT NULL, PRIMARY KEY(event_id,user_id));
CREATE TABLE IF NOT EXISTS places(id INTEGER PRIMARY KEY, gang_id INTEGER NOT NULL REFERENCES gangs(id), name TEXT NOT NULL, lat REAL, lon REAL, osm TEXT, address TEXT, added_by INTEGER, created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS votes(event_id INTEGER NOT NULL, user_id INTEGER NOT NULL, place_id INTEGER NOT NULL, PRIMARY KEY(event_id,user_id));
CREATE TABLE IF NOT EXISTS date_options(id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL, day TEXT NOT NULL, added_by INTEGER, created INTEGER NOT NULL, UNIQUE(event_id,day));
CREATE TABLE IF NOT EXISTS date_votes(option_id INTEGER NOT NULL, user_id INTEGER NOT NULL, PRIMARY KEY(option_id,user_id));
CREATE TABLE IF NOT EXISTS rounds(id INTEGER PRIMARY KEY, gang_id INTEGER NOT NULL REFERENCES gangs(id), user_id INTEGER NOT NULL, n INTEGER NOT NULL, day TEXT NOT NULL, logged_by INTEGER NOT NULL, created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS members_user ON members(user_id);
CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id);
CREATE INDEX IF NOT EXISTS credentials_user ON credentials(user_id);
CREATE INDEX IF NOT EXISTS events_gang ON events(gang_id, closed, day);
CREATE INDEX IF NOT EXISTS places_gang ON places(gang_id);
CREATE INDEX IF NOT EXISTS rounds_gang ON rounds(gang_id);
CREATE INDEX IF NOT EXISTS votes_place ON votes(place_id);
"""


def connect() -> sqlite3.Connection:
    c = sqlite3.connect(DB_PATH, isolation_level=None, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c


Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
with connect() as _c:
    _cols = [r["name"] for r in _c.execute("PRAGMA table_info(events)")]
    if _cols and "gang_id" not in _cols:
        raise SystemExit(f"Databasen {DB_PATH} er fra en versjon uten grupper og kan ikke brukes. Flytt fila og start på nytt.")
    _c.executescript(SCHEMA)
    if "counted" not in [r["name"] for r in _c.execute("PRAGMA table_info(gangs)")]:   # fra versjoner uten teller
        _c.execute("ALTER TABLE gangs ADD COLUMN counted INTEGER NOT NULL DEFAULT 0")


@contextmanager
def tx():
    c = connect()
    try:
        c.execute("BEGIN IMMEDIATE")
        yield c
        c.execute("COMMIT")
    except Exception:
        c.execute("ROLLBACK")
        raise
    finally:
        c.close()


@contextmanager
def reading():
    """Bare lesing: tar ingen skrivelås, så mange kan lese samtidig."""
    c = connect()
    try:
        yield c
    finally:
        c.close()


def token_hash(token: str) -> str:
    """Økter og enhetslenker lagres bare som hash. En kopi av databasen gir ingen vei inn i kontoene."""
    return hashlib.sha256(token.encode()).hexdigest()


def hash_old_tokens(c: sqlite3.Connection) -> None:
    """Gjør om økter fra før tokenene ble hashet. Enhetslenker varer i 15 minutter og slettes bare."""
    if c.execute("SELECT 1 FROM settings WHERE key='tokens_hashed'").fetchone():
        return
    for r in c.execute("SELECT token FROM sessions").fetchall():
        c.execute("UPDATE sessions SET token=? WHERE token=?", (token_hash(r["token"]), r["token"]))
    c.execute("DELETE FROM device_links")
    c.execute("INSERT INTO settings(key,value) VALUES('tokens_hashed','1')")


def member_key(c: sqlite3.Connection) -> bytes:
    r = c.execute("SELECT value FROM settings WHERE key='member_key'").fetchone()
    if r is None:
        c.execute("INSERT INTO settings(key,value) VALUES('member_key',?)", (secrets.token_hex(32),))
        r = c.execute("SELECT value FROM settings WHERE key='member_key'").fetchone()
    return bytes.fromhex(r["value"])


# Tellerne på forsiden: kvelder der minst to sa «Jeg kommer», og grupper som har hatt minst én slik kveld.
# De ligger for seg selv og går bare opp, så de ikke synker når gamle kvelder og grupper slettes.
# To påmeldte gjør det til en kveld ute med gjengen, og gjør det tyngre å blåse opp tallene med roboter.
TOTALS_MIN_JA = 2
TOTALS_FROM = 25   # linjen vises først når så mange kvelder er gjennomført; «3 grupper og 0 kvelder» frister ingen
_REAL = (f"SELECT e.id, e.gang_id FROM events e WHERE e.closed=1 AND "
         f"(SELECT COUNT(*) FROM rsvps r WHERE r.event_id=e.id AND r.status='ja')>={TOTALS_MIN_JA}")


def start_totals(c: sqlite3.Connection) -> None:
    """Første gang: tellerne starter på det som alt ligger i databasen."""
    if c.execute("SELECT 1 FROM settings WHERE key='total_evenings'").fetchone():
        return
    real = c.execute(_REAL).fetchall()
    gangs = {r["gang_id"] for r in real}
    for gid in gangs:
        c.execute("UPDATE gangs SET counted=1 WHERE id=?", (gid,))
    c.execute("INSERT INTO settings(key,value) VALUES('total_evenings',?),('total_gangs',?)", (str(len(real)), str(len(gangs))))


def bump(c: sqlite3.Connection, key: str) -> None:
    c.execute("UPDATE settings SET value=CAST(value AS INTEGER)+1 WHERE key=?", (key,))


def totals(c: sqlite3.Connection) -> dict:
    get = lambda k: int((c.execute("SELECT value FROM settings WHERE key=?", (k,)).fetchone() or {"value": 0})["value"])
    return {"gangs": get("total_gangs"), "evenings": get("total_evenings")}


with tx() as _c:
    hash_old_tokens(_c)
    MEMBER_KEY = member_key(_c)
    start_totals(_c)


def member_id(gid: int, uid: int) -> int:
    """Id-en en person har i én gruppe. Samme person får ulik id i hver gruppe, så ingen kan se
    at «Kari» i den ene gruppen er den samme som «K» i den andre. 48 biter passer i et tall i JavaScript."""
    return int.from_bytes(hmac.new(MEMBER_KEY, f"{gid}:{uid}".encode(), hashlib.sha256).digest()[:6], "big")


def member_uid(c: sqlite3.Connection, gid: int, mid: int) -> Optional[int]:
    """Kontoen bak en id i gruppen, eller None hvis ingen i gruppen har den."""
    for r in c.execute("SELECT user_id FROM members WHERE gang_id=?", (gid,)):
        if member_id(gid, r["user_id"]) == mid:
            return r["user_id"]
    return None


def next_friday(after: Optional[date] = None) -> date:
    d = after or today()
    return d + timedelta(days=((4 - d.weekday()) % 7) or 7)


def payday_in(y: int, m: int, payday: int) -> date:
    # Faller lønningsdagen på en helg, blir det fredagen før
    d = date(y, m, payday)
    return d - timedelta(days=max(0, d.weekday() - 4))


def next_day(after: date, payday: Optional[int], inclusive: bool = False) -> date:
    """Neste kveld etter (eller på, hvis inclusive) en gitt dato. payday=None er hver fredag."""
    if payday is None:
        if inclusive and after.weekday() == 4:
            return after
        return next_friday(after)
    y, m = after.year, after.month
    for _ in range(3):
        d = payday_in(y, m, payday)
        if d > after or (inclusive and d == after):
            return d
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return after + timedelta(days=30)


_OPEN_EVENT = "SELECT * FROM events WHERE gang_id=? AND closed=0 ORDER BY id DESC LIMIT 1"


def current_event(c: sqlite3.Connection, gang: sqlite3.Row) -> sqlite3.Row:
    ev = c.execute(_OPEN_EVENT, (gang["id"],)).fetchone()
    if ev is None:
        payday = None if gang["cadence"] == NO_RHYTHM else parse_cadence(gang["cadence"])   # uten rytme: førstkommende fredag
        day = next_day(today(), payday, inclusive=True)
        c.execute("INSERT INTO events(gang_id,day,time) VALUES(?,?,?)", (gang["id"], day.isoformat(), "16:00"))
        ev = c.execute(_OPEN_EVENT, (gang["id"],)).fetchone()
    return ev


# ---------------------------------------------------------------- sletting
def drop_dates(c: sqlite3.Connection, events: str, *args) -> None:
    """Fjerner datoforslagene og svarene på dem for kveldene spørringen gir."""
    c.execute(f"DELETE FROM date_votes WHERE option_id IN (SELECT id FROM date_options WHERE event_id IN ({events}))", args)
    c.execute(f"DELETE FROM date_options WHERE event_id IN ({events})", args)


def delete_gang(c: sqlite3.Connection, gid: int) -> None:
    drop_dates(c, "SELECT id FROM events WHERE gang_id=?", gid)
    for table in ("rsvps", "votes"):
        c.execute(f"DELETE FROM {table} WHERE event_id IN (SELECT id FROM events WHERE gang_id=?)", (gid,))
    for table in ("events", "places", "rounds", "members"):
        c.execute(f"DELETE FROM {table} WHERE gang_id=?", (gid,))
    c.execute("DELETE FROM gangs WHERE id=?", (gid,))


def leave_gang(c: sqlite3.Connection, gid: int, uid: int, wipe: bool = False) -> None:
    """Tar en person ut av gruppen, med påmeldinger, stemmer og runder. Steder blir stående uten «foreslått av».

    wipe=True er for opprydding etter misbruk: da fjernes også stedene personen foreslo
    og rundene den logget på andre. Er det ingen igjen, slettes gruppen. Er det ingen vert igjen,
    overtar den som har vært med lengst.
    """
    in_gang = "SELECT id FROM date_options WHERE event_id IN (SELECT id FROM events WHERE gang_id=?)"
    if wipe:
        c.execute(f"DELETE FROM date_votes WHERE option_id IN ({in_gang} AND added_by=?)", (gid, uid))
        c.execute(f"DELETE FROM date_options WHERE id IN ({in_gang} AND added_by=?)", (gid, uid))
        c.execute("DELETE FROM votes WHERE place_id IN (SELECT id FROM places WHERE gang_id=? AND added_by=?)", (gid, uid))
        c.execute("DELETE FROM places WHERE gang_id=? AND added_by=?", (gid, uid))
        c.execute("DELETE FROM rounds WHERE gang_id=? AND logged_by=?", (gid, uid))
    for table in ("rsvps", "votes"):
        c.execute(f"DELETE FROM {table} WHERE user_id=? AND event_id IN (SELECT id FROM events WHERE gang_id=?)", (uid, gid))
    c.execute("DELETE FROM rounds WHERE gang_id=? AND user_id=?", (gid, uid))
    c.execute("UPDATE rounds SET logged_by=user_id WHERE gang_id=? AND logged_by=?", (gid, uid))
    c.execute("UPDATE places SET added_by=NULL WHERE gang_id=? AND added_by=?", (gid, uid))
    c.execute(f"DELETE FROM date_votes WHERE user_id=? AND option_id IN ({in_gang})", (uid, gid))
    c.execute(f"UPDATE date_options SET added_by=NULL WHERE added_by=? AND id IN ({in_gang})", (uid, gid))
    c.execute("DELETE FROM members WHERE gang_id=? AND user_id=?", (gid, uid))
    left = c.execute("SELECT user_id, host FROM members WHERE gang_id=? ORDER BY joined, user_id", (gid,)).fetchall()
    if not left:
        delete_gang(c, gid)
    elif not any(m["host"] for m in left):
        c.execute("UPDATE members SET host=1 WHERE gang_id=? AND user_id=?", (gid, left[0]["user_id"]))


def delete_user(c: sqlite3.Connection, uid: int, wipe: bool = False) -> None:
    """Sletter kontoen og alt som hører til, i alle gruppene den er med i."""
    for r in c.execute("SELECT gang_id FROM members WHERE user_id=?", (uid,)).fetchall():
        leave_gang(c, r["gang_id"], uid, wipe)
    for table in ("credentials", "sessions", "device_links"):
        c.execute(f"DELETE FROM {table} WHERE user_id=?", (uid,))
    c.execute("DELETE FROM users WHERE id=?", (uid,))


def purge(now: Optional[int] = None) -> dict:
    """Sletter det som er eldre enn RETENTION_DAYS, og utløpte økter og lenker."""
    now = int(now or time.time())
    cutoff_ts = now - RETENTION_DAYS * 86400
    cutoff_day = (datetime.fromtimestamp(now, OSLO).date() - timedelta(days=RETENTION_DAYS)).isoformat()
    old = "SELECT id FROM events WHERE closed=1 AND day<?"
    with tx() as c:
        past = c.execute("SELECT id FROM date_options WHERE day<?", (today().isoformat(),)).fetchall()   # dager som har vært
        for r in past:
            c.execute("DELETE FROM date_votes WHERE option_id=?", (r["id"],))
            c.execute("DELETE FROM date_options WHERE id=?", (r["id"],))
        drop_dates(c, old, cutoff_day)
        c.execute("DELETE FROM sessions WHERE expires<?", (now,))
        c.execute("DELETE FROM device_links WHERE expires<?", (now,))
        c.execute(f"DELETE FROM rsvps WHERE event_id IN ({old})", (cutoff_day,))
        c.execute(f"DELETE FROM votes WHERE event_id IN ({old})", (cutoff_day,))
        events = c.execute("DELETE FROM events WHERE closed=1 AND day<?", (cutoff_day,)).rowcount
        rounds = c.execute("DELETE FROM rounds WHERE day<?", (cutoff_day,)).rowcount
        # Grupper der bare én er med, og kontoer uten gruppe, går mye raskere. Administratorer får stå.
        solo_ts = now - SOLO_DAYS * 86400
        idle = [r["id"] for r in c.execute(
            "SELECT id FROM gangs g WHERE last_active<? OR (last_active<? AND "
            "(SELECT COUNT(*) FROM members m WHERE m.gang_id=g.id)<=1)", (cutoff_ts, solo_ts))]
        for gid in idle:
            delete_gang(c, gid)
        gone = [r["id"] for r in c.execute(
            "SELECT id FROM users u WHERE COALESCE(last_seen,created)<? OR (COALESCE(last_seen,created)<? AND is_admin=0 "
            "AND NOT EXISTS(SELECT 1 FROM members m WHERE m.user_id=u.id))", (cutoff_ts, solo_ts))]
        for uid in gone:
            delete_user(c, uid)
    return {"events": events, "rounds": rounds, "gangs": len(idle), "users": len(gone)}


async def keep_clean():
    while True:
        try:
            n = await asyncio.to_thread(purge)
            if any(n.values()):
                log.info("Slettet gamle data: %s", n)
        except Exception:
            log.exception("Sletting av gamle data feilet")
        await asyncio.sleep(86400)


# ---------------------------------------------------------------- vern mot botter
# Enkel hastighetsgrense i minnet (appen kjører som en prosess).
_hits: dict[str, list[float]] = {}
_pruned = 0.0
# Endepunktene kjører i flere tråder. Låsen verner tellerne her og passkey-utfordringene lenger ned.
_lock = threading.RLock()
SLOW_DOWN = "For mange forsøk. Vent litt og prøv igjen."


def recent(key: str, per: float) -> list[float]:
    global _pruned
    now = time.time()
    with _lock:
        if len(_hits) > 20000 and now - _pruned > 60:   # rydd høyst en gang i minuttet; dagsgrensene trenger et døgn
            _pruned = now
            for k in [k for k, v in _hits.items() if not v or v[-1] < now - 86400]:
                _hits.pop(k, None)
        q = [t for t in _hits.get(key, ()) if t > now - per]
        _hits[key] = q
        return q


def hit(key: str) -> None:
    """Teller et treff uten å spørre om det slipper gjennom, for eksempel et feil forsøk."""
    with _lock:
        _hits.setdefault(key, []).append(time.time())


def allow(key: str, n: int, per: float) -> bool:
    """Høyst n treff per `per` sekunder for nøkkelen. Teller treffet hvis det slipper gjennom."""
    with _lock:
        q = recent(key, per)
        if len(q) >= n:
            return False
        q.append(time.time())
        return True


def client_ip(request: Request) -> str:
    if CLIENT_IP_HEADER:   # bak Cloudflare Tunnel. Mangler headeren, kom kallet ikke via tunnelen: ingen adresse.
        return request.headers.get(CLIENT_IP_HEADER, "").strip()
    return request.client.host if request.client else ""


def limit_key(request: Request) -> str:
    """Adressen grensene telles på. En IPv6-kunde rår over et helt nett, så der telles nettet (/64) under ett."""
    ip = client_ip(request)
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if a.version == 6:
        if a.ipv4_mapped:
            return str(a.ipv4_mapped)
        return str(ipaddress.IPv6Network((int(a) >> 64 << 64, 64)))
    return str(a)


def day_limit(m: Member, what: str, n: Optional[int] = None, msg: Optional[str] = None) -> None:
    """Høyst n ganger i døgnet per medlem i gruppen (se DAY_LIMITS). Verten har egne, høyere grenser."""
    if m.host:
        n, msg = HOST_DAY_LIMITS[what], None
    if not allow(f"{what}:{m.gid}:{m.id}", n or DAY_LIMITS[what], 86400):
        raise HTTPException(429, msg or "Du har gjort dette mange ganger i dag. Prøv igjen i morgen.",
                            headers={"Retry-After": "86400"})


def is_new(c: sqlite3.Connection, m: Member) -> bool:
    """Er medlemmet i prøvetid? Gjelder ikke verten, og ikke før noen har vært med lenger enn
    prøvetiden: da er gruppen ny, og alle har kommet inn omtrent samtidig."""
    cutoff = time.time() - NEW_MEMBER_HOURS * 3600
    if m.host or m.joined <= cutoff:
        return False
    return c.execute("SELECT 1 FROM members WHERE gang_id=? AND joined<=? LIMIT 1", (m.gid, cutoff)).fetchone() is not None


NEW_SPAN = "det første døgnet" if NEW_MEMBER_HOURS == 24 else f"de første {NEW_MEMBER_HOURS} timene"


def not_for_new(c: sqlite3.Connection, m: Member, what: str) -> None:
    if is_new(c, m):
        raise HTTPException(403, f"Nye medlemmer kan ikke {what} {NEW_SPAN}. Spør verten eller en som har vært med en stund.")


# ---------------------------------------------------------------- app
geo = GeoFilter(Path(DB_PATH).parent / "geo-no.txt", extra=GEO_ALLOW, fail_closed=GEO_FAIL_CLOSED, relay=GEO_PRIVATE_RELAY)
steder = PlaceIndex(Path(DB_PATH).parent / "steder.db", PLACE_TYPES, OVERPASS_URLS,
                    f"{'SharePint' if BRAND == 'sharepint' else 'Lonningssaft'}/2.0 (+{ORIGIN}{'; ' + CONTACT if CONTACT else ''})")


@asynccontextmanager
async def lifespan(_app):
    tasks = [asyncio.create_task(keep_clean())]
    if GEO_BLOCK:
        tasks.append(asyncio.create_task(geo.keep_fresh()))
    if PLACE_SYNC:
        tasks.append(asyncio.create_task(steder.keep_fresh()))
    if not PRIVACY_EMAIL:
        log.warning("PRIVACY_EMAIL er ikke satt. Personvernsiden mangler kontaktadresse, og den må på plass før tjenesten åpnes.")
    yield
    for t in tasks:
        t.cancel()


app = FastAPI(title="SharePint", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

CSP = (
    f"default-src 'self'; img-src 'self' data: {TILE_HOST}; "
    "style-src 'self'; script-src 'self'; connect-src 'self'; "
    "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
)


BLOCKED_HTML = """<!DOCTYPE html><html lang="nb"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Bare i Norge</title><body style="font:18px/1.5 system-ui,sans-serif;max-width:32em;margin:15vh auto;padding:0 20px">
<h1>Bare tilgjengelig i Norge</h1><p>Denne tjenesten kan bare brukes fra norske nettverk.</p>
<p>Er du i Norge og ser dette likevel? Slå av VPN, eller prøv med mobilnettet. Noen jobbnett går ut på internett via et annet land.</p>
<p>Bruker du iCloud Privat trafikkformidling på iPhone, iPad eller Mac og blir stoppet likevel, kan du slå den av for denne siden i Safari.</p></body></html>"""


def security_links(source: str, contact: str = "") -> tuple[str, str]:
    """Kontakt og retningslinjer til security.txt. Med kildekoden på GitHub: skjemaet for sårbarheter og SECURITY.md."""
    github = source.rstrip("/") if source.startswith("https://github.com/") else ""
    return (contact or (f"{github}/security/advisories/new" if github else ""),
            f"{github}/blob/main/SECURITY.md" if github else "")


SECURITY_CONTACT, SECURITY_POLICY = security_links(SOURCE_URL, SECURITY_CONTACT)
SECURITY_TXT_PATH = "/.well-known/security.txt"
# Lekene: tekstene appen bruker, og som lekesidene viser
LEKER = lekesider.load(Path(__file__).parent / "leker.json")
LEKE_PATHS = lekesider.paths(LEKER, BRAND)   # /drikkeleker og én side per lek
# Åpent for alle, også utenfor Norge: forsiden, personvernsiden, lekesidene og det søkemotorer trenger for å lese dem.
# Dette er faste sider uten data. Alt som leser eller skriver noe (/api/) er fortsatt bare for Norge.
PUBLIC_PATHS = {"/", "/robots.txt", "/sitemap.xml", "/healthz", "/personvern", SECURITY_TXT_PATH, *LEKE_PATHS}
NOINDEX = {"X-Robots-Tag": "noindex"}
MAX_BODY = 64 * 1024   # en passkey-registrering er noen få kB; alt annet er mye mindre


def public_page(request: Request) -> bool:
    p = request.url.path
    return request.method in ("GET", "HEAD") and (p in PUBLIC_PATHS or p.startswith("/static/"))


@app.middleware("http")
async def guard(request: Request, call_next):
    # Bare norske IP-adresser. Caddy setter klientens ekte adresse; appen nås ikke direkte utenfra.
    if GEO_BLOCK and not public_page(request) and not geo.allowed(client_ip(request)):
        if request.url.path.startswith("/api/"):
            return JSONResponse({"detail": "Tjenesten er bare tilgjengelig i Norge."}, status_code=403, headers=NOINDEX)
        return HTMLResponse(BLOCKED_HTML, status_code=403, headers=NOINDEX)
    # Store forespørsler leses inn i minnet. Appen trenger aldri mer enn noen få kB, så resten avvises før kroppen leses.
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        size = request.headers.get("content-length")
        if size is None and "transfer-encoding" in request.headers:
            return JSONResponse({"detail": "Mangler lengde"}, status_code=411)
        if size is not None and (not size.isdigit() or int(size) > MAX_BODY):
            return JSONResponse({"detail": "Forespørselen er for stor."}, status_code=413)
    # CSRF-vern: endrende kall må være JSON fra egen side
    if request.method in ("POST", "PUT", "DELETE") and request.url.path.startswith("/api/"):
        if request.headers.get("x-sharepint") != "1":
            return JSONResponse({"detail": "Mangler header"}, status_code=403)
        origin = request.headers.get("origin")
        if origin and origin != ORIGIN:
            return JSONResponse({"detail": "Feil origin"}, status_code=403)
        # Registrering og innlogging er åpne for alle, så de begrenses per IP-adresse
        if request.url.path.startswith(("/api/register/", "/api/login/", "/api/join", "/api/start", "/api/invitasjon")) \
                and not allow("auth:" + limit_key(request), 200, 600):
            return JSONResponse({"detail": SLOW_DOWN}, status_code=429, headers={"Retry-After": "600"})
    resp = await call_next(request)
    if getattr(request.state, "renew", None):   # økta forlenges mens kontoen er i bruk
        session_cookie(resp, request.state.renew)
    resp.headers["Content-Security-Policy"] = CSP
    resp.headers["X-Content-Type-Options"] = "nosniff"
    if SECURE_COOKIES:
        resp.headers["Strict-Transport-Security"] = "max-age=31536000"
    resp.headers["Referrer-Policy"] = "same-origin"
    resp.headers["Permissions-Policy"] = "geolocation=(self), camera=(), microphone=()"
    if request.url.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
        resp.headers["X-Robots-Tag"] = "noindex"
    else:   # sider og skript sjekkes mot serveren hver gang, så en ny versjon slår inn med en gang
        resp.headers["Cache-Control"] = "no-cache"
    return resp


# ---------------------------------------------------------------- økter
def session_cookie(resp: Response, token: str) -> None:
    resp.set_cookie("sp_session", token, max_age=SESSION_DAYS * 86400, httponly=True,
                    secure=SECURE_COOKIES, samesite="lax", path="/")


def set_session(resp: Response, user_id: int) -> None:
    token = secrets.token_urlsafe(32)
    with tx() as c:
        c.execute("DELETE FROM sessions WHERE expires<?", (int(time.time()),))
        c.execute("DELETE FROM sessions WHERE user_id=? AND token NOT IN "
                  "(SELECT token FROM sessions WHERE user_id=? ORDER BY expires DESC LIMIT ?)", (user_id, user_id, MAX_SESSIONS - 1))
        c.execute("INSERT INTO sessions VALUES(?,?,?)", (token_hash(token), user_id, int(time.time()) + SESSION_DAYS * 86400))
        c.execute("UPDATE users SET last_seen=? WHERE id=?", (int(time.time()), user_id))
    session_cookie(resp, token)


def current_user(request: Request) -> sqlite3.Row:
    token = request.cookies.get("sp_session")
    if not token:
        raise HTTPException(401, "Ikke logget inn")
    c = connect()
    try:
        row = c.execute(
            "SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=? AND s.expires>?",
            (token_hash(token), int(time.time())),
        ).fetchone()
    finally:
        c.close()
    if row is None:
        raise HTTPException(401, "Ikke logget inn")
    if request.method != "GET" and not allow(f"write:{row['id']}", 60, 60):
        raise HTTPException(429, SLOW_DOWN, headers={"Retry-After": "60"})
    if (row["last_seen"] or 0) < time.time() - 86400:   # brukes til å slette kontoer ingen bruker
        # En gang i døgnet forlenges også økta. Uten passkey er økta den eneste veien inn til kontoen.
        with tx() as c:
            c.execute("UPDATE users SET last_seen=? WHERE id=?", (int(time.time()), row["id"]))
            c.execute("UPDATE sessions SET expires=? WHERE token=?", (int(time.time()) + SESSION_DAYS * 86400, token_hash(token)))
        request.state.renew = token
    return row


def optional_user(request: Request) -> Optional[sqlite3.Row]:
    """Kontoen nettleseren er logget inn på, eller None."""
    try:
        return current_user(request)
    except HTTPException as e:
        if e.status_code == 401:
            return None
        raise


@dataclass
class Member:
    """En innlogget person i en bestemt gruppe. Alt under /api/gruppe/{gid}/ går gjennom denne sjekken."""
    id: int
    gid: int
    name: str
    host: bool
    joined: int
    user: sqlite3.Row
    gang: sqlite3.Row


def member(gid: int, user=Depends(current_user)) -> Member:
    with reading() as c:
        m = c.execute("SELECT * FROM members WHERE gang_id=? AND user_id=?", (gid, user["id"])).fetchone()
        gang = c.execute("SELECT * FROM gangs WHERE id=?", (gid,)).fetchone()
    if m is None or gang is None:   # samme svar enten gruppen ikke finnes eller du ikke er med
        raise HTTPException(404, "Du er ikke med i denne gruppen.")
    if gang["last_active"] < time.time() - 86400:   # brukes til å slette grupper ingen bruker
        with tx() as c:
            c.execute("UPDATE gangs SET last_active=? WHERE id=?", (int(time.time()), gid))
    return Member(user["id"], gid, m["name"], bool(m["host"]), m["joined"], user, gang)


def host(m: Member = Depends(member)) -> Member:
    if not m.host:
        raise HTTPException(403, "Bare verten kan gjøre dette.")
    return m


# Utfordringer (challenges) holdes i minnet i fem minutter
_challenges: dict[str, dict] = {}


def put_challenge(resp: Response, data: dict) -> None:
    now, key = time.time(), secrets.token_urlsafe(24)
    with _lock:
        for k in [k for k, v in _challenges.items() if v["exp"] < now]:
            _challenges.pop(k, None)
        if len(_challenges) >= 5000:
            raise HTTPException(503, "Det er travelt akkurat nå. Prøv igjen om litt.")
        _challenges[key] = {**data, "exp": now + 300}
    resp.set_cookie("sp_chal", key, max_age=300, httponly=True, secure=SECURE_COOKIES, samesite="strict", path="/api/")


def take_challenge(request: Request, kind: str) -> dict:
    with _lock:
        data = _challenges.pop(request.cookies.get("sp_chal", ""), None)
    if not data or data["exp"] < time.time() or data["kind"] != kind:
        raise HTTPException(400, "Utfordringen er utløpt. Prøv igjen.")
    return data


# ---------------------------------------------------------------- grupper og invitasjoner
REG_CLOSED = "Det er stengt for nye grupper og kontoer akkurat nå. Prøv igjen senere."
BAD_INVITE = "Invitasjonen virker ikke. Lenken kan være byttet. Be om en ny fra en i gruppen."
GANG_CLOSED = "Gruppen tar ikke imot nye medlemmer akkurat nå. Spør den som inviterte deg."


def set_setting(c: sqlite3.Connection, key: str, value: str) -> None:
    c.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
              (key, value))


def signup_open(c: sqlite3.Connection) -> bool:
    """Nødbrems for hele tjenesten, styrt med «manage.py registrering»."""
    r = c.execute("SELECT value FROM settings WHERE key='signup_open'").fetchone()
    return r is None or r["value"] == "1"


def new_token() -> str:
    return secrets.token_urlsafe(18)


def invite_url(token: str) -> str:
    # Fragmentet (#...) sendes aldri til serveren og havner derfor ikke i tilgangslogger
    return f"{ORIGIN}/bli-med#{token}"


def find_invite(c: sqlite3.Connection, request: Request, invite: Optional[str]) -> sqlite3.Row:
    """Gruppen invitasjonen gjelder. Feil lenker begrenses per adresse, romslig nok til at et kontor med en gammel lenke ikke stenges ute."""
    bad = "invite:" + limit_key(request)
    if len(recent(bad, 3600)) >= 60:
        raise HTTPException(429, SLOW_DOWN, headers={"Retry-After": "3600"})
    gang = c.execute("SELECT * FROM gangs WHERE invite=?", (invite or "",)).fetchone()
    if gang is None:
        hit(bad)
        raise HTTPException(403, BAD_INVITE)
    return gang


# ---------------------------------------------------------------- navn
_INVISIBLE = "\u034f\u115f\u1160\u17b4\u17b5\u2800\u3164\uffa0"   # tegn som ikke synes, men som ikke er styretegn


def clean_name(s: str) -> str:
    """Navn slik det lagres: tegn som ikke synes, fjernes, og mellomrom slås sammen."""
    out = []
    for ch in unicodedata.normalize("NFKC", s):
        cat = unicodedata.category(ch)
        if cat[0] == "Z" or ch in "\t\n\r":
            out.append(" ")
        elif ch == "\u200d" or (cat not in ("Cc", "Cf", "Co", "Cs") and ch not in _INVISIBLE):
            out.append(ch)   # U+200D holder sammensatte emojier sammen
    return " ".join("".join(out).split())


def name_key(s: str) -> str:
    """To navn med samme nøkkel regnes som samme navn, så ingen kan utgi seg for en annen
    med store bokstaver eller tegn som ikke synes."""
    s = clean_name(s).replace("\u200d", "")
    return "".join(ch for ch in s if not ("\ufe00" <= ch <= "\ufe0f" or "\U000e0100" <= ch <= "\U000e01ef")).casefold()


def valid_name(raw: Optional[str], limit: int = 30, missing: str = "Skriv inn et navn.") -> str:
    name = clean_name(raw or "")
    if not name_key(name):
        raise HTTPException(400, missing)
    if len(name) > limit:
        raise HTTPException(400, f"Navnet kan ha høyst {limit} tegn.")
    return name


def name_taken(c: sqlite3.Connection, gid: int, name: str, me: Optional[int] = None) -> bool:
    key = name_key(name)
    return any(name_key(r["name"]) == key for r in
               c.execute("SELECT user_id,name FROM members WHERE gang_id=?", (gid,)) if r["user_id"] != me)


TAKEN = "Det er allerede en i gruppen som heter det. Legg til en bokstav eller et etternavn."
BUSY = "Det har kommet uvanlig mange nye i dag. Prøv igjen i morgen."
BUSY_HERE = "Det har kommet uvanlig mange nye fra nettverket ditt i dag. Prøv igjen i morgen, eller fra et annet nett."


def create_user(c: sqlite3.Connection, request: Request, name: str) -> int:
    """Ny konto uten passkey. Takene verner maskinen mot masseregistrering."""
    now = int(time.time())
    if not signup_open(c):
        raise HTTPException(403, REG_CLOSED)
    if c.execute("SELECT COUNT(*) FROM users").fetchone()[0] >= MAX_USERS:
        raise HTTPException(403, "Det er ikke plass til flere brukere akkurat nå.")
    if c.execute("SELECT COUNT(*) FROM users WHERE created>?", (now - 86400,)).fetchone()[0] >= MAX_NEW_PER_DAY:
        if allow("log:newcap", 1, 3600):
            log.warning("Dagstaket for nye kontoer (%s) er nådd. Se «manage.py oversikt».", MAX_NEW_PER_DAY)
        raise HTTPException(429, BUSY, headers={"Retry-After": "86400"})
    key = limit_key(request)
    if len(recent("newday:" + key, 86400)) >= MAX_NEW_PER_IP_DAY:
        raise HTTPException(429, BUSY_HERE, headers={"Retry-After": "86400"})
    if not allow("new:" + key, 60, 3600):   # et helt kontor kan dele adresse
        raise HTTPException(429, SLOW_DOWN, headers={"Retry-After": "3600"})
    hit("newday:" + key)
    return c.execute("INSERT INTO users(handle,name,created,last_seen) VALUES(?,?,?,?)",
                     (secrets.token_bytes(16), name, now, now)).lastrowid


def add_member(c: sqlite3.Connection, gid: int, uid: int, name: str, is_host: bool) -> None:
    if c.execute("SELECT COUNT(*) FROM members WHERE user_id=?", (uid,)).fetchone()[0] >= MAX_GANGS_PER_USER:
        raise HTTPException(400, f"Du kan være med i høyst {MAX_GANGS_PER_USER} grupper.")
    c.execute("INSERT INTO members(gang_id,user_id,name,host,joined) VALUES(?,?,?,?,?)",
              (gid, uid, name, int(is_host), int(time.time())))


def valid_cadence(s: Optional[str]) -> str:
    s = (s or CADENCE).strip().lower()
    if s == NO_RHYTHM:
        return s
    try:
        parse_cadence(s)
    except ValueError:
        raise HTTPException(400, "Ugyldig rytme.")
    return s


def valid_area(lat: float, lon: float, area: str) -> tuple[float, float, str]:
    if not in_norway(lat, lon):
        raise HTTPException(400, "Stedet må ligge i Norge.")
    # Tre desimaler er omtrent 100 meter. Nøyaktig posisjon lagres aldri.
    return round(lat, 3), round(lon, 3), valid_name(area, 60, "Velg hvor dere holder til.")


class StartIn(BaseModel):
    name: str = Field(max_length=60)
    gang: str = Field(max_length=80)
    area: str = Field(max_length=120)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    cadence: Optional[str] = Field(None, max_length=20)


@app.post("/api/start")
def start_gang(body: StartIn, request: Request):
    """Lag en ny gruppe. Den som lager gruppen, blir vert. Er du ikke logget inn, får du en konto samtidig."""
    user = optional_user(request)
    name, gang = valid_name(body.name), valid_name(body.gang, 40, "Gi gruppen et navn.")
    lat, lon, area = valid_area(body.lat, body.lon, body.area)
    cadence, now = valid_cadence(body.cadence), int(time.time())
    with tx() as c:
        if not signup_open(c):
            raise HTTPException(403, REG_CLOSED)
        if c.execute("SELECT COUNT(*) FROM gangs").fetchone()[0] >= MAX_GANGS:
            raise HTTPException(403, "Det er ikke plass til flere grupper akkurat nå.")
        if c.execute("SELECT COUNT(*) FROM gangs WHERE created>?", (now - 86400,)).fetchone()[0] >= MAX_NEW_GANGS_PER_DAY:
            if allow("log:gangcap", 1, 3600):
                log.warning("Dagstaket for nye grupper (%s) er nådd. Se «manage.py oversikt».", MAX_NEW_GANGS_PER_DAY)
            raise HTTPException(429, BUSY, headers={"Retry-After": "86400"})
        key = limit_key(request)
        if len(recent("gangday:" + key, 86400)) >= MAX_NEW_GANGS_PER_IP_DAY:
            raise HTTPException(429, BUSY_HERE, headers={"Retry-After": "86400"})
        if not allow("gang:" + key, 10, 3600):
            raise HTTPException(429, SLOW_DOWN, headers={"Retry-After": "3600"})
        uid = user["id"] if user else create_user(c, request, name)
        hit("gangday:" + key)
        gid = c.execute("INSERT INTO gangs(name,area,lat,lon,cadence,invite,created,last_active) VALUES(?,?,?,?,?,?,?,?)",
                        (gang, area, lat, lon, cadence, new_token(), now, now)).lastrowid
        add_member(c, gid, uid, name, True)
    resp = JSONResponse({"gang": gid})
    if not user:
        set_session(resp, uid)
    return resp


class InviteIn(BaseModel):
    invite: str = Field(max_length=200)


@app.post("/api/invitasjon")
def invite_info(body: InviteIn, request: Request):
    """Hva invitasjonen gjelder, så man ser navnet på gruppen før man blir med."""
    user = optional_user(request)
    with reading() as c:
        gang = find_invite(c, request, body.invite)
        ids = [r["user_id"] for r in c.execute("SELECT user_id FROM members WHERE gang_id=?", (gang["id"],))]
    mine = user is not None and user["id"] in ids
    return {"gang": gang["name"], "area": gang["area"], "members": len(ids), "open": bool(gang["invite_open"]),
            "already": gang["id"] if mine else None, "name": user["name"] if user else None}


class JoinIn(BaseModel):
    invite: str = Field(max_length=200)
    name: str = Field(max_length=60)


@app.post("/api/join")
def join(body: JoinIn, request: Request):
    """Bli med i en gruppe. Invitasjon og navn er nok. Nettleseren huskes med en informasjonskapsel."""
    user = optional_user(request)
    with tx() as c:
        gang = find_invite(c, request, body.invite)
        gid = gang["id"]
        if user and c.execute("SELECT 1 FROM members WHERE gang_id=? AND user_id=?", (gid, user["id"])).fetchone():
            return {"gang": gid}
        if not gang["invite_open"]:
            raise HTTPException(403, GANG_CLOSED)
        name = valid_name(body.name)
        if name_taken(c, gid, name):
            raise HTTPException(409, TAKEN)
        if c.execute("SELECT COUNT(*) FROM members WHERE gang_id=?", (gid,)).fetchone()[0] >= MAX_MEMBERS:
            raise HTTPException(403, f"Gruppen er full. Det er plass til {MAX_MEMBERS}.")
        uid = user["id"] if user else create_user(c, request, name)
        add_member(c, gid, uid, name, False)
    resp = JSONResponse({"gang": gid})
    if not user:
        set_session(resp, uid)
    return resp


# ---------------------------------------------------------------- passkeys
class RegStart(BaseModel):
    device: str = Field(max_length=200)


TOO_MANY_KEYS = f"Kontoen har allerede {MAX_KEYS} passkeys, og det er det meste den kan ha."


def reg_options(response: Response, user: sqlite3.Row, excl: list, device: Optional[str]) -> dict:
    if len(excl) >= MAX_KEYS:   # sier fra før man har gått gjennom hele passkey-dialogen
        raise HTTPException(400, TOO_MANY_KEYS)
    opts = generate_registration_options(
        rp_id=DOMAIN, rp_name=RP_NAME, user_id=user["handle"], user_name=user["name"], user_display_name=user["name"],
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED,
            user_verification=USER_VERIFICATION,
        ),
        exclude_credentials=excl,
    )
    put_challenge(response, {"kind": "reg", "challenge": opts.challenge, "user_id": user["id"], "device": device})
    return json.loads(options_to_json(opts))


def own_keys(c: sqlite3.Connection, uid: int) -> list:
    return [PublicKeyCredentialDescriptor(id=r["id"]) for r in c.execute("SELECT id FROM credentials WHERE user_id=?", (uid,))]


@app.post("/api/passkey/options")
def passkey_options(response: Response, user=Depends(current_user)):
    """Lag en passkey for kontoen man er logget inn på. Fullføres med /api/register/verify."""
    with reading() as c:
        excl = own_keys(c, user["id"])
    return reg_options(response, user, excl, None)


@app.post("/api/register/options")
def register_options(body: RegStart, response: Response):
    """Lag en passkey på en ny enhet, med engangslenken fra «Legg til en annen enhet»."""
    with reading() as c:
        user = c.execute("SELECT u.* FROM device_links d JOIN users u ON u.id=d.user_id WHERE d.token=? AND d.expires>?",
                         (token_hash(body.device), int(time.time()))).fetchone()
        if not user:
            raise HTTPException(400, "Lenken er ugyldig eller utløpt.")
        excl = own_keys(c, user["id"])
    return reg_options(response, user, excl, body.device)


@app.post("/api/register/verify")
async def register_verify(request: Request):
    ch = take_challenge(request, "reg")
    cred = await request.json()
    try:
        v = verify_registration_response(credential=cred, expected_challenge=ch["challenge"],
                                         expected_rp_id=DOMAIN, expected_origin=ORIGIN,
                                         require_user_verification=REQUIRE_UV)
    except Exception as e:
        log.info("Registrering avvist: %s", e)
        raise HTTPException(400, "Passkeyen kunne ikke bekreftes. Prøv igjen.")
    uid = ch["user_id"]
    with tx() as c:
        if not c.execute("SELECT 1 FROM users WHERE id=?", (uid,)).fetchone():
            raise HTTPException(400, "Kontoen finnes ikke lenger.")
        if ch["device"] and not c.execute("DELETE FROM device_links WHERE token=?", (token_hash(ch["device"]),)).rowcount:
            raise HTTPException(400, "Lenken er ugyldig eller utløpt.")   # brukt av noen andre i mellomtiden
        if c.execute("SELECT COUNT(*) FROM credentials WHERE user_id=?", (uid,)).fetchone()[0] >= MAX_KEYS:
            raise HTTPException(400, TOO_MANY_KEYS)
        c.execute("INSERT INTO credentials VALUES(?,?,?,?,?)",
                  (v.credential_id, uid, v.credential_public_key, v.sign_count, int(time.time())))
    resp = JSONResponse({"ok": True})
    set_session(resp, uid)
    return resp


# ---------------------------------------------------------------- innlogging
@app.post("/api/login/options")
def login_options(response: Response):
    opts = generate_authentication_options(rp_id=DOMAIN, user_verification=USER_VERIFICATION)
    put_challenge(response, {"kind": "auth", "challenge": opts.challenge})
    return json.loads(options_to_json(opts))


@app.post("/api/login/verify")
async def login_verify(request: Request):
    ch = take_challenge(request, "auth")
    cred = await request.json()
    try:
        cid = base64url_to_bytes(cred["rawId"])
    except Exception:
        raise HTTPException(400, "Ugyldig svar.")
    c = connect()
    try:
        row = c.execute("SELECT * FROM credentials WHERE id=?", (cid,)).fetchone()
    finally:
        c.close()
    if row is None:
        raise HTTPException(400, "Ukjent passkey. Er du registrert?")
    try:
        v = verify_authentication_response(credential=cred, expected_challenge=ch["challenge"],
                                           expected_rp_id=DOMAIN, expected_origin=ORIGIN,
                                           credential_public_key=row["public_key"],
                                           credential_current_sign_count=row["sign_count"],
                                           require_user_verification=REQUIRE_UV)
    except Exception as e:
        log.info("Innlogging avvist: %s", e)
        raise HTTPException(400, "Innloggingen feilet. Prøv igjen.")
    with tx() as c:
        c.execute("UPDATE credentials SET sign_count=? WHERE id=?", (v.new_sign_count, cid))
    resp = JSONResponse({"ok": True})
    set_session(resp, row["user_id"])
    return resp


@app.post("/api/logout")
def logout(request: Request):
    with tx() as c:
        c.execute("DELETE FROM sessions WHERE token=?", (token_hash(request.cookies.get("sp_session", "")),))
    resp = JSONResponse({"ok": True})
    resp.delete_cookie("sp_session", path="/")
    return resp


@app.get("/api/config")
def config():
    # Offentlig: trengs for å vise riktig navn, tema og valg før innlogging
    with reading() as c:
        is_open, t = signup_open(c), totals(c)
    return {"brand": BRAND, "name": RP_NAME, "cadence": CADENCE, "open": is_open,
            "totals": t if t["evenings"] >= TOTALS_FROM else None}


@app.get("/api/omrader")
def areas(q: str, request: Request):
    """Stedsnavn til «Hvor holder dere til?». Åpent, fordi det brukes før man har en konto."""
    if not allow("areas:" + limit_key(request), 240, 60):
        raise HTTPException(429, SLOW_DOWN, headers={"Retry-After": "60"})
    return steder.areas(q[:60])


@app.get("/api/me")
def me(user=Depends(current_user)):
    with reading() as c:
        gangs = [{"id": r["id"], "name": r["name"], "host": bool(r["host"])} for r in c.execute(
            "SELECT g.id,g.name,m.host FROM members m JOIN gangs g ON g.id=m.gang_id WHERE m.user_id=? ORDER BY m.joined,g.id",
            (user["id"],))]
        has_passkey = bool(own_keys(c, user["id"]))
    return {"id": user["id"], "name": user["name"], "has_passkey": has_passkey, "admin": bool(user["is_admin"]), "gangs": gangs}


@app.delete("/api/me")
def delete_me(user=Depends(current_user)):
    """Slett egen konto, med alt som hører til, i alle grupper."""
    with tx() as c:
        delete_user(c, user["id"])
    resp = JSONResponse({"ok": True})
    resp.delete_cookie("sp_session", path="/")
    return resp


@app.post("/api/device-link")
def device_link(user=Depends(current_user)):
    token = secrets.token_urlsafe(24)
    with tx() as c:
        c.execute("DELETE FROM device_links WHERE expires<? OR user_id=?", (int(time.time()), user["id"]))
        c.execute("INSERT INTO device_links VALUES(?,?,?)", (token_hash(token), user["id"], int(time.time()) + 900))
    return {"url": f"{ORIGIN}/enhet#{token}", "minutes": 15}


# ---------------------------------------------------------------- gruppen
G = "/api/gruppe/{gid}"


class NameIn(BaseModel):
    name: str = Field(max_length=60)


@app.post(G + "/navn")
def rename(body: NameIn, m: Member = Depends(member)):
    # Alt annet peker på brukerens id, så navnet endres overalt i gruppen: påmelding, regnskap og historikk
    name = valid_name(body.name)
    with tx() as c:
        if name_taken(c, m.gid, name, me=m.id):
            raise HTTPException(409, TAKEN)
        c.execute("UPDATE members SET name=? WHERE gang_id=? AND user_id=?", (name, m.gid, m.id))
        c.execute("UPDATE users SET name=? WHERE id=?", (name, m.id))
    # handle brukes av nettleseren til å oppdatere navnet som står på passkeyen
    return {"id": member_id(m.gid, m.id), "name": name, "handle": bytes_to_base64url(m.user["handle"])}


@app.get(G + "/invitasjon")
def invite(m: Member = Depends(member)):
    is_open = bool(m.gang["invite_open"])
    return {"url": invite_url(m.gang["invite"]) if is_open else None, "open": is_open}


class InviteAction(BaseModel):
    action: Literal["ny", "steng", "apne"]


@app.post(G + "/invitasjon")
def change_invite(body: InviteAction, m: Member = Depends(host)):
    with tx() as c:
        if body.action == "ny":
            c.execute("UPDATE gangs SET invite=? WHERE id=?", (new_token(), m.gid))
        else:
            c.execute("UPDATE gangs SET invite_open=? WHERE id=?", (int(body.action == "apne"), m.gid))
    return {"ok": True}


class GangIn(BaseModel):
    name: str = Field(max_length=80)
    area: str = Field(max_length=120)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    cadence: str = Field(max_length=20)


@app.post(G + "/innstillinger")
def gang_settings(body: GangIn, m: Member = Depends(host)):
    name = valid_name(body.name, 40, "Gi gruppen et navn.")
    lat, lon, area = valid_area(body.lat, body.lon, body.area)
    cadence = valid_cadence(body.cadence)   # gjelder fra neste gang en kveld avsluttes
    with tx() as c:
        c.execute("UPDATE gangs SET name=?,area=?,lat=?,lon=?,cadence=? WHERE id=?", (name, area, lat, lon, cadence, m.gid))
        if cadence != NO_RHYTHM:   # står kvelden uten dato, får den en nå som gruppen har fått rytme
            day = next_day(today(), parse_cadence(cadence), inclusive=True)
            c.execute("UPDATE events SET day=? WHERE gang_id=? AND closed=0 AND day=''", (day.isoformat(), m.gid))
    return {"ok": True}


class HostIn(BaseModel):
    host: bool


@app.post(G + "/medlemmer/{mid}/vert")
def set_host(mid: int, body: HostIn, m: Member = Depends(host)):
    with tx() as c:
        uid = member_uid(c, m.gid, mid)
        if uid is None:
            raise HTTPException(404, "Ukjent person")
        others = c.execute("SELECT COUNT(*) FROM members WHERE gang_id=? AND host=1 AND user_id<>?", (m.gid, uid)).fetchone()[0]
        if not body.host and not others:
            raise HTTPException(400, "Gruppen må ha minst én vert. Gjør en annen til vert først.")
        c.execute("UPDATE members SET host=? WHERE gang_id=? AND user_id=?", (int(body.host), m.gid, uid))
    return {"ok": True}


@app.delete(G + "/medlemmer/{mid}")
def remove_member(mid: int, m: Member = Depends(host)):
    """Verten fjerner et medlem. Invitasjonslenken byttes samtidig, ellers kunne personen kommet rett inn igjen."""
    with tx() as c:
        uid = member_uid(c, m.gid, mid)
        if uid is None:
            raise HTTPException(404, "Ukjent person")
        if uid == m.id:
            raise HTTPException(400, "Bruk «Forlat gruppen» for å gå ut selv.")
        leave_gang(c, m.gid, uid)
        c.execute("UPDATE gangs SET invite=? WHERE id=?", (new_token(), m.gid))
    return {"ok": True}


@app.post(G + "/forlat")
def leave(m: Member = Depends(member)):
    with tx() as c:
        leave_gang(c, m.gid, m.id)
    return {"ok": True}


@app.delete(G)
def remove_gang(m: Member = Depends(host)):
    with tx() as c:
        delete_gang(c, m.gid)
    return {"ok": True}


# ---------------------------------------------------------------- tilstand
@app.get(G + "/state")
def state(m: Member = Depends(member)):
    with reading() as c:
        pending = c.execute(_OPEN_EVENT, (m.gid,)).fetchone() is None
    if pending:   # bare første gang for en gruppe trengs skrivelåsen
        with tx() as c:
            current_event(c, m.gang)
    with reading() as c:
        ev = c.execute(_OPEN_EVENT, (m.gid,)).fetchone()
        if ev is None:
            raise HTTPException(404, "Du er ikke med i denne gruppen.")   # slettet i mellomtiden
        # Personene vises med gruppens id (member_id), aldri kontoens, så ingen kan kjenne igjen noen fra en annen gruppe
        P = lambda uid: None if uid is None else member_id(m.gid, uid)
        members = c.execute("SELECT * FROM members WHERE gang_id=? ORDER BY joined,user_id", (m.gid,)).fetchall()
        users = {P(r["user_id"]): r["name"] for r in members}
        rsvps = [{"user": P(r["user_id"]), "status": r["status"]} for r in
                 c.execute("SELECT * FROM rsvps WHERE event_id=?", (ev["id"],))]
        votes: dict[int, list[int]] = {}
        for r in c.execute("SELECT * FROM votes WHERE event_id=?", (ev["id"],)):
            votes.setdefault(r["place_id"], []).append(P(r["user_id"]))
        places = [{"id": p["id"], "name": p["name"], "lat": p["lat"], "lon": p["lon"], "address": p["address"],
                   "added_by": P(p["added_by"]), "votes": votes.get(p["id"], [])}
                  for p in c.execute("SELECT * FROM places WHERE gang_id=? ORDER BY created,id", (m.gid,))]
        rounds = [{**dict(r), "user_id": P(r["user_id"]), "logged_by": P(r["logged_by"])} for r in c.execute(
            "SELECT id,user_id,n,day,logged_by FROM rounds WHERE gang_id=? ORDER BY id DESC LIMIT 20", (m.gid,))]
        pils = {P(r["user_id"]): r["s"] for r in c.execute(
            "SELECT user_id, SUM(n) s FROM rounds WHERE gang_id=? GROUP BY user_id", (m.gid,))}
        kv = {P(r["user_id"]): r["k"] for r in c.execute(
            "SELECT r.user_id, COUNT(*) k FROM rsvps r JOIN events e ON e.id=r.event_id "
            "WHERE e.gang_id=? AND e.closed=1 AND r.status='ja' GROUP BY r.user_id", (m.gid,))}
        dvotes: dict[int, list[int]] = {}
        for r in c.execute("SELECT v.* FROM date_votes v JOIN date_options d ON d.id=v.option_id WHERE d.event_id=?", (ev["id"],)):
            dvotes.setdefault(r["option_id"], []).append(P(r["user_id"]))
        dates = [{"id": d["id"], "day": d["day"], "added_by": P(d["added_by"]), "votes": dvotes.get(d["id"], [])} for d in c.execute(
            "SELECT * FROM date_options WHERE event_id=? AND day>=? ORDER BY day", (ev["id"], today().isoformat()))]
        history = []
        for e in c.execute("SELECT * FROM events WHERE gang_id=? AND closed=1 ORDER BY day DESC,id DESC LIMIT 20", (m.gid,)).fetchall():
            ppl = [P(r["user_id"]) for r in c.execute("SELECT user_id FROM rsvps WHERE event_id=? AND status='ja'", (e["id"],))]
            history.append({"day": e["day"], "place": e["place_name"], "people": ppl})
        new, has_passkey = is_new(c, m), bool(own_keys(c, m.id))
    g = m.gang
    return {
        "me": P(m.id), "has_passkey": has_passkey, "host": m.host, "users": users,
        "gang": {"id": m.gid, "name": g["name"], "area": g["area"], "lat": g["lat"], "lon": g["lon"],
                 "cadence": g["cadence"], "open": bool(g["invite_open"])},
        "members": [{"id": P(r["user_id"]), "host": bool(r["host"]), "joined": r["joined"]} for r in members],
        "new": new, "new_span": NEW_SPAN,   # i prøvetid: nettsiden skjuler det medlemmet ikke får gjøre ennå
        "event": {"id": ev["id"], "day": ev["day"] or None, "time": ev["time"]},   # uten dato: ingen kveld er satt opp ennå
        "rsvps": rsvps, "places": places, "rounds": rounds, "dates": dates,   # dates: datoforslag, tom når dagen er bestemt
        "ledger": [{"user": uid, "pils": pils.get(uid, 0), "kvelder": kv.get(uid, 0)} for uid in users],
        "history": history,
        "retention_days": RETENTION_DAYS, "solo_days": SOLO_DAYS, "bounds": MAP_BOUNDS,
        "tiles": {"url": TILE_URL, "attribution": TILE_ATTRIBUTION},
    }


class RSVP(BaseModel):
    status: Optional[str] = None


@app.post(G + "/rsvp")
def rsvp(body: RSVP, m: Member = Depends(member)):
    if body.status not in (None, "ja", "kanskje", "nei"):
        raise HTTPException(400, "Ugyldig status")
    with tx() as c:
        ev = current_event(c, m.gang)
        c.execute("DELETE FROM rsvps WHERE event_id=? AND user_id=?", (ev["id"], m.id))
        if body.status:
            c.execute("INSERT INTO rsvps VALUES(?,?,?)", (ev["id"], m.id, body.status))
    return {"ok": True}


class EventIn(BaseModel):
    day: date
    time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")


@app.post(G + "/event")
def set_event(body: EventIn, m: Member = Depends(member)):
    if body.day > today() + timedelta(days=MAX_AHEAD_DAYS):
        raise HTTPException(400, "Datoen kan være høyst ett år fram i tid.")
    with tx() as c:
        not_for_new(c, m, "flytte kvelden")
        ev = current_event(c, m.gang)
        day_limit(m, "move")
        c.execute("UPDATE events SET day=?, time=? WHERE id=?", (body.day.isoformat(), body.time, ev["id"]))
    return {"ok": True}


@app.post(G + "/event/close")
def close_event(m: Member = Depends(member)):
    with tx() as c:
        not_for_new(c, m, "avslutte kvelden")
        ev = current_event(c, m.gang)
        if not ev["day"]:
            raise HTTPException(400, "Kvelden har ingen dato ennå. Velg en dato først.")
        day_limit(m, "close")
        lead = leading_place(c, ev["id"])
        c.execute("UPDATE events SET closed=1, place_name=? WHERE id=?", (lead["name"] if lead else None, ev["id"]))
        drop_dates(c, "SELECT ?", ev["id"])
        ja = c.execute("SELECT COUNT(*) FROM rsvps WHERE event_id=? AND status='ja'", (ev["id"],)).fetchone()[0]
        if ja >= TOTALS_MIN_JA:
            bump(c, "total_evenings")
            if c.execute("UPDATE gangs SET counted=1 WHERE id=? AND counted=0", (m.gid,)).rowcount:
                bump(c, "total_gangs")
        if m.gang["cadence"] == NO_RHYTHM:
            nxt = ""   # ingen fast rytme: neste kveld får dato når noen velger en
        else:   # neste kveld etter den som avsluttes, men aldri tilbake i tid om appen har stått urørt en stund
            nxt = next_day(max(date.fromisoformat(ev["day"]), today() - timedelta(days=1)), parse_cadence(m.gang["cadence"])).isoformat()
        c.execute("INSERT INTO events(gang_id,day,time) VALUES(?,?,?)", (m.gid, nxt, ev["time"]))
    return {"ok": True}


def leading_place(c: sqlite3.Connection, event_id: int) -> Optional[sqlite3.Row]:
    """Stedet med flest stemmer. Står det likt, vinner det som ble foreslått først."""
    return c.execute("SELECT p.name, p.address, COUNT(*) n FROM votes v JOIN places p ON p.id=v.place_id "
                     "WHERE v.event_id=? GROUP BY p.id ORDER BY n DESC, p.created LIMIT 1", (event_id,)).fetchone()


# ---------------------------------------------------------------- kalender
# «Legg i kalenderen»: kvelden som en .ics-fil, som Apple Kalender, Outlook og de fleste andre åpner, og som en ferdig
# utfylt lenke til Google Kalender, siden Google-appen på Android ikke åpner .ics-filer. Ingenting må spikres først:
# stedet med flest stemmer blir med, ellers stedet gruppen holder til, og avtalen har en lenke tilbake til gruppen.
CALENDAR_HOURS = 3   # kvelden har ingen sluttid, men kalenderen trenger en
CALENDAR_TITLES = {"sharepint": "🍻 Pils med {}", "lonningssaft": "🥤 Lønningssaft med {}"}


def calendar_event(m: Member, tema: str) -> dict:
    brand = tema if tema in CALENDAR_TITLES else BRAND
    with reading() as c:
        ev = c.execute(_OPEN_EVENT, (m.gid,)).fetchone()
        if ev is None or not ev["day"]:
            raise HTTPException(409, "Kvelden har ingen dato ennå.")
        if c.execute("SELECT 1 FROM date_options WHERE event_id=? AND day>=? LIMIT 1", (ev["id"], today().isoformat())).fetchone():
            raise HTTPException(409, "Gjengen stemmer på dato. Legg kvelden i kalenderen når dagen er valgt.")
        lead = leading_place(c, ev["id"])
    try:
        start = datetime.strptime(f"{ev['day']} {ev['time']}", "%Y-%m-%d %H:%M").replace(tzinfo=OSLO)
    except ValueError:
        raise HTTPException(409, "Klokkeslettet for kvelden er ugyldig. Sett det på nytt.")
    link = f"{ORIGIN}/gruppe/{m.gid}"
    about = f"Flest stemmer så langt: {lead['name']}." if lead else "Stedet er ikke bestemt ennå."
    return {"id": ev["id"], "brand": brand, "start": start, "end": start + timedelta(hours=CALENDAR_HOURS),
            "title": CALENDAR_TITLES[brand].format(m.gang["name"]), "decided": lead is not None,
            "location": ", ".join(x for x in (lead["name"], lead["address"]) if x) if lead else m.gang["area"],
            "details": f"{about}\nSe hvem som kommer, og om noe er endret: {link}", "url": link}


def ics_text(s: str) -> str:
    """Tekst i en .ics-fil: bakstrek, semikolon, komma og linjeskift skrives med bakstrek foran."""
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")


def ics_line(line: str) -> str:
    """En linje i en .ics-fil er høyst 75 byte. Lengre linjer brettes med linjeskift og mellomrom, uten å dele et tegn."""
    parts, cur, room = [], "", 75
    for ch in line:
        if len((cur + ch).encode()) > room:
            parts.append(cur)
            cur, room = "", 74   # mellomrommet først på neste linje teller med
        cur += ch
    return "\r\n ".join(parts + [cur])


@app.get(G + "/kalender")
def calendar_links(tema: str = "", m: Member = Depends(member)):
    e = calendar_event(m, tema)
    wall = lambda t: t.strftime("%Y%m%dT%H%M%S")   # norsk tid; Google får tidssonen i ctz
    google = "https://calendar.google.com/calendar/render?" + urlencode({
        "action": "TEMPLATE", "text": e["title"], "dates": f"{wall(e['start'])}/{wall(e['end'])}", "ctz": "Europe/Oslo",
        "details": e["details"], "location": e["location"]})
    return {"location": e["location"], "decided": e["decided"], "google": google,
            "ics": f"/api/gruppe/{m.gid}/kalender.ics?tema={e['brand']}"}


@app.get(G + "/kalender.ics")
def calendar_file(tema: str = "", m: Member = Depends(member)):
    e = calendar_event(m, tema)
    utc = lambda t: t.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    now = datetime.now(timezone.utc)
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:-//{RP_NAME}//NO", "CALSCALE:GREGORIAN", "METHOD:PUBLISH", "BEGIN:VEVENT",
             # Samme UID hver gang og et høyere SEQUENCE: kalendere som kjenner igjen avtalen, oppdaterer den i stedet for å lage en ny
             f"UID:kveld-{e['id']}@{DOMAIN}", f"SEQUENCE:{int(now.timestamp()) - 1735689600}", f"DTSTAMP:{utc(now)}",
             f"DTSTART:{utc(e['start'])}", f"DTEND:{utc(e['end'])}", f"SUMMARY:{ics_text(e['title'])}",
             f"LOCATION:{ics_text(e['location'])}", f"DESCRIPTION:{ics_text(e['details'])}", f"URL:{e['url']}",
             "END:VEVENT", "END:VCALENDAR"]
    # inline: Safari på iPhone viser da kalenderens «Legg til» i stedet for å lagre filen. Andre nettlesere laster den ned.
    return Response("".join(ics_line(x) + "\r\n" for x in lines), media_type="text/calendar; charset=utf-8",
                    headers={"Content-Disposition": f'inline; filename="{e["brand"]}-{e["start"]:%Y-%m-%d}.ics"'})


# ---------------------------------------------------------------- datoforslag
# Valgfritt: er dagen usikker, kan gjengen foreslå flere datoer og si hvilke som passer. Den som kan flytte kvelden,
# velger til slutt én. Da blir de som sa at dagen passet, meldt på, og forslagene forsvinner.
MAX_DATES = 5


class DateIn(BaseModel):
    day: date


class FitsIn(BaseModel):
    fits: bool


def date_option(c: sqlite3.Connection, m: Member, oid: int) -> sqlite3.Row:
    """Forslaget, men bare hvis det hører til den åpne kvelden i denne gruppen."""
    o = c.execute("SELECT o.* FROM date_options o JOIN events e ON e.id=o.event_id "
                  "WHERE o.id=? AND e.gang_id=? AND e.closed=0", (oid, m.gid)).fetchone()
    if o is None:
        raise HTTPException(404, "Finnes ikke")
    return o


@app.post(G + "/dates")
def add_date(body: DateIn, m: Member = Depends(member)):
    day, now = body.day.isoformat(), today().isoformat()
    if day < now:
        raise HTTPException(400, "Velg en dag fra i dag og framover.")
    if body.day > today() + timedelta(days=MAX_AHEAD_DAYS):
        raise HTTPException(400, "Datoen kan være høyst ett år fram i tid.")
    with tx() as c:
        not_for_new(c, m, "foreslå datoer")
        ev = current_event(c, m.gang)
        days = {r["day"] for r in c.execute("SELECT day FROM date_options WHERE event_id=? AND day>=?", (ev["id"], now))}
        if day in days:
            raise HTTPException(409, "Den datoen er allerede foreslått.")
        # Første forslag: datoen som står nå, blir med. De som har sagt at de kommer, har sagt at den passer.
        seed = not days and ev["day"] and ev["day"] >= now and ev["day"] != day
        if len(days) + 1 + bool(seed) > MAX_DATES:
            raise HTTPException(400, f"Det kan være høyst {MAX_DATES} datoforslag. Fjern ett først.")
        day_limit(m, "move")
        add = lambda d: c.execute("INSERT INTO date_options(event_id,day,added_by,created) VALUES(?,?,?,?)",
                                  (ev["id"], d, m.id, int(time.time()))).lastrowid
        if seed:
            first = add(ev["day"])
            c.execute("INSERT INTO date_votes SELECT ?, user_id FROM rsvps WHERE event_id=? AND status='ja'", (first, ev["id"]))
        oid = add(day)
    return {"id": oid}


@app.post(G + "/dates/{oid}/vote")
def vote_date(oid: int, body: FitsIn, m: Member = Depends(member)):
    with tx() as c:
        if date_option(c, m, oid)["day"] < today().isoformat():
            raise HTTPException(400, "Den dagen har vært.")
        c.execute("DELETE FROM date_votes WHERE option_id=? AND user_id=?", (oid, m.id))
        if body.fits:
            c.execute("INSERT INTO date_votes VALUES(?,?)", (oid, m.id))
    return {"ok": True}


@app.delete(G + "/dates/{oid}")
def delete_date(oid: int, m: Member = Depends(member)):
    with tx() as c:
        o = date_option(c, m, oid)
        if o["added_by"] not in (None, m.id) and not m.host:   # None: den som foreslo datoen, er ikke med lenger
            raise HTTPException(403, "Bare den som foreslo datoen, og verten, kan fjerne den.")
        c.execute("DELETE FROM date_votes WHERE option_id=?", (oid,))
        c.execute("DELETE FROM date_options WHERE id=?", (oid,))
    return {"ok": True}


@app.post(G + "/dates/{oid}/choose")
def choose_date(oid: int, m: Member = Depends(member)):
    with tx() as c:
        not_for_new(c, m, "velge dato")
        o = date_option(c, m, oid)
        if o["day"] < today().isoformat():
            raise HTTPException(400, "Den dagen har vært. Velg en annen.")
        day_limit(m, "move")
        ev = o["event_id"]
        fits = {r["user_id"] for r in c.execute("SELECT user_id FROM date_votes WHERE option_id=?", (oid,))}
        voted = {r["user_id"] for r in c.execute(
            "SELECT DISTINCT v.user_id FROM date_votes v JOIN date_options d ON d.id=v.option_id WHERE d.event_id=?", (ev,))}
        # De som sa at dagen passet, er meldt på. De som svarte, men ikke på denne dagen, svarer på nytt.
        # De som ikke svarte på datoene, beholder det de hadde svart, som når kvelden flyttes.
        for uid in voted:
            c.execute("DELETE FROM rsvps WHERE event_id=? AND user_id=?", (ev, uid))
            if uid in fits:
                c.execute("INSERT INTO rsvps VALUES(?,?,'ja')", (ev, uid))
        c.execute("UPDATE events SET day=? WHERE id=?", (o["day"], ev))
        drop_dates(c, "SELECT ?", ev)
    return {"day": o["day"], "joined": len(fits)}


class PlaceIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    lat: Optional[float] = Field(None, ge=-90, le=90)
    lon: Optional[float] = Field(None, ge=-180, le=180)
    osm: Optional[str] = Field(None, max_length=40)
    address: Optional[str] = Field(None, max_length=120)


@app.post(G + "/places")
def add_place(body: PlaceIn, m: Member = Depends(member)):
    if (body.lat is None) != (body.lon is None) or (body.lat is not None and not in_norway(body.lat, body.lon)):
        raise HTTPException(400, "Stedet må ligge i Norge.")
    name, address = clean_name(body.name), clean_name(body.address or "") or None
    key = name_key(name)
    if not key:
        raise HTTPException(400, "Skriv inn et navn på stedet.")
    with tx() as c:
        # Sammenlignes som navn på folk. SQLite sin lower() kan bare A–Z, så «ØLHALLEN» og «Ølhallen» slapp gjennom.
        if any(name_key(p["name"]) == key or (body.osm and p["osm"] == body.osm)
               for p in c.execute("SELECT name,osm FROM places WHERE gang_id=?", (m.gid,))):
            raise HTTPException(409, "Det stedet er allerede foreslått.")
        if c.execute("SELECT COUNT(*) FROM places WHERE gang_id=?", (m.gid,)).fetchone()[0] >= MAX_PLACES:
            raise HTTPException(400, "Det er for mange forslag. Fjern noen først.")
        if is_new(c, m):
            day_limit(m, "place", NEW_PLACES, f"Nye medlemmer kan foreslå {NEW_PLACES} steder {NEW_SPAN}.")
        else:
            day_limit(m, "place")
        pid = c.execute("INSERT INTO places(gang_id,name,lat,lon,osm,address,added_by,created) VALUES(?,?,?,?,?,?,?,?)",
                        (m.gid, name, body.lat, body.lon, body.osm, address, m.id, int(time.time()))).lastrowid
    return {"id": pid}


@app.delete(G + "/places/{pid}")
def delete_place(pid: int, m: Member = Depends(member)):
    with tx() as c:
        p = c.execute("SELECT * FROM places WHERE id=? AND gang_id=?", (pid, m.gid)).fetchone()
        if not p:
            raise HTTPException(404, "Finnes ikke")
        if p["added_by"] not in (None, m.id) and not m.host:   # None: den som foreslo stedet, er ikke med lenger
            raise HTTPException(403, "Bare den som foreslo stedet, og verten, kan fjerne det.")
        c.execute("DELETE FROM votes WHERE place_id=?", (pid,))
        c.execute("DELETE FROM places WHERE id=?", (pid,))
    return {"ok": True}


class VoteIn(BaseModel):
    place_id: Optional[int] = None


@app.post(G + "/vote")
def vote(body: VoteIn, m: Member = Depends(member)):
    with tx() as c:
        ev = current_event(c, m.gang)
        c.execute("DELETE FROM votes WHERE event_id=? AND user_id=?", (ev["id"], m.id))
        if body.place_id is not None:
            if not c.execute("SELECT 1 FROM places WHERE id=? AND gang_id=?", (body.place_id, m.gid)).fetchone():
                raise HTTPException(404, "Ukjent sted")
            c.execute("INSERT INTO votes VALUES(?,?,?)", (ev["id"], m.id, body.place_id))
    return {"ok": True}


class RoundIn(BaseModel):
    user_id: int
    n: int = Field(ge=1, le=30)


@app.post(G + "/rounds")
def add_round(body: RoundIn, m: Member = Depends(member)):
    with tx() as c:
        uid = member_uid(c, m.gid, body.user_id)   # gruppens id for personen, ikke kontoens
        if uid is None:
            raise HTTPException(404, "Ukjent person")
        if uid != m.id:
            not_for_new(c, m, "logge runder på andre")
        day_limit(m, "round")
        rid = c.execute("INSERT INTO rounds(gang_id,user_id,n,day,logged_by,created) VALUES(?,?,?,?,?,?)",
                        (m.gid, uid, body.n, today().isoformat(), m.id, int(time.time()))).lastrowid
    return {"id": rid}


@app.delete(G + "/rounds/{rid}")
def delete_round(rid: int, m: Member = Depends(member)):
    with tx() as c:
        r = c.execute("SELECT * FROM rounds WHERE id=? AND gang_id=?", (rid, m.gid)).fetchone()
        if not r:
            raise HTTPException(404, "Finnes ikke")
        if r["logged_by"] != m.id and not m.host:
            raise HTTPException(403, "Bare den som logget runden, og verten, kan angre den.")
        c.execute("DELETE FROM rounds WHERE id=?", (rid,))
    return {"ok": True}


# ---------------------------------------------------------------- administrasjon
# Administratoren driver tjenesten og ser tall og en liste over grupper, men ikke innholdet i dem.
def require_admin(user=Depends(current_user)) -> sqlite3.Row:
    if not user["is_admin"]:
        raise HTTPException(403, "Bare for administrator.")
    return user


class ClaimIn(BaseModel):
    token: str = Field(max_length=200)


@app.post("/api/admin/claim")
def admin_claim(body: ClaimIn, request: Request, user=Depends(current_user)):
    bad = "admin:" + limit_key(request)
    if len(recent(bad, 3600)) >= 5:
        raise HTTPException(429, SLOW_DOWN, headers={"Retry-After": "3600"})
    if not ADMIN_TOKEN or not secrets.compare_digest(body.token.encode(), ADMIN_TOKEN.encode()):
        hit(bad)
        raise HTTPException(403, "Ugyldig administratorlenke.")
    with tx() as c:
        c.execute("UPDATE users SET is_admin=1 WHERE id=?", (user["id"],))
    log.warning("Bruker %s er nå administrator", user["id"])
    return {"ok": True}


@app.get("/api/admin")
def admin_overview(admin=Depends(require_admin)):
    return overview()


def overview() -> dict:
    """Tall og gruppeliste. Brukes både av fanen «Admin» og av manage.py på maskinen."""
    now = int(time.time())
    month, day = now - 30 * 86400, now - 86400
    with reading() as c:
        one = lambda q, *a: c.execute(q, a).fetchone()[0]
        closed = one("SELECT COUNT(*) FROM events WHERE closed=1")
        came = one("SELECT COUNT(*) FROM rsvps r JOIN events e ON e.id=r.event_id WHERE e.closed=1 AND r.status='ja'")
        stats = {
            "signup_open": signup_open(c),
            "gangs": one("SELECT COUNT(*) FROM gangs"), "max_gangs": MAX_GANGS,
            "gangs_active_30": one("SELECT COUNT(*) FROM gangs WHERE last_active>?", month),
            "gangs_new_day": one("SELECT COUNT(*) FROM gangs WHERE created>?", day), "max_new_gangs_day": MAX_NEW_GANGS_PER_DAY,
            "users": one("SELECT COUNT(*) FROM users"), "max_users": MAX_USERS,
            "active_30": one("SELECT COUNT(*) FROM users WHERE last_seen>?", month),
            "new_day": one("SELECT COUNT(*) FROM users WHERE created>?", day), "max_new_day": MAX_NEW_PER_DAY,
            "passkeys": one("SELECT COUNT(DISTINCT user_id) FROM credentials"),
            "events": closed, "avg_attendance": round(came / closed, 1) if closed else 0,
            "total_evenings": totals(c)["evenings"], "total_gangs": totals(c)["gangs"], "totals_from": TOTALS_FROM,
            "places_updated": int(steder.loaded_at) or None,
            "retention_days": RETENTION_DAYS,
        }
        gangs = [dict(r) for r in c.execute(
            "SELECT g.id,g.name,g.area,g.created,g.last_active,(SELECT COUNT(*) FROM members m WHERE m.gang_id=g.id) members "
            "FROM gangs g ORDER BY g.created DESC LIMIT 200")]
    return {"stats": stats, "gangs": gangs}


@app.delete("/api/admin/grupper/{gid}")
def admin_delete_gang(gid: int, admin=Depends(require_admin)):
    with tx() as c:
        if not c.execute("SELECT 1 FROM gangs WHERE id=?", (gid,)).fetchone():
            raise HTTPException(404, "Finnes ikke")
        delete_gang(c, gid)
    log.warning("Administrator %s slettet gruppe %s", admin["id"], gid)
    return {"ok": True}


# ---------------------------------------------------------------- kartsøk (lokalt stedsregister)
@app.get("/api/bars")
def bars(lat: float, lon: float, radius: int = 1200, user=Depends(current_user)):
    if not in_norway(lat, lon):
        raise HTTPException(400, "Kartsøket fungerer bare i Norge.")
    if not allow(f"bars:{user['id']}", 60, 60):
        raise HTTPException(429, SLOW_DOWN, headers={"Retry-After": "60"})
    if not steder.ready:
        raise HTTPException(503, "Stedslisten hentes for første gang. Prøv igjen om noen minutter.")
    return steder.bars(lat, lon, max(200, min(radius, 3000)))


# ---------------------------------------------------------------- statiske filer
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/healthz")
def healthz():
    return {"ok": True}


# Tittel og beskrivelse er det søkemotorene legger mest vekt på, så de bruker ordene folk søker på.
# Rytmen som står klar (lønningsdag eller fredag) kommer først.
_PILS = "lønningspils, fredagspils" if PAYDAY is not None else "fredagspils, lønningspils"
DESCRIPTIONS = {
    "sharepint": f"Gratis app for {_PILS} og afterwork med gjengen. Meld dere på, stem på sted, se hvem som står for tur "
                 "til å spandere, og ta fram drikkeleker. Uten reklame.",
    "lonningssaft": "Gratis app for sosiale kvelder med gjengen på lønningsdagen. Meld dere på, stem på sted, "
                    "hold regnskap over rundene og ta fram leker. Uten reklame.",
}
_html = (STATIC / "index.html").read_text(encoding="utf-8")


def versioned(page: str) -> str:
    """Gir skript og stilark et versjonsnummer i adressen. Cloudflare lar nettleseren gjemme statiske filer i
    fire timer uansett hva appen sier, så uten dette kan en ny side få et gammelt skript etter en publisering."""
    def stamp(m: re.Match) -> str:
        path = STATIC / m.group(2).removeprefix("/static/")
        if not path.is_file():
            return m.group(0)
        return f'{m.group(1)}="{m.group(2)}?v={hashlib.sha256(path.read_bytes()).hexdigest()[:10]}"'
    return re.sub(r'(src|href)="(/static/[^"?]+\.(?:js|css))"', stamp, page)


def about_html(note: str, source: str, donate: str) -> str:
    """Linja nederst på forsiden: fri tekst, lenke til kildekoden og kaffelenke. Hver del vises bare hvis den er satt."""
    def link(url: str, text: str) -> str:
        return f'<a href="{html.escape(url, quote=True)}" rel="noopener noreferrer">{text}</a>'
    parts = [html.escape(note)] if note else []
    if source:
        parts.append(link(source, "Kildekoden er åpen") + ", så du kan se selv hva den gjør.")
    if donate:
        parts.append("Liker du tjenesten? " + link(donate, "Spander en kaffe") + ", så går den til strømregningen.")
    return f'<p class="about">{" ".join(parts)}</p>' if parts else ""


ABOUT_HTML = about_html(ABOUT_NOTE, SOURCE_URL, DONATE_URL)


def privacy_html() -> str:
    """/personvern. Fristene og kontaktadressen hentes fra innstillingene, så teksten alltid stemmer med det appen gjør."""
    e = lambda t: html.escape(t, quote=True)
    # Adressen skrives med ord, så roboter som leter etter e-postadresser, ikke finner den. kontakt.js gjør den om til en lenke.
    contact = (f'<span id="kontakt">{e(PRIVACY_EMAIL.replace(".", " (punktum) ").replace("@", " (krøllalfa) "))}</span>' if PRIVACY_EMAIL
               else "<strong>kontaktadressen er ikke lagt inn ennå</strong>")
    keep = "12 måneder" if RETENTION_DAYS == 365 else f"{RETENTION_DAYS} dager"
    page = (STATIC / "personvern.html").read_text(encoding="utf-8")
    for key, value in {"brand": BRAND, "app": e(RP_NAME), "who": e(PRIVACY_NAME) or "Den som driver tjenesten",
                       "contact": contact, "keep": keep, "solo": str(SOLO_DAYS), "session": str(SESSION_DAYS), "tiles": e(_tile.netloc)}.items():
        page = page.replace("{{" + key + "}}", value)
    return page


PRIVACY_HTML = versioned(privacy_html())
TAGLINES = {"sharepint": "Del dokumenter? Nei, del en pint.", "lonningssaft": "Lønningspils? Nei, lønningssaft."}
TITLES = {"sharepint": f"planlegg {_PILS.split(',')[0]} og afterwork med gjengen", "lonningssaft": "planlegg sosiale kvelder med gjengen"}
TITLE = f"{RP_NAME} – {TITLES[BRAND]}"


def seo_html() -> str:
    """Det søkemotorer og lenkeforhåndsvisninger (Slack, Teams, Discord) leser: kanonisk adresse og Open Graph."""
    e = lambda s: html.escape(s, quote=True)
    return "\n".join([
        f'<link rel="canonical" href="{e(ORIGIN)}/">',
        '<meta property="og:type" content="website">',
        f'<meta property="og:site_name" content="{e(RP_NAME)}">',
        f'<meta property="og:title" content="{e(TITLE)}">',
        f'<meta property="og:description" content="{e(DESCRIPTIONS[BRAND])}">',
        f'<meta property="og:url" content="{e(ORIGIN)}/">',
        '<meta property="og:locale" content="nb_NO">',
        # Bildet vises når lenken deles i Messenger, Slack, Teams og Discord. Det ligger under /static, som er åpent fra utlandet.
        f'<meta property="og:image" content="{e(ORIGIN)}/static/og-{BRAND}.png">',
        '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
        f'<meta property="og:image:alt" content="{e(RP_NAME)}: {e(TAGLINES[BRAND])}">',
        '<meta name="twitter:card" content="summary_large_image">',
    ])


INDEX_HTML = versioned(
    _html.replace('<html lang="nb">',
                  f'<html lang="nb" data-brand="{BRAND}" data-cadence="{"weekly" if PAYDAY is None else "monthly"}">', 1)
    .replace("<title>SharePint</title>", f"<title>{html.escape(TITLE)}</title>", 1)
    .replace("<!--seo-->", seo_html(), 1)
    .replace('content="SharePint – fredagspils med gjengen. Del dokumenter? Nei, del en pint."',
             f'content="{DESCRIPTIONS[BRAND]}"', 1)
    .replace('href="/static/favicon.svg"', f'href="/static/favicon-{BRAND}.svg"', 1)
    .replace("<!--about-->", ABOUT_HTML, 1)
    .replace("<!--lekelenke-->", f'<a href="{LEKE_PATHS[0]}">{lekesider.hub(BRAND)["name"]}</a> · ', 1)
    .replace("<!--lekedata-->", lekesider.data_script(LEKER), 1)
)
LEKE_HTML = {p: versioned(h) for p, h in lekesider.pages(LEKER, brand=BRAND, app=RP_NAME, origin=ORIGIN).items()}


# Bare disse søkemotorene får indeksere, og bare forsiden. Invitasjons- og adminsidene er samme enkeltside og
# holdes utenfor. Dette er en beskjed til roboter som følger reglene, ikke en sperre.
SEARCH_BOTS = ["Googlebot", "Bingbot", "DuckDuckBot"]
# Henter bare tittel og beskrivelse når noen limer inn en lenke i en samtale. De indekserer ikke.
PREVIEW_BOTS = ["Slackbot", "Discordbot", "Twitterbot", "facebookexternalhit", "LinkedInBot"]
# Forsiden spør /api/me og /api/config når den lastes. Får ikke Google hente dem, viser siden en feil i Googles kopi.
# Begge svarer bare «ikke logget inn» eller offentlige innstillinger, og alt under /api/ sendes med noindex.
ROBOTS_TXT = "".join(f"User-agent: {b}\n" for b in SEARCH_BOTS + PREVIEW_BOTS) + f"""Allow: /api/me
Allow: /api/config
Disallow: /api/
Disallow: /admin
Disallow: /bli-med
Disallow: /enhet
Disallow: /start
Disallow: /gruppe/

User-agent: *
Disallow: /

Sitemap: {ORIGIN}/sitemap.xml
"""
SITEMAP_XML = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
""" + "".join(f"  <url><loc>{html.escape(ORIGIN + p)}</loc></url>\n" for p in ["/", *LEKE_PATHS]) + "</urlset>\n"
PAGES = {"bli-med", "enhet", "admin", "start"}


@app.get("/robots.txt")
def robots():
    return PlainTextResponse(ROBOTS_TXT)


@app.get("/sitemap.xml")
def sitemap():
    return Response(SITEMAP_XML, media_type="application/xml")


def security_txt() -> Optional[str]:
    """/.well-known/security.txt (RFC 9116): hvor sikkerhetsfeil meldes. Utløpsdatoen regnes ut ved hvert kall, så
    fila aldri går ut på dato. Innholdet kommer fra innstillingene og er derfor alltid riktig."""
    if not SECURITY_CONTACT:
        return None
    expires = (datetime.now(timezone.utc) + timedelta(days=364)).strftime("%Y-%m-%dT00:00:00Z")
    lines = [f"Contact: {SECURITY_CONTACT}", f"Expires: {expires}"]
    if SECURITY_POLICY:
        lines.append(f"Policy: {SECURITY_POLICY}")
    lines += ["Preferred-Languages: nb, en", f"Canonical: {ORIGIN}{SECURITY_TXT_PATH}"]
    return "\n".join(lines) + "\n"


@app.get(SECURITY_TXT_PATH)
def security():
    body = security_txt()
    return PlainTextResponse(body) if body else HTMLResponse(INDEX_HTML, status_code=404, headers=NOINDEX)


@app.get("/personvern")
def privacy():
    return HTMLResponse(PRIVACY_HTML)


@app.get(LEKE_PATHS[0])
def games_hub():
    return HTMLResponse(LEKE_HTML[LEKE_PATHS[0]])


@app.get(LEKE_PATHS[0] + "/{slug}")
def game_page(slug: str):
    page = LEKE_HTML.get(f"{LEKE_PATHS[0]}/{slug}")
    return HTMLResponse(page) if page else HTMLResponse(INDEX_HTML, status_code=404, headers=NOINDEX)


@app.get("/{path:path}")
def spa(path: str):
    # Alle sider (/, /start, /bli-med, /enhet, /admin og /gruppe/<id>) er samme enkeltside, med valgt tema satt på <html>
    if path == "":
        return HTMLResponse(INDEX_HTML)
    if "/" + path.rstrip("/") in LEKE_HTML:   # /drikkeleker/ → /drikkeleker, så hver side bare har én adresse
        return RedirectResponse("/" + path.rstrip("/"), status_code=301)
    # Ukjente adresser får 404, så de ikke ser ut som ekte sider for søkemotorer
    return HTMLResponse(INDEX_HTML, status_code=200 if path.rstrip("/") in PAGES or re.fullmatch(r"gruppe/\d+/?", path) else 404, headers=NOINDEX)
