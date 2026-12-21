"""Åpne sider om lekene: én oversikt og én side per lek, med regler, alle spørsmålene og leken klar til å spille.

Folk søker etter «jeg har aldri spørsmål» og «drikkeleker», og her finner de svaret uten å logge inn. Sidene lages
én gang når appen starter, fra leker.json, som også appen henter lekene fra. Teksten står i HTML-en, så søkemotorer
leser alt uten å kjøre skript. Skriptet legger bare til leken, så den kan spilles rett på siden.
"""
from __future__ import annotations

import html
import json
from pathlib import Path

# Oversiktssiden. Lønningssaft har ikke drikkeleker i navnet.
HUBS = {
    "sharepint": {"path": "/drikkeleker", "name": "Drikkeleker",
                  "title": "Drikkeleker: 7 enkle leker for afterwork og fest",
                  "lead": "Sju enkle leker for afterwork, lønningspils og fest. Les reglene, eller spill rett på mobilen."},
    "lonningssaft": {"path": "/leker", "name": "Leker",
                     "title": "Selskapsleker: 7 enkle leker for jobben og vennegjengen",
                     "lead": "Sju enkle leker for sosiale kvelder. Les reglene, eller spill rett på mobilen."},
}
CARD_NAMES = {"A": "Ess", "J": "Knekt", "Q": "Dame"}
FACES = ["", "⚀", "⚁", "⚂", "⚃", "⚄", "⚅"]
# Det appen trenger for å spille. Resten (regler, overskrifter og beskrivelser) brukes bare på sidene.
APP_KEYS = ("never", "likely", "truth", "dare", "five", "spin", "dice", "cards")

e = lambda s: html.escape(str(s), quote=True)


def load(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    slugs = [g["slug"] for g in data["games"]]
    assert len(set(slugs)) == len(slugs), "to leker har samme adresse"
    for g in data["games"]:
        assert all(key in data for _, _, key in g.get("lists", [])), g["id"]
    return data


def data_script(data: dict) -> str:
    """Tekstene til lekene, lagt inn i siden som JSON. Et skript av typen application/json kjøres ikke, så det går
    gjennom sikkerhetsreglene (CSP). Alle < skrives som \\u003c, så teksten aldri kan avslutte skriptblokken."""
    lean = {k: data[k] for k in APP_KEYS}
    lean["games"] = [{k: g[k] for k in ("id", "emoji", "name", "how")} for g in data["games"]]
    body = json.dumps(lean, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return f'<script type="application/json" id="lekedata">{body}</script>'


def hub(brand: str) -> dict:
    return HUBS.get(brand, HUBS["sharepint"])


def paths(data: dict, brand: str) -> list[str]:
    root = hub(brand)["path"]
    return [root] + [f"{root}/{g['slug']}" for g in data["games"]]


def _count(data: dict, g: dict) -> int:
    return sum(len(data[key]) for _, _, key in g.get("lists", []))


def _page(*, brand: str, app: str, origin: str, path: str, title: str, description: str, crumbs: list, heading: str,
          lead: str, slurk: str, main: str, data: dict) -> str:
    h = hub(brand)
    trail = " <span aria-hidden=\"true\">›</span> ".join(
        f'<a href="{e(href)}">{e(text)}</a>' if href else f'<span aria-current="page">{e(text)}</span>' for text, href in crumbs)
    return f"""<!DOCTYPE html>
<html lang="nb" data-brand="{e(brand)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)} | {e(app)}</title>
<meta name="description" content="{e(description)}">
<link rel="canonical" href="{e(origin + path)}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="{e(app)}">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(description)}">
<meta property="og:url" content="{e(origin + path)}">
<meta property="og:locale" content="nb_NO">
<meta property="og:image" content="{e(origin)}/static/og-{e(brand)}.png">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="/static/favicon-{e(brand)}.svg" type="image/svg+xml">
<link rel="stylesheet" href="/static/style.css">
</head>
<body>
<header class="pubhero"><div class="wrap">
  <p class="pubtop"><a class="pubname" href="/">{e(app)}</a><a class="pubcta" href="/start">Lag en gruppe</a></p>
  <nav class="crumbs" aria-label="Du er her">{trail}</nav>
  <h1>{heading}</h1>
  <p class="lead">{e(lead)}</p>
  <p class="slurk">{e(slurk)}</p>
</div></header>
<main class="wrap pub">
{main}
<aside class="cta">
  <h2>Planlegg neste kveld med {e(app)}</h2>
  <p>Gjengen melder seg på med ett trykk, stemmer på hvor dere skal og ser hvem som står for tur til å spandere. Lekene ligger klare i appen. Gratis, uten reklame og uten å laste ned noe.</p>
  <a class="btn primary" href="/start">Lag en gruppe</a>
</aside>
</main>
<footer class="wrap small muted pubfoot"><a href="/">{e(app)}</a> · <a href="{e(h['path'])}">{e(h['name'])}</a> · <a href="/personvern">Personvern</a></footer>
{data_script(data)}
<script src="/static/leker.js"></script>
<script src="/static/lekside.js"></script>
</body>
</html>
"""


def _grid(data: dict, brand: str, skip: str = "") -> str:
    root = hub(brand)["path"]
    items = "".join(f'<li><a href="{e(root)}/{e(g["slug"])}"><span class="em" aria-hidden="true">{e(g["emoji"])}</span>'
                    f'<b>{e(g["name"])}</b><span>{e(g["how"])}</span></a></li>' for g in data["games"] if g["id"] != skip)
    return f'<ul class="gamegrid">{items}</ul>'


def _table(data: dict, kind: str) -> str:
    if kind == "dice":
        rows = [(f'<span aria-hidden="true">{FACES[n]}</span> {n}', data["dice"][n]) for n in range(1, 7)]
        head, h2 = ("Kast", "Hva skjer"), "Hva hvert kast betyr"
    else:
        rows = [(e(CARD_NAMES.get(k, k)), f"<b>{e(name)}.</b> {e(rule)}") for k, (name, rule) in data["cards"].items()]
        rows.append(("Konge", "<b>Konge.</b> De tre første: Du bestemmer en skål, og alle tar en slurk. "
                              "Den som trekker den fjerde, spanderer neste runde."))
        head, h2 = ("Kort", "Regel"), "Regler for hvert kort"
    body = "".join(f"<tr><td>{a}</td><td>{b if kind == 'cards' else e(b)}</td></tr>" for a, b in rows)
    return (f'<section><h2>{h2}</h2><table class="ruletable"><thead><tr><th>{head[0]}</th><th>{head[1]}</th></tr></thead>'
            f"<tbody>{body}</tbody></table></section>")


def pages(data: dict, *, brand: str, app: str, origin: str) -> dict[str, str]:
    """Adresse → ferdig HTML for oversikten og hver lek."""
    h = hub(brand)
    out = {}
    common = dict(brand=brand, app=app, origin=origin, slurk=data["slurk"], data=data)
    out[h["path"]] = _page(
        **common, path=h["path"], title=h["title"],
        description="Jeg har aldri, Hvem er mest sannsynlig, Sannhet eller utfordring, kortleken og flere. "
                    "Regler, spørsmål og spill rett på mobilen. Vann og brus teller like mye.",
        crumbs=[("Forsiden", "/"), (h["name"], "")], heading=e(h["name"]), lead=h["lead"],
        main=f"<section><h2>Velg en lek</h2>{_grid(data, brand)}</section>")
    for g in data["games"]:
        path, n = f"{h['path']}/{g['slug']}", _count(data, g)
        title = g["title"].format(n=n)
        parts = [f'<section><h2>Slik spiller dere</h2><ol class="steps">'
                 + "".join(f"<li><span>{e(r)}</span></li>" for r in g["rules"]) + "</ol></section>"]
        if g.get("play", True):
            parts.append(f'<section><h2>Spill her</h2><div class="play" id="spill" data-game="{e(g["id"])}">'
                         "<noscript><p>Slå på JavaScript for å spille her. Alt står også under.</p></noscript></div></section>")
        for heading, pre, key in g.get("lists", []):
            items = "".join(f"<li>{e(x)}</li>" for x in data[key])
            parts.append(f'<section><h2>{e(heading.format(n=len(data[key])))}</h2><p class="pre">{e(pre)}</p>'
                         f'<ul class="qlist">{items}</ul></section>')
        if g.get("table"):
            parts.append(_table(data, g["table"]))
        parts.append(f"<section><h2>Flere leker</h2>{_grid(data, brand, skip=g['id'])}</section>")
        more = "Se reglene og alle spørsmålene, eller spill rett på mobilen." if g.get("lists") else "Se reglene, eller spill rett på mobilen."
        out[path] = _page(
            **common, path=path, title=title, description=f"{g['lead']} {more}",
            crumbs=[("Forsiden", "/"), (h["name"], h["path"]), (g["name"], "")],
            heading=f'<span aria-hidden="true">{e(g["emoji"])}</span> {e(g["name"])}', lead=g["lead"], main="\n".join(parts))
    return out
