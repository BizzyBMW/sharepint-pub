"""Lokal administrasjon av SharePint. Kjøres på maskinen der appen står, ikke over nett:

    docker compose exec app python manage.py oversikt
    docker compose exec app python manage.py grupper                  # alle grupper, nyeste først
    docker compose exec app python manage.py gruppe 12                 # medlemmene i én gruppe
    docker compose exec app python manage.py fjern-gruppe 12 --ja      # slett en gruppe med alt innhold
    docker compose exec app python manage.py fjern-gruppe 12 --kontoer --ja   # også kontoer som bare er med der
    docker compose exec app python manage.py finn "Navn"              # kontoer med dette navnet
    docker compose exec app python manage.py fjern 34 --ja            # slett en konto (id fra «finn» eller «gruppe»)
    docker compose exec app python manage.py fjern 34 --alt --ja      # etter misbruk: også steder og runder kontoen la inn
    docker compose exec app python manage.py registrering steng       # nødbrems: ingen nye grupper eller kontoer
    docker compose exec app python manage.py registrering apne
    docker compose exec app python manage.py admin 34                 # gi tilgang til fanen «Admin»
    docker compose exec app python manage.py admin 34 --fjern         # ta den bort igjen
    docker compose exec app python manage.py steder                   # oppdater stedsregisteret nå

Endringene gjelder med en gang. Appen trenger ikke startes på nytt.
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import datetime

import main


def _dag(ts) -> str:
    return datetime.fromtimestamp(ts, main.OSLO).strftime("%d.%m.%Y") if ts else "–"


def _konto(c, uid: int):
    u = c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not u:
        raise SystemExit(f"Fant ingen konto med id {uid}. Søk med «finn».")
    return u


def _gruppe(c, gid: int):
    g = c.execute("SELECT * FROM gangs WHERE id=?", (gid,)).fetchone()
    if not g:
        raise SystemExit(f"Fant ingen gruppe med id {gid}. Se «grupper».")
    return g


def _oversikt() -> None:
    s = main.overview()["stats"]
    for label, value in [
        ("Registrering", "åpen" if s["signup_open"] else "stengt"),
        ("Grupper", f'{s["gangs"]} av {s["max_gangs"]}'), ("Aktive grupper, 30 dager", s["gangs_active_30"]),
        ("Nye grupper siste døgn", f'{s["gangs_new_day"]} av høyst {s["max_new_gangs_day"]}'),
        ("Kontoer", f'{s["users"]} av {s["max_users"]}'), ("Aktive kontoer, 30 dager", s["active_30"]),
        ("Nye kontoer siste døgn", f'{s["new_day"]} av høyst {s["max_new_day"]}'), ("Har passkey", s["passkeys"]),
        ("Avsluttede kvelder", s["events"]), ("Snitt påmeldte", str(s["avg_attendance"]).replace(".", ",")),
        ("Kvelder ute, totalt", f'{s["total_evenings"]} (forsiden viser tallene fra {s["totals_from"]})'),
        ("Grupper som har vært ute", s["total_gangs"]),
        ("Stedsregister oppdatert", _dag(s["places_updated"])), ("Data slettes etter", f'{s["retention_days"]} dager'),
    ]:
        print(f"{label:<26}{value}")


def _grupper() -> None:
    print(f'{"Id":>5}  {"Navn":<40}  {"Sted":<24}  {"Medl.":>5}  {"Startet":<10}  Sist brukt')
    for g in main.overview()["gangs"]:
        print(f'{g["id"]:>5}  {g["name"]:<40}  {g["area"][:24]:<24}  {g["members"]:>5}  {_dag(g["created"]):<10}  {_dag(g["last_active"])}')


def _vis_gruppe(gid: int) -> None:
    with main.reading() as c:
        g = _gruppe(c, gid)
        print(f'{g["name"]} ({g["area"]}), startet {_dag(g["created"])}')
        for m in c.execute("SELECT m.*, u.last_seen FROM members m JOIN users u ON u.id=m.user_id WHERE gang_id=? ORDER BY joined", (gid,)):
            print(f'{m["user_id"]:>6}  {m["name"]:<30}  {"vert" if m["host"] else "":<4}  sist brukt {_dag(m["last_seen"])}')


def _fjern_gruppe(gid: int, kontoer: bool, ja: bool) -> None:
    with main.tx() as c:
        g = _gruppe(c, gid)
        bare_her = [r["user_id"] for r in c.execute(
            "SELECT user_id FROM members WHERE gang_id=? AND user_id NOT IN (SELECT user_id FROM members WHERE gang_id<>?)", (gid, gid))]
        if not ja:
            mer = f", og de {len(bare_her)} kontoene som bare er med der" if kontoer else ""
            print(f'Dette sletter gruppen «{g["name"]}» med alt innhold{mer}. Det kan ikke angres.\n'
                  f'Kjør kommandoen på nytt med --ja for å bekrefte.')
            return
        main.delete_gang(c, gid)
        if kontoer:
            for uid in bare_her:
                main.delete_user(c, uid)
        print(f'Gruppen «{g["name"]}» er slettet{f", og {len(bare_her)} kontoer" if kontoer else ""}.')


def _finn(navn: str) -> None:
    key = main.name_key(navn)
    with main.reading() as c:
        rows = [r for r in c.execute(
            "SELECT m.user_id, m.name, m.gang_id, g.name gang FROM members m JOIN gangs g ON g.id=m.gang_id ORDER BY m.user_id")
            if main.name_key(r["name"]) == key]
        rows += [{"user_id": u["id"], "name": u["name"], "gang_id": "–", "gang": "ikke med i noen gruppe"} for u in c.execute(
            "SELECT * FROM users WHERE id NOT IN (SELECT user_id FROM members)") if main.name_key(u["name"]) == key]
    if not rows:
        raise SystemExit(f"Fant ingen som heter «{navn}».")
    for r in rows:
        print(f'{r["user_id"]:>6}  {r["name"]:<30}  gruppe {r["gang_id"]}: {r["gang"]}')


def run(argv: list[str]) -> None:
    p = argparse.ArgumentParser(prog="manage.py", description="Lokal administrasjon av SharePint.")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("oversikt", help="tall for tjenesten")
    sub.add_parser("grupper", help="liste over grupper, nyeste først")
    g = sub.add_parser("gruppe", help="medlemmene i én gruppe")
    g.add_argument("id", type=int)
    fg = sub.add_parser("fjern-gruppe", help="slett en gruppe med alt innhold")
    fg.add_argument("id", type=int)
    fg.add_argument("--kontoer", action="store_true", help="slett også kontoer som bare er med i denne gruppen")
    fg.add_argument("--ja", action="store_true", help="bekreft slettingen")
    n = sub.add_parser("finn", help="finn kontoer med et navn")
    n.add_argument("navn")
    f = sub.add_parser("fjern", help="slett en konto med påmeldinger, stemmer og runder")
    f.add_argument("id", type=int)
    f.add_argument("--alt", action="store_true", help="fjern også stedene kontoen foreslo og rundene den logget på andre")
    f.add_argument("--ja", action="store_true", help="bekreft slettingen")
    r = sub.add_parser("registrering", help="vis, steng eller åpne for nye grupper og kontoer")
    r.add_argument("valg", nargs="?", default="vis", choices=["vis", "steng", "apne", "åpne"])
    a = sub.add_parser("admin", help="gi eller fjern tilgang til fanen «Admin»")
    a.add_argument("id", type=int)
    a.add_argument("--fjern", action="store_true")
    sub.add_parser("steder", help="oppdater stedsregisteret fra OpenStreetMap nå")
    args = p.parse_args(argv)

    if args.cmd == "oversikt":
        return _oversikt()
    if args.cmd == "grupper":
        return _grupper()
    if args.cmd == "gruppe":
        return _vis_gruppe(args.id)
    if args.cmd == "fjern-gruppe":
        return _fjern_gruppe(args.id, args.kontoer, args.ja)
    if args.cmd == "finn":
        return _finn(args.navn)
    if args.cmd == "steder":
        try:
            asyncio.run(main.steder.refresh())
        except RuntimeError as e:
            raise SystemExit(f"Klarte ikke å oppdatere: {e}. Den gamle listen gjelder fortsatt.")
        print("Stedsregisteret er oppdatert.")
        return
    with main.tx() as c:
        if args.cmd == "registrering":
            if args.valg != "vis":
                main.set_setting(c, "signup_open", "0" if args.valg == "steng" else "1")
            print("Registreringen er åpen." if main.signup_open(c) else
                  "Registreringen er stengt. Ingen kan starte grupper eller lage kontoer. De som er med fra før, merker ingenting.")
            return
        u = _konto(c, args.id)
        if args.cmd == "admin":
            c.execute("UPDATE users SET is_admin=? WHERE id=?", (0 if args.fjern else 1, u["id"]))
            print(f'{u["name"]} er {"ikke lenger" if args.fjern else "nå"} administrator.')
        elif not args.ja:
            mer = ", og stedene og rundene kontoen har lagt inn for andre" if args.alt else ""
            print(f'Dette sletter kontoen «{u["name"]}» med påmeldinger, stemmer og runder{mer}. Det kan ikke angres.\n'
                  f'Kjør kommandoen på nytt med --ja for å bekrefte.')
        else:
            main.delete_user(c, u["id"], wipe=args.alt)
            print(f'{u["name"]} er fjernet{", med alt kontoen la inn" if args.alt else ""}.')


if __name__ == "__main__":
    run(sys.argv[1:])
