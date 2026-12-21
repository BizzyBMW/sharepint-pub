# SharePint

*Del dokumenter? Nei, del en pint.*

### 🍻 [Prøv SharePint på sharepint.no](https://sharepint.no)

Gratis, uten reklame og uten noe å laste ned. Du trenger bare et navn. Drikkelekene med regler og spørsmål finner du på [sharepint.no/drikkeleker](https://sharepint.no/drikkeleker).

[![SharePint: Del dokumenter? Nei, del en pint.](app/static/og-sharepint.png)](https://sharepint.no)

En liten webapp for lønningspils, fredagspils, afterwork og andre kvelder. Hvem som helst i Norge kan lage sin egen **gruppe** og invitere de andre med en lenke. Hver gruppe har sitt eget sted på kartet og ser bare sitt eget innhold. Går gjengen ut fast, for eksempel hver fredag eller på lønningsdagen, kan den velge det, så settes neste kveld opp av seg selv. Appen kan brukes til å:

- melde seg på neste kveld (kommer / kanskje / kan ikke)
- flytte kvelden ved å trykke på datoen og velge en ny i kalenderen
- er dagen usikker: «Usikker på dagen? Foreslå flere datoer» under datoen. Gjengen foreslår opptil 5 dager og trykker på dem som passer, og den som velger dagen, melder samtidig på dem som sa at den passet. Datoen som sto, blir med som første forslag, og de som alt hadde sagt «Jeg kommer», står oppført på den. Det er valgfritt: uten forslag ser alt ut som før
- «Legg i kalenderen» ved siden av «Del med gjengen» når du har sagt at du kommer eller kanskje kommer. Den gir en kalenderfil til Apple Kalender, Outlook og andre, og en ferdig utfylt Google Kalender-lenke (først på Android, der Google-appen ikke åpner kalenderfiler). Stedet med flest stemmer blir med, ellers stedet gruppen holder til, og avtalen har en lenke tilbake til gruppen. Blir kvelden flyttet etter at du la den inn, blir knappen til «Oppdater kalenderen». Ingenting lagres på serveren; nettleseren husker bare hvilken kveld du la inn
- foreslå og stemme over steder, også barer funnet på kartet (OpenStreetMap), eller la «Tilfeldig sted» trekke ett i nærheten
- føre pilsregnskap over hvem som har spandert, og se hvem som står for tur (egen fane, for dem som vil)
- ta fram drikkeleker og spill i samme fane: «Jeg har aldri», «Hvem er mest sannsynlig», terningen, kortstokken, «Sannhet eller utfordring», «Fem sekunder» og «Snurr flaska», som velger blant dem som kommer. Alt skjer i nettleseren og lagres ikke. Lekene sier alltid «ta en slurk», og vann og brus teller like mye. Hver lek har også en åpen side under `/drikkeleker` med regler, alle spørsmålene og leken klar til å spille, så folk som søker etter for eksempel «jeg har aldri spørsmål», finner fram
- dele kvelden med «Del med gjengen»: en ferdig tekst med dag, klokkeslett, sted og lenke, klar til å lime inn i Slack, Teams eller Discord. Teksten trekkes tilfeldig blant 26–45 varianter, avhengig av tema og ukedag
- avslutte kvelden, som lagrer den i historikken. Har gruppen en fast rytme, settes neste kveld opp av seg selv

Når 25 kvelder er gjennomført, viser forsiden også «Så langt: 31 grupper og 112 kvelder ute 🍻». En kveld teller når den avsluttes og minst to har sagt «Jeg kommer», og en gruppe teller etter sin første slike kveld. Tallene går bare opp, også når gamle kvelder og grupper slettes. `manage.py oversikt` viser hvor langt det er igjen. Grensen heter `TOTALS_FROM` i `app/main.py`.

Nederst på forsiden står en linje om at tjenesten går på en liten maskin i en krok, med åpne kartdata; den kan endres eller skjules med `ABOUT_NOTE`. Setter du `SOURCE_URL`, får linjen en lenke til kildekoden, og med `DONATE_URL` en «Spander en kaffe»-lenke. Ligger kildekoden på GitHub, får `/.well-known/security.txt` også GitHubs private skjema for sårbarheter som kontakt, og `SECURITY.md` som retningslinjer. Ligger den et annet sted, setter du kontakten med `SECURITY_CONTACT`. Fila er åpen også fra utlandet, og utløpsdatoen regnes ut på nytt hver gang, så den aldri går ut.

### Grupper og verter

- **Lage:** «Lag en gruppe» på forsiden. Man skriver navnet sitt, navnet på gruppen, og velger by, tettsted eller bydel fra en liste. De som går ut fast, krysser av for det og velger rytme. Det trengs verken e-post eller passord.
- **Bli med:** Alle i gruppen kan kopiere invitasjonslenken. Den som åpner den, ser hvilken gruppe det gjelder, velger et navn og er med.
- **Verten** er den som laget gruppen. Verten kan endre navn, sted og rytme, bytte eller stenge invitasjonslenken, fjerne medlemmer, steder og runder, gjøre andre til vert og slette gruppen. Fjernes et medlem, byttes lenken samtidig.
- **Forlate:** Alle kan forlate en gruppe. Går den siste verten, overtar den som har vært med lengst. Går den siste i det hele tatt, slettes gruppen.
- **Flere grupper:** Samme konto kan være med i opptil 20 grupper, med ulike navn. Man bytter øverst i appen.
- **Slette kontoen:** «Kontoen din» under fanen «Gruppe og konto». Alt som hører til kontoen, forsvinner med en gang.

### To temaer: SharePint eller Lønningssaft

Noen arbeidsplasser vil ikke fremheve alkohol. Øverst i appen, og på innloggingssiden, er det en bryter mellom **SharePint** og **Lønningssaft**. Hver person velger selv, og valget huskes i nettleseren. Data, brukere og passkeys er de samme uansett tema.

| | SharePint | Lønningssaft |
|---|---|---|
| Slagord | «Del dokumenter? Nei, del en pint.» | «Lønningspils? Nei, lønningssaft.» |
| Farger og glass | Gyllent ølglass med skum | Bringebærrødt saftglass med isbiter |
| Regnskapet teller | pils | glass |

`BRAND` i `.env` bestemmer hvilket tema nye besøkende ser først. Temaet påvirker ikke rytmen.

Fast rytme er valgfritt, og de fleste grupper klarer seg uten. Da foreslås første kveld til førstkommende fredag, og etter at en kveld er avsluttet, står neste uten dato til noen velger en. Grupper som krysser av for fast rytme, går ut en gang i måneden på lønningsdagen (fredagen før hvis det er helg) eller hver fredag. `CADENCE` bestemmer hvilken rytme som står forhåndsvalgt når de krysser av.

### Kartsøket

Kartet finner steder som serverer alkohol, men ikke butikker: barer, puber, ølhager, nattklubber og restauranter, pluss kafeer som er merket med at de serverer øl, vin eller annen alkohol i OpenStreetMap. OSM vet ikke hvem som har skjenkebevilling, så noen restauranter uten bevilling kan dukke opp. Listen kan endres med `PLACE_TYPES` (OSM-verdier for `amenity`).

Søkene går mot et **lokalt stedsregister** (`steder.db` i datavolumet) med rundt 4 600 serveringssteder og 2 800 byer, tettsteder og bydeler i hele Norge. Det hentes fra OpenStreetMap ved første oppstart og deretter en gang i uken. Brukernes søk sendes dermed aldri videre, og kartsøket virker selv om de offentlige tjenerne er nede. Første henting tar vanligvis under et minutt. Til den er ferdig, kan man lage en gruppe i de største byene, men ikke søke etter steder. Oppdater selv med `manage.py steder`.

Nettleseren husker deg med en informasjonskapsel. **Passkey er valgfritt** og lages under «Kontoen din» av dem som vil logge inn fra flere enheter eller være sikre på å beholde kontoen. Det finnes ikke noe passordfelt, så det er ingenting å phishe. Det er med vilje, fordi domenet ligner på SharePoint.

## Kom i gang

Du trenger en maskin med Docker og Docker Compose. Kommandoene under virker likt i PowerShell på Windows og i et skall på Linux eller Mac.

```sh
cp .env.example .env
# Åpne .env i en teksteditor (notepad .env på Windows) og sett DOMAIN, ORIGIN, ACME_EMAIL,
# CONTACT_EMAIL, PRIVACY_NAME og PRIVACY_EMAIL
```

Deretter velger du hvordan tjenesten skal nås fra internett:

- **Cloudflare Tunnel** (anbefalt på Windows og på maskiner hjemme): se «Cloudflare Tunnel» under.
- **Caddy med åpne porter** (Linux-server med offentlig IP): port 80 og 443 må være åpne mot internett.
  ```sh
  docker compose up -d --build
  docker compose logs -f    # Caddy henter TLS-sertifikat automatisk
  ```

### Windows med Docker Desktop

Appen kjører fint på en Windows-maskin med Docker Desktop, men det er noen ting å passe på:

- **Bruk Cloudflare Tunnel, ikke Caddy.** Docker Desktop på Windows sender normalt ikke klientens ekte IP-adresse videre til containere bak åpne porter; alle besøkende ser ut til å komme fra en intern adresse. Da slipper IP-sperren inn alle, og hastighetsgrensene deles av alle brukere. Bak tunnelen leser appen den ekte adressen fra Cloudflare, og du slipper å åpne porter i Windows-brannmuren og ruteren.
- **Docker Desktop må kjøre.** Slå på «Start Docker Desktop when you sign in to your computer» under Settings → General. Docker Desktop starter først når en bruker er logget inn, så etter omstart av maskinen må noen logge inn (eller sett opp automatisk innlogging). Containerne starter da av seg selv.
- **Maskinen må ikke sove.** Sett «Hvilemodus» til «Aldri» under Strøm og batteri i Windows-innstillingene.
- **Windows Update starter maskinen på nytt** av og til. Tjenesten er nede til noen har logget inn igjen.

Sjekk at alt går etter en omstart:

```powershell
docker compose -f docker-compose.tunnel.yml ps
```

Gå så til forsiden og trykk «Lag en gruppe».

### Før du åpner for alle

- Sett `PRIVACY_NAME` og `PRIVACY_EMAIL`. Personvernsiden (`/personvern`) må si hvem som er ansvarlig, og hvor folk kan henvende seg. Uten adressen står det en advarsel i loggen og på siden. Bruk gjerne en egen adresse eller et alias. Den står skrevet med ord i koden («navn (krøllalfa) …») og gjøres om til en lenke i nettleseren, så enkle roboter ikke plukker den opp til søppelpost.
- Les gjennom `app/static/personvern.html` og se at den stemmer med hvordan du kjører tjenesten, særlig hvem som ser trafikken og hvor lenge du tar vare på sikkerhetskopier (teksten sier 15 dager).
- Bestem domenet. Passkeys er knyttet til det, så et bytte senere låser folk ute.
- Vurder en annen leverandør av kartfliser, se «OpenStreetMap».

### DNS

Hos registraren (Norid-forhandleren) legger du inn:

| Navn | Type | Verdi |
|---|---|---|
| `sharepint.no` | A | maskinens offentlige IPv4 |
| `sharepint.no` | AAAA | maskinens IPv6, hvis du har |
| `www` | CNAME | `sharepint.no` |

Kjører maskinen hjemme bak NAT, må port 80 og 443 videresendes til den. Har du ikke fast IP, trenger du dynamisk DNS. Et alternativ er Cloudflare Tunnel, se under.

### Cloudflare Tunnel

Står maskinen hjemme eller på et kontornett, eller kjører den Windows med Docker Desktop, er en tunnel bedre enn å åpne porter: ingen portvideresending, hjemme-IP-en skjules, og du trenger verken fast IP eller dynamisk DNS. Ulempen er at Cloudflare avslutter TLS og dermed kan se trafikken.

1. Flytt DNS for domenet til Cloudflare (bytt navnetjenere hos registraren).
2. I Cloudflare Zero Trust: **Networks → Tunnels → Create a tunnel** (Cloudflared). Kopier tokenet inn som `TUNNEL_TOKEN` i `.env`.
3. Legg til et **Public hostname** for domenet med tjenesten `http://app:8000`.
4. Start med tunnel-oppsettet i stedet for det vanlige:
   ```sh
   docker compose -f docker-compose.tunnel.yml up -d --build
   ```

Oppsettet bruker `cloudflared` i stedet for Caddy og setter `CLIENT_IP_HEADER=CF-Connecting-IP`, slik at IP-sperren og hastighetsgrensene ser klientens ekte adresse. Sett aldri `CLIENT_IP_HEADER` når appen også kan nås utenom tunnelen; da kan adressen forfalskes.

Slå av **Rocket Loader** og **Email Address Obfuscation** for domenet i Cloudflare. De setter inn egne skript, som appens strenge CSP blokkerer.

Vil du ha landsperren i Cloudflare også, lag en WAF-regel (Security → WAF → Custom rules) som blokkerer når stien begynner med `/api/` og landet ikke er Norge. Da stoppes trafikken før den når maskinen din, og appens egen sperre blir reserve. Ikke blokker hele domenet: forsiden skal være åpen for søkemotorer. Cloudflare plasserer adresser etter egen geolokasjon, så en og annen norsk adresse i utlandet kan bli stoppet der selv om appen ville sluppet den inn.

Med `CAA`-oppføringen `0 issue "letsencrypt.org"` kan bare Let's Encrypt utstede sertifikat for domenet.

## Bare i Norge

- **Norske IP-adresser:** Appen slipper bare inn adresser som RIPE NCC har tildelt Norge. Lista hentes fra [RIPE sin offentlige statistikk](https://ftp.ripe.net/pub/stats/ripencc/) ved oppstart og deretter hver dag, og lagres i datavolumet så den virker etter omstart. Det trengs ingen lisensnøkkel. Andre ser en enkel side med teksten «Bare tilgjengelig i Norge» og et tips om VPN og jobbnett, som kan gi utenlandsk adresse. Lokale adresser (hjemmenett, Docker) slipper alltid inn. Teredo- og 6to4-adresser regnes ikke som lokale, selv om Python gjør det.
  - **iCloud Privat trafikkformidling** sender Safari på iPhone, iPad og Mac ut via Apples adresser, som ikke er tildelt Norge. Apple publiserer [hvilke adresser som brukes for hvilket land](https://mask-api.icloud.com/egress-ip-ranges.csv), og appen henter lista hver dag og slipper inn dem som er merket med Norge. Mange deler samme adresse der, så hastighetsgrensene per adresse deles av flere. Slå av med `GEO_PRIVATE_RELAY=false`.
  - Dette er tildelingsland, ikke posisjon. Nordmenn på ferie med mobildata har som regel fortsatt norsk IP. En utenlandsk VPN med norske servere slipper inn.
  - Vil du slippe inn et bestemt nett i utlandet, legg det i `GEO_ALLOW`. Slå av hele sperren med `GEO_BLOCK=false`.
  - Forsiden (`/`), `robots.txt`, `sitemap.xml` og filene under `/static/` er åpne for alle, så søkemotorer og lenkeforhåndsvisninger kan lese dem. Det er faste filer uten data. Personvernsiden og lekesidene under `/drikkeleker` er også åpne. Innlogging, invitasjonssiden og alt under `/api/` er bare for Norge.
  - Sperren stoler på at Caddy setter klientens ekte IP. Caddy overskriver `X-Forwarded-For` fra klienten, og appen er ikke eksponert direkte, så adressen kan ikke forfalskes. Bak Cloudflare Tunnel leser appen adressen fra `CF-Connecting-IP` i stedet (`docker-compose.tunnel.yml` setter dette).
- **Kart og søk:** Kartet kan ikke flyttes ut av Norge. Kartsøket avviser punkter utenfor Norge, og stedsregisteret er hentet med Norges grense i OpenStreetMap, så det kommer aldri treff fra Sverige eller Finland. Svalbard er med.
- **Norsk språk og format:** Alle tekster er på norsk. Dato skrives som `dd.mm.åååå` og klokkeslett som `tt:mm` med 24 timer, uansett hvilket språk nettleseren står på. Serveren regner datoer i norsk tid (Europe/Oslo). Selve passkey-dialogen kommer fra operativsystemet og følger språket der.

## Søkemotorer

Bare forsiden skal dukke opp i søk:

- `/robots.txt` slipper til Google, Bing og DuckDuckGo, og ber alle andre roboter holde seg unna. De tre får lese forsiden og de to API-adressene den trenger, men ikke resten av `/api/`, `/admin`, `/start`, `/bli-med`, `/enhet` og `/gruppe/`. Fila peker til `/sitemap.xml`, som inneholder forsiden og lekesidene.
- Robotene som lager lenkeforhåndsvisninger (Slack, Discord, X, Facebook og LinkedIn) får også lese forsiden. De henter bare tittel, beskrivelse og bilde og indekserer ikke.
- Google får hente `/api/me` og `/api/config`, fordi forsiden spør om dem når den vises. Uten dem viste Googles kopi av forsiden «Noe gikk galt». Resten av `/api/` er stengt for roboter, og alt under `/api/` sendes med `noindex`.
- Lekesidene (`/drikkeleker` og én side per lek) lages når appen starter, fra `app/leker.json`. Teksten står i selve HTML-en, så søkemotorene leser alle reglene og spørsmålene uten å kjøre skript, og hver side har egen tittel, beskrivelse og kanonisk adresse. Med `BRAND=lonningssaft` heter oversikten `/leker`. Lenken nederst på forsiden fører dit.
- Tittel, beskrivelse og «Slik fungerer det» på forsiden bruker ordene folk søker på: lønningspils, fredagspils, afterwork, pilsregnskap og hvem som spanderer. Søkemotorene besøker ofte fra utlandet, så forsiden sier da i en vanlig setning at tjenesten bare er for Norge, i stedet for å vise en feilmelding.
- Bildet i lenkeforhåndsvisningen er `app/static/og-sharepint.png` eller `og-lonningssaft.png` (1200 × 630), etter temaet i `BRAND`.
- `robots.txt` er en beskjed til roboter som følger reglene, ikke en sperre. Listene heter `SEARCH_BOTS` og `PREVIEW_BOTS` i `app/main.py`.
- Forsiden har tittel, beskrivelse, kanonisk adresse og Open Graph-merking, så treff i søk og lenker limt inn i Slack, Teams og Discord får navn og beskrivelse. Adressen hentes fra `ORIGIN`.
- Alle andre sider sendes med `X-Robots-Tag: noindex`, og adresser som ikke finnes, svarer 404.

Vil du ikke ha tjenesten i søk i det hele tatt, tøm `SEARCH_BOTS` i `app/main.py`.

## Brukere og passkeys

- **Invitasjonslenken:** `/bli-med#<token>`. Hver gruppe har sitt eget tilfeldige token. Det ligger etter `#`, så det sendes ikke i adressen og havner ikke i tilgangslogger.
- **Navn:** Navnet vises for de andre i gruppen og kan endres under «Kontoen din». Da endres det også i regnskapet og historikken i den gruppen, men ikke i andre grupper. Passordbehandleren kan fortsatt vise det gamle navnet på passkeyen; det påvirker ikke innloggingen. To i samme gruppe kan ikke hete det samme, og navn som bare skiller seg i store og små bokstaver eller i tegn som ikke synes, regnes som like.
- **Passkey (valgfritt):** «Lag passkey» under «Kontoen din». Uten passkey er kontoen tapt hvis informasjonskapselen slettes, økta utløper etter 90 dager uten bruk, eller man logger ut. Da må man bli med på nytt under et nytt navn. Verter får en påminnelse om å lage passkey, siden en vert som mister kontoen, også mister styringen av gruppen.
- **Ny enhet:** Under «Kontoen din» lager «Legg til en annen enhet» en engangslenke som varer i 15 minutter. Åpne den på den andre enheten og lag en passkey der. De fleste passkeys synkroniseres uansett via iCloud-nøkkelring, Google eller en passordbehandler.
- **Prøvetid:** Det første døgnet i en gruppe kan et nytt medlem melde seg på, stemme, foreslå tre steder og logge egne runder, men ikke flytte eller avslutte kvelden eller logge runder på andre. Verten har ingen prøvetid, og den gjelder ikke før noen har vært med i gruppen i over et døgn. Lengden settes med `NEW_MEMBER_HOURS`; `0` slår den av.

## Administrator

Vertene styrer gruppene sine selv. Den som driver tjenesten, administrerer **lokalt på maskinen der appen kjører**. Åpne PowerShell eller et skall på maskinen og kjør (med Cloudflare Tunnel: legg til `-f docker-compose.tunnel.yml` etter `docker compose`):

```sh
docker compose exec app python manage.py oversikt              # tall for tjenesten
docker compose exec app python manage.py grupper               # alle grupper, nyeste først
docker compose exec app python manage.py gruppe 12              # medlemmene i én gruppe
docker compose exec app python manage.py finn "Navn"           # kontoer med dette navnet, i alle grupper
docker compose exec app python manage.py fjern 34 --ja         # slett en konto (id fra «finn» eller «gruppe»)
docker compose exec app python manage.py fjern-gruppe 12 --ja   # slett en gruppe med alt innhold
docker compose exec app python manage.py steder                # oppdater stedsregisteret nå
```

Slettinger viser først hva som skjer, og utføres bare med `--ja`. Tallene i oversikten er opptellinger av det som alt ligger i databasen; appen logger ikke hva brukerne gjør.

### Ved misbruk

```sh
docker compose exec app python manage.py registrering steng          # 1. ingen nye grupper eller kontoer
docker compose exec app python manage.py grupper                     # 2. se hva som har kommet
docker compose exec app python manage.py fjern-gruppe 12 --kontoer --ja   # 3. slett gruppen og kontoene som bare er med der
docker compose exec app python manage.py registrering apne           # 4. åpne igjen
```

Å stenge er en nødbrems. De som er med fra før, merker ingenting. Plages en gruppe av én person, kan verten fjerne vedkommende selv. Med `fjern 34 --alt --ja` forsvinner også stedene og rundene kontoen la inn.

### Fanen «Admin» (valgfri)

Vil du ha oversikten i appen også, gi en konto administratorrollen fra maskinen:

```sh
docker compose exec app python manage.py admin 34           # gi tilgang
docker compose exec app python manage.py admin 34 --fjern   # ta den bort
```

Fanen viser tallene og en liste over gruppene, med mulighet til å slette dem. Den viser ikke hvem som er med eller hva de gjør, og administratoren kommer ikke inn i andres grupper. Lag en passkey på en slik konto.

Det går også an å gi rollen over nett: sett `ADMIN_TOKEN` i `.env` og åpne `https://sharepint.no/admin#<ADMIN_TOKEN>` mens du er logget inn. Dette er avslått så lenge `ADMIN_TOKEN` står tom, som er standard.

## Sikkerhet

- Ingen passord. Uten passkey er kontoen knyttet til informasjonskapselen i nettleseren; med passkey (WebAuthn, med krav om brukerbekreftelse) kan man logge inn igjen. Øktinformasjonskapselen er `HttpOnly`, `Secure` og `SameSite=Lax`, varer i 90 dager og forlenges så lenge kontoen er i bruk.
- Alt innhold hører til en gruppe, og hvert kall sjekker at man er medlem. Andre får samme svar som om gruppen ikke fantes. Testene prøver alle rutene fra en annen gruppe.
- Hver person har en egen id i hver gruppe. Den som er med i to grupper sammen med deg, kan ikke se på id-en at «Kari» i den ene er den samme som «K» i den andre.
- Økter og engangslenker lagres bare som hash (SHA-256). En kopi av databasen, for eksempel en sikkerhetskopi på avveie, gir ingen vei inn i kontoene. Økter fra eldre versjoner gjøres om ved første oppstart. Den endringen kan ikke tas tilbake: går du tilbake til en versjon fra før, må alle uten passkey bli med på nytt.
- Forespørsler over 64 kB avvises før de leses inn.
- Invitasjonslenken er eneste sperre mot at utenforstående blir med i en gruppe. Verten bør stenge når alle er inne, og bytte lenken hvis den kommer på avveie.
- Alle endrende API-kall krever headeren `x-sharepint: 1` og riktig `Origin`. Det stopper CSRF.
- Streng CSP: bare egne skript, og bilder bare fra flistjeneren i `TILE_URL`. Flistjeneren krever `Referer`, så kartflisene sender med domenet (ikke stien); ellers sendes ingen `Referer` ut av appen. Leaflet og fontene ligger lokalt, så det lastes ingenting fra tredjeparts-CDN.
- Appcontaineren kjører som en vanlig bruker uten rettigheter, med skrivebeskyttet filsystem og `cap_drop: ALL`.
- Kartsøket går bare til din egen server. Posisjonen sendes bare når brukeren selv trykker «Bruk min posisjon», avrundes til omtrent 100 meter og lagres ikke. Stedet en gruppe holder til, lagres med samme avrunding.
- Stedsregisteret hentes fra tre offentlige Overpass-tjenere etter tur (`overpass-api.de`, `overpass.openstreetmap.fr`, `overpass.private.coffee`). Svaret brukes bare hvis det er komplett; ellers gjelder den gamle listen, og appen prøver igjen senere. Tjenerne kan endres med `OVERPASS_URL`.

## Lagring og sletting

Appen lagrer bare det den trenger: visningsnavn, passkey (offentlig nøkkel), gruppene med sted, påmeldinger, stemmer og runder. Ingen e-postadresser, og IP-adresser lagres ikke i databasen.

| Data | Lagres | Hvorfor |
|---|---|---|
| Kommende kveld | kan settes høyst ett år fram i tid | lengre fram er det ingen som planlegger |
| Datoforslag og hvem de passer for | til en dag er valgt, kvelden avsluttes eller dagen har vært | |
| Avsluttede kvelder, påmeldinger og stemmer | 12 måneder etter kvelden | historikk og «kvelder» i regnskapet |
| Runder i regnskapet | 12 måneder | hvem som står for tur avgjøres av det siste året |
| Kontoer (navn og passkeys) | til 12 måneder uten bruk, eller 14 dager uten bruk hvis kontoen ikke er med i noen gruppe | da slettes kontoen og alt som hører til. Administratorer slettes bare etter 12 måneder |
| Grupper | til 12 måneder uten bruk, 14 dager uten bruk hvis bare én er med, eller til verten sletter dem | da slettes alt innholdet. Den korte fristen hindrer at tomme grupper fra roboter fyller takene |
| Økter | 90 dager etter siste bruk | forlenges daglig mens kontoen brukes; utløpte slettes daglig |
| Lenke for ny enhet | 15 minutter | |
| Foreslåtte steder | til noen fjerner dem | ingen persondata; «foreslått av» nulles når den som foreslo det, går ut |
| Tilgangslogg (Caddy, med IP-adresser) | høyst 3 × 5 MB | roteres av Docker, se `logging` i `docker-compose.yml` |

Appen fører ingen tilgangslogg selv (`--no-access-log` i `app/Dockerfile`); den logger bare advarsler og feil. Bak Cloudflare Tunnel finnes det dermed ingen tilgangslogg på maskinen.

Slettingen kjører ved oppstart og deretter en gang i døgnet. Fristen på 12 måneder kan endres med `RETENTION_DAYS`, og fristen på 14 dager heter `SOLO_DAYS` i `app/main.py`. Regnskapet viser dermed alltid de siste 12 månedene, ikke «all tid». Husk at sikkerhetskopier du tar selv, ikke slettes av appen.

## Vern mot botter

Det finnes ingen CAPTCHA, med vilje: det ville betydd skript fra en tredjepart og sporing av brukerne. I stedet er det som er åpent for alle, begrenset:

- Innlogging, oppstart og invitasjoner: høyst 200 kall per 10 minutter per adresse.
- Feil invitasjon: 60 forsøk i timen per adresse. Tokenet har 144 tilfeldige biter og kan ikke gjettes.
- Nye kontoer: høyst 60 i timen og `MAX_NEW_PER_IP_DAY` (100) i døgnet per adresse, `MAX_NEW_PER_DAY` (1000) i døgnet og `MAX_USERS` (20 000) totalt.
- Nye grupper: høyst 10 i timen og `MAX_NEW_GANGS_PER_IP_DAY` (20) i døgnet per adresse, `MAX_NEW_GANGS_PER_DAY` (200) i døgnet og `MAX_GANGS` (5000) totalt.
- Grensene per adresse i døgnet er en tidel av dagstakene, så én adresse ikke kan bruke opp et dagstak og stenge ute alle andre. Grupper der bare én er med, og kontoer uten gruppe, slettes etter 14 dager uten bruk, så de heller ikke fyller takene over tid.
- Per konto: høyst 10 passkeys og 20 innlogginger. Logger man inn på en 21. enhet, logges den eldste ut.
- Per gruppe: høyst `MAX_MEMBERS` (100) medlemmer og 100 steder.
- Innloggede brukere: høyst 60 endringer og 60 kartsøk i minuttet.
- Per medlem i døgnet: 20 nye steder, 20 runder, 20 flyttinger av kvelden og 2 avsluttede kvelder. Verten har høyere grenser: 100 runder, 100 flyttinger og 10 avsluttede kvelder, og steder til gruppetaket på 100.
- Lekene under Pilsregnskap kjører bare i nettleseren og sender ingenting til serveren.
- Misbruk i én gruppe rammer bare den gruppen. Verten kan fjerne medlemmer, og du kan stenge all registrering med én kommando (se «Administrator»).
- I tillegg slipper bare norske IP-adresser inn (se over).

Grensene per adresse deles av et helt kontor bak samme IPv4-adresse. For IPv6 telles hele nettet (/64) under ett, fordi én kunde rår over milliarder av adresser. Grensene ligger i minnet og nullstilles ved omstart. Takene på nye kontoer og grupper og prøvetiden regnes fra databasen og overlever omstart.

Dette bremser misbruk, men hindrer det ikke helt. En avsluttet kveld kan ikke angres; sikkerhetskopien (se under) er veien tilbake. Følg med på `manage.py oversikt` den første tiden, og øk takene når tjenesten vokser.

## Backup

Alt ligger i en SQLite-fil i Docker-volumet `data`. Stedsregisteret (`steder.db`) ligger samme sted, men trenger ikke backup, for det hentes på nytt:

```sh
docker compose exec app python -c "import sqlite3;s=sqlite3.connect('/data/sharepint.db');d=sqlite3.connect('/data/backup.db');s.backup(d)"
docker compose cp app:/data/backup.db ./sharepint-backup.db
```

Gi fila et navn med dato etterpå, og legg den et annet sted enn på samme disk. Kjører du med Cloudflare Tunnel, legg til `-f docker-compose.tunnel.yml` etter `docker compose` i begge kommandoene.

## Kjøre lokalt uten Docker

```sh
cd app
pip install -r requirements.txt
DOMAIN=localhost ORIGIN=http://localhost:8000 DB_PATH=./dev.db uvicorn main:app --reload
# åpne http://localhost:8000
```

Eller med Docker, uten Caddy og TLS:

```sh
docker compose -f docker-compose.test.yml up -d --build
# åpne http://localhost:8000
docker compose -f docker-compose.test.yml down -v   # stopp og slett testdataene
```

Passkeys fungerer på `http://localhost` uten TLS i Chrome, Edge, Firefox og Safari.

Testene kjøres med `python tests/test_api.py` og trenger i tillegg pakkene i `tests/requirements.txt`. På GitHub kjøres de automatisk ved hver endring på `main` og i hver pull request (`.github/workflows/test.yml`).

## OpenStreetMap

Kartfliser kommer som standard fra `tile.openstreetmap.org`. De er gratis og greie i starten, men [bruksreglene](https://operations.osmfoundation.org/policies/tiles/) sier at tilgangen kan stenges uten varsel, og at tjenester som ber om penger eller donasjoner, er særlig utsatt. Får dere mange brukere, bytt til en leverandør med avtale (for eksempel MapTiler eller Stadia) med `TILE_URL` og `TILE_ATTRIBUTION` i `.env`. Da oppdateres også CSP-en og personvernsiden. Nettleseren henter flisene direkte, så nøkkelen i adressen er synlig for alle; begrens den til domenet ditt hos leverandøren.

## Struktur

```
docker-compose.yml   app + Caddy
docker-compose.tunnel.yml   app + Cloudflare Tunnel (uten åpne porter)
docker-compose.test.yml     lokal testversjon
Caddyfile            TLS og videresending
.env.example         innstillinger
app/main.py          FastAPI: grupper, kontoer og passkeys, API
app/steder.py        stedsregisteret for hele Norge
app/leker.json       spørsmål, regler og tekster til lekene; brukes av appen og lekesidene
app/lekesider.py     de åpne lekesidene under /drikkeleker
app/geo.py           norske IP-blokker og Norges grenser
app/manage.py        lokal administrasjon fra kommandolinjen
app/static/          enkeltside (HTML, CSS, JS) og personvernside, med Leaflet og fonter lokalt
tests/test_api.py    tester for hele API-et
.github/workflows/   kjører testene på GitHub
LICENSE              MIT-lisensen
SECURITY.md          slik melder du en sikkerhetsfeil
```

## Lisens

Koden er fri programvare under [MIT-lisensen](LICENSE): du kan bruke, endre og dele den, så lenge lisensteksten følger med.

Mappen `app/static/vendor/` inneholder andres arbeid, med egne lisenser:

- [Leaflet](https://leafletjs.com) 1.9.4, BSD 2-Clause
- Skriftene [Work Sans](https://fonts.google.com/specimen/Work+Sans) og [Alfa Slab One](https://fonts.google.com/specimen/Alfa+Slab+One), SIL Open Font License 1.1

Kartdata og kartfliser kommer fra [OpenStreetMap](https://www.openstreetmap.org/copyright) og er lisensiert under ODbL.
