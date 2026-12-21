"""Kjør: python tests/test_api.py  (valgfritt: sti til app-mappen)"""
import os, sys, base64, tempfile, time, subprocess, asyncio, io, contextlib, re, html, json
from datetime import date, timedelta
from urllib.parse import parse_qs, urlsplit
TMP = tempfile.mkdtemp()
os.environ.update(DOMAIN="localhost", ORIGIN="http://localhost:8000", REQUIRE_UV="false", GEO_BLOCK="false", PLACE_SYNC="false",
                  ADMIN_TOKEN="admintoken-1234567890", PRIVACY_EMAIL="hei@example.com", PRIVACY_NAME="Testdriveren",
                  DB_PATH=os.path.join(TMP, "test.db"))
for k in ("CADENCE", "BRAND", "SOURCE_URL", "DONATE_URL", "TILE_URL"): os.environ.pop(k, None)
APP = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app")
sys.path.insert(0, APP)
from fastapi.testclient import TestClient
from soft_webauthn import SoftWebauthnDevice
import main, manage, steder, lekesider

b = lambda x: base64.urlsafe_b64encode(x).decode().rstrip("=")
d = lambda s: base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
H = {"x-sharepint": "1"}
OSLO = {"area": "Oslo", "lat": 59.91334, "lon": 10.73897}
DAY = 86400

def to_json_create(c):
    return {"id": c["id"].decode().rstrip("=") if isinstance(c["id"], bytes) else c["id"], "rawId": b(c["rawId"]), "type": "public-key",
            "response": {"clientDataJSON": b(c["response"]["clientDataJSON"]), "attestationObject": b(c["response"]["attestationObject"])}}
def to_json_get(c):
    r = c["response"]
    return {"id": b(c["rawId"]), "rawId": b(c["rawId"]), "type": "public-key",
            "response": {"clientDataJSON": b(r["clientDataJSON"]), "authenticatorData": b(r["authenticatorData"]),
                         "signature": b(r["signature"]), "userHandle": b(r["userHandle"]) if r.get("userHandle") else None}}
def passkey(cl, dev, body={}, path="/api/passkey/options"):
    r = cl.post(path, json=body, headers=H); assert r.status_code == 200, r.text
    o = r.json(); o["challenge"] = d(o["challenge"]); o["user"]["id"] = d(o["user"]["id"])
    r = cl.post("/api/register/verify", json=to_json_create(dev.create({"publicKey": o}, "http://localhost:8000")), headers=H)
    assert r.status_code == 200, r.text
def login(cl, dev):
    o = cl.post("/api/login/options", json={}, headers=H).json(); o["challenge"] = d(o["challenge"]); o["rpId"] = "localhost"
    r = cl.post("/api/login/verify", json=to_json_get(dev.get({"publicKey": o}, "http://localhost:8000")), headers=H)
    assert r.status_code == 200, r.text

class Person:
    """En nettleser, med snarveier inn i gruppen den sist ble med i."""
    def __init__(self, ip="testclient"): self.c = TestClient(main.app, client=(ip, 1)); self.gid = None
    def start(self, name, gang="Gruppen", **kw):
        r = self.c.post("/api/start", json={"name": name, "gang": gang, **OSLO, **kw}, headers=H)
        if r.status_code == 200: self.gid = r.json()["gang"]
        return r
    def join(self, invite, name):
        r = self.c.post("/api/join", json={"invite": invite, "name": name}, headers=H)
        if r.status_code == 200: self.gid = r.json()["gang"]
        return r
    def post(self, path, gid=None, **body): return self.c.post(f"/api/gruppe/{gid or self.gid}/{path}", json=body, headers=H)
    def delete(self, path="", gid=None): return self.c.delete(f"/api/gruppe/{gid or self.gid}" + ("/" + path if path else ""), headers=H)
    def get(self, path, gid=None): return self.c.get(f"/api/gruppe/{gid or self.gid}/{path}")
    @property
    def s(self):
        r = self.get("state"); assert r.status_code == 200, r.text; return r.json()
    @property
    def id(self): return self.c.get("/api/me").json()["id"]           # kontoens id, for SQL og manage.py
    @property
    def mid(self): return self.s["me"]                                   # id-en personen har i gruppen
    @property
    def token(self): return self.get("invitasjon").json()["url"].split("#")[1]

def sql(q, *a):
    with main.tx() as c: return c.execute(q, a).fetchall()
def joined(p, days): sql("UPDATE members SET joined=? WHERE gang_id=? AND user_id=?", int(time.time()) - days * DAY, p.gid, p.id)
def cli(*a):
    out = io.StringIO()
    with contextlib.redirect_stdout(out): manage.run(list(a))
    return out.getvalue()
def ok(*rs):
    for r in rs: assert r.status_code == 200, (r.status_code, r.text)
    return rs[0]
def feil(r, code, text=""):
    assert r.status_code == code and text in r.text, (r.status_code, r.text)
info = lambda p, t: p.c.post("/api/invitasjon", json={"invite": t}, headers=H)

# ---------------------------------------------------------------- start en gruppe og bli med
anon = TestClient(main.app)
feil(anon.post("/api/start", json={"name": "Kari", "gang": "X", **OSLO}), 403)                     # CSRF-header kreves
assert anon.get("/api/me").status_code == 401 and anon.get("/api/gruppe/1/state").status_code == 401
feil(Person().start(" "), 400, "Skriv inn et navn"); feil(Person().start("Kari", "\u200b"), 400, "Gi gruppen et navn")
feil(Person().start("Kari", lat=48.85, lon=2.35), 400, "i Norge"); feil(Person().start("Kari", cadence="daglig"), 400, "rytme")
feil(Person().start("x" * 31), 400, "30 tegn"); feil(Person().start("Kari", "x" * 41), 400, "40 tegn")
assert not sql("SELECT 1 FROM users") and not sql("SELECT 1 FROM gangs")                            # feil etterlater ingenting
kari, ola = Person(), Person()
ok(kari.start("Kari", "  Fredags\u200bgjengen ")); s = kari.s
assert s["host"] is True and s["gang"]["name"] == "Fredagsgjengen" and s["users"] == {str(kari.mid): "Kari"}
assert (s["gang"]["lat"], s["gang"]["lon"]) == (59.913, 10.739) and s["gang"]["cadence"] == "monthly:20"   # avrundet til ca. 100 m
assert s["tiles"]["url"].startswith("https://tile.openstreetmap.org/") and s["bounds"]
assert ok(info(ola, kari.token)).json() == {"gang": "Fredagsgjengen", "area": "Oslo", "members": 1, "open": True, "already": None, "name": None}
feil(info(ola, "feil"), 403, "virker ikke"); feil(ola.join("feil", "Ola"), 403); feil(ola.join("", "Ola"), 403)
feil(ola.join(kari.token, "KARI"), 409, "heter det"); ok(ola.join(kari.token, "Ola"))
assert ola.s["host"] is False and info(ola, kari.token).json()["already"] == kari.gid
ok(ola.join(kari.token, "Ola igjen")); assert list(ola.s["users"].values()) == ["Kari", "Ola"]     # allerede med: ingen dobling
print("GRUPPER OK")

# ---------------------------------------------------------------- gruppene er atskilt
eva = Person(); ok(eva.start("Kari", "Bergensgjengen", area="Bergen", lat=60.39, lon=5.32, cadence="weekly"))   # samme navn i en annen gruppe
assert eva.gid != kari.gid and list(eva.s["users"].values()) == ["Kari"] and eva.s["gang"]["cadence"] == "weekly"
pid = ok(kari.post("places", name="Kulturhuset", lat=59.9, lon=10.7)).json()["id"]
rid = ok(kari.post("rounds", user_id=ola.mid, n=4)).json()["id"]
doid = ok(kari.post("dates", day=(main.today() + timedelta(days=9)).isoformat())).json()["id"]
before, K, OID, OUID = kari.s, kari.gid, ola.mid, ola.id
alle = [eva.get("state", K), eva.get("invitasjon", K), eva.post("rsvp", K, status="ja"), eva.post("event", K, day=main.today().isoformat(), time="18:00"),
        eva.post("event/close", K), eva.post("places", K, name="Innbrudd"), eva.delete(f"places/{pid}", K), eva.post("vote", K, place_id=pid),
        eva.post("rounds", K, user_id=OID, n=1), eva.delete(f"rounds/{rid}", K), eva.post("navn", K, name="Hei"),
        eva.post("invitasjon", K, action="ny"), eva.post("innstillinger", K, name="Kapret", cadence="weekly", **OSLO),
        eva.post(f"medlemmer/{OID}/vert", K, host=True), eva.delete(f"medlemmer/{OID}", K), eva.post("forlat", K), eva.delete("", K),
        eva.post("dates", K, day=main.today().isoformat()), eva.post(f"dates/{doid}/vote", K, fits=True), eva.delete(f"dates/{doid}", K),
        eva.post(f"dates/{doid}/choose", K), eva.get("kalender", K), eva.get("kalender.ics", K)]
assert [r.status_code for r in alle] == [404] * 23, [r.status_code for r in alle]
# alle rutene under /api/gruppe/ er prøvd over; kommer det en ny, skal den med her også
ruter = [r for r in main.app.routes if getattr(r, "path", "").startswith("/api/gruppe/{gid}")]
assert len(ruter) == 23, sorted((r.path, *r.methods) for r in ruter)
assert eva.get("state", K).json() == eva.get("state", 99999).json()                                 # røper ikke om gruppen finnes
# innhold fra en annen gruppe kan ikke nås gjennom ens egen
feil(eva.post("vote", place_id=pid), 404); feil(eva.delete(f"places/{pid}"), 404); feil(eva.delete(f"rounds/{rid}"), 404)
feil(eva.post("rounds", user_id=OID, n=1), 404); feil(eva.delete(f"medlemmer/{OID}"), 404); feil(eva.post(f"medlemmer/{OID}/vert", host=True), 404)
feil(eva.post(f"dates/{doid}/vote", fits=True), 404); feil(eva.delete(f"dates/{doid}"), 404); feil(eva.post(f"dates/{doid}/choose"), 404)
assert kari.s == before and eva.s["places"] == [] and eva.s["rounds"] == [] and eva.s["dates"] == []
for x in kari.s["dates"]: ok(kari.delete(f"dates/{x['id']}"))                                       # tilbake til en vanlig kveld
ok(eva.post("places", name="Kulturhuset"))                                                          # samme sted i to grupper er greit
print("ATSKILT OK")

# ---------------------------------------------------------------- kvelden
ok(kari.post("rsvp", status="ja"), ola.post("rsvp", status="ja"), eva.post("rsvp", status="ja"))
assert len(kari.s["rsvps"]) == 2 and len(eva.s["rsvps"]) == 1
feil(ola.post("places", name="kulturhuset"), 409)
ok(kari.post("places", name="Ølhallen", osm="n77")); feil(ola.post("places", name="ØLHALLEN"), 409)       # også Æ, Ø og Å, og tegn som ikke synes
feil(ola.post("places", name="Ølhal\u200blen "), 409); feil(ola.post("places", name="Nytt navn", osm="n77"), 409); feil(ola.post("places", name="\ufe0f"), 400)
ok(kari.post("vote", place_id=pid), ola.post("vote", place_id=pid))
feil(ola.delete(f"places/{pid}"), 403, "verten"); feil(ola.delete(f"rounds/{rid}"), 403, "verten")
far = main.today() + timedelta(days=366)
feil(kari.post("event", day=far.isoformat(), time="17:00"), 400)
ok(kari.post("event", day=(far - timedelta(days=1)).isoformat(), time="17:00"))
feil(kari.post("event", day=main.today().isoformat(), time="<x>"), 422)
ok(kari.post("event", day=main.today().isoformat(), time="17:00"), kari.post("event/close"))
s = kari.s
assert s["event"]["day"] == main.next_day(main.today(), 20).isoformat() and s["event"]["time"] == "17:00"
assert s["history"] == [{"day": main.today().isoformat(), "place": "Kulturhuset", "people": [kari.mid, OID]}]
assert s["rsvps"] == [] and all(p["votes"] == [] for p in s["places"]) and eva.s["history"] == [] and len(eva.s["rsvps"]) == 1
assert {l["user"]: (l["pils"], l["kvelder"]) for l in s["ledger"]} == {kari.mid: (0, 1), OID: (4, 1)}
ok(eva.post("event/close")); assert date.fromisoformat(eva.s["event"]["day"]).weekday() == 4         # hver gruppe har sin rytme
feil(kari.post("places", name="London-pub", lat=51.5, lon=-0.12), 400); ok(kari.post("places", name="Longyearbyen", lat=78.22, lon=15.65))
print("KVELDEN OK")

# ---------------------------------------------------------------- uten fast rytme
fri = Person(); ok(fri.start("Fri", "Når det passer", cadence="none")); s = fri.s
assert s["gang"]["cadence"] == "none" and s["event"]["day"] == main.next_day(main.today(), None, inclusive=True).isoformat()   # første kveld: førstkommende fredag
ok(fri.post("rsvp", status="ja"), fri.post("event/close")); s = fri.s
assert s["event"] == {"id": s["event"]["id"], "day": None, "time": "16:00"} and len(s["history"]) == 1 and s["rsvps"] == []   # ingen ny kveld før noen velger dato
feil(fri.post("event/close"), 400, "ingen dato"); ok(fri.post("rsvp", status="ja"))
om_ti = (main.today() + timedelta(days=10)).isoformat(); ok(fri.post("event", day=om_ti, time="18:00"))
s = fri.s; assert (s["event"]["day"], s["event"]["time"]) == (om_ti, "18:00") and len(s["rsvps"]) == 1          # påmeldingen følger med når datoen settes
ok(fri.post("event/close")); assert fri.s["event"]["day"] is None and len(fri.s["history"]) == 2
ok(fri.post("innstillinger", name="Når det passer", cadence="weekly", **OSLO))
fredag = fri.s["event"]["day"]; assert date.fromisoformat(fredag).weekday() == 4                                   # kvelden får dato når gruppen får rytme
ok(fri.post("innstillinger", name="Når det passer", cadence="none", **OSLO)); assert fri.s["event"]["day"] == fredag   # og beholder den uten
ok(fri.c.delete("/api/me", headers=H)); assert not sql("SELECT 1 FROM gangs WHERE name='Når det passer'")
print("UTEN RYTME OK")

# ---------------------------------------------------------------- rytme og innstillinger ved oppstart
assert main.next_day(date(2026, 12, 14), 20) == date(2026, 12, 18)   # 20. des 2026 er søndag -> fredag 18.
assert main.next_day(date(2026, 12, 18), 20) == date(2027, 1, 20)
assert main.next_day(date(2026, 12, 18), 20, inclusive=True) == date(2026, 12, 18)
assert main.next_day(date(2027, 2, 19), 20) == date(2027, 3, 19)     # 20. mars 2027 er lørdag
assert main.next_day(date(2026, 12, 18), None) == date(2026, 12, 25) and main.next_day(date(2026, 12, 18), None, True) == date(2026, 12, 18)
for bad in ("monthly:0", "monthly:29", "monthly:", "monthly:²", "daily", ""):
    try: main.parse_cadence(bad); raise AssertionError(bad)
    except ValueError: pass
def oppstart(i, env):
    e = {**os.environ, "PYTHONIOENCODING": "utf-8", **env, "DB_PATH": os.path.join(TMP, f"x{i}", "x.db")}
    kode = "import sys; sys.path.insert(0, sys.argv[1]); import main; print(main.BRAND, main.PAYDAY, main.DESCRIPTIONS['sharepint'].split(' med ')[0], main.TILE_HOST)"
    return subprocess.Popen([sys.executable, "-c", kode, APP], env=e, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
forventet = [   # startes samtidig, for hver oppstart tar litt tid
    ({}, "sharepint 20 Gratis app for lønningspils, fredagspils og afterwork https://tile.openstreetmap.org"), ({"BRAND": "lonningssaft"}, "lonningssaft 20 "),
    ({"CADENCE": "weekly"}, "sharepint None Gratis app for fredagspils, lønningspils og afterwork"), ({"CADENCE": "daglig"}, "CADENCE må være"),
    ({"CADENCE": "none"}, "CADENCE må være"),   # «ingen fast rytme» velger gruppen selv; innstillingen er rytmen som står klar
    ({"TILE_URL": "https://kart.example.com/{z}/{x}/{y}.png?key=a"}, "sharepint 20 Gratis app for lønningspils, fredagspils og afterwork https://kart.example.com"),
    ({"TILE_URL": "http://kart.example.com/{z}/{x}/{y}.png"}, "TILE_URL må være"), ({"TILE_URL": "https://x.no; script-src */{z}"}, "TILE_URL må være"),
    ({"ADMIN_TOKEN": "kort"}, "ADMIN_TOKEN må ha")]
for p, (env, svar) in [(oppstart(i, f[0]), f) for i, f in enumerate(forventet)]:
    out, err = p.communicate(timeout=60); assert (out.strip() or err.strip().splitlines()[-1]).startswith(svar), (env, out, err[-300:])
print("RYTME OK")

# ---------------------------------------------------------------- vertsrollen
for r in (ola.post("invitasjon", action="ny"), ola.post("innstillinger", name="X", cadence="weekly", **OSLO), ola.delete(f"medlemmer/{kari.mid}"),
          ola.post(f"medlemmer/{OID}/vert", host=True), ola.delete()): feil(r, 403, "Bare verten")
ok(kari.post("innstillinger", name="Ny tid", cadence="weekly", area="Hamar", lat=60.79, lon=11.07))
g = ola.s["gang"]; assert (g["name"], g["area"], g["cadence"], g["lat"]) == ("Ny tid", "Hamar", "weekly", 60.79)
feil(kari.post("innstillinger", name="X", cadence="weekly", area="Paris", lat=48.8, lon=2.3), 400)
gammel = kari.token; ok(kari.post("invitasjon", action="ny")); ny = kari.token
assert ny != gammel and len(ny) >= 24 and ola.token == ny; feil(Person().join(gammel, "Sen"), 403, "virker ikke")
ok(kari.post("invitasjon", action="steng")); assert kari.get("invitasjon").json() == {"url": None, "open": False} and kari.s["gang"]["open"] is False
feil(Person().join(ny, "Sen"), 403, "tar ikke imot"); assert info(Person(), ny).json()["open"] is False and ola.get("state").status_code == 200
ok(kari.post("invitasjon", action="apne")); per = Person(); ok(per.join(ny, "Per")); per_id = per.mid
feil(kari.post("invitasjon", action="tull"), 422); feil(kari.delete(f"medlemmer/{kari.mid}"), 400, "Forlat")
ok(per.post("rsvp", status="ja"), kari.delete(f"medlemmer/{per_id}"))                                # fjernet: ute, og lenken er byttet
feil(per.get("state"), 404); assert per.c.get("/api/me").json()["gangs"] == [] and kari.s["rsvps"] == [] and kari.token != ny
feil(per.join(ny, "Per"), 403); feil(kari.post(f"medlemmer/{per_id}/vert", host=True), 404)
feil(kari.post(f"medlemmer/{kari.mid}/vert", host=False), 400, "minst én vert")
ok(kari.post(f"medlemmer/{OID}/vert", host=True)); assert ola.s["host"] is True
ok(ola.post(f"medlemmer/{kari.mid}/vert", host=False)); assert kari.s["host"] is False
ok(ola.post(f"medlemmer/{kari.mid}/vert", host=True), kari.post(f"medlemmer/{OID}/vert", host=False))
print("VERT OK")

# ---------------------------------------------------------------- flere grupper, forlate og slette
ok(kari.c.post("/api/join", json={"invite": eva.token, "name": "Kari O"}, headers=H))                # samme konto, annet navn der
me = kari.c.get("/api/me").json(); assert [(x["id"], x["host"]) for x in me["gangs"]] == [(kari.gid, True), (eva.gid, False)]
kari_hos_eva = kari.get("state", eva.gid).json()["me"]
assert kari.s["users"][str(kari.mid)] == "Kari" and eva.s["users"][str(kari_hos_eva)] == "Kari O"
assert kari_hos_eva != kari.mid and str(kari.id) not in eva.s["users"]                                # ulik id i hver gruppe, aldri kontoens
ok(kari.post("navn", eva.gid, name="Kari Olsen")); assert kari.s["users"][str(kari.mid)] == "Kari"     # navnet endres bare i den ene
tom = Person(); ok(tom.start("Tone", "Alene")); tg = tom.gid; tom.s
ok(tom.post("forlat")); assert not sql("SELECT 1 FROM gangs WHERE id=?", tg) and tom.c.get("/api/me").json()["gangs"] == []   # siste ut slukker lyset
assert not sql("SELECT 1 FROM events WHERE gang_id=?", tg)
a, b1, c1 = Person(), Person(), Person(); ok(a.start("A", "Arv")); ok(b1.join(a.token, "B")); ok(c1.join(a.token, "C"))
joined(b1, 5); joined(c1, 9); ok(a.post("places", name="As bar"), a.post("rounds", user_id=b1.mid, n=2), a.post("rounds", user_id=a.mid, n=3))
ok(a.post("forlat")); s = b1.s
assert [m["id"] for m in s["members"] if m["host"]] == [c1.mid]                                       # den som har vært med lengst, overtar
assert s["places"][0]["added_by"] is None and [(r["user_id"], r["logged_by"]) for r in s["rounds"]] == [(b1.mid, b1.mid)]
feil(b1.delete(), 403); ok(c1.delete()); feil(b1.get("state"), 404)
for t in ("members", "events", "places", "rounds"): assert not sql(f"SELECT 1 FROM {t} WHERE gang_id=?", b1.gid), t
# slett egen konto
uid = kari.id; passkey(kari.c, SoftWebauthnDevice())
ok(kari.c.delete("/api/me", headers=H)); assert kari.c.get("/api/me").status_code == 401
for t in ("users WHERE id", "members WHERE user_id", "credentials WHERE user_id", "sessions WHERE user_id", "rsvps WHERE user_id", "rounds WHERE user_id"):
    assert not sql(f"SELECT 1 FROM {t}=?", uid), t
assert ola.s["host"] is True and str(kari_hos_eva) not in eva.s["users"]
kari = Person(); ok(kari.join(ola.token, "Kari")); ok(ola.post(f"medlemmer/{kari.mid}/vert", host=True), kari.post(f"medlemmer/{OID}/vert", host=False))
print("FORLATE OK")

# ---------------------------------------------------------------- passkeys og økter
dev = SoftWebauthnDevice(); assert kari.s["has_passkey"] is False; passkey(kari.c, dev); assert kari.s["has_passkey"] is True
kid = kari.id; kari.c.post("/api/logout", json={}, headers=H); assert kari.c.get("/api/me").status_code == 401
login(kari.c, dev); assert kari.id == kid and kari.s["host"] is True
assert anon.post("/api/passkey/options", json={}, headers=H).status_code == 401
uv = lambda: (anon.post("/api/login/options", json={}, headers=H).json()["userVerification"],
              kari.c.post("/api/passkey/options", json={}, headers=H).json()["authenticatorSelection"]["userVerification"])
assert uv() == ("preferred", "preferred")                                                            # testene kjører med REQUIRE_UV=false
main.USER_VERIFICATION = main.UserVerificationRequirement.REQUIRED; assert uv() == ("required", "required")   # det som kreves, er det nettleseren blir bedt om
main.USER_VERIFICATION = main.UserVerificationRequirement.PREFERRED
tok = ok(kari.c.post("/api/device-link", json={}, headers=H)).json()["url"].split("#")[1]
mob = Person(); mob.gid = kari.gid; passkey(mob.c, SoftWebauthnDevice(), {"device": tok}, "/api/register/options"); assert mob.id == kid and mob.s
feil(mob.c.post("/api/register/options", json={"device": tok}, headers=H), 400, "utløpt")            # brukt opp
sql("UPDATE users SET last_seen=last_seen-2*86400 WHERE id=?", kid); sql("UPDATE sessions SET expires=expires-80*86400 WHERE user_id=?", kid)
assert "sp_session=" in kari.c.get("/api/me").headers.get("set-cookie", "")                          # økta forlenges mens kontoen er i bruk
assert "set-cookie" not in kari.c.get("/api/me").headers                                             # bare en gang i døgnet
cookie = kari.c.cookies.get("sp_session"); lagret = [r[0] for r in sql("SELECT token FROM sessions WHERE user_id=?", kid)]
assert cookie and cookie not in lagret and main.token_hash(cookie) in lagret                         # bare hashen ligger i databasen
tok2 = ok(kari.c.post("/api/device-link", json={}, headers=H)).json()["url"].split("#")[1]
assert not sql("SELECT 1 FROM device_links WHERE token=?", tok2) and sql("SELECT 1 FROM device_links WHERE token=?", main.token_hash(tok2))
lagret = [tuple(r) for r in sql("SELECT * FROM sessions")]; sql("DELETE FROM sessions")              # som en database fra før hashingen
gammel = main.secrets.token_urlsafe(32); sql("INSERT INTO sessions VALUES(?,?,?)", gammel, kid, int(time.time()) + DAY)
sql("DELETE FROM settings WHERE key='tokens_hashed'")
with main.tx() as c: main.hash_old_tokens(c)
assert not sql("SELECT 1 FROM device_links") and sql("SELECT 1 FROM sessions WHERE token=?", main.token_hash(gammel))
gml = TestClient(main.app); gml.cookies.set("sp_session", gammel); assert gml.get("/api/me").json()["id"] == kid   # gamle økter virker fortsatt
with main.tx() as c: main.hash_old_tokens(c)                                                         # bare en gang
assert sql("SELECT 1 FROM sessions WHERE token=?", main.token_hash(gammel))
for r in lagret: sql("INSERT INTO sessions VALUES(?,?,?)", *r)
print("PASSKEY OK")

# ---------------------------------------------------------------- Norge-sperren
from geo import GeoFilter, parse_delegated
from pathlib import Path
import ipaddress as ia
lines = ["2|ripencc|20261214|5|19830705|20261213|+0100", "ripencc|*|ipv4|*|3|summary"]
lines += [f"ripencc|NO|ipv4|{i}.0.0.0|65536|20000101|allocated|x" for i in range(1, 3)]
lines += [f"ripencc|NO|ipv4|84.150.{i}.0|256|20000101|assigned|x" for i in range(0, 200)]
lines += ["ripencc|SE|ipv4|90.0.0.0|65536|20000101|allocated|x", "ripencc|NO|ipv6|2001:4600::|23|20000101|allocated|x",
          "ripencc|NO|ipv4|5.0.0.0|256|20000101|available|x"]
v4, v6 = parse_delegated("\n".join(lines))
assert v4[0] == (int(ia.ip_address('1.0.0.0')), int(ia.ip_address('1.0.255.255'))) and len(v4) == 3  # 84.0-84.199 slått sammen til en blokk
p = Path(TMP) / "geo.txt"; p.write_text("\n".join(lines))
gf = GeoFilter(p, extra="203.0.113.0/24"); assert gf.ready
for ip in ("1.0.3.4", "2.0.9.9", "84.150.0.9", "2001:4600:1::5", "::ffff:1.0.3.4", "192.168.1.10", "172.18.0.3", "127.0.0.1", "203.0.113.7"): assert gf.allowed(ip), ip
for ip in ("1.2.3.4", "90.0.0.1", "84.150.200.1", "5.0.0.1", "8.8.8.8", "ikke-en-ip",
           "2001:0:4136:e378::1", "2002:c000:204::1", "198.18.0.1", "100.64.0.1"): assert not gf.allowed(ip), ip   # Teredo og 6to4 er ikke lokale
g2 = GeoFilter(Path(TMP) / "ingen", fail_closed=True); assert not g2.allowed("1.0.3.4") and g2.allowed("10.0.0.1")
assert GeoFilter(Path(TMP) / "ingen").allowed("8.8.8.8")                                             # ingen liste ennå: slipp inn
# iCloud Privat trafikkformidling: Apples utgangsadresser for Norge slipper inn, de for andre land gjør ikke
import geo
apple = [f"172.225.{i}.0/28,NO,,Oslo," for i in range(30)] + ["2a02:26f7:cf80::/54,NO,,Oslo,", "146.75.0.0/24,SE,,Stockholm,", "tull,NO,,,", "", "NO"]
r4, r6 = geo.parse_relay("\n".join(apple)); assert len(r4) == 30 and len(r6) == 1
assert not gf.allowed("172.225.3.5") and gf._use_relay("\n".join(apple))
for ip in ("172.225.3.5", "2a02:26f7:cf80:3ff::9", "1.0.3.4", "84.150.0.9", "2001:4600:1::5"): assert gf.allowed(ip), ip
for ip in ("172.225.3.16", "2a02:26f7:cf80:400::1", "146.75.0.5", "8.8.8.8", "90.0.0.1"): assert not gf.allowed(ip), ip
assert not gf._use_relay("172.225.99.0/28,NO,,Oslo,") and gf.allowed("172.225.3.5") and not gf.allowed("172.225.99.1")   # en liste som ser ufullstendig ut, byttes ikke inn
bare_apple = GeoFilter(Path(TMP) / "ingen2", fail_closed=True); bare_apple._use_relay("\n".join(apple))
assert not bare_apple.ready and not bare_apple.allowed("172.225.3.5")                               # uten RIPE-lista avgjør Apples liste ingenting
class AppleKlient:
    def __init__(self, **kw): pass
    async def __aenter__(self): return self
    async def __aexit__(self, *a): pass
    async def get(self, url): assert url == geo.RELAY_SOURCE; return type("Svar", (), {"text": "\n".join(apple), "raise_for_status": lambda s: None})()
ekte_http = geo.httpx.AsyncClient; geo.httpx.AsyncClient = AppleKlient
fersk = GeoFilter(p); assert not fersk.allowed("172.225.3.5"); asyncio.run(fersk.refresh_relay()); assert fersk.allowed("172.225.3.5")
geo.httpx.AsyncClient = ekte_http
lagret = (Path(TMP) / "geo-relay.txt").read_text().splitlines(); assert len(lagret) == 32 and all(",NO," in l for l in lagret)   # bare de norske linjene lagres
assert GeoFilter(p).allowed("172.225.3.5") and not GeoFilter(p, relay=False).allowed("172.225.3.5")  # huskes etter omstart; kan slås av
main.GEO_BLOCK = True; main.geo = gf
blocked = TestClient(main.app, client=("8.8.8.8", 1234))
r = blocked.get("/bli-med"); assert r.status_code == 403 and "Bare tilgjengelig i Norge" in r.text and "VPN" in r.text and r.headers["X-Robots-Tag"] == "noindex"
assert "Privat trafikkformidling" in r.text and TestClient(main.app, client=("172.225.3.5", 1234)).get("/bli-med").status_code == 200
assert TestClient(main.app, client=("84.150.0.9", 1234)).get("/bli-med").status_code == 200
main.CLIENT_IP_HEADER = "cf-connecting-ip"                                                           # bak Cloudflare Tunnel
tunnel = TestClient(main.app, client=("172.18.0.5", 1234))
assert tunnel.get("/bli-med", headers={"CF-Connecting-IP": "84.150.0.9"}).status_code == 200
assert tunnel.get("/bli-med", headers={"CF-Connecting-IP": "8.8.8.8"}).status_code == 403
assert tunnel.get("/bli-med").status_code == 403 and tunnel.get("/healthz").status_code == 200       # uten header: ikke via tunnelen
main.CLIENT_IP_HEADER = ""
assert blocked.get("/bli-med", headers={"CF-Connecting-IP": "84.150.0.9"}).status_code == 403        # uten innstillingen stoles det ikke på headeren
for side in ("/", "/robots.txt", "/sitemap.xml", "/personvern", "/static/app.js", "/healthz", "/drikkeleker", "/drikkeleker/jeg-har-aldri"):
    assert blocked.get(side).status_code == 200, side
for side in ("/start", "/admin", "/gruppe/1", "/finnes-ikke", "/drikkeleker/finnes-ikke", "/api/config", "/api/me", "/api/omrader?q=os"):
    assert blocked.get(side).status_code == 403, side
feil(blocked.post("/api/start", json={"name": "Ute", "gang": "Ute", **OSLO}, headers=H), 403, "Norge")
main.GEO_BLOCK = False
print("NORGE OK")

# ---------------------------------------------------------------- sletting av gamle data
now = int(time.time()); old = now - main.RETENTION_DAYS * DAY - 100
old_day = (main.today() - timedelta(days=main.RETENTION_DAYS + 1)).isoformat(); edge_day = (main.today() - timedelta(days=main.RETENTION_DAYS - 1)).isoformat()
glemt = Person(); ok(glemt.start("Glemt", "Glemt gruppe")); gg = glemt.gid; ok(glemt.post("rsvp", status="ja"))
sql("DELETE FROM rounds")
sql("INSERT INTO events(gang_id,day,time,closed) VALUES(?,?,'16:00',1)", K, old_day); sql("INSERT INTO events(gang_id,day,time,closed,place_name) VALUES(?,?,'16:00',1,'Nesten')", K, edge_day)
sql("INSERT INTO rounds(gang_id,user_id,n,day,logged_by,created) VALUES(?,?,2,?,?,?)", K, kid, old_day, kid, now)
sql("INSERT INTO rounds(gang_id,user_id,n,day,logged_by,created) VALUES(?,?,3,?,?,?)", K, kid, edge_day, OUID, now)
sql("INSERT INTO sessions VALUES('utlopt',?,?)", kid, now - 5)
sql("UPDATE users SET last_seen=? WHERE id=?", old, OUID); sql("UPDATE gangs SET last_active=? WHERE id=?", old, gg)
n = main.purge(); assert n == {"events": 1, "rounds": 1, "gangs": 1, "users": 1}, n
s = kari.s; assert str(OID) not in s["users"] and [(r["n"], r["logged_by"]) for r in s["rounds"]] == [(3, kari.mid)] and "Nesten" in [h["place"] for h in s["history"]]
assert not sql("SELECT 1 FROM sessions WHERE token='utlopt'") and not sql("SELECT 1 FROM gangs WHERE id=?", gg) and glemt.c.get("/api/me").json()["gangs"] == []
sql("UPDATE gangs SET last_active=? WHERE id=?", now - 3 * DAY, K); kari.s; assert sql("SELECT last_active FROM gangs WHERE id=?", K)[0][0] >= now   # bruk holder gruppen i live
# grupper der bare én er med, og kontoer uten gruppe, slettes etter SOLO_DAYS uten bruk
alene = Person("10.9.9.9"); ok(alene.start("Alene", "Ensom gruppe")); ag, aid = alene.gid, alene.id
par = Person("10.9.9.10"); ok(par.start("Par", "Pargruppe")); partner = Person("10.9.9.11"); ok(partner.join(par.token, "Partner")); pg = par.gid
fersk = Person("10.9.9.12"); ok(fersk.start("Fersk", "Fersk gruppe")); fg = fersk.gid
uten = Person("10.9.9.13"); ok(uten.start("Uten", "Forlatt gruppe")); uten_id = uten.id
sjef = Person("10.9.9.14"); ok(sjef.start("Sjef", "Sjefgruppe")); sjef_id = sjef.id; sql("UPDATE users SET is_admin=1 WHERE id=?", sjef_id)
with main.tx() as c: main.leave_gang(c, uten.gid, uten_id); main.leave_gang(c, sjef.gid, sjef_id)
foreldet = now - (main.SOLO_DAYS + 1) * DAY
sql("UPDATE gangs SET last_active=? WHERE id IN (?,?)", foreldet, ag, pg)
sql("UPDATE users SET last_seen=? WHERE id IN (?,?,?)", foreldet, aid, uten_id, sjef_id)
n = main.purge(); assert n["gangs"] == 1 and n["users"] == 2, n
assert not sql("SELECT 1 FROM gangs WHERE id=?", ag) and not sql("SELECT 1 FROM users WHERE id IN (?,?)", aid, uten_id)
assert sql("SELECT 1 FROM gangs WHERE id=?", pg) and sql("SELECT 1 FROM gangs WHERE id=?", fg) and sql("SELECT 1 FROM users WHERE id=?", sjef_id)
assert alene.c.get("/api/me").status_code == 401 and par.s and fersk.s
rydd = [p.id for p in (par, partner, fersk)] + [sjef_id]
with main.tx() as c:   # rydd etter oss, så tallene lenger ned stemmer
    for u in rydd: main.delete_user(c, u)
print("SLETTING OK")

# ---------------------------------------------------------------- stedsregisteret
E = lambda i, lat, lon, **t: {"type": "node", "id": i, "lat": lat, "lon": lon, "tags": {k.replace("_", ":"): v for k, v in t.items()}}
feil(kari.c.get("/api/bars?lat=59.91&lon=10.75"), 503, "første gang")                                # ikke hentet ennå
assert [x["name"] for x in anon.get("/api/omrader?q=os").json()] == ["Oslo"]                         # byene er likevel der, så man kan starte
bars = [E(1, 59.9130, 10.7390, name="Nærbaren", amenity="pub", addr_street="Gata", addr_housenumber="1"), E(2, 59.9200, 10.7390, name="Fjernbaren", amenity="bar"),
        E(3, 59.9131, 10.7391, amenity="bar"), {"type": "way", "id": 4, "center": {"lat": 59.9140, "lon": 10.7390}, "tags": {"name": "Huset", "amenity": "restaurant"}},
        E(5, 60.39, 5.32, name="Bergensbaren", amenity="bar")]
omr = [E(10, 59.913, 10.739, name="Oslo", place="city", population="700 000"), E(11, 60.39, 5.32, name="Bergen", place="city", population="280000"),
       E(12, 59.95, 10.80, name="Berg", place="suburb"), E(13, 60.2, 5.4, name="Berg", place="village"), E(14, 69.47, 25.51, name="Kárášjohka - Karasjok", name_no="Karasjok", place="village"),
       E(15, 59.0, 10.0, name="100%_by", place="village"), E(16, 59.0, 10.1, name="Gård", place="farm")]
class FakeResp:
    def __init__(self, data): self.data = data
    def raise_for_status(self): pass
    def json(self):
        if self.data is None: raise ValueError("feilside")
        return self.data
class FakeClient:
    up, calls = {}, []
    def __init__(self, **kw): pass
    async def __aenter__(self): return self
    async def __aexit__(self, *a): pass
    async def post(self, url, data=None):
        FakeClient.calls.append(url)
        if url == "https://nede.test": raise steder.httpx.ConnectError("nede")
        got = FakeClient.up.get(url)
        return FakeResp(got and {**got, "elements": got["elements"][1 if '"place"' in data["data"] else 0]})
ekte_klient = steder.httpx.AsyncClient; steder.httpx.AsyncClient = FakeClient
main.steder.urls[:] = ["https://nede.test", "https://feilside.test", "https://avbrutt.test", "https://b.test"]
FakeClient.up = {"https://avbrutt.test": {"remark": "runtime error: timed out", "elements": [[], []]}, "https://b.test": {"elements": [bars, omr]}}
try: asyncio.run(main.steder.refresh()); raise AssertionError("skulle feilet")
except RuntimeError as e: assert "ufullstendig" in str(e)                                            # for få treff: lista byttes ikke
assert not main.steder.ready; steder.MIN_BARS = steder.MIN_AREAS = 3
assert "oppdatert" in cli("steder") and main.steder.urls[0] == "https://b.test" and main.steder.ready and not main.steder.stale
r = kari.c.get("/api/bars?lat=59.913&lon=10.739").json()
assert [x["name"] for x in r] == ["Nærbaren", "Huset", "Fjernbaren"] and r[0]["address"] == "Gata 1" and r[0]["osm"] == "n1" and r[1]["osm"] == "w4"   # nærmest først
assert [x["name"] for x in kari.c.get("/api/bars?lat=59.913&lon=10.739&radius=300").json()] == ["Nærbaren", "Huset"]
assert kari.c.get("/api/bars?lat=48.85&lon=2.35").status_code == 400 and anon.get("/api/bars?lat=59.9&lon=10.7").status_code == 401
omrade = lambda q: [(x["name"], x["near"]) for x in anon.get("/api/omrader", params={"q": q}).json()]
assert omrade("berg") == [("Bergen", None), ("Berg", "Oslo"), ("Berg", "Bergen")], omrade("berg")
assert omrade("kárá") == omrade("KARAS") and [x[0] for x in omrade("karas")] == ["Karasjok"]         # samisk og norsk navn
assert omrade("") == omrade("%") == omrade("|") == omrade("gård") == [] and [x[0] for x in omrade("100%_")] == ["100%_by"]
FakeClient.up = {}
try: cli("steder"); raise AssertionError("skulle feilet")
except SystemExit as e: assert "gjelder fortsatt" in str(e)
assert len(kari.c.get("/api/bars?lat=59.913&lon=10.739").json()) == 3                                # alle tjenere nede: den gamle lista virker
main.steder.types = ["bar"]; assert main.steder.stale; main.steder.types = main.PLACE_TYPES          # endret PLACE_TYPES gir ny henting
n = len(FakeClient.calls); kari.c.get("/api/bars?lat=60.39&lon=5.32"); assert len(FakeClient.calls) == n   # brukersøk går aldri til Overpass
steder.httpx.AsyncClient = ekte_klient
print("STEDER OK")

# ---------------------------------------------------------------- administrator og manage.py
main._hits.clear(); adm = "/api/admin"
assert kari.c.get(adm).status_code == 403 and anon.get(adm).status_code == 401 and kari.c.get("/api/me").json()["admin"] is False
feil(kari.c.post(adm + "/claim", json={"token": "gjetter"}, headers=H), 403); ok(kari.c.post(adm + "/claim", json={"token": "admintoken-1234567890"}, headers=H))
a = kari.c.get(adm).json(); assert a["stats"]["gangs"] == len(a["gangs"]) == 2 and a["stats"]["passkeys"] == 1
assert set(a["gangs"][0]) == {"id", "name", "area", "created", "last_active", "members"}             # ikke innhold eller navn på folk
feil(kari.get("state", eva.gid), 404)                                                                # administrator ser ikke inn i andres grupper
spam = Person(); ok(spam.start("Spam", "Spam")); feil(spam.c.delete(f"{adm}/grupper/{kari.gid}", headers=H), 403)
ok(kari.c.delete(f"{adm}/grupper/{spam.gid}", headers=H)); feil(kari.c.delete(f"{adm}/grupper/{spam.gid}", headers=H), 404)
for _ in range(4): feil(kari.c.post(adm + "/claim", json={"token": "gjetter"}, headers=H), 403)
feil(kari.c.post(adm + "/claim", json={"token": "admintoken-1234567890"}, headers=H), 429)
assert "ikke lenger" in cli("admin", str(kid), "--fjern") and kari.c.get(adm).status_code == 403
assert "2 av 5000" in cli("oversikt") and "Bergensgjengen" in cli("grupper") and "vert" in cli("gruppe", str(eva.gid))
assert f"{kid}" in cli("finn", "KARI") and f"{eva.id}" in cli("finn", "kari") and "ikke med i noen" in cli("finn", "spam")
ok(spam.start("Spam", "Spam to"), spam.c.post("/api/join", json={"invite": eva.token, "name": "Spam"}, headers=H)); bot = Person(); ok(bot.join(spam.token, "Bot"))
ut = cli("fjern-gruppe", str(spam.gid), "--kontoer"); assert "--ja" in ut and "1 kontoene" in ut and spam.get("state").status_code == 200
cli("fjern-gruppe", str(spam.gid), "--kontoer", "--ja"); assert bot.c.get("/api/me").status_code == 401 and spam.c.get("/api/me").status_code == 200   # Spam er med hos Eva også
spam.gid = eva.gid; joined(spam, 3); sp = ok(spam.post("places", name="Spambaren")).json()["id"]; ok(eva.post("vote", place_id=sp), spam.post("rounds", user_id=eva.mid, n=30))
assert "--ja" in cli("fjern", str(spam.id), "--alt") and spam.c.get("/api/me").status_code == 200
cli("fjern", str(spam.id), "--alt", "--ja"); s = eva.s; assert spam.c.get("/api/me").status_code == 401 and not [p for p in s["places"] if p["id"] == sp] and s["rounds"] == []
assert not sql("SELECT 1 FROM votes WHERE place_id=?", sp)
for cmd in (("fjern", "99999"), ("gruppe", "99999"), ("finn", "Finnes ikke")):
    try: cli(*cmd); raise AssertionError("skulle feilet")
    except SystemExit as e: assert "Fant ingen" in str(e)
assert "stengt" in cli("registrering", "steng") and anon.get("/api/config").json()["open"] is False and "stengt" in cli("oversikt")
feil(Person().start("Ny"), 403, "stengt"); feil(Person().join(eva.token, "Ny"), 403, "stengt"); feil(eva.start("Kari"), 403, "stengt"); eva.s
assert "åpen" in cli("registrering", "apne") and cli("registrering") == cli("registrering", "åpne"); ok(Person().start("Ny", "Etter åpning"))
print("ADMIN OK")

# ---------------------------------------------------------------- navn
main._hits.clear(); T = kari.token
for dobbel in ("Ka\u200bri", "KARI\ufe0f", "\uff2b\uff41\uff52\uff49", "K\u2060ari", " kari\u3164", "Ka\u200dri"): feil(Person().join(T, dobbel), 409)
for tomt in ("\u3164", "\u200b\u200d", "\u2800 \ufeff", "\t\n"): feil(Person().join(T, tomt), 400)
aase = Person(); ok(aase.join(T, "  Åse \t Marie\u202e ")); assert aase.s["users"][str(aase.mid)] == "Åse Marie"
feil(Person().join(T, "åSE  marie"), 409); feil(aase.post("navn", name="K\u200bari"), 409); feil(aase.post("navn", name=" "), 400); feil(aase.post("navn", name="x" * 31), 400)
r = ok(aase.post("navn", name="ÅSE MARIE")).json(); assert r["name"] == "ÅSE MARIE" and r["handle"]    # eget navn, bare store bokstaver
feil(Person().join(T, "\ufdfa\ufdfa"), 400)                                                           # blir lengre enn 30 tegn når det normaliseres
assert main.clean_name("a\u202eb\x00c") == "abc" and main.clean_name("\U0001f469\u200d\U0001f4bb Kari") == "\U0001f469\u200d\U0001f4bb Kari"
assert main.name_key("Stra\u00dfe") == main.name_key("STRASSE") and main.name_key("P\u00e5l") != main.name_key("Pal")
pid = ok(kari.post("places", name="Bar\u200b  Usynlig\u202e", address="Gata\u200b 1")).json()["id"]
assert [(p["name"], p["address"]) for p in kari.s["places"] if p["id"] == pid] == [("Bar Usynlig", "Gata 1")]; feil(kari.post("places", name="\u200b"), 400)
print("NAVN OK")

# ---------------------------------------------------------------- prøvetid og dagsgrenser
main._hits.clear()
ny1 = Person(); ok(ny1.join(T, "Fersk")); assert ny1.s["new"] is False                                # ny gruppe: ingen har vært med i et døgn
joined(kari, 30); s = ny1.s; assert s["new"] is True and s["new_span"] == "det første døgnet" and kari.s["new"] is False
dag = (main.today() + timedelta(days=10)).isoformat()
feil(ny1.post("event", day=dag, time="18:00"), 403, "flytte kvelden det første døgnet"); feil(ny1.post("event/close"), 403, "avslutte kvelden")
feil(ny1.post("rounds", user_id=kari.mid, n=30), 403); ok(ny1.post("rounds", user_id=ny1.mid, n=2), ny1.post("rsvp", status="ja"))
r = [ny1.post("places", name=f"Fersk bar {i}") for i in range(4)]; assert [x.status_code for x in r] == [200, 200, 200, 429] and "foreslå 3 steder" in r[3].text
ok(ny1.post("vote", place_id=r[0].json()["id"])); assert kari.s["event"]["day"] != dag
fersk_gid = ny1.gid; ok(ny1.start("Fersk", "Egen gruppe")); ok(ny1.post("event", day=dag, time="18:00")); ny1.gid = fersk_gid   # prøvetid gjelder bare der man er ny
main.NEW_MEMBER_HOURS = 0; assert ny1.s["new"] is False; main.NEW_MEMBER_HOURS = 24
joined(ny1, 2); assert ny1.s["new"] is False; ok(ny1.post("event", day=dag, time="18:00"))
main._hits.clear(); r = [ny1.post("event/close") for _ in range(3)]; assert [x.status_code for x in r] == [200, 200, 429] and r[2].headers["Retry-After"] == "86400"
grenser = dict(main.DAY_LIMITS); main.DAY_LIMITS.update(move=2, round=1, place=1)
assert [ny1.post("event", day=dag, time=f"1{i}:00").status_code for i in range(3)] == [200, 200, 429]
assert [ny1.post("rounds", user_id=ny1.mid, n=1).status_code for _ in range(2)] == [200, 429]
assert [ny1.post("places", name=f"Grense {i}").status_code for i in range(2)] == [200, 429]; feil(ny1.post("places", name="Grense 0"), 409)
vertsgrenser = dict(main.HOST_DAY_LIMITS); main.HOST_DAY_LIMITS.update(move=3)
assert [kari.post("event", day=dag, time=f"1{i}:30").status_code for i in range(4)] == [200] * 3 + [429]   # verten har egne, høyere grenser
main.DAY_LIMITS.update(grenser); main.HOST_DAY_LIMITS.update(vertsgrenser)
assert all(main.HOST_DAY_LIMITS[k] > main.DAY_LIMITS[k] for k in main.DAY_LIMITS)
print("GRENSER I GRUPPEN OK")

# ---------------------------------------------------------------- vern mot botter
class Req:
    headers = {}
    def __init__(self, ip): self.client = type("C", (), {"host": ip})
assert main.limit_key(Req("2a01:799:1:2:aaaa::1")) == main.limit_key(Req("2a01:799:1:2:ffff:1:2:3")) == "2a01:799:1:2::/64"
assert main.limit_key(Req("2a01:799:1:3::1")) != main.limit_key(Req("2a01:799:1:2::1")) and main.limit_key(Req("::ffff:84.150.0.9")) == "84.150.0.9"
main._hits.clear()
for i in range(60): feil(info(Person(f"2a01:799:1:2::{i + 1:x}"), "gjetter"), 403)
feil(Person("2a01:799:1:2:dead:beef:0:1").join(T, "Bot"), 429); ok(Person("2a01:799:1:3::1").join(T, "Nabo"))   # nabonettet er ikke rammet
codes = [anon.post("/api/login/options", json={}, headers=H).status_code for _ in range(201)]; assert codes[:200] == [200] * 200 and codes[200] == 429
codes = [kari.post("rsvp", status="ja").status_code for _ in range(61)]; assert 429 in codes and codes[0] == 200 and kari.s   # skrivegrense, men lesing går
# tellerne og utfordringene tåler at endepunktene kjører i flere tråder samtidig
import threading
gammelt_bytte = sys.getswitchinterval(); sys.setswitchinterval(1e-5); main._hits.clear(); main._challenges.clear(); krasj = []
def mange():
    try:
        for i in range(600): main.put_challenge(main.Response(), {"kind": "auth", "challenge": b"x"}); main.allow(f"t{threading.get_ident()}:{i}", 5, 60)
    except Exception as e: krasj.append(repr(e))
traader = [threading.Thread(target=mange) for _ in range(8)]; [t.start() for t in traader]; [t.join() for t in traader]
sys.setswitchinterval(gammelt_bytte); assert not krasj and len(main._challenges) == 4800, (krasj[:1], len(main._challenges)); main._challenges.clear()
main._hits.clear()
codes = [Person("10.2.2.2").start(f"S{i}", f"Gruppe {i}").status_code for i in range(11)]; assert codes == [200] * 10 + [429]   # nye grupper per adresse
# grense per adresse i døgnet, så én adresse ikke kan bruke opp dagstakene for alle andre
main._hits.clear(); gammel = main.MAX_NEW_GANGS_PER_IP_DAY; main.MAX_NEW_GANGS_PER_IP_DAY = 3
r = [Person("10.4.4.4").start(f"D{i}", f"Dag {i}") for i in range(4)]; ok(*r[:3]); feil(r[3], 429, "nettverket ditt")
ok(Person("10.4.4.5").start("Nabo", "Nabogruppe")); main.MAX_NEW_GANGS_PER_IP_DAY = gammel   # andre adresser merker ingenting
main._hits.clear(); gammel = main.MAX_NEW_PER_IP_DAY; main.MAX_NEW_PER_IP_DAY = 2
r = [Person("10.5.5.5").join(T, f"Dagnavn {i}") for i in range(3)]; ok(*r[:2]); feil(r[2], 429, "nettverket ditt")
feil(Person("10.5.5.5").start("Ny", "Ny gruppe"), 429, "nettverket ditt"); main.MAX_NEW_PER_IP_DAY = gammel
# høyst MAX_SESSIONS innlogginger per konto; den eldste går ut
okt = Person("10.7.7.7"); ok(okt.start("Økter", "Øktgruppe")); okt_id = okt.id; gammel = main.MAX_SESSIONS; main.MAX_SESSIONS = 3
for _ in range(5): main.set_session(main.Response(), okt_id)
assert sql("SELECT COUNT(*) FROM sessions WHERE user_id=?", okt_id)[0][0] == 3; main.MAX_SESSIONS = gammel
# høyst MAX_KEYS passkeys per konto, både før og etter passkey-dialogen
nk = Person("10.8.8.8"); ok(nk.start("Nøkkel", "Nøkkelgruppe")); gammel = main.MAX_KEYS; main.MAX_KEYS = 2
passkey(nk.c, SoftWebauthnDevice()); passkey(nk.c, SoftWebauthnDevice()); feil(nk.c.post("/api/passkey/options", json={}, headers=H), 400, "det meste")
main.MAX_KEYS = 3; o = nk.c.post("/api/passkey/options", json={}, headers=H).json(); o["challenge"] = d(o["challenge"]); o["user"]["id"] = d(o["user"]["id"])
main.MAX_KEYS = 2; feil(nk.c.post("/api/register/verify", json=to_json_create(SoftWebauthnDevice().create({"publicKey": o}, "http://localhost:8000")), headers=H), 400, "det meste")
assert sql("SELECT COUNT(*) FROM credentials WHERE user_id=?", nk.id)[0][0] == 2; main.MAX_KEYS = gammel
def tak(navn, verdi, r, code, text):
    gammel = getattr(main, navn); setattr(main, navn, verdi)
    try: feil(r(), code, text)
    finally: setattr(main, navn, gammel)
antall = lambda t: sql(f"SELECT COUNT(*) FROM {t}")[0][0]
X = lambda: Person("10.3.0.1")
tak("MAX_USERS", antall("users"), lambda: X().join(T, "Full"), 403, "plass"); tak("MAX_GANGS", antall("gangs"), lambda: X().start("Full"), 403, "plass")
sql("UPDATE users SET created=?", now); sql("UPDATE gangs SET created=?", now)
tak("MAX_NEW_PER_DAY", antall("users"), lambda: X().join(T, "Full"), 429, "uvanlig mange"); tak("MAX_NEW_GANGS_PER_DAY", antall("gangs"), lambda: X().start("Full"), 429, "uvanlig mange")
tak("MAX_MEMBERS", len(aase.s["users"]), lambda: X().join(T, "Full"), 403, "full"); tak("MAX_GANGS_PER_USER", 1, lambda: aase.c.post("/api/start", json={"name": "Åse", "gang": "To", **OSLO}, headers=H), 400, "høyst 1")
tak("MAX_PLACES", 0, lambda: aase.post("places", name="For mye"), 400, "for mange")
print("BOTVERN OK")

# ---------------------------------------------------------------- datoforslag
main._hits.clear(); dag = lambda n: (main.today() + timedelta(days=n)).isoformat()
vert = Person("10.12.0.1"); ok(vert.start("Vert", "Datogruppe", cadence="weekly")); T2 = vert.token
a, b, c, ny = Person("10.12.0.2"), Person("10.12.0.3"), Person("10.12.0.4"), Person("10.12.0.5")
ok(a.join(T2, "Anne"), b.join(T2, "Bjørn"), c.join(T2, "Cecilie"), ny.join(T2, "Ny"))
joined(a, 2); joined(b, 2); joined(c, 2)                                                            # ny er i prøvetid
s = vert.s; d0 = s["event"]["day"]; assert s["dates"] == [] and d0 >= dag(0)
ok(vert.post("rsvp", status="ja"), a.post("rsvp", status="nei"), b.post("rsvp", status="kanskje"), c.post("rsvp", status="kanskje"), ny.post("rsvp", status="ja"))
feil(ny.post("dates", day=dag(20)), 403, "foreslå datoer")
ok(a.post("dates", day=dag(20))); s = vert.s
assert [x["day"] for x in s["dates"]] == [d0, dag(20)]                                               # datoen som sto, blir med
assert sorted(s["dates"][0]["votes"]) == sorted([vert.mid, ny.mid]) and s["dates"][1]["votes"] == []   # de som kommer, passer den
feil(a.post("dates", day=dag(20)), 409, "allerede"); feil(a.post("dates", day=dag(-1)), 400, "i dag"); feil(a.post("dates", day=dag(400)), 400, "ett år")
ok(b.post("dates", day=dag(21)), b.post("dates", day=dag(22)), vert.post("dates", day=dag(23))); feil(vert.post("dates", day=dag(24)), 400, "høyst 5")
ids = {x["day"]: x["id"] for x in vert.s["dates"]}
ok(a.post(f"dates/{ids[dag(20)]}/vote", fits=True), b.post(f"dates/{ids[dag(20)]}/vote", fits=True), ny.post(f"dates/{ids[dag(21)]}/vote", fits=True))
ok(b.post(f"dates/{ids[dag(21)]}/vote", fits=True), b.post(f"dates/{ids[dag(21)]}/vote", fits=False))   # angret
votes = {x["day"]: sorted(x["votes"]) for x in vert.s["dates"]}
assert votes[dag(20)] == sorted([a.mid, b.mid]) and votes[dag(21)] == [ny.mid]                       # også nye kan svare
feil(a.delete(f"dates/{ids[dag(22)]}"), 403, "Bare den som"); ok(vert.delete(f"dates/{ids[dag(22)]}"), vert.delete(f"dates/{ids[dag(23)]}"))
feil(ny.post(f"dates/{ids[dag(20)]}/choose"), 403, "velge dato")
assert ok(a.post(f"dates/{ids[dag(20)]}/choose")).json() == {"day": dag(20), "joined": 2}
s = vert.s; assert s["dates"] == [] and s["event"]["day"] == dag(20)
# a og b sa at dagen passet og er meldt på. Verten og ny svarte bare på andre dager og må svare på nytt. c svarte ikke på datoene og beholder svaret.
assert {x["user"]: x["status"] for x in s["rsvps"]} == {a.mid: "ja", b.mid: "ja", c.mid: "kanskje"}
ok(vert.post("dates", day=dag(30))); assert len(vert.s["dates"]) == 2; ok(vert.post("event/close")); assert vert.s["dates"] == []   # avsluttet: borte
o = ok(a.post("dates", day=dag(40))).json()["id"]; ok(b.post(f"dates/{o}/vote", fits=True), b.post("forlat"), a.post("forlat"))
d = next(x for x in vert.s["dates"] if x["id"] == o); assert d["votes"] == [] and d["added_by"] is None; ok(c.delete(f"dates/{o}"))   # gått ut: hvem som helst kan fjerne
o = ok(vert.post("dates", day=dag(50))).json()["id"]; sql("UPDATE date_options SET day=? WHERE id=?", dag(-2), o)
assert o not in [x["id"] for x in vert.s["dates"]]; main.purge(); assert not sql("SELECT 1 FROM date_options WHERE id=?", o)   # dager som har vært
evs = [r[0] for r in sql("SELECT id FROM events WHERE gang_id=?", vert.gid)]; ok(vert.delete(""))
assert not any(sql("SELECT 1 FROM date_options WHERE event_id=?", e) for e in evs) and not sql("SELECT 1 FROM date_votes WHERE user_id=?", ny.id)
print("DATOFORSLAG OK")

# ---------------------------------------------------------------- kalender
def neste(mnd, d):   # neste gang det er denne datoen: vintertid (UTC+1) i januar, sommertid (UTC+2) i juli
    t = main.today(); x = date(t.year, mnd, d); return x if x > t else date(t.year + 1, mnd, d)
vinter, sommer = neste(1, 15), neste(7, 15)
kal = Person("10.13.0.1"); ok(kal.start("Kalle", "Pils; og, sånt", cadence="none"))                  # tegn som må skrives med bakstrek
feil(kal.post("event", day=vinter.isoformat(), time="24:00"), 422); feil(kal.post("event", day=vinter.isoformat(), time="18:60"), 422)
ok(kal.post("event", day=vinter.isoformat(), time="16:30"))
r = ok(kal.get("kalender.ics")); t = r.text; flat = t.replace("\r\n ", "")                              # brettede linjer satt sammen
assert r.headers["content-type"].startswith("text/calendar") and r.headers["content-disposition"] == f'inline; filename="sharepint-{vinter}.ics"'
assert r.headers["cache-control"] == "no-store" and t.startswith("BEGIN:VCALENDAR\r\n") and t.endswith("END:VCALENDAR\r\n")
assert all(len(x.encode()) <= 75 for x in t.split("\r\n")) and "\n" not in t.replace("\r\n", "")    # høyst 75 byte, alltid CRLF
assert f"DTSTART:{vinter:%Y%m%d}T153000Z" in flat and f"DTEND:{vinter:%Y%m%d}T183000Z" in flat              # 16:30 norsk tid, tre timer
assert "SUMMARY:🍻 Pils med Pils\\; og\\, sånt" in flat and "LOCATION:Oslo\r\n" in flat and "ikke bestemt ennå" in flat
assert f"URL:http://localhost:8000/gruppe/{kal.gid}" in flat
uid, seq = re.search(r"UID:(\S+)", flat)[1], int(re.search(r"SEQUENCE:(\d+)", flat)[1])
ok(kal.post("event", day=sommer.isoformat(), time="16:30"))
pid = ok(kal.post("places", name="Bar, «Nabo»")).json()["id"]; ok(kal.post("vote", place_id=pid))
flat = ok(kal.get("kalender.ics?tema=lonningssaft")).text.replace("\r\n ", "")
assert f"DTSTART:{sommer:%Y%m%d}T143000Z" in flat and f"UID:{uid}\r\n" in flat and int(re.search(r"SEQUENCE:(\d+)", flat)[1]) >= seq   # samme avtale
assert "SUMMARY:🥤 Lønningssaft med" in flat and "LOCATION:Bar\\, «Nabo»\r\n" in flat and "Flest stemmer så langt: Bar\\, «Nabo»." in flat
g = ok(kal.get("kalender")).json(); q = parse_qs(urlsplit(g["google"]).query)
assert g["google"].startswith("https://calendar.google.com/calendar/render?") and q["action"] == ["TEMPLATE"] and q["ctz"] == ["Europe/Oslo"]
assert q["dates"] == [f"{sommer:%Y%m%d}T163000/{sommer:%Y%m%d}T193000"] and q["text"] == ["🍻 Pils med Pils; og, sånt"]
assert q["location"] == [g["location"]] and g["location"] == "Bar, «Nabo»" and g["decided"] is True and f"/gruppe/{kal.gid}" in q["details"][0]
assert g["ics"] == f"/api/gruppe/{kal.gid}/kalender.ics?tema=sharepint"
ok(kal.post("dates", day=dag(3))); feil(kal.get("kalender"), 409, "stemmer på dato"); feil(kal.get("kalender.ics"), 409)   # dagen er ikke bestemt
for x in kal.s["dates"]: ok(kal.delete(f"dates/{x['id']}"))
sql("UPDATE events SET day='' WHERE gang_id=?", kal.gid); feil(kal.get("kalender"), 409, "ingen dato")
assert anon.get(f"/api/gruppe/{kal.gid}/kalender.ics").status_code == 401
ok(kal.delete(""))
print("KALENDER OK")

# ---------------------------------------------------------------- tellerne på forsiden
def tall():
    with main.reading() as c: return main.totals(c)
main._hits.clear(); t0 = tall(); i_dag = main.today().isoformat()
v = Person("10.11.0.1"); ok(v.start("Vert", "Tellergruppe")); gjest = Person("10.11.0.2"); ok(gjest.join(v.token, "Gjest"))
ok(v.post("event", day=i_dag, time="18:00"), v.post("rsvp", status="ja"), v.post("event/close")); assert tall() == t0   # én alene er ingen kveld ute
for _ in range(2): ok(v.post("event", day=i_dag, time="18:00"), v.post("rsvp", status="ja"), gjest.post("rsvp", status="ja"), v.post("event/close"))
assert tall() == {"gangs": t0["gangs"] + 1, "evenings": t0["evenings"] + 2}             # samme gruppe telles bare én gang
with main.tx() as c: main.start_totals(c)
assert tall() == {"gangs": t0["gangs"] + 1, "evenings": t0["evenings"] + 2}             # startverdiene settes bare første gang
assert anon.get("/api/config").json()["totals"] is None                                 # under grensen vises ingenting
gammel = main.TOTALS_FROM; main.TOTALS_FROM = tall()["evenings"]
assert anon.get("/api/config").json()["totals"] == tall(); main.TOTALS_FROM = gammel
assert "Kvelder ute, totalt" in cli("oversikt")
with main.tx() as c: main.delete_gang(c, v.gid)
assert tall()["evenings"] == t0["evenings"] + 2                                          # sletting trekker ikke fra
print("TELLER OK")

# ---------------------------------------------------------------- sider og søkemotorer
r = anon.get("/robots.txt"); assert r.headers["content-type"].startswith("text/plain")
from urllib.robotparser import RobotFileParser
rp = RobotFileParser(); rp.parse(r.text.splitlines())
for x in ("Googlebot", "bingbot", "DuckDuckBot", "Googlebot-Image", "Slackbot", "Discordbot"):
    assert rp.can_fetch(x, "/") and rp.can_fetch(x, "/static/style.css"), x
    assert rp.can_fetch(x, "/api/me") and rp.can_fetch(x, "/api/config"), x                    # forsiden trenger dem når Google viser den
    assert not any(rp.can_fetch(x, p) for p in ("/api/gruppe/1/state", "/api/omrader", "/admin", "/bli-med", "/enhet", "/start", "/gruppe/1")), x
for x in ("GPTBot", "CCBot", "YandexBot", "AhrefsBot", "EnHeltUkjentRobot"): assert not rp.can_fetch(x, "/"), x
assert rp.site_maps() == ["http://localhost:8000/sitemap.xml"] and "<loc>http://localhost:8000/</loc>" in anon.get("/sitemap.xml").text
r = anon.get("/"); assert "X-Robots-Tag" not in r.headers and "<!--seo-->" not in r.text and "<!--about-->" not in r.text and "surrer i en krok" in r.text
assert "<title>SharePint – planlegg lønningspils og afterwork med gjengen</title>" in r.text and '<link rel="canonical" href="http://localhost:8000/">' in r.text
assert '<meta property="og:image" content="http://localhost:8000/static/og-sharepint.png">' in r.text and "summary_large_image" in r.text
assert 'id="how"' in r.text and "Slik fungerer det" in r.text and "fredagspils" in r.text and "afterwork" in r.text
assert anon.get("/static/og-sharepint.png").headers["content-type"] == "image/png" and anon.get("/static/og-lonningssaft.png").status_code == 200
assert "Spander en kaffe" not in r.text and "Kildekoden" not in r.text and 'href="/personvern"' in r.text
assert "img-src 'self' data: https://tile.openstreetmap.org;" in r.headers["Content-Security-Policy"]
for side in ("/bli-med", "/enhet", "/admin", "/start", "/bli-med/", "/gruppe/12"):
    r = anon.get(side); assert r.status_code == 200 and r.headers["X-Robots-Tag"] == "noindex", side
for side in ("/wp-login.php", "/gruppe/x", "/gruppe/1/2"): assert anon.get(side).status_code == 404, side
r = anon.get("/personvern"); assert r.status_code == 200 and "{{" not in r.text and "hei (krøllalfa) example (punktum) com" in r.text and "Testdriveren" in r.text and "12 måneder" in r.text
assert not __import__("re").search(r"[\w.-]+@[\w-]|mailto:", r.text) and "/static/kontakt.js" in r.text                # ingenting for roboter å plukke
a = main.about_html("Hei <b>", "https://example.com/kode?a=1&b=2", "https://example.com/kaffe")
assert a.startswith('<p class="about">Hei &lt;b&gt; <a href="https://example.com/kode?a=1&amp;b=2"') and "Spander en kaffe" in a and main.about_html("", "", "") == ""
feil(kari.c.post(f"/api/gruppe/{kari.gid}/rsvp", content=b'{"status":"ja","x":"' + b"x" * 70000 + b'"}', headers={**H, "content-type": "application/json"}), 413, "for stor")
feil(kari.c.post(f"/api/gruppe/{kari.gid}/rsvp", content=iter([b'{"status":"ja"}']), headers={**H, "content-type": "application/json"}), 411)   # uten lengde
ok(kari.post("rsvp", status="ja"))
# lekesidene: åpne for søkemotorer, i sitemapen og med alle spørsmålene i selve siden
leker = main.LEKER; sm = anon.get("/sitemap.xml").text
assert sm.count("<loc>") == 2 + len(leker["games"]) and "<loc>http://localhost:8000/drikkeleker/jeg-har-aldri</loc>" in sm
for x in ("Googlebot", "bingbot"): assert rp.can_fetch(x, "/drikkeleker") and rp.can_fetch(x, "/drikkeleker/kortleken"), x
r = anon.get("/drikkeleker"); assert r.status_code == 200 and "X-Robots-Tag" not in r.headers
assert "<title>Drikkeleker: 7 enkle leker for afterwork og fest | SharePint</title>" in r.text and '<link rel="canonical" href="http://localhost:8000/drikkeleker">' in r.text
assert all(f'href="/drikkeleker/{g["slug"]}"' in r.text for g in leker["games"]) and "Vann og brus teller like mye" in r.text
for g in leker["games"]:
    r = anon.get(f"/drikkeleker/{g['slug']}"); assert r.status_code == 200 and "{n}" not in r.text and "X-Robots-Tag" not in r.headers, g["id"]
    assert all(html.escape(x) in r.text for _, _, key in g.get("lists", []) for x in leker[key]), g["id"]   # alle spørsmålene står i siden
    assert ('id="spill"' in r.text) == g.get("play", True) and "/static/lekside.js?v=" in r.text and "/static/style.css?v=" in r.text, g["id"]
assert "<title>Jeg har aldri: regler og 40 spørsmål | SharePint</title>" in anon.get("/drikkeleker/jeg-har-aldri").text
assert "Ring of Fire" in anon.get("/drikkeleker/kortleken").text and "Sannhet eller utfordring: 40 spørsmål" in anon.get("/drikkeleker/sannhet-eller-utfordring").text
r = anon.get("/drikkeleker/", follow_redirects=False); assert r.status_code == 301 and r.headers["location"] == "/drikkeleker"
r = anon.get("/drikkeleker/finnes-ikke"); assert r.status_code == 404 and r.headers["X-Robots-Tag"] == "noindex"
# appen og sidene får tekstene fra samme fil, og ingenting i teksten kan avslutte skriptblokken
r = anon.get("/"); data = re.search(r'<script type="application/json" id="lekedata">(.*?)</script>', r.text)[1]
assert json.loads(data)["never"] == leker["never"] and "<!--lekedata-->" not in r.text and '<a href="/drikkeleker">Drikkeleker</a> · ' in r.text
assert "<" not in lekesider.data_script({**leker, "never": ["</script><b>"]}).split(">", 1)[1].rsplit("<", 1)[0]
# security.txt: finnes bare med en kontakt, og er åpen også fra utlandet
assert anon.get("/.well-known/security.txt").status_code == 404 and main.SECURITY_TXT_PATH in main.PUBLIC_PATHS
assert main.security_links("https://github.com/x/y/") == ("https://github.com/x/y/security/advisories/new", "https://github.com/x/y/blob/main/SECURITY.md")
assert main.security_links("https://gitlab.com/x/y") == ("", "") and main.security_links("https://gitlab.com/x/y", "mailto:a@b.no") == ("mailto:a@b.no", "")
main.SECURITY_CONTACT, main.SECURITY_POLICY = main.security_links("https://github.com/x/y")
r = anon.get("/.well-known/security.txt"); t = r.text
assert r.status_code == 200 and r.headers["content-type"].startswith("text/plain") and t.startswith("Contact: https://github.com/x/y/security/advisories/new\n")
utlop = date.fromisoformat(re.search(r"^Expires: (\d{4}-\d\d-\d\d)T00:00:00Z$", t, re.M)[1])
assert timedelta(days=300) < utlop - date.today() <= timedelta(days=365) and "mailto:" not in t   # aldri utløpt, aldri over ett år
assert "Policy: https://github.com/x/y/blob/main/SECURITY.md\n" in t and "Canonical: http://localhost:8000/.well-known/security.txt\n" in t
main.SECURITY_CONTACT = main.SECURITY_POLICY = ""
print("SIDER OK")
print("ALLE TESTER OK")
