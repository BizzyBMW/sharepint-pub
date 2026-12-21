"""Lokalt stedsregister: serveringssteder og stedsnavn i Norge, hentet fra OpenStreetMap.

Hele landet hentes med to spørringer i uka og lagres i en egen SQLite-fil. Alle søk går mot den.
De åpne Overpass-tjenerne er en dugnad og skal ikke være motoren i en app for folk flest, så
brukernes søk sendes aldri dit. Da virker kartsøket også når tjenerne er nede.
"""
from __future__ import annotations

import asyncio
import logging
import math
import sqlite3
import time
from pathlib import Path

import httpx

log = logging.getLogger("sharepint.steder")

MAX_AGE = 7 * 86400
MIN_BARS, MIN_AREAS = 1000, 500   # færre treff enn dette betyr at svaret er ufullstendig

# Brukes til registeret er hentet for første gang, så det går an å starte en gruppe med en gang
BYER = [
    ("Oslo", 59.9133, 10.7389), ("Bergen", 60.3943, 5.3259), ("Trondheim", 63.4305, 10.3952),
    ("Stavanger", 58.9700, 5.7331), ("Kristiansand", 58.1462, 7.9957), ("Tromsø", 69.6517, 18.9559),
    ("Drammen", 59.7440, 10.2045), ("Fredrikstad", 59.2053, 10.9530), ("Sandnes", 58.8517, 5.7361),
    ("Ålesund", 62.4722, 6.1549), ("Bodø", 67.2827, 14.3751), ("Tønsberg", 59.2675, 10.4076),
    ("Sandefjord", 59.1313, 10.2166), ("Haugesund", 59.4136, 5.2680), ("Skien", 59.2096, 9.6090),
    ("Moss", 59.4340, 10.6577), ("Arendal", 58.4615, 8.7722), ("Hamar", 60.7945, 11.0680),
    ("Lillehammer", 61.1153, 10.4662), ("Gjøvik", 60.7954, 10.6916), ("Molde", 62.7375, 7.1591),
    ("Harstad", 68.7986, 16.5415), ("Alta", 69.9689, 23.2716), ("Kongsberg", 59.6689, 9.6502),
    ("Lillestrøm", 59.9560, 11.0493), ("Longyearbyen", 78.2232, 15.6267),
]
RANK = {"city": 0, "town": 1, "borough": 2, "suburb": 2, "village": 3}

SCHEMA = """
CREATE TABLE IF NOT EXISTS steder(osm TEXT PRIMARY KEY, name TEXT NOT NULL, lat REAL NOT NULL, lon REAL NOT NULL, kind TEXT, address TEXT, hours TEXT);
CREATE INDEX IF NOT EXISTS steder_pos ON steder(lat, lon);
CREATE TABLE IF NOT EXISTS omrader(name TEXT NOT NULL, key TEXT NOT NULL, lat REAL NOT NULL, lon REAL NOT NULL, rank INTEGER NOT NULL, pop INTEGER NOT NULL, near TEXT);
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


def distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Avstand i meter (haversine)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 12742000 * math.asin(math.sqrt(a))


def parse_bars(elements: list) -> list[tuple]:
    out = {}
    for e in elements:
        t = e.get("tags", {})
        lat = e.get("lat") or e.get("center", {}).get("lat")
        lon = e.get("lon") or e.get("center", {}).get("lon")
        if not t.get("name") or lat is None or lon is None:
            continue
        addr = " ".join(x for x in [t.get("addr:street"), t.get("addr:housenumber")] if x)
        osm = f'{e["type"][0]}{e["id"]}'
        out[osm] = (osm, t["name"][:60], lat, lon, t.get("amenity"), addr[:120] or None,
                    (t.get("opening_hours") or "")[:80] or None)
    return list(out.values())


def parse_areas(elements: list) -> list[tuple]:
    rows, towns = [], []
    for e in elements:
        t = e.get("tags", {})
        name, rank = t.get("name:no") or t.get("name:nb") or t.get("name"), RANK.get(t.get("place"))
        if not name or rank is None or "lat" not in e:
            continue
        # Søket treffer alle navn stedet har, også samiske og kvenske
        names = {n.strip().casefold() for k in ("name", "name:no", "name:nb", "name:nn", "name:se", "name:fkv", "alt_name")
                 for part in t.get(k, "").split(";") for n in part.replace(" - ", "/").split("/") if n.strip()}
        pop = t.get("population", "").replace(" ", "")
        rows.append((name[:60], "|" + "|".join(sorted(names)) + "|", e["lat"], e["lon"], rank, int(pop) if pop.isdigit() else 0))
        if rank <= 1:
            towns.append((name[:60], e["lat"], e["lon"]))
    out = []
    for name, key, lat, lon, rank, pop in rows:
        # Mange steder heter det samme (Nes, Vik). Nærmeste by skiller dem i listen.
        near = min(towns, key=lambda b: distance(lat, lon, b[1], b[2]))[0] if rank > 1 and towns else None
        out.append((name, key, lat, lon, rank, pop, near if near != name else None))
    return out


class PlaceIndex:
    def __init__(self, path: Path, types: list[str], urls: list[str], user_agent: str):
        self.path, self.types, self.urls, self.user_agent = path, types, urls, user_agent
        path.parent.mkdir(parents=True, exist_ok=True)
        c = self._connect()
        try:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript(SCHEMA)
        finally:
            c.close()
        self._read_meta()

    def _read_meta(self) -> None:
        c = self._connect()
        try:
            meta = {r["key"]: r["value"] for r in c.execute("SELECT * FROM meta")}
        finally:
            c.close()
        self.loaded_at = float(meta.get("loaded_at", 0))
        self.loaded_types = meta.get("types", "")

    def _connect(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.path, isolation_level=None, check_same_thread=False)
        c.row_factory = sqlite3.Row
        return c

    @property
    def ready(self) -> bool:
        if not self.loaded_at:   # kan være hentet av «manage.py steder» i mellomtiden
            self._read_meta()
        return self.loaded_at > 0

    @property
    def stale(self) -> bool:
        return time.time() - self.loaded_at > MAX_AGE or self.loaded_types != ",".join(self.types)

    # ------------------------------------------------------------ søk
    def bars(self, lat: float, lon: float, radius: int, limit: int = 150) -> list[dict]:
        dlat = radius / 111000
        dlon = radius / (111000 * max(0.1, math.cos(math.radians(lat))))
        c = self._connect()
        try:
            rows = c.execute("SELECT * FROM steder WHERE lat BETWEEN ? AND ? AND lon BETWEEN ? AND ?",
                             (lat - dlat, lat + dlat, lon - dlon, lon + dlon)).fetchall()
        finally:
            c.close()
        hits = [(distance(lat, lon, r["lat"], r["lon"]), r) for r in rows]
        hits = sorted((h for h in hits if h[0] <= radius), key=lambda h: h[0])[:limit]
        return [dict(r) for _, r in hits]

    def areas(self, q: str, limit: int = 8) -> list[dict]:
        key = " ".join(q.split()).casefold().replace("|", "")
        if not key:
            return []
        if not self.ready:
            return [{"name": n, "near": None, "lat": la, "lon": lo} for n, la, lo in BYER if n.casefold().startswith(key)][:limit]
        like = key.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        c = self._connect()
        try:
            rows = c.execute(
                "SELECT name,near,lat,lon FROM omrader WHERE key LIKE ? ESCAPE '\\' "
                "ORDER BY rank=0 DESC, key LIKE ? ESCAPE '\\' DESC, rank, pop DESC, name LIMIT ?",
                (f"%|{like}%", f"%|{like}|%", limit)).fetchall()
        finally:
            c.close()
        return [dict(r) for r in rows]

    # ------------------------------------------------------------ oppdatering
    def replace(self, bars: list[tuple], areas: list[tuple]) -> None:
        """Bytter hele registeret i én transaksjon, så søk aldri ser en halv liste."""
        now = time.time()
        c = self._connect()
        try:
            c.execute("BEGIN IMMEDIATE")
            try:
                c.execute("DELETE FROM steder")
                c.execute("DELETE FROM omrader")
                c.executemany("INSERT INTO steder VALUES(?,?,?,?,?,?,?)", bars)
                c.executemany("INSERT INTO omrader VALUES(?,?,?,?,?,?,?)", areas)
                c.executemany("INSERT OR REPLACE INTO meta VALUES(?,?)",
                              [("loaded_at", str(now)), ("types", ",".join(self.types))])
                c.execute("COMMIT")
            except Exception:
                c.execute("ROLLBACK")
                raise
        finally:
            c.close()
        self.loaded_at, self.loaded_types = now, ",".join(self.types)

    async def _ask(self, query: str) -> list:
        """Prøver tjenerne i rekkefølge. Den som svarte, prøves først neste gang."""
        async with httpx.AsyncClient(timeout=httpx.Timeout(240, connect=10), headers={"User-Agent": self.user_agent}) as cl:
            for url in list(self.urls):
                try:
                    r = await cl.post(url, data={"data": query})
                    r.raise_for_status()
                    data = await asyncio.to_thread(r.json)   # en overbelastet tjener kan svare 200 med en feilside
                    if data.get("remark"):                   # tidsavbrudd midt i svaret: lista er ikke hel
                        raise ValueError(data["remark"][:200])
                    els = data["elements"]
                except Exception as e:
                    log.warning("Overpass svarte ikke (%s): %s", url, type(e).__name__)
                    continue
                self.urls.remove(url)
                self.urls.insert(0, url)
                return els
        raise RuntimeError("ingen av Overpass-tjenerne svarte")

    async def refresh(self) -> None:
        head = '[out:json][timeout:180];area["ISO3166-1"="NO"]["admin_level"="2"]->.no;'
        bars = await self._ask(
            f'{head}(nwr["amenity"~"^({"|".join(self.types)})$"]["name"](area.no);'
            f'nwr["amenity"="cafe"]["name"][~"^(drink:(beer|wine|cider|spirits)|alcohol|bar)$"~"^(yes|served|only)$"](area.no);'
            f');out center tags;')
        areas = await self._ask(f'{head}node["place"~"^({"|".join(RANK)})$"]["name"](area.no);out tags center;')
        bars, areas = await asyncio.to_thread(lambda: (parse_bars(bars), parse_areas(areas)))
        if len(bars) < MIN_BARS or len(areas) < MIN_AREAS:
            raise RuntimeError(f"lista ser ufullstendig ut ({len(bars)} serveringssteder, {len(areas)} stedsnavn)")
        await asyncio.to_thread(self.replace, bars, areas)
        log.info("Stedsregisteret er oppdatert: %d serveringssteder, %d stedsnavn", len(bars), len(areas))

    async def keep_fresh(self) -> None:
        while True:
            self._read_meta()
            if self.stale:
                try:
                    await self.refresh()
                except Exception as e:   # den gamle lista gjelder til neste forsøk
                    log.warning("Klarte ikke å oppdatere stedsregisteret: %s", e)
            await asyncio.sleep(6 * 3600 if not self.stale else 3600 if self.ready else 600)   # første gang: prøv oftere
