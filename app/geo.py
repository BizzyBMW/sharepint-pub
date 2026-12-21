"""Norge-sperrer: norske IP-adresser og koordinater innenfor Norge.

IP-listen bygges fra RIPE NCCs offentlige tildelingsstatistikk (delegated-extended),
der hver IP-blokk står oppført med landet den er tildelt. Det er gratis og krever
ingen lisensnøkkel. Det er tildelingsland, ikke nøyaktig posisjon: en norsk
mobilbruker på ferie i utlandet beholder som regel norsk IP, mens en
utenlandsk VPN-tjeneste med norske servere slipper inn.

iCloud Privat trafikkformidling sender Safari ut via Apples adresser, som ikke er tildelt Norge.
Apple publiserer hvilke av dem som brukes for hvilket land, og de norske slipper inn i tillegg.
"""
from __future__ import annotations

import asyncio
import bisect
import ipaddress
import logging
import os
import time
from pathlib import Path

import httpx

log = logging.getLogger("sharepint.geo")

# Grove rammer rundt fastlands-Norge og Svalbard (breddegrad, lengdegrad)
NORWAY_BOXES = [
    (57.75, 71.40, 4.00, 31.30),   # fastlandet
    (74.00, 81.00, 10.00, 34.00),  # Svalbard og Bjørnøya
]
# Kartet får ikke panoreres lenger ut enn dette (sørvest, nordøst)
MAP_BOUNDS = [[57.0, 2.0], [81.5, 35.0]]


# Lokale nett som alltid slipper inn: hjemmenett, Docker og helsesjekken. Listen er skrevet ut med vilje.
# Pythons is_private regner også Teredo (2001::/32) og 6to4 (2002::/16) som private, og de kan nås fra hele verden.
LOCAL_NETS = [ipaddress.ip_network(n) for n in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "169.254.0.0/16",
    "::1/128", "fc00::/7", "fe80::/10")]


def in_norway(lat: float, lon: float) -> bool:
    return any(a <= lat <= b and c <= lon <= d for a, b, c, d in NORWAY_BOXES)


SOURCES = [s.strip() for s in os.environ.get(
    "GEO_SOURCES", "https://ftp.ripe.net/pub/stats/ripencc/delegated-ripencc-extended-latest"
).split(",") if s.strip()]


# Apples liste over utgangsadresser for iCloud Privat trafikkformidling, med land per blokk
RELAY_SOURCE = os.environ.get("GEO_RELAY_SOURCE", "https://mask-api.icloud.com/egress-ip-ranges.csv").strip()
MIN_RELAY = 20   # Apple har over tusen norske blokker; færre enn dette betyr at lista er ufullstendig


def relay_lines(text: str, country: str = "NO") -> list[str]:
    """Linjene for ett land i Apples liste. Hver linje er «nett,land,region,by,»."""
    return [line for line in text.splitlines() if line.split(",")[1:2] == [country]]


def parse_relay(text: str, country: str = "NO") -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    """Gir sorterte, sammenslåtte (start, slutt)-intervaller for IPv4 og IPv6 fra Apples liste."""
    v4, v6 = [], []
    for line in relay_lines(text, country):
        try:
            net = ipaddress.ip_network(line.split(",")[0].strip(), strict=False)
        except ValueError:
            continue
        (v4 if net.version == 4 else v6).append((int(net.network_address), int(net.broadcast_address)))
    return merge(v4), merge(v6)


def parse_delegated(text: str, country: str = "NO") -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    """Gir sorterte, sammenslåtte (start, slutt)-intervaller for IPv4 og IPv6."""
    v4, v6 = [], []
    for line in text.splitlines():
        if not line or line[0] == "#":
            continue
        p = line.split("|")
        if len(p) < 7 or p[1] != country or p[6] not in ("allocated", "assigned"):
            continue
        try:
            if p[2] == "ipv4":
                start = int(ipaddress.IPv4Address(p[3]))
                v4.append((start, start + int(p[4]) - 1))  # antall adresser
            elif p[2] == "ipv6":
                net = ipaddress.IPv6Network(f"{p[3]}/{p[4]}")  # prefikslengde
                v6.append((int(net.network_address), int(net.broadcast_address)))
        except ValueError:
            continue
    return merge(v4), merge(v6)


def merge(r: list[tuple[int, int]]) -> list[tuple[int, int]]:
    r.sort()
    out: list[list[int]] = []
    for a, b in r:
        if out and a <= out[-1][1] + 1:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]


class GeoFilter:
    def __init__(self, cache: Path, extra: str = "", fail_closed: bool = False, relay: bool = True):
        self.cache = cache
        self.relay_cache = cache.with_name(cache.stem + "-relay.txt")
        self.fail_closed = fail_closed
        self.relay_on = relay and bool(RELAY_SOURCE)
        # To lister: blokkene RIPE har tildelt Norge, og Apples norske utgangsadresser. Oppslaget bruker dem samlet.
        self.ripe: tuple[list, list] = ([], [])
        self.relay: tuple[list, list] = ([], [])
        self.v4: list[tuple[int, int]] = []
        self.v6: list[tuple[int, int]] = []
        self.starts4: list[int] = []
        self.starts6: list[int] = []
        self.loaded_at = self.relay_loaded_at = 0.0
        self.extra = [ipaddress.ip_network(x.strip(), strict=False) for x in extra.split(",") if x.strip()]
        if cache.exists():
            self._use(cache.read_text())
        if self.relay_on and self.relay_cache.exists():
            self._use_relay(self.relay_cache.read_text())

    def _index(self) -> None:
        self.v4, self.v6 = merge(self.ripe[0] + self.relay[0]), merge(self.ripe[1] + self.relay[1])
        self.starts4 = [a for a, _ in self.v4]
        self.starts6 = [a for a, _ in self.v6]

    def _use(self, text: str) -> bool:
        v4, v6 = parse_delegated(text)
        raw = text.count("|NO|ipv4|")
        if raw < 100:  # Norge har flere tusen oppføringer; noe er galt med fila
            log.warning("IP-listen ser ufullstendig ut (%d IPv4-oppføringer); beholder den gamle", raw)
            return False
        self.ripe = (v4, v6)
        self._index()
        self.loaded_at = time.time()
        log.info("Norske IP-blokker lastet: %d IPv4, %d IPv6", len(v4), len(v6))
        return True

    def _use_relay(self, text: str) -> bool:
        rows = len(relay_lines(text))
        if rows < MIN_RELAY:
            log.warning("Apples liste for Privat trafikkformidling ser ufullstendig ut (%d norske blokker); beholder den gamle", rows)
            return False
        self.relay = parse_relay(text)
        self._index()
        self.relay_loaded_at = time.time()
        log.info("Apples norske utgangsadresser lastet: %d blokker", rows)
        return True

    async def refresh(self) -> None:
        texts = []
        async with httpx.AsyncClient(timeout=60, follow_redirects=True,
                                     headers={"User-Agent": "SharePint geo-filter"}) as cl:
            for url in SOURCES:
                r = await cl.get(url)
                r.raise_for_status()
                texts.append(r.text)
        text = "\n".join(texts)
        if self._use(text):
            tmp = self.cache.with_suffix(".tmp")
            tmp.write_text(text)
            tmp.replace(self.cache)

    async def refresh_relay(self) -> None:
        async with httpx.AsyncClient(timeout=60, follow_redirects=True,
                                     headers={"User-Agent": "SharePint geo-filter"}) as cl:
            r = await cl.get(RELAY_SOURCE)
            r.raise_for_status()
        # Lista dekker hele verden og er stor. Bare de norske linjene tas vare på.
        text = await asyncio.to_thread(lambda: "\n".join(relay_lines(r.text)))
        if self._use_relay(text):
            tmp = self.relay_cache.with_suffix(".tmp")
            tmp.write_text(text)
            tmp.replace(self.relay_cache)

    async def keep_fresh(self) -> None:
        while True:
            # Hver liste hentes for seg, så en feil hos den ene kilden ikke stopper den andre
            if time.time() - self.loaded_at > 24 * 3600:
                try:
                    await self.refresh()
                except Exception as e:  # nettverksfeil o.l.: prøv igjen om en time
                    log.warning("Klarte ikke å oppdatere norske IP-blokker: %s", e)
            if self.relay_on and time.time() - self.relay_loaded_at > 24 * 3600:
                try:
                    await self.refresh_relay()
                except Exception as e:
                    log.warning("Klarte ikke å oppdatere Apples adresser for Privat trafikkformidling: %s", e)
            await asyncio.sleep(3600)

    @property
    def ready(self) -> bool:
        return bool(self.ripe[0])   # Apples liste alene er ikke nok til å avgjøre hvem som er i Norge

    def allowed(self, ip: str) -> bool:
        try:
            addr = ipaddress.ip_address(ip)
        except ValueError:
            return False
        if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
            addr = addr.ipv4_mapped
        if any(addr in n for n in LOCAL_NETS):
            return True  # eget nett, Docker og helsesjekk
        if any(addr in n for n in self.extra):
            return True
        if not self.ready:
            return not self.fail_closed
        n = int(addr)
        rng, starts = (self.v4, self.starts4) if addr.version == 4 else (self.v6, self.starts6)
        i = bisect.bisect_right(starts, n) - 1
        return i >= 0 and rng[i][0] <= n <= rng[i][1]
