'use strict';
{
const $ = id => document.getElementById(id);
const h = (tag, props = {}, ...kids) => {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === 'class') el.className = v;
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (v !== null && v !== undefined && v !== false) el.setAttribute(k, v === true ? '' : v);
  }
  for (const k of kids.flat()) if (k !== null && k !== undefined && k !== false) el.append(k);
  return el;
};

/* ------------------------------------------------ tema og tekster */
const BRANDS = ['sharepint', 'lonningssaft'];
let BRAND = document.documentElement.dataset.brand === 'lonningssaft' ? 'lonningssaft' : 'sharepint';
try { const b = localStorage.getItem('sp_brand'); if (BRANDS.includes(b)) BRAND = b; } catch (e) {}
const MONTHLY = document.documentElement.dataset.cadence === 'monthly';
const TEXTS = {
  sharepint: {
    name: 'SharePint', tagline: 'Del dokumenter? Nei, del en pint.', next: 'Neste pils',
    title: `SharePint – planlegg ${MONTHLY ? 'lønningspils' : 'fredagspils'} og afterwork med gjengen`,
    mapH: 'Finn steder i nærheten', mapAria: 'Kart over steder i nærheten', ledgerH: 'Pilsregnskap',
    unitAria: 'Antall pils', spent: 'Pils spandert', glassAria: 'Ølglass som fylles etter antall påmeldte',
    footer: 'SharePint er en pilsapp for gjengen, ikke Microsoft SharePoint. Her skriver du aldri inn passord.',
    about: `En liten app for ${MONTHLY ? 'lønningspils' : 'fredagspils'}, afterwork og andre kvelder ute med gjengen.`,
    stampTop: MONTHLY ? 'LØNNINGSPILS' : 'FREDAGSPILS',
    stampAria: `Stempel: ${MONTHLY ? 'Lønningspils' : 'Fredagspils'} certified, 100 % uoffisielt`,
    featLedger: 'Før pilsregnskap over hvem som har spandert, og se hvem som står for tur.',
    gamesH: 'Drikkeleker og spill', featGames: 'Ta fram drikkeleker og spill når kvelden er i gang.',
    howDate: 'Fast fredagspils, lønningspils eller afterwork. Alle svarer med ett trykk.',
    howPlace: 'Stem på puben, eller la terningen velge en bar i nærheten.',
    howLedger: 'Se hvem som står for tur til å spandere, og ta fram drikkeleker.',
    faqWork: 'Ja. Den er laget for lønningspils og afterwork med kollegaer. Vil dere ikke ha øl i sentrum, kan hver enkelt bytte til Lønningssaft øverst.',
    unit: 'pils', count: n => n + ' pils i glasset', cheers: '🍻',
  },
  lonningssaft: {
    name: 'Lønningssaft', tagline: 'Lønningspils? Nei, lønningssaft.', next: 'Neste lønningssaft',
    title: 'Lønningssaft – planlegg sosiale kvelder med gjengen',
    mapH: 'Finn steder i nærheten', mapAria: 'Kart over steder i nærheten', ledgerH: 'Runderegnskap',
    unitAria: 'Antall glass', spent: 'Glass spandert', glassAria: 'Saftglass som fylles etter antall påmeldte',
    footer: 'Lønningssaft er en app for sosiale kvelder med gjengen. Her skriver du aldri inn passord.',
    about: 'En liten app for sosiale kvelder med gjengen på lønningsdagen.',
    stampTop: 'LØNNINGSSAFT', stampAria: 'Stempel: Lønningssaft certified, 100 % uoffisielt',
    featLedger: 'Før regnskap over hvem som har spandert, og se hvem som står for tur.',
    gamesH: 'Leker og spill', featGames: 'Ta fram leker og spill når kvelden er i gang.',
    howDate: 'Hver fredag, på lønningsdagen eller når det passer. Alle svarer med ett trykk.',
    howPlace: 'Stem på kafé eller restaurant, eller la terningen velge et sted i nærheten.',
    howLedger: 'Se hvem som står for tur til å spandere, og ta fram leker.',
    faqWork: 'Ja. Den er laget for sosiale kvelder med kollegaer, og ingen trenger å drikke alkohol.',
    unit: 'glass', count: n => n === 1 ? '1 glass skjenket' : n + ' glass skjenket', cheers: '🥤',
  },
};
let T = TEXTS[BRAND];
function applyBrand() {
  T = TEXTS[BRAND];
  document.documentElement.dataset.brand = BRAND;
  document.querySelectorAll('[data-t]').forEach(el => { if (T[el.dataset.t]) el.textContent = T[el.dataset.t]; });
  document.querySelectorAll('[data-ta]').forEach(el => { if (T[el.dataset.ta]) el.setAttribute('aria-label', T[el.dataset.ta]); });
  document.querySelectorAll('.brandswitch button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.brand === BRAND)));
  document.title = T.title;
  const fav = document.querySelector('link[rel=icon]'); if (fav) fav.href = '/static/favicon-' + BRAND + '.svg';
}
applyBrand();
document.querySelectorAll('.brandswitch').forEach(sw => sw.addEventListener('click', e => {
  const b = e.target.closest('button[data-brand]'); if (!b || b.dataset.brand === BRAND) return;
  BRAND = b.dataset.brand;
  try { localStorage.setItem('sp_brand', BRAND); } catch (err) {}
  applyBrand(); drawTotals();
  if (S) render();
}));

/* ------------------------------------------------ API */
async function api(path, body, method) {
  const opt = { method: method || (body === undefined ? 'GET' : 'POST'), headers: { 'x-sharepint': '1' }, credentials: 'same-origin' };
  if (body !== undefined) { opt.headers['content-type'] = 'application/json'; opt.body = JSON.stringify(body); }
  const r = await fetch(path, opt);
  let data = null; try { data = await r.json(); } catch (e) {}
  if (!r.ok) { const err = new Error((data && data.detail && (typeof data.detail === 'string' ? data.detail : 'Ugyldig forespørsel')) || 'Noe gikk galt'); err.status = r.status; throw err; }
  return data;
}

let toastT;
function toast(msg, ms) { const t = $('toast'); t.textContent = msg; t.classList.add('show'); clearTimeout(toastT); toastT = setTimeout(() => t.classList.remove('show'), ms || 2600); }
let dlgCb = null;
function ask(text, cb) { $('dlgText').textContent = text; dlgCb = cb; $('dlg').hidden = false; $('dlgOk').focus(); }
$('dlgOk').addEventListener('click', () => { $('dlg').hidden = true; const cb = dlgCb; dlgCb = null; cb && cb(); });
$('dlgNo').addEventListener('click', () => { $('dlg').hidden = true; dlgCb = null; });
document.addEventListener('keydown', e => { if (e.key === 'Escape' && !$('dlg').hidden) $('dlgNo').click(); });

/* ------------------------------------------------ passkeys */
const dec = s => { s = s.replace(/-/g, '+').replace(/_/g, '/'); while (s.length % 4) s += '='; return Uint8Array.from(atob(s), c => c.charCodeAt(0)).buffer; };
const enc = b => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');

async function createPasskey(startBody, path) {
  const o = await api(path || '/api/register/options', startBody);
  const publicKey = { ...o, challenge: dec(o.challenge), user: { ...o.user, id: dec(o.user.id) },
    excludeCredentials: (o.excludeCredentials || []).map(c => ({ ...c, id: dec(c.id) })) };
  const cred = await navigator.credentials.create({ publicKey });
  const r = cred.response;
  await api('/api/register/verify', {
    id: cred.id, rawId: enc(cred.rawId), type: cred.type,
    authenticatorAttachment: cred.authenticatorAttachment || undefined,
    clientExtensionResults: cred.getClientExtensionResults(),
    response: { clientDataJSON: enc(r.clientDataJSON), attestationObject: enc(r.attestationObject),
      transports: r.getTransports ? r.getTransports() : undefined },
  });
}

async function usePasskey() {
  const o = await api('/api/login/options', {});
  const publicKey = { ...o, challenge: dec(o.challenge), allowCredentials: (o.allowCredentials || []).map(c => ({ ...c, id: dec(c.id) })) };
  const cred = await navigator.credentials.get({ publicKey });
  const r = cred.response;
  await api('/api/login/verify', {
    id: cred.id, rawId: enc(cred.rawId), type: cred.type,
    authenticatorAttachment: cred.authenticatorAttachment || undefined,
    clientExtensionResults: cred.getClientExtensionResults(),
    response: { clientDataJSON: enc(r.clientDataJSON), authenticatorData: enc(r.authenticatorData),
      signature: enc(r.signature), userHandle: r.userHandle ? enc(r.userHandle) : null },
  });
}

function passkeyError(e) {
  if (e && e.name === 'NotAllowedError') return 'Avbrutt, eller passkeyen ble ikke godkjent.';
  if (e && e.name === 'InvalidStateError') return 'Denne enheten har allerede en passkey for deg.';
  if (!window.PublicKeyCredential) return 'Nettleseren din støtter ikke passkeys.';
  return (e && e.message) || 'Noe gikk galt.';
}

/* ------------------------------------------------ oppstart, forside og innlogging */
let ME = null, GID = null, CONFIG = { open: true }, joinToken = '';
let ABROAD = false;   // tjenesten svarte at besøket ikke kommer fra Norge
const G = path => `/api/gruppe/${GID}${path ? '/' + path : ''}`;
const here = () => location.pathname.replace(/\/+$/, '') || '/';
const remembered = key => { try { return localStorage.getItem(key); } catch (e) { return null; } };
const remember = (key, v) => { try { localStorage.setItem(key, v); } catch (e) {} };

function view(id, err) {
  $('app').hidden = true; $('auth').hidden = false;
  document.querySelectorAll('[data-view]').forEach(el => { el.hidden = el.dataset.view !== id; });
  $('feats').hidden = id !== 'join';   // forsiden har «Slik fungerer det» i stedet
  $('how').hidden = id !== 'home';
  $('authErr').textContent = err || '';
  const title = document.querySelector(`[data-view=${id}] h2`);
  if (title) { window.scrollTo(0, 0); title.focus(); }
}
function stop(title, text) { $('stopH').textContent = title; $('stopText').textContent = text; view('stop'); }
function go(path) { history.pushState(null, '', path); boot(); }

// Adressen bestemmer hva som vises: /, /start, /bli-med#<invitasjon>, /enhet#<lenke>, /gruppe/<id> og /admin#<nøkkel>
let shown = null, booting = 0;
async function boot() {
  const run = ++booting, path = here(), token = location.hash.slice(1);
  shown = path;
  let err = '';
  try { ME = await api('/api/me'); } catch (e) {
    ME = null; ABROAD = e.status === 403;
    if (e.status !== 401) err = e.status ? e.message : 'Fikk ikke kontakt med tjenesten. Sjekk nettet og last siden på nytt.';
  }
  if (run !== booting) return;

  if (path === '/bli-med') return token ? showJoin(token) : view('invite', err);
  if (path === '/enhet' && token) {
    if (!ME) return view('device', err);
    toast('Du er allerede logget inn på denne enheten.');
  }
  if (path === '/start') return showStart(err);
  let claimed = false;
  if (path === '/admin' && token && ME) {
    history.replaceState(null, '', '/');   // nøkkelen skal ikke bli stående i adressefeltet
    try { await api('/api/admin/claim', { token }); claimed = true; ME.admin = true; } catch (e) { toast(e.message); }
  }
  if (!ME || !ME.gangs.length) return showHome(err);

  const wanted = Number((path.match(/^\/gruppe\/(\d+)$/) || [])[1]) || Number(remembered('sp_gang'));
  const gang = ME.gangs.find(g => g.id === wanted) || ME.gangs[0];
  history.replaceState(null, '', claimed ? '/#admin' : path === '/' ? '/' + location.hash : '/');
  shown = '/';
  if (claimed) toast('Du er nå administrator.');
  await openGang(gang.id);
}

async function showHome(err) {
  // Fra utlandet: en vanlig beskjed i stedet for en rød feil. Søkemotorene leser også forsiden derfra.
  view('home', ABROAD ? '' : err);
  $('homeLogin').hidden = !!ME; $('homeOut').hidden = !ME; $('homeNote').hidden = !ME && !ABROAD;
  $('homeHint').hidden = !!ME;
  if (ME) $('homeNote').textContent = `Hei, ${ME.name}! Du er ikke med i noen gruppe nå.`;
  if (ABROAD) $('homeNote').textContent = `${T.name} er bare tilgjengelig i Norge. Er du i Norge og bruker VPN, prøv uten.`;
  if (err) return;
  try { CONFIG = await api('/api/config'); } catch (e) { return; }
  if (!CONFIG.open && !ME) { $('homeNote').hidden = false; $('homeNote').textContent = 'Det er stengt for nye grupper og kontoer akkurat nå. Prøv igjen senere.'; }
  drawTotals();
}
// «Så langt: 31 grupper og 112 kvelder». Serveren sender tallene først når de har blitt pene.
function drawTotals() {
  const t = CONFIG.totals, el = $('totals');
  el.hidden = !t; if (!t) return;
  const n = (x, one, many) => `${x.toLocaleString('nb-NO')} ${x === 1 ? one : many}`;
  el.textContent = `Så langt: ${n(t.gangs, 'gruppe', 'grupper')} og ${n(t.evenings, 'kveld', 'kvelder')} ute ${T.cheers}`;
}

async function showStart(err) {
  view('start', err);
  if (ME && !$('startName').value) $('startName').value = ME.name;
  try { CONFIG = await api('/api/config'); } catch (e) { return; }
  if (!startRhythm.touched) startRhythm.set('none', CONFIG.cadence);
}

const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
const andList = a => a.length < 2 ? a.join('') : `${a.slice(0, -1).join(', ')} og ${a[a.length - 1]}`;   // «Anne, Kari og Ola»
async function showJoin(token) {
  joinToken = token;
  let inv; try { inv = await api('/api/invitasjon', { invite: token }); }
  catch (e) { return stop(e.status === 403 ? 'Lenken virker ikke' : 'Noe gikk galt', e.status ? e.message : 'Fikk ikke kontakt med tjenesten. Sjekk nettet og prøv lenken igjen.'); }
  if (inv.already) { remember('sp_gang', inv.already); history.replaceState(null, '', '/'); return boot(); }
  if (!inv.open) return stop(inv.gang, 'Gruppen tar ikke imot nye medlemmer akkurat nå. Spør den som inviterte deg.');
  $('joinH').textContent = `Bli med i ${inv.gang}`;
  $('joinIntro').textContent = `Du er invitert! Gruppen holder til ved ${inv.area} og har ${plural(inv.members, 'medlem', 'medlemmer')}.`;
  if (!$('joinName').value && inv.name) $('joinName').value = inv.name;
  $('joinLogin').hidden = $('joinHint').hidden = !!ME;
  $('joinWebview').hidden = !!ME || !/FBAN|FBAV|Instagram|Messenger|Snapchat|Line\/|; wv\)/.test(navigator.userAgent);
  view('join');
}

// Innsending fra forsiden: feilen vises i kortet, og knappen kan ikke trykkes to ganger
function submit(id, fn) {
  $(id).addEventListener('submit', async e => {
    e.preventDefault(); const b = $(id).querySelector('[type=submit]');
    b.disabled = true; $('authErr').textContent = '';
    try { await fn(); } catch (err) { $('authErr').textContent = err.message || 'Noe gikk galt.'; $('authErr').scrollIntoView({ block: 'nearest' }); }
    b.disabled = false;
  });
}
submit('startForm', async () => {
  const area = await startArea.resolve();
  const r = await api('/api/start', { name: $('startName').value, gang: $('startGang').value, area: area.name, lat: area.lat, lon: area.lon, cadence: startRhythm.get() });
  $('startForm').reset(); startArea.set(null); startRhythm.touched = false;
  enter(r.gang); toast('Gruppen er klar! Send invitasjonslenken til de andre.', 5000);
});
submit('inviteForm', async () => {
  const raw = $('inviteLink').value.trim(), m = raw.match(/#([\w-]{10,})$/) || raw.match(/^([\w-]{10,})$/);
  if (!m) throw new Error('Dette ser ikke ut som en invitasjonslenke. Kopier hele lenken og prøv igjen.');
  $('inviteLink').value = ''; go('/bli-med#' + m[1]);
});
submit('joinForm', async () => {
  const r = await api('/api/join', { invite: joinToken, name: $('joinName').value });
  $('joinName').value = '';
  enter(r.gang); toast('Velkommen! Trykk «Jeg kommer» for å melde deg på.', 5000);
});
submit('deviceForm', async () => {
  try { await createPasskey({ device: location.hash.slice(1) }); } catch (err) { throw new Error(passkeyError(err)); }
  history.replaceState(null, '', '/'); boot();
});
// Inn i en gruppe. replaceState, så «tilbake» ikke fører til skjemaet som nettopp ble sendt
function enter(gid) { remember('sp_gang', gid); history.replaceState(null, '', '/'); return boot(); }

document.querySelectorAll('[data-go]').forEach(b => b.addEventListener('click', () => go(b.dataset.go)));
document.querySelectorAll('[data-login]').forEach(b => b.addEventListener('click', async () => {
  b.disabled = true; $('authErr').textContent = '';
  try { await usePasskey(); await boot(); } catch (err) { $('authErr').textContent = passkeyError(err); }
  b.disabled = false;
}));
window.addEventListener('popstate', () => {
  if (here() !== shown || (here() === '/bli-med' && location.hash.slice(1) !== joinToken)) boot();
  else showTab();
});

/* ------------------------------------------------ velg sted og rytme */
// Stedet må velges fra registeret, så kartet vet hvor det skal åpne seg
function areaPicker(input, list) {
  let chosen = null, items = [], at = -1, timer, seq = 0;
  const label = a => a.near ? `${a.name} (${a.near})` : a.name;
  const close = () => { list.hidden = true; at = -1; input.setAttribute('aria-expanded', 'false'); input.removeAttribute('aria-activedescendant'); };
  const pick = a => { chosen = a; input.value = label(a); close(); };
  const mark = i => {
    at = i; [...list.children].forEach((li, k) => li.setAttribute('aria-selected', String(k === i)));
    if (i < 0) return input.removeAttribute('aria-activedescendant');
    input.setAttribute('aria-activedescendant', list.children[i].id); list.children[i].scrollIntoView({ block: 'nearest' });
  };
  async function search(q) {
    const run = ++seq; const found = await api('/api/omrader?q=' + encodeURIComponent(q));
    return run === seq ? found : null;
  }
  input.addEventListener('input', () => {
    chosen = null; clearTimeout(timer); seq++;
    const q = input.value.trim(); if (!q) { items = []; return close(); }
    timer = setTimeout(async () => {
      let found; try { found = await search(q); } catch (e) { return; }
      if (!found || document.activeElement !== input) return;
      items = found; at = -1;
      list.replaceChildren(...(items.length ? items.map((a, i) => h('li', { id: `${list.id}-${i}`, role: 'option', 'aria-selected': 'false',
        onmousedown: e => e.preventDefault(), onclick: () => pick(a) }, a.name, a.near ? h('small', {}, 'ved ' + a.near) : null))
        : [h('li', { class: 'none' }, 'Fant ikke stedet. Prøv en by eller et tettsted i nærheten.')]));
      list.hidden = false; input.setAttribute('aria-expanded', 'true');
    }, 180);
  });
  input.addEventListener('keydown', e => {
    if (list.hidden || !items.length) return;
    if (e.key === 'ArrowDown') { e.preventDefault(); mark((at + 1) % items.length); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); mark((at + items.length - (at < 0 ? 0 : 1)) % items.length); }
    else if (e.key === 'Enter') { e.preventDefault(); pick(items[Math.max(at, 0)]); }
    else if (e.key === 'Escape') close();
  });
  input.addEventListener('blur', close);
  return {
    set(a) { chosen = a; input.value = a ? label(a) : ''; items = []; close(); },
    // Skrev man hele navnet uten å velge fra lista, er det treffet med samme navn som gjelder
    async resolve() {
      if (chosen) return chosen;
      const q = input.value.trim().toLowerCase(), found = q ? await search(q) || [] : [];
      const a = found.find(x => x.name.toLowerCase() === q) || (found.length === 1 ? found[0] : null);
      if (!a) { input.focus(); throw new Error('Velg hvor dere holder til fra listen som kommer opp når du skriver.'); }
      pick(a); return a;
    },
  };
}
// Litt fest når noen krysser av for at de går ut fast, eller svarer på en kveld. Hvert svar har sin variant:
// full fest for «Jeg kommer», litt mindre for «Kanskje» og noen få tårer for «Kan ikke».
// Hoppes over for dem som har slått av animasjoner.
const PARTIES = {
  ja: { emoji: document.documentElement.dataset.brand === 'lonningssaft' ? ['🎉', '🍓', '🥤', '✨'] : ['🎉', '🍻', '🍺', '✨'],
        colors: ['var(--ja)', 'var(--kanskje)', 'var(--acc)', 'var(--bandink)', 'var(--card)'], count: 40, power: 1 },
  kanskje: { emoji: ['🤞', '🤔', '✨'], colors: ['var(--kanskje)', 'var(--kanskjekant)', 'var(--card)'], count: 24, power: .75 },
  nei: { emoji: ['😢', '💧'], colors: ['var(--nei)', 'var(--card)'], count: 12, power: .4 },
};
const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
function party(from, kind = PARTIES.ja) {
  if (calm() || !Element.prototype.animate) return;
  const r = from.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
  const layer = document.createElement('div'); layer.className = 'party'; layer.setAttribute('aria-hidden', 'true');
  const { emoji, colors, count, power } = kind;
  let longest = 0;
  for (let i = 0; i < count; i++) {
    const p = document.createElement('span');
    if (i % 3 === 0) p.textContent = emoji[(i / 3) % emoji.length];
    else { p.className = 'bit'; p.style.background = colors[i % colors.length]; }
    p.style.left = `${x}px`; p.style.top = `${y}px`;
    layer.append(p);
    // Skytes opp og ut til sidene, og faller ned igjen
    const angle = -Math.PI / 2 + (Math.random() - .5) * 2.2, dist = (90 + Math.random() * 170) * power;
    const dx = Math.cos(angle) * dist, dy = Math.sin(angle) * dist, spin = (Math.random() - .5) * 900;
    const ms = 1100 + Math.random() * 800; longest = Math.max(longest, ms);
    p.animate([
      { transform: 'translate(0,0) rotate(0) scale(.4)', opacity: 1 },
      { transform: `translate(${dx}px,${dy}px) rotate(${spin / 2}deg) scale(1)`, opacity: 1, offset: .4 },
      { transform: `translate(${dx * 1.25}px,${dy + 240}px) rotate(${spin}deg) scale(.9)`, opacity: 0 },
    ], { duration: ms, easing: 'cubic-bezier(.15,.7,.35,1)', fill: 'forwards' });
  }
  document.body.append(layer);
  setTimeout(() => layer.remove(), longest + 100);
}
// Fast rytme er valgfritt. Spørsmålene om hvor ofte og hvilken dag glir fram av seg selv når man krysser av.
function rhythmPicker(check, box, select, row, day) {
  const show = () => { box.hidden = !check.checked; row.hidden = select.value === 'weekly'; };
  const r = {
    touched: false,
    get: () => !check.checked ? 'none' : select.value === 'weekly' ? 'weekly' : `monthly:${Math.max(1, Math.min(28, parseInt(day.value, 10) || 20))}`,
    // preset er rytmen som står klar hvis man krysser av
    set(c, preset) {
      check.checked = c !== 'none';
      const v = c === 'none' ? preset || 'monthly:20' : c;
      select.value = v === 'weekly' ? 'weekly' : 'monthly'; if (v !== 'weekly') day.value = v.split(':')[1];
      show();
    },
  };
  check.addEventListener('change', () => {
    r.touched = true; show();
    if (!check.checked) return;
    box.classList.remove('pop'); void box.offsetWidth; box.classList.add('pop');
    party(check.closest('label') || check);
    box.scrollIntoView({ block: 'nearest', behavior: calm() ? 'auto' : 'smooth' });
  });
  select.addEventListener('change', () => { r.touched = true; show(); });
  day.addEventListener('input', () => { r.touched = true; });
  return r;
}
const startArea = areaPicker($('startArea'), $('startAreaList')), setArea = areaPicker($('setArea'), $('setAreaList'));
const startRhythm = rhythmPicker($('startFixed'), $('startRhythmBox'), $('startRhythm'), $('startPaydayRow'), $('startPayday'));
const setRhythm = rhythmPicker($('setFixed'), $('setRhythmBox'), $('setRhythm'), $('setPaydayRow'), $('setPayday'));

/* ------------------------------------------------ bytte gruppe */
async function openGang(id) {
  const other = GID !== id;
  GID = id; remember('sp_gang', id);
  if (other) { S = null; settingsDirty = false; inviteUrl = null; $('inviteOut').textContent = $('deviceOut').textContent = ''; $('evPick').value = ''; }
  await refresh();
  if (!S) return;
  $('auth').hidden = true; $('app').hidden = false;
  if (other) window.scrollTo(0, 0);
  showTab();
}
$('gangPick').addEventListener('change', () => {
  const v = $('gangPick').value; $('gangPick').value = GID;
  if (v === 'start') go('/start'); else if (v === 'bli-med') go('/bli-med'); else openGang(Number(v));
});

/* ------------------------------------------------ faner */
function showTab() {
  if ($('app').hidden) return;
  const tab = { '#regnskap': 'regnskap', '#gruppen': 'gruppen', '#admin': ME && ME.admin && 'admin' }[location.hash] || 'kvelden';
  $('adminTab').hidden = !(ME && ME.admin);
  if (tab === 'admin') loadAdmin();
  document.querySelectorAll('[data-pane]').forEach(el => { el.hidden = el.dataset.pane !== tab; });
  banners(tab);
  document.querySelectorAll('.tabs a').forEach(a => { if (a.dataset.tab === tab) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); });
  if (tab === 'kvelden') showMap();   // kartet har ingen størrelse mens det er skjult
}
// Høyst én påminnelse om gangen: først å få med noen, så å sikre kontoen til verten
function banners(tab) {
  const on = S && tab === 'kvelden', alone = on && S.gang.open && S.members.length === 1;
  $('aloneBanner').hidden = !alone;
  $('pkBanner').hidden = !(on && !alone && S.host && !S.has_passkey && window.PublicKeyCredential && Date.now() > Number(remembered('sp_pk_later') || 0));
}
$('pkLater').addEventListener('click', () => { remember('sp_pk_later', Date.now() + 14 * 86400e3); $('pkBanner').hidden = true; });

/* ------------------------------------------------ admin */
const fmtTs = ts => ts ? new Date(ts * 1000).toLocaleDateString('nb-NO', { day: 'numeric', month: 'short', year: 'numeric' }) : '–';
async function loadAdmin() {
  let a; try { a = await api('/api/admin'); } catch (e) { toast(e.message); return; }
  const s = a.stats, stat = (label, value, sub) => h('div', {}, h('dt', {}, label), h('dd', {}, String(value), sub ? h('small', {}, ' ' + sub) : null));
  $('adminStats').replaceChildren(
    stat('Grupper', s.gangs, 'av ' + s.max_gangs),
    stat('Aktive grupper, 30 dager', s.gangs_active_30),
    stat('Nye grupper siste døgn', s.gangs_new_day, 'av høyst ' + s.max_new_gangs_day),
    stat('Kontoer', s.users, 'av ' + s.max_users),
    stat('Aktive kontoer, 30 dager', s.active_30),
    stat('Nye kontoer siste døgn', s.new_day, 'av høyst ' + s.max_new_day),
    stat('Registrering', s.signup_open ? 'Åpen' : 'Stengt'),
    stat('Har passkey', s.passkeys),
    stat('Avsluttede kvelder', s.events),
    stat('Snitt påmeldte', String(s.avg_attendance).replace('.', ',')),
    stat('Kvelder ute, totalt', s.total_evenings, `forsiden viser tallene fra ${s.totals_from}`),
    stat('Grupper som har vært ute', s.total_gangs),
    stat('Stedsliste hentet', fmtTs(s.places_updated)));
  $('adminGangs').replaceChildren(...a.gangs.map(g => h('tr', {},
    h('td', {}, g.name), h('td', {}, g.area), h('td', { class: 'n' }, String(g.members)), h('td', {}, fmtTs(g.created)), h('td', {}, fmtTs(g.last_active)),
    h('td', { class: 'n' }, h('button', { type: 'button', 'aria-label': 'Slett ' + g.name,
      onclick: () => ask(`Slette gruppen ${g.name} med alt innhold? Det kan ikke angres.`, async () => {
        try { await api('/api/admin/grupper/' + g.id, undefined, 'DELETE'); } catch (e) { return toast(e.message); }
        toast(g.name + ' er slettet.'); if (g.id === GID) boot(); else loadAdmin();
      }) }, 'Slett')))));
}

/* ------------------------------------------------ tilstand */
let S = null;
const name = id => (S && S.users[id]) || 'Ukjent';
const parse = s => { const [y, m, d] = s.split('-').map(Number); return new Date(y, m - 1, d); };
const fmtLong = s => { const t = parse(s).toLocaleDateString('nb-NO', { weekday: 'long', day: 'numeric', month: 'long' }); return t.charAt(0).toUpperCase() + t.slice(1); };
const fmtShort = s => parse(s).toLocaleDateString('nb-NO', { day: 'numeric', month: 'short', year: 'numeric' });

// Tegnes bare på nytt når noe er endret. Ellers ville tastaturfokus og åpne kartbobler forsvunnet hver gang det spørres.
let drawn = '';
async function refresh() {
  const id = GID;
  try {
    const next = await api(G('state')); if (id !== GID) return;
    const json = JSON.stringify(next); if (S && json === drawn) return;
    drawn = json; S = next; render();
  }
  catch (e) {
    if (id !== GID) return;
    if (e.status === 401) { S = null; boot(); }
    else if (e.status === 404) { S = null; GID = null; toast('Du er ikke med i denne gruppen lenger.', 5000); boot(); }
    else toast(e.status ? e.message : 'Fikk ikke kontakt med tjenesten.');
  }
}
async function act(fn) { try { await fn(); await refresh(); } catch (e) { toast(e.message); } }

let settingsDirty = false;
const rhythmText = c => c === 'weekly' ? 'hver fredag' : `én gang i måneden, på lønningsdagen den ${c.split(':')[1]}.`;
function renderGang() {
  const g = S.gang, mine = ME.gangs.find(x => x.id === g.id); if (mine) mine.name = g.name;
  if (document.activeElement !== $('gangPick')) {
    $('gangPick').replaceChildren(...ME.gangs.map(x => h('option', { value: x.id }, x.name)),
      h('option', { value: 'start' }, '+ Lag en ny gruppe'), h('option', { value: 'bli-med' }, '+ Bli med i en annen gruppe'));
    $('gangPick').value = g.id;
  }
  const hosts = S.members.filter(m => m.host).length;
  $('memberSum').textContent = `${plural(S.members.length, 'medlem', 'medlemmer')}. ${hosts > 1 ? 'Vertene' : 'Verten'} styrer navn, sted og hvem som er med.`;
  $('members').replaceChildren(...S.members.map(m => h('li', {},
    h('span', { class: 'nm' }, name(m.id), m.host ? h('span', { class: 'badge' }, 'vert') : null, m.id === S.me ? h('span', { class: 'badge' }, 'deg') : null),
    S.host && (m.id !== S.me || hosts > 1) ? h('button', { type: 'button', onclick: () => {
      const doIt = () => act(() => api(G(`medlemmer/${m.id}/vert`), { host: !m.host }));
      m.id === S.me ? ask('Vil du slutte å være vert?', doIt) : doIt();
    } }, m.host ? 'Fjern som vert' : 'Gjør til vert') : null,
    S.host && m.id !== S.me ? h('button', { type: 'button', class: 'danger', 'aria-label': 'Fjern ' + name(m.id),
      onclick: () => ask(`Fjerne ${name(m.id)} fra gruppen? Påmeldinger og runder forsvinner, og invitasjonslenken byttes.`,
        () => act(async () => { const n = name(m.id); await api(G('medlemmer/' + m.id), undefined, 'DELETE'); $('inviteOut').textContent = ''; toast(n + ' er fjernet.'); })) }, 'Fjern') : null)));

  $('inviteText').textContent = g.open ? 'Alle som har lenken, kan bli med. Del den bare med folk dere vil ha med.' : 'Gruppen er stengt for nye medlemmer.';
  $('inviteBtn').hidden = !g.open;
  $('inviteNew').hidden = $('inviteToggle').hidden = $('inviteHostHint').hidden = !S.host;
  $('inviteToggle').textContent = g.open ? 'Steng for nye' : 'Åpne for nye';

  $('gangInfo').textContent = g.cadence === 'none' ? `${g.name} holder til ved ${g.area}. Dere har ingen fast rytme og setter opp hver kveld selv.`
    : `${g.name} holder til ved ${g.area} og går ut ${rhythmText(g.cadence)}${g.cadence === 'weekly' ? '.' : ''}`;
  $('setForm').hidden = $('dropBtn').hidden = !S.host;
  if (S.host && !settingsDirty) {
    $('setName').value = g.name; setArea.set({ name: g.area, lat: g.lat, lon: g.lon }); setRhythm.set(g.cadence, CONFIG.cadence);
  }
}
$('setForm').addEventListener('input', () => { settingsDirty = true; });
$('setForm').addEventListener('click', e => { if (e.target.closest('li')) settingsDirty = true; });
$('setForm').addEventListener('submit', e => {
  e.preventDefault();
  act(async () => {
    const a = await setArea.resolve();
    await api(G('innstillinger'), { name: $('setName').value, area: a.name, lat: a.lat, lon: a.lon, cadence: setRhythm.get() });
    settingsDirty = false; toast('Lagret.');
  });
});
$('inviteNew').addEventListener('click', () => ask('Lage en ny invitasjonslenke? Den gamle slutter å virke med en gang.', () => act(async () => {
  await api(G('invitasjon'), { action: 'ny' }); $('inviteOut').textContent = ''; toast('Ny lenke er klar. Kopier den og send den til dem som skal være med.', 5000);
})));
$('inviteToggle').addEventListener('click', () => act(async () => {
  await api(G('invitasjon'), { action: S.gang.open ? 'steng' : 'apne' }); $('inviteOut').textContent = '';
}));
async function leaveTo(path, method, msg) {
  try { await api(G(path), method === 'DELETE' ? undefined : {}, method); } catch (e) { return toast(e.message); }
  S = null; GID = null; history.replaceState(null, '', '/'); await boot(); toast(msg, 5000);
}
$('leaveBtn').addEventListener('click', () => {
  const alone = S.members.length === 1, n = S.gang.name;
  ask(alone ? `Du er den eneste i ${n}. Forlater du gruppen, slettes den med alt innhold. Det kan ikke angres.`
    : `Forlate ${n}? Påmeldingene og rundene dine der forsvinner.${S.host && S.members.filter(m => m.host).length === 1 ? ' Den som har vært med lengst, blir vert.' : ''}`,
  () => leaveTo('forlat', 'POST', `Du har forlatt ${n}.`));
});
$('dropBtn').addEventListener('click', () => {
  const n = S.gang.name;
  ask(`Slette ${n}${S.members.length > 1 ? ` for alle ${S.members.length} som er med` : ''}? Alt innhold forsvinner, og det kan ikke angres.`, () => leaveTo('', 'DELETE', `${n} er slettet.`));
});

function render() {
  renderGang();
  $('whoami').textContent = 'Hei, ' + name(S.me);
  if (document.activeElement !== $('myName')) $('myName').value = name(S.me);
  $('pkBtn').hidden = S.has_passkey;
  if (!$('app').hidden) banners(document.querySelector('.tabs [aria-current]').dataset.tab);
  $('pkHint').textContent = S.has_passkey
    ? 'Du har passkey på kontoen og kan logge inn med den på enheter der den er lagret.'
    : 'Du har ingen passkey. Nettleseren husker deg på denne enheten, men sletter du nettleserdata eller bytter telefon, mister du kontoen. Lag en passkey for å kunne logge inn igjen.';
  // Uten fast rytme står neste kveld uten dato til noen velger en
  const day = S.event.day, poll = S.dates.length > 0;
  $('when').textContent = poll ? 'Når passer det?' : day ? fmtLong(day) + ' kl. ' + S.event.time : 'Ikke bestemt ennå';
  $('evDate').textContent = day ? toNoDate(day) : 'Velg dato';
  const pick = $('evPick'); pick.min = isoDay(new Date()); pick.max = maxDay();
  if (document.activeElement !== pick || !pick.value) pick.value = day || '';
  if (document.activeElement !== $('evTime')) $('evTime').value = S.event.time;
  // I prøvetid kan en ny konto ikke flytte eller avslutte kvelden. Serveren håndhever det; her skjules bare knappene.
  const isNew = !!S.new;
  pick.disabled = $('evTime').disabled = isNew;
  $('endBtn').hidden = isNew || !day || poll; $('shareBtn').hidden = !day && !poll;
  $('endBtn').textContent = S.gang.cadence === 'none' ? 'Avslutt kvelden' : 'Avslutt kvelden og planlegg neste';
  $('when').classList.toggle('locked', isNew || poll); $('when').title = isNew || poll ? '' : 'Trykk for å endre dato';
  // Mens gjengen stemmer på dato, vises forslagene i stedet for dato, klokkeslett og påmelding
  $('whenRow').hidden = $('rsvp').hidden = poll; $('dates').hidden = !poll; $('datesStart').hidden = poll || isNew;
  if (poll) drawDates();

  const mine = (S.rsvps.find(r => r.user === S.me) || {}).status;
  document.querySelectorAll('#rsvp button').forEach(b => b.setAttribute('aria-pressed', String(mine === b.dataset.v)));
  // «Legg i kalenderen» for dem som kommer eller kanskje kommer, når dagen er bestemt
  $('calBtn').hidden = !day || poll || !(mine === 'ja' || mine === 'kanskje');
  const moved = calMoved();
  $('calBtn').textContent = moved ? 'Oppdater kalenderen' : 'Legg i kalenderen'; $('calBtn').classList.toggle('stale', moved);
  const by = { ja: [], kanskje: [], nei: [] };
  S.rsvps.forEach(r => by[r.status] && by[r.status].push(name(r.user)));
  const ja = by.ja.length;
  $('count').textContent = T.count(ja);
  // Ingen svar: én setning i stedet for tre tomme kolonner. Ellers står antallet i overskriften, og under står hvem som ikke har svart.
  const answered = new Set(S.rsvps.map(r => r.user));
  const silent = S.members.filter(m => !answered.has(m.id)).map(m => name(m.id)).sort((a, b) => a.localeCompare(b, 'nb'));
  $('rsvpSum').textContent = !S.rsvps.length ? (poll ? 'Påmeldingen åpner når dere har valgt dag.' : 'Ingen har svart ennå.')
    : !poll && silent.length ? `Ikke svart ennå: ${andList(silent)}.` : '';
  $('rsvpSum').hidden = !$('rsvpSum').textContent;
  const lbl = { ja: 'Kommer', kanskje: 'Kanskje', nei: 'Kan ikke' };
  $('people').hidden = !S.rsvps.length;
  $('people').replaceChildren(...Object.keys(by).map(k => h('div', { class: 'col ' + k }, h('h3', {}, lbl[k], ' ', h('span', { class: 'n' }, String(by[k].length))),
    by[k].length ? h('ul', {}, by[k].sort((a, b) => a.localeCompare(b, 'nb')).map(n => h('li', { class: 'chip' }, n))) : h('div', { class: 'empty' }, 'Ingen'))));
  drawGlass(ja);

  // steder
  $('placeHint').hidden = !S.places.length;
  const max = Math.max(1, ...S.places.map(p => p.votes.length));
  const lead = leader();
  $('places').replaceChildren(...(S.places.length ? S.places.map(p => {
    const v = p.votes.includes(S.me);
    const bar = h('i'); bar.style.width = (p.votes.length / max * 100) + '%';
    return h('div', { class: 'place' + (lead && lead.id === p.id ? ' lead' : '') },
      h('span', { class: 'nm' }, p.name, h('span', { class: 'muted' }, ' · ' + p.votes.length)),
      h('span', { class: 'acts' },
        p.lat != null ? h('button', { type: 'button', onclick: () => focusPlace(p) }, 'Kart') : null,
        (p.added_by === S.me || p.added_by === null || S.host) ? h('button', { type: 'button', 'aria-label': 'Fjern ' + p.name, onclick: () => ask(`Fjerne ${p.name} fra listen?`, () => act(() => api(G('places/' + p.id), undefined, 'DELETE'))) }, 'Fjern') : null,
        h('button', { type: 'button', 'aria-pressed': String(v), onclick: () => act(() => api(G('vote'), { place_id: v ? null : p.id })) }, v ? 'Stemt' : 'Stem')),
      h('div', { class: 'bar' }, bar),
      (p.address || p.votes.length) ? h('div', { class: 'sub' }, [p.address, p.votes.map(name).join(', ')].filter(Boolean).join(' · ')) : null);
  }) : [h('div', { class: 'empty' }, 'Ingen forslag ennå. Finn et sted på kartet under, eller skriv inn et navn.')]));

  // regnskap
  const ids = Object.keys(S.users).map(Number).sort((a, b) => name(a).localeCompare(name(b), 'nb'));
  const sel = $('logWho'), keep = sel.value;
  sel.replaceChildren(...ids.filter(id => !S.new || id === S.me).map(id => h('option', { value: id }, name(id))));
  sel.value = keep && S.users[keep] ? keep : String(S.me);

  const L = S.ledger.map(r => ({ ...r, r: r.kvelder ? r.pils / r.kvelder : r.pils })).sort((a, b) => b.pils - a.pils);
  const rmax = Math.max(1, ...L.map(r => r.r));
  $('ledger').replaceChildren(...L.map(r => { const b = h('div', { class: 'hbar', title: r.r.toFixed(1) + ' per kveld' }); b.style.width = (r.r / rmax * 100) + '%';
    return h('tr', {}, h('td', {}, name(r.user)), h('td', { class: 'n' }, String(r.pils)), h('td', { class: 'n' }, String(r.kvelder)), h('td', {}, b)); }));

  const jaIds = S.rsvps.filter(r => r.status === 'ja').map(r => r.user);
  const pool = L.filter(r => !jaIds.length || jaIds.includes(r.user)).sort((a, b) => a.r - b.r || a.pils - b.pils);
  $('turn').replaceChildren(...(pool.length ? [
    h('div', { class: 'small' }, 'Står for tur til å spandere'), h('div', { class: 'big' }, name(pool[0].user)),
    h('div', { class: 'small' }, `${pool[0].pils} ${T.unit} spandert hittil${jaIds.length ? ', blant dem som kommer' : ''}.`)] : [h('div', { class: 'big' }, 'Ingen ennå')]));

  $('log').replaceChildren(...S.rounds.slice(0, 6).map(r => h('li', {},
    h('span', {}, h('b', {}, name(r.user_id)), ` spanderte ${r.n} ${T.unit} `, h('span', { class: 'muted' }, '· ' + fmtShort(r.day))),
    r.logged_by === S.me || S.host ? h('button', { type: 'button', onclick: () => act(() => api(G('rounds/' + r.id), undefined, 'DELETE')) }, 'Angre') : null)));

  $('endHint').textContent = S.new ? `Nye medlemmer kan ikke avslutte eller flytte kvelden ${S.new_span}. Du kan melde deg på, stemme og foreslå steder med en gang.`
    : poll ? 'Gjengen stemmer på dato. Når en dag er valgt, kan dere avslutte kvelden når den er over.'
    : !day ? 'Ingen kveld er satt opp. Velg en dato øverst når dere vil ut igjen.'
    : `Trykk når kvelden er over. Det lagrer den i historikken med ${ja} deltakere${lead ? ' på ' + lead.name : ''}`
      + (S.gang.cadence === 'none' ? '. Neste kveld setter dere opp selv, når dere vil ut igjen.'
        : `, og flytter ${T.next.toLowerCase()} ${S.gang.cadence === 'weekly' ? 'til neste fredag' : 'til neste lønningsdag'}.`);
  $('hist').replaceChildren(...(S.history.length ? S.history.map(e => h('div', {}, h('b', {}, fmtShort(e.day)), h('span', {}, e.place || 'Ukjent sted'), h('span', { class: 'muted' }, e.people.map(name).join(', ')))) : [h('div', { class: 'empty' }, 'Ingen kvelder ennå.')]));

  const keepFor = S.retention_days === 365 ? 'ett år' : S.retention_days + ' dager';
  const solo = Object.keys(S.users).length < 2 ? ` Så lenge du er alene i gruppen, slettes den etter ${S.solo_days} dager uten bruk.` : '';
  $('keepHint').textContent = `Kvelder og runder slettes automatisk etter ${keepFor}. Kontoer som ikke er brukt på like lenge, slettes også.${solo}`;
  $('mapIntro').textContent = `Kartet starter ved ${S.gang.area}. Trykk på et sted for å foreslå det.`;
  $('backHome').textContent = 'Tilbake til ' + S.gang.area;
  if (map) { drawPlaceMarkers(); if (!$('map').closest('section').hidden) showMap(); }
}

function leader() { return S.places.reduce((a, p) => p.votes.length > (a ? a.votes.length : 0) ? p : a, null); }

const NS = 'http://www.w3.org/2000/svg';
const svg = (tag, attrs) => { const el = document.createElementNS(NS, tag); for (const k in attrs) el.setAttribute(k, attrs[k]); return el; };
function drawGlass(n) {
  const frac = n ? Math.min(1, n / Math.max(6, n)) : 0;
  const top = 280 - frac * 245;
  $('beerRect').setAttribute('y', top); $('beerRect').setAttribute('height', 280 - top);
  $('beerRect').setAttribute('fill', BRAND === 'sharepint' ? 'url(#beer)' : 'url(#saft)');
  let foam = [];
  if (n && BRAND === 'sharepint') foam = [0, 1, 2, 3, 4, 5, 6].map(i => svg('circle', { cx: 20 + i * 27, cy: top - 2, r: 16 + (i % 3) * 4, fill: '#fffdf6' })).concat(svg('rect', { x: 0, y: top - 4, width: 200, height: 14, fill: '#fffdf6' }));
  else if (n) foam = [[62, -6, -14], [96, 2, 10], [128, -4, 22], [80, 22, 35]].slice(0, Math.min(4, 1 + Math.floor(n / 2)))
    .map(([x, dy, rot]) => svg('rect', { x, y: top + dy - 14, width: 28, height: 28, rx: 5, fill: '#ffffff', opacity: '.72', stroke: '#ffffff', 'stroke-width': 2, transform: `rotate(${rot} ${x + 14} ${top + dy})` }));
  $('foam').replaceChildren(...foam);
  $('bubbles').replaceChildren(...(n ? Array.from({ length: Math.min(14, n * 3) }, (_, i) => { const c = svg('circle', { class: 'bub', cx: 60 + (i * 37) % 90, cy: 272 - (i * 13) % 30, r: 2 + (i % 3), fill: '#fff6d0', opacity: '.8' }); c.style.animationDelay = ((i * 0.41) % 3.2) + 's'; return c; }) : []));
}

/* ------------------------------------------------ handlinger */
$('rsvp').addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return;
  const mine = (S.rsvps.find(r => r.user === S.me) || {}).status;
  const status = mine === b.dataset.v ? null : b.dataset.v;
  // Svaret vises med en gang. Går lagringen galt, hentes det som faktisk er lagret.
  document.querySelectorAll('#rsvp button').forEach(x => x.setAttribute('aria-pressed', String(x === b && !!status)));
  if (status) party(b, PARTIES[status]);
  act(() => api(G('rsvp'), { status }).catch(e => { refresh(); throw e; }));
});
// Norsk format: dd.mm.åååå og 24-timers tt:mm, uansett nettleserens språk
const toNoDate = iso => { const [y, m, d] = iso.split('-'); return `${d}.${m}.${y}`; };
function fromNoTime(t) {
  const m = t.trim().match(/^(\d{1,2})(?:[:.]?(\d{2}))?$/); if (!m) return null;
  const hh = +m[1], mm = +(m[2] || 0);
  return hh < 24 && mm < 60 ? `${String(hh).padStart(2, '0')}:${String(mm).padStart(2, '0')}` : null;
}
const isoDay = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const maxDay = () => { const d = new Date(); d.setDate(d.getDate() + 365); return isoDay(d); };
function moveEvent(day, time) {
  // Ble kvelden ikke flyttet, skal feltene vise det som gjelder
  const undo = () => { $('evPick').value = S.event.day || ''; $('evTime').value = S.event.time; }, was = S.event.day;
  if (day > maxDay()) { undo(); toast('Datoen kan være høyst ett år fram i tid.'); return; }
  act(async () => {
    try { await api(G('event'), { day, time }); } catch (e) { undo(); throw e; }
    $('evTime').value = time;   // også når feltet har fokus
    toast(was ? `Flyttet til ${fmtLong(day).toLowerCase()} kl. ${time}. Påmeldingene er beholdt.` : `Kvelden er satt til ${fmtLong(day).toLowerCase()} kl. ${time}.`);
  });
}
// Dato velges i nettleserens egen kalender. Den åpnes fra datoen øverst og fra datofeltet.
function openCalendar() {
  const p = $('evPick');
  if (S.dates.length) return;   // mens det stemmes, velges dagen blant forslagene
  if (S.new) { toast(`Nye medlemmer kan ikke flytte kvelden ${S.new_span}.`); return; }
  try { p.showPicker(); }
  catch (e) { p.parentElement.classList.add('plain'); p.focus(); }   // eldre nettlesere: vis det vanlige datofeltet
}
[$('when'), $('evPick')].forEach(el => el.addEventListener('click', openCalendar));
$('evPick').addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openCalendar(); } });
$('evPick').addEventListener('change', () => { const v = $('evPick').value; if (v && v !== S.event.day) moveEvent(v, S.event.time); });
$('evTime').addEventListener('keydown', e => { if (e.key === 'Enter') $('evTime').blur(); });
$('evTime').addEventListener('change', () => {
  const time = fromNoTime($('evTime').value);
  if (!time) { toast('Skriv klokkeslettet som tt:mm, for eksempel 16:30.'); $('evTime').value = S.event.time; return; }
  if (time === S.event.time) { $('evTime').value = time; return; }
  if (!S.event.day) { toast('Velg en dato først.'); $('evTime').value = S.event.time; return; }
  moveEvent(S.event.day, time);
});

/* ------------------------------------------------ kalender */
// Serveren lager kalenderfilen og Google-lenken. Nettleseren husker hvilken kveld som ble lagt inn, og når,
// så knappen kan si fra hvis kvelden er flyttet siden.
const calKey = () => 'sp_cal_' + GID;
function calMoved() {
  let c = null; try { c = JSON.parse(remembered(calKey()) || 'null'); } catch (e) {}
  return !!(c && c.ev === S.event.id && (c.day !== S.event.day || c.time !== S.event.time));
}
const ANDROID = /Android/i.test(navigator.userAgent), IOS = /iPhone|iPad|iPod/.test(navigator.userAgent);
$('calBtn').addEventListener('click', async () => {
  let k; try { k = await api(G('kalender') + '?tema=' + BRAND); } catch (e) { toast(e.message); return; }
  $('calWhen').textContent = `${fmtLong(S.event.day)} kl. ${S.event.time}`;
  $('calWhere').textContent = k.decided ? k.location : `${k.location}. Stedet er ikke bestemt ennå.`;
  $('calIcs').href = k.ics; $('calGoogle').href = k.google;
  // Google-appen på Android åpner ikke kalenderfiler, så der kommer Google først
  const first = ANDROID ? $('calGoogle') : $('calIcs'), other = ANDROID ? $('calIcs') : $('calGoogle');
  $('calOpts').replaceChildren(first, other); first.classList.add('primary'); other.classList.remove('primary');
  $('calNote').textContent = calMoved() ? 'Kvelden er flyttet siden du la den i kalenderen. Legg den inn på nytt, og slett den gamle hvis den fortsatt ligger der.'
    : 'Avtalen får en lenke hit, så du kan sjekke om noe er endret.';
  $('calDlg').hidden = false; first.focus();
});
['calIcs', 'calGoogle'].forEach(id => $(id).addEventListener('click', () => {
  remember(calKey(), JSON.stringify({ ev: S.event.id, day: S.event.day, time: S.event.time }));
  $('calBtn').textContent = 'Legg i kalenderen'; $('calBtn').classList.remove('stale');
  setTimeout(() => { $('calDlg').hidden = true; }, 300);
  if (id === 'calIcs' && !IOS) toast('Åpner ikke kalenderen seg av seg selv, ligger filen blant nedlastingene.', 6000);
}));
$('calClose').addEventListener('click', () => { $('calDlg').hidden = true; });
$('calDlg').addEventListener('click', e => { if (e.target === $('calDlg')) $('calDlg').hidden = true; });
document.addEventListener('keydown', e => { if (e.key === 'Escape' && !$('calDlg').hidden) $('calDlg').hidden = true; });

/* ------------------------------------------------ datoforslag (valgfritt) */
// Kort dato til smale skjermer, så hvert forslag får plass på én linje: «Tor 31. des»
function shortDay(s) {
  const d = parse(s), wd = d.toLocaleDateString('nb-NO', { weekday: 'long' }), mo = d.toLocaleDateString('nb-NO', { month: 'long' });
  return `${cap(wd.slice(0, 3))} ${d.getDate()}. ${mo.slice(0, 3)}`;
}
function drawDates() {
  const n = Object.keys(S.users).length, most = Math.max(...S.dates.map(d => d.votes.length));
  $('datesHint').textContent = S.new ? 'Trykk på dagene som passer for deg.'
    : 'Trykk på dagene som passer for deg. Når dere er enige, trykker du «Velg» ved den beste.';
  $('dateList').replaceChildren(...S.dates.map(d => {
    const k = d.votes.length, mine = d.votes.includes(S.me), when = fmtLong(d.day);
    return h('li', { class: k && k === most ? 'lead' : '' },
      h('button', { type: 'button', class: 'fit', 'aria-pressed': String(mine), title: k ? 'Passer for ' + d.votes.map(name).join(', ') : 'Ingen har svart ennå',
        onclick: () => fits(d, !mine) }, h('span', { class: 'd' }, h('span', { class: 'long' }, when), h('span', { class: 'short' }, shortDay(d.day))),
        h('span', { class: 'k' }, `${k} av ${n}`)),
      S.new ? null : h('button', { type: 'button', class: 'pick', 'aria-label': `Velg ${when.toLowerCase()}`, onclick: () => chooseDate(d) }, 'Velg'),
      d.added_by === S.me || d.added_by === null || S.host
        ? h('button', { type: 'button', class: 'x', 'aria-label': `Fjern ${when.toLowerCase()}`, onclick: () => dropDate(d) }, '×') : null);
  }));
  $('dateAdd').hidden = S.new || S.dates.length >= 5;
}
// Svaret vises med en gang, som påmeldingen. Går lagringen galt, hentes det som faktisk er lagret.
function fits(d, yes) {
  d.votes = yes ? [...d.votes, S.me] : d.votes.filter(u => u !== S.me); drawDates();
  act(() => api(G(`dates/${d.id}/vote`), { fits: yes }).catch(e => { refresh(); throw e; }));
}
function chooseDate(d) {
  const k = d.votes.length, mine = d.votes.includes(S.me), when = fmtLong(d.day).toLowerCase();
  const who = !k ? '' : mine ? (k === 1 ? ' Du blir meldt på.' : ` Du og ${k - 1} til som sa at dagen passer, blir meldt på.`)
    : k === 1 ? ' Den som sa at dagen passer, blir meldt på.' : ` De ${k} som sa at dagen passer, blir meldt på.`;
  ask(`Sette ${T.next.toLowerCase()} til ${when} kl. ${S.event.time}?${who}`, () => act(async () => {
    const r = await api(G(`dates/${d.id}/choose`), {});
    const joined = !r.joined ? '' : r.joined === 1 && mine ? ' Du er meldt på.' : ` ${r.joined} er meldt på.`;
    toast(`${cap(when)} kl. ${S.event.time} er valgt.${joined}`, 5000); party($('when'));
  }));
}
function dropDate(d) {
  const go = () => act(() => api(G(`dates/${d.id}`), undefined, 'DELETE'));
  const k = d.votes.length;
  if (k) ask(`Fjerne ${fmtLong(d.day).toLowerCase()}? ${k === 1 ? 'Én har' : `${k} har`} sagt at dagen passer.`, go); else go();
}
// «Foreslå flere datoer» og «Legg til en dato» åpner nettleserens egen kalender
document.querySelectorAll('.datepick').forEach(p => {
  const open = () => { try { p.showPicker(); } catch (err) { p.parentElement.classList.add('plain'); p.focus(); } };   // eldre nettlesere: vanlig datofelt
  p.addEventListener('click', open);
  p.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(); } });
  p.addEventListener('change', () => {
    const day = p.value; if (!day) return;
    p.value = ''; p.parentElement.classList.remove('plain');
    if (day < isoDay(new Date())) { toast('Velg en dag fra i dag og framover.'); return; }
    const first = !S.dates.length;
    act(async () => {
      await api(G('dates'), { day });
      toast(first ? 'Datoene er foreslått. Del med gjengen, så kan alle si hvilke dager som passer.' : `${cap(fmtLong(day).toLowerCase())} er lagt til.`, 5000);
    });
  });
});

$('placeForm').addEventListener('submit', e => {
  e.preventDefault();
  const n = $('placeName').value.trim(); if (!n) return;
  act(async () => { await api(G('places'), { name: n }); $('placeName').value = ''; });
});

$('nameForm').addEventListener('submit', e => {
  e.preventDefault();
  const n = $('myName').value.trim(); if (!n) return;
  if (n === name(S.me)) { $('myName').blur(); return; }
  act(async () => {
    const r = await api(G('navn'), { name: n });
    $('myName').blur(); toast('Navnet er endret til ' + r.name + '.');
    // Oppdater navnet som står på passkeyen, der nettleseren og passordbehandleren støtter det
    try {
      if (window.PublicKeyCredential && PublicKeyCredential.signalCurrentUserDetails)
        await PublicKeyCredential.signalCurrentUserDetails({ rpId: location.hostname, userId: r.handle, name: r.name, displayName: r.name });
    } catch (err) {}
  });
});

$('logForm').addEventListener('submit', e => {
  e.preventDefault();
  const n = Math.max(1, Math.min(30, parseInt($('logN').value, 10) || 1));
  act(async () => { await api(G('rounds'), { user_id: Number($('logWho').value), n }); $('logN').value = 1; toast('Skål! Runden er logget.'); });
});

$('endBtn').addEventListener('click', () => {
  const ja = S.rsvps.filter(r => r.status === 'ja').length, day = S.event.day;
  const early = day > isoDay(new Date()) ? `Kvelden er ikke før ${fmtLong(day).toLowerCase()}. ` : '';
  ask(`${early}Avslutte kvelden ${fmtShort(day)} med ${ja} ${ja === 1 ? 'deltaker' : 'deltakere'}?`, async () => {
    try { await api(G('event/close'), {}); await refresh(); } catch (e) { toast(e.message); return; }
    // Vis at noe skjedde: gå til toppen, der neste kveld står, og si hvor den forrige ble av
    window.scrollTo({ top: 0, behavior: 'smooth' });
    toast(`Kvelden ${fmtShort(day)} er lagret under «${T.ledgerH}». ${S.event.day ? `Neste er ${fmtLong(S.event.day).toLowerCase()}.` : 'Velg en dato når dere vil ut igjen.'}`, 6000);
  });
});

async function copy(text, okMsg) {
  try { await navigator.clipboard.writeText(text); toast(okMsg); return true; } catch (e) { return false; }
}
$('deviceBtn').addEventListener('click', () => act(async () => {
  const r = await api('/api/device-link', {});
  $('deviceOut').textContent = `Åpne denne lenken på den andre enheten innen ${r.minutes} minutter: ${r.url}`;
  await copy(r.url, 'Lenken er kopiert.');
}));
document.querySelectorAll('[data-invite]').forEach(b => b.addEventListener('click', async () => {
  let r; try { r = await api(G('invitasjon')); } catch (e) { return toast(e.message); }
  if (!r.url) return toast('Gruppen er stengt for nye medlemmer akkurat nå.');
  if (await copy(r.url, 'Lenken er kopiert. Lim den inn i en melding til gjengen.')) return;
  $('inviteOut').textContent = 'Kopier denne lenken: ' + r.url; location.hash = '#gruppen';   // nettleseren tillot ikke kopiering
}));
document.querySelectorAll('[data-passkey]').forEach(b => b.addEventListener('click', async () => {
  b.disabled = true;
  try { await createPasskey({}, '/api/passkey/options'); toast('Passkeyen er laget. Du kan nå logge inn med den.'); await refresh(); }
  catch (err) { toast(passkeyError(err)); }
  b.disabled = false;
}));
const home = () => { S = null; location.href = '/'; };
const logout = async () => { try { await api('/api/logout', {}); home(); } catch (e) { toast(e.message); } };
document.querySelectorAll('[data-logout]').forEach(b => b.addEventListener('click', () => {
  if (ME.has_passkey || (S && S.has_passkey)) logout();
  else ask('Du har ingen passkey. Logger du ut, kommer du ikke inn på denne kontoen igjen. Logge ut likevel?', logout);
}));
document.querySelectorAll('[data-delete]').forEach(b => b.addEventListener('click', () => {
  const many = ME.gangs.length > 1 ? `, i alle ${ME.gangs.length} gruppene du er med i` : '';
  ask(`Slette kontoen din? Påmeldinger, stemmer og runder forsvinner${many}. Grupper der du er alene, slettes også. Det kan ikke angres.`, async () => {
    try { await api('/api/me', undefined, 'DELETE'); home(); } catch (e) { toast(e.message); }
  });
}));

/* ------------------------------------------------ del kvelden */
// {dag} = fredag, {Dag} = Fredag, {dagen} = fredagen, {kl} = 16:00. Detaljer og lenke legges til under.
const SHARE = {
  alle: [
    'Hold av {dagen}! Vi tar en tur ut etter jobb.',
    'Kalenderen din har et hull på {dag}. Vi har fylt det.',
    'Ukas viktigste møte er på {dag}. Ingen agenda, ingen referat.',
    'Innkalling til det eneste møtet denne uka uten PowerPoint.',
    'Hvem blir med ut på {dag}? Si ja nå, angre aldri.',
    'Jobben klarer seg uten deg etter klokka {kl} på {dag}.',
    'Vi rydder pultene og går ut på {dag}. Bli med!',
    'Det blir sosialt på {dag}. Du er herved invitert.',
    'Teambygging uten tau og tillitsøvelser: {dag} kl. {kl}.',
    'Lav terskel, høy stemning. Vi sees på {dag}?',
    'Påmeldingen er åpen! Det tar tre sekunder å si at du kommer.',
    'Trenger du en grunn til å gå tidlig på {dag}? Her er den.',
    'Slipp det du har i hendene på {dag} kl. {kl}. Vi går ut.',
    'Gjengen er enda hyggeligere rundt et bord. Bevis følger på {dag}.',
    'Dette er ikke en øvelse: vi går ut etter jobb på {dag}.',
    'Vi trenger deg på {dag}. Praten går ikke av seg selv.',
    'Ingen kleskode, ingen taler, bare bra folk. {Dag} kl. {kl}.',
    'Meld deg på før noen booker et møte på {dag} ettermiddag.',
    'Stem på hvor vi skal, så slipper vi å stå på fortauet og diskutere.',
    '{Dagen} er reddet. Det eneste som mangler, er deg.',
  ],
  fredag: [
    'Endelig fredag! Vi feirer at uka er over.',
    'Fredag uten planer? Nå har du en.',
    'Fredagsfølelsen starter kl. {kl}. Bli med!',
    'Helga begynner offisielt kl. {kl} på fredag.',
    'Fredag er ikke fredag uten gjengen. Meld deg på!',
    'Ta helg sammen med oss på fredag.',
  ],
  sharepint: [
    'Del dokumenter? Nei, del en pint. {Dag} kl. {kl}.',
    'Glasset er tomt og trenger hjelp. Meld deg på, så fyller vi det.',
    'Det er pils i lufta. Blir du med på {dag}?',
    'Første runde bestiller ikke seg selv. Vi sees på {dag}.',
    'Tørst på noe annet enn kaffe fra automaten? {Dag} kl. {kl}.',
    'Pilsregnskapet lyver ikke: noen står for tur. Kom og se hvem.',
    'Skål for en uke vi kom oss gjennom. {Dag} kl. {kl}.',
    'En kald en etter jobb på {dag}? Alkoholfritt teller like mye.',
    'SharePint kaller. Dette er ikke SharePoint, og godt er det.',
    'Vi synkroniserer oss på gamlemåten: rundt et bord med noe i glasset.',
    'Ukas beste vedlegg er en pint. {Dag} kl. {kl}.',
    'Ny versjon av {dagen} er lansert, nå med pils.',
    'Hvem tar første runde på {dag}? Meld deg på og finn ut.',
    'Utepils eller innepils, samme det. Bare kom på {dag}.',
    'Glasset fylles for hver som melder seg på. Ikke la det stå halvtomt.',
  ],
  sharepintFredag: [
    'Fredagspils! Trenger vi å si mer?',
    'Fredag + pils = fredagspils. Regnestykket går opp kl. {kl}.',
    'Tapp opp helga med oss. Fredagspils kl. {kl}.',
    'Det er fredagspils, og du er savnet allerede.',
  ],
  lonningssaft: [
    'Lønningspils? Nei, lønningssaft. {Dag} kl. {kl}.',
    'Lønna er inne og glasset er klart. Blir du med på {dag}?',
    'Vi blander saft og godt humør på {dag}.',
    'Glasset fylles for hver som melder seg på. Ikke la det stå halvtomt.',
    'Lønningsdag fortjener selskap. Vi sees på {dag}?',
    'Skjenk deg en pause sammen med oss. {Dag} kl. {kl}.',
  ],
  lonningssaftFredag: [],
  datoer: [
    'Når passer det? Trykk på dagene som passer deg, så velger vi den beste.',
    'Vi skal ut, men hvilken dag? Si fra hvilke dager som passer deg.',
    'Datoene ligger på bordet. Trykk på dem du kan, så finner vi dagen som passer flest.',
    'Hjelp oss å finne dagen! Det tar fem sekunder å si hvilke dager som passer.',
  ],
};
let shareLine = null, inviteUrl = null;
const cap = s => s.charAt(0).toUpperCase() + s.slice(1);

function shareMessage() {
  const invite = $('shareInvite').checked && inviteUrl, url = invite ? inviteUrl : `${location.origin}/gruppe/${GID}`;
  if (S.dates.length) {   // gjengen stemmer på dato: teksten lister forslagene
    if (shareLine === null || !SHARE.datoer.includes(shareLine)) {
      let i; do { i = Math.floor(Math.random() * SHARE.datoer.length); } while (SHARE.datoer[i] === shareMessage.last);
      shareMessage.last = shareLine = SHARE.datoer[i];
    }
    return `${shareLine}\n\n${S.dates.map(x => fmtLong(x.day)).join('\n')}\n\n${invite ? 'Bli med og svar' : 'Svar her'}: ${url}`;
  }
  const d = parse(S.event.day), dag = d.toLocaleDateString('nb-NO', { weekday: 'long' });
  const dato = d.toLocaleDateString('nb-NO', { day: 'numeric', month: 'long' });
  const fill = t => t.replace(/\{dagen\}/g, dag + 'en').replace(/\{Dagen\}/g, cap(dag) + 'en')
    .replace(/\{dag\}/g, dag).replace(/\{Dag\}/g, cap(dag)).replace(/\{kl\}/g, S.event.time);
  if (shareLine === null || SHARE.datoer.includes(shareLine)) {
    const friday = d.getDay() === 5;
    const pool = [...SHARE.alle, ...SHARE[BRAND], ...(friday ? [...SHARE.fredag, ...SHARE[BRAND + 'Fredag']] : [])];
    let i; do { i = Math.floor(Math.random() * pool.length); } while (pool.length > 1 && pool[i] === shareMessage.last);
    shareMessage.last = shareLine = pool[i];
  }
  const lead = S.places.filter(p => p.votes.length).sort((a, b) => b.votes.length - a.votes.length)[0];
  return `${fill(shareLine)}\n\n${cap(dag)} ${dato} kl. ${S.event.time}${lead ? ' på ' + lead.name : ''}.\n`
    + `${invite ? 'Bli med og meld deg på' : 'Meld deg på'}: ${url}`;
}
const drawShare = () => { $('shareText').textContent = shareMessage(); };

$('shareBtn').addEventListener('click', async () => {
  shareLine = null;
  let on = true; try { on = localStorage.getItem('sp_share_invite') !== '0'; } catch (e) {}
  $('shareInvite').checked = on;
  $('shareGo').hidden = !navigator.share;
  // Hentes hver gang: lenken kan være byttet eller stengt siden sist
  try { inviteUrl = (await api(G('invitasjon'))).url; } catch (e) { inviteUrl = null; }
  $('shareInviteRow').hidden = $('shareInviteHint').hidden = !inviteUrl;
  drawShare(); $('shareDlg').hidden = false; $('shareCopy').focus();
});
$('shareNew').addEventListener('click', () => { shareLine = null; drawShare(); });
$('shareInvite').addEventListener('change', () => {
  try { localStorage.setItem('sp_share_invite', $('shareInvite').checked ? '1' : '0'); } catch (e) {}
  drawShare();
});
$('shareCopy').addEventListener('click', async () => {
  if (await copy($('shareText').textContent, 'Teksten er kopiert. Lim den inn der gjengen er.')) $('shareDlg').hidden = true;
  else toast('Fikk ikke kopiert. Marker teksten og kopier den selv.');
});
$('shareGo').addEventListener('click', async () => {
  try { await navigator.share({ text: $('shareText').textContent }); $('shareDlg').hidden = true; } catch (e) {}
});
$('shareClose').addEventListener('click', () => { $('shareDlg').hidden = true; });
$('shareDlg').addEventListener('click', e => { if (e.target === $('shareDlg')) $('shareDlg').hidden = true; });
document.addEventListener('keydown', e => { if (e.key === 'Escape' && !$('shareDlg').hidden) $('shareDlg').hidden = true; });

setInterval(() => { if (S && !$('app').hidden && !document.hidden && $('dlg').hidden) refresh(); }, 20000);
document.addEventListener('visibilitychange', () => { if (!document.hidden && S && !$('app').hidden) refresh(); });

/* ------------------------------------------------ kart */
let map = null, mapAt = '', homePin = null, placeLayer = null, barLayer = null, bars = [], searched = false;
const icon = cls => L.divIcon({ className: '', html: `<div class="pin ${cls}"></div>`, iconSize: [22, 22], iconAnchor: [11, 26], popupAnchor: [0, -24] });

// Lager kartet første gang det trengs, og flytter det når gruppen eller stedet er byttet
function showMap() {
  if (!window.L || !S) return;
  const g = S.gang, at = [g.id, g.lat, g.lon].join();
  if (!map) {
    map = L.map('map', { scrollWheelZoom: false, zoomControl: false, maxBounds: S.bounds, maxBoundsViscosity: 1, minZoom: 4 }).setView([g.lat, g.lon], 15);
    L.control.zoom({ zoomInTitle: 'Zoom inn', zoomOutTitle: 'Zoom ut' }).addTo(map);
    map.attributionControl.setPrefix(false);
    // OSM krever Referer på flisene og svarer ellers 403. Bare origin sendes (ikke sti), og bare til flistjeneren.
    L.tileLayer(S.tiles.url, { maxZoom: 19, attribution: S.tiles.attribution, referrerPolicy: 'strict-origin-when-cross-origin' }).addTo(map);
    homePin = L.marker([g.lat, g.lon], { icon: icon('office') }).addTo(map);
    placeLayer = L.layerGroup().addTo(map);
    barLayer = L.layerGroup().addTo(map);
    drawPlaceMarkers();
  }
  map.invalidateSize();
  if (at === mapAt) return;
  mapAt = at;
  homePin.setLatLng([g.lat, g.lon]).unbindPopup().bindPopup(h('b', {}, g.area));
  goHome();
}
const goHome = () => { map.setView([S.gang.lat, S.gang.lon], 15, { animate: false }); return searchBars(S.gang.lat, S.gang.lon); };

function drawPlaceMarkers() {
  if (!placeLayer) return;
  placeLayer.clearLayers();
  S.places.filter(p => p.lat != null).forEach(p => {
    L.marker([p.lat, p.lon], { icon: icon('voted'), title: p.name, zIndexOffset: 500 }).addTo(placeLayer)
      .bindPopup(h('div', {}, h('b', {}, p.name), h('div', {}, `${p.votes.length} stemme${p.votes.length === 1 ? '' : 'r'}`)));
  });
  renderBarList();
}

function focusPlace(p) {
  $('map').scrollIntoView({ behavior: 'smooth', block: 'center' });
  map.setView([p.lat, p.lon], 17);
}

let barRun = 0;
async function searchBars(lat, lon) {
  $('barList').replaceChildren(h('li', { class: 'empty' }, 'Leter etter steder …'));
  searched = false; bars = []; barLayer.clearLayers();
  const run = ++barRun;
  // Tre desimaler er omtrent 100 meter: nok for søket, og nøyaktig posisjon havner ikke i serverloggen
  let found;
  try { found = await api(`/api/bars?lat=${lat.toFixed(3)}&lon=${lon.toFixed(3)}&radius=1200`); }
  catch (e) { if (run === barRun) $('barList').replaceChildren(h('li', { class: 'empty' }, e.message)); return; }
  if (run !== barRun) return;   // et nyere søk er i gang
  bars = found; searched = true;
  const c = L.latLng(lat, lon);
  bars.forEach(b => b.dist = c.distanceTo([b.lat, b.lon]));
  bars.sort((a, b) => a.dist - b.dist);
  barLayer.clearLayers();
  bars.forEach(b => { b.marker = L.marker([b.lat, b.lon], { icon: icon(''), title: b.name }).addTo(barLayer).bindPopup(() => barPopup(b)); });
  renderBarList();
}

const suggested = b => S.places.some(p => (p.name.toLowerCase() === b.name.toLowerCase()));
const kind = { bar: 'Bar', pub: 'Pub', biergarten: 'Ølhage', cafe: 'Kafe', restaurant: 'Restaurant', nightclub: 'Nattklubb', ice_cream: 'Iskrem', fast_food: 'Gatekjøkken', food_court: 'Matsal' };
function addBar(b) { act(async () => { await api(G('places'), { name: b.name, lat: b.lat, lon: b.lon, osm: b.osm, address: b.address }); toast(b.name + ' er foreslått.'); map.closePopup(); }); }
function barPopup(b) {
  return h('div', {}, h('b', {}, b.name), h('div', {}, [kind[b.kind], b.address].filter(Boolean).join(' · ')),
    b.hours ? h('div', { class: 'small' }, b.hours) : null,
    suggested(b) ? h('div', {}, 'Allerede foreslått') : h('button', { type: 'button', onclick: () => addBar(b) }, 'Foreslå'));
}
function renderBarList() {
  if (!searched) return;
  if (!bars.length) { $('barList').replaceChildren(h('li', { class: 'empty' }, 'Fant ingen steder her. Flytt kartet og søk igjen, eller skriv inn et navn under «Hvor går vi?».')); return; }
  $('barList').replaceChildren(...bars.slice(0, 40).map(b => h('li', { class: suggested(b) ? 'on' : '' },
    h('span', { class: 'nm', tabindex: '0', role: 'button', onclick: () => { map.setView([b.lat, b.lon], 17); b.marker.openPopup(); },
      onkeydown: e => { if (e.key === 'Enter') { map.setView([b.lat, b.lon], 17); b.marker.openPopup(); } } }, b.name),
    h('span', { class: 'sub' }, [kind[b.kind], Math.round(b.dist) + ' m', b.address].filter(Boolean).join(' · ')),
    suggested(b) ? h('span', { class: 'small muted' }, 'Foreslått') : h('button', { type: 'button', onclick: () => addBar(b) }, 'Foreslå'))));
}

// Tilfeldig sted: trekker blant stedene fra kartsøket som ikke er foreslått ennå
$('randomPlace').addEventListener('click', () => act(async () => {
  const list = searched ? bars : await api(`/api/bars?lat=${S.gang.lat.toFixed(3)}&lon=${S.gang.lon.toFixed(3)}&radius=1200`);
  const free = list.filter(b => !suggested(b));
  if (!free.length) { toast('Fant ingen nye steder i nærheten.'); return; }
  const b = free[Math.floor(Math.random() * free.length)];
  await api(G('places'), { name: b.name, lat: b.lat, lon: b.lon, osm: b.osm, address: b.address });
  toast(`Terningen landet på ${b.name}.`);
}));

$('searchHere').addEventListener('click', () => { const c = map.getCenter(); searchBars(c.lat, c.lng); });
$('backHome').addEventListener('click', goHome);
$('locateMe').addEventListener('click', () => {
  if (!navigator.geolocation) return toast('Nettleseren kan ikke dele posisjon.');
  navigator.geolocation.getCurrentPosition(
    p => {
      if (!L.latLngBounds(S.bounds).contains([p.coords.latitude, p.coords.longitude])) return toast('Du ser ut til å være utenfor Norge. Kartet viser bare Norge.');
      map.setView([p.coords.latitude, p.coords.longitude], 15); searchBars(p.coords.latitude, p.coords.longitude);
    },
    () => toast('Fikk ikke tilgang til posisjonen din.'), { timeout: 10000, maximumAge: 60000 });
});

/* ------------------------------------------------ leker og spill (leker.js) */
// Flaska velger blant dem som har sagt de kommer, eller hele gruppen hvis færre enn to har svart.
if (window.SharePintLeker) SharePintLeker.mount($('games'), {
  names() {
    if (!S) return [];
    const ja = S.rsvps.filter(r => r.status === 'ja').map(r => r.user);
    return (ja.length >= 2 ? ja : Object.keys(S.users)).map(name);
  },
  party, calm,
});

boot();
}
