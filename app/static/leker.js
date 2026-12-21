'use strict';
// Leker og spill under Pilsregnskap. Alt skjer i nettleseren: ingenting sendes til serveren eller lagres.
// Lekene sier alltid «ta en slurk», og vann og brus teller like mye. Ingen må drikke, og alle kan stå over.
// app.js kaller SharePintLeker.mount() med navnene i gruppen og konfettien.
{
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
const pick = a => a[Math.floor(Math.random() * a.length)];
function shuffle(a) {
  for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
  return a;
}
// Trekker fra en bunke uten å gjenta noe før hele bunken er brukt
function bag(items) {
  let left = [];
  return () => { if (!left.length) left = shuffle([...items]); return left.pop(); };
}

/* ------------------------------------------------ innholdet */
// Tekstene ligger i leker.json, som serveren legger inn i siden. Lekesidene på /drikkeleker viser de samme tekstene.
const D = JSON.parse(document.getElementById('lekedata').textContent);
const NEVER = D.never, LIKELY = D.likely, TRUTH = D.truth, DARE = D.dare, FIVE = D.five, DICE = D.dice, CARDS = D.cards, SPIN = D.spin;
const META = Object.fromEntries(D.games.map(g => [g.id, g]));   // navn, emoji og kort forklaring
const FACES = ['', '⚀', '⚁', '⚂', '⚃', '⚄', '⚅'];
const RANKS = ['A', 2, 3, 4, 5, 6, 7, 8, 9, 10, 'J', 'Q', 'K'], SUITS = ['♠', '♥', '♦', '♣'];

/* ------------------------------------------------ lekene */
// Hver lek får et kort å tegne i: tittel og regler står fast, out er teksten som byttes, og knappene ligger under.
// live() sier om leken fortsatt vises, så en terning eller nedtelling som er i gang, ikke tegner over en annen lek.
const GAMES = [
  { id: 'aldri',
    view({ out, buttons }) {
      const next = bag(NEVER);
      const draw = () => out.replaceChildren(h('span', { class: 'pre' }, 'Jeg har aldri …'), h('span', {}, next()));
      buttons(['Neste kort', draw]); draw();
    } },
  { id: 'mest',
    view({ out, buttons }) {
      const next = bag(LIKELY);
      const draw = () => out.replaceChildren(h('span', { class: 'pre' }, 'Hvem er mest sannsynlig til å …'), h('span', {}, next() + '?'));
      buttons(['Neste kort', draw]); draw();
    } },
  { id: 'terning',
    view({ out, buttons, live, ctx, card }) {
      const show = n => out.replaceChildren(h('span', { class: 'face', 'aria-hidden': 'true' }, FACES[n]), h('span', {}, `Du fikk ${n}. ${DICE[n]}`));
      const roll = btn => {
        const n = 1 + Math.floor(Math.random() * 6);
        const done = () => { if (!live()) return; out.setAttribute('aria-live', 'polite'); btn.disabled = false; show(n); if (n === 6) ctx.party(card); };
        if (ctx.calm()) return done();
        // Terningen triller litt før den lander
        btn.disabled = true; out.setAttribute('aria-live', 'off');
        let i = 0;
        const t = setInterval(() => {
          if (!live() || ++i > 9) { clearInterval(t); return done(); }
          out.replaceChildren(h('span', { class: 'face rolling', 'aria-hidden': 'true' }, FACES[1 + Math.floor(Math.random() * 6)]));
        }, 70);
      };
      buttons(['Kast terningen', roll]);
      out.replaceChildren(h('span', { class: 'face', 'aria-hidden': 'true' }, '🎲'), h('span', {}, 'Trykk for å kaste.'));
    } },
  { id: 'kort',
    view({ out, buttons, ctx, card }) {
      let deck = [], kings = 0;
      const fresh = () => { deck = shuffle(SUITS.flatMap(s => RANKS.map(r => ({ s, r })))); kings = 0; };
      let btn;
      const draw = () => {
        if (!deck.length) { fresh(); btn.textContent = 'Trekk kort'; out.replaceChildren(h('span', {}, 'Kortene er stokket. Trekk det første.')); return; }
        const c = deck.pop(), red = c.s === '♥' || c.s === '♦';
        let rule = CARDS[c.r];
        if (c.r === 'K') {
          kings++;
          rule = kings < 4 ? ['Konge', `Konge nummer ${kings}. Du bestemmer en skål, og alle tar en slurk.`]
            : ['Den fjerde kongen!', ctx.app === false ? 'Du spanderer neste runde.' : 'Du spanderer neste runde. Husk å føre den i regnskapet.'];
        }
        const spoken = { A: 'ess', J: 'knekt', Q: 'dame', K: 'konge' }[c.r] || c.r;
        const suit = { '♠': 'spar', '♥': 'hjerter', '♦': 'ruter', '♣': 'kløver' }[c.s];
        out.replaceChildren(
          h('span', { class: 'playcard' + (red ? ' red' : ''), role: 'img', 'aria-label': `${suit} ${spoken}` }, h('b', {}, String(c.r)), h('span', {}, c.s)),
          h('span', { class: 'rule' }, h('b', {}, rule[0]), h('span', {}, rule[1])),
          h('span', { class: 'small muted' }, deck.length ? `${deck.length} kort igjen · ${kings} av 4 konger trukket` : 'Det var siste kort.'));
        if (c.r === 'K' && kings === 4) ctx.party(card);
        if (!deck.length) btn.textContent = 'Stokk på nytt';
      };
      [btn] = buttons(['Trekk kort', draw]);
      fresh();
      out.replaceChildren(h('span', { class: 'playcard back', 'aria-hidden': 'true' }, '🂠'), h('span', {}, '52 kort er stokket. Trekk det første.'));
    } },
  { id: 'sannhet',
    view({ out, buttons }) {
      const truth = bag(TRUTH), dare = bag(DARE);
      buttons(['Sannhet', () => out.replaceChildren(h('span', { class: 'pre' }, 'Sannhet'), h('span', {}, truth()))],
              ['Utfordring', () => out.replaceChildren(h('span', { class: 'pre' }, 'Utfordring'), h('span', {}, dare()))]);
      out.replaceChildren(h('span', {}, 'Hva velger du?'));
    } },
  { id: 'fem',
    view({ out, buttons, live }) {
      const next = bag(FIVE);
      let task = '', run = 0;
      const show = (...extra) => out.replaceChildren(h('span', { class: 'pre' }, 'Nevn tre …'), h('span', {}, task), ...extra);
      const fresh = () => { run++; task = next(); start.disabled = false; show(); };
      const go = () => {
        const me = ++run, end = Date.now() + 5000;
        const num = h('span', { class: 'count', 'aria-hidden': 'true' }, '5'), fill = h('span');
        start.disabled = true; show(num, h('span', { class: 'gbar', 'aria-hidden': 'true' }, fill));
        const t = setInterval(() => {
          if (!live() || me !== run) return clearInterval(t);
          const left = Math.max(0, end - Date.now());
          num.textContent = String(Math.ceil(left / 1000)); fill.style.width = (left / 50) + '%';
          if (left) return;
          clearInterval(t); start.disabled = false;
          show(h('span', { class: 'count' }, 'Tiden er ute!'));
          if (navigator.vibrate) navigator.vibrate(200);
        }, 100);
      };
      const [start] = buttons(['Start', go], ['Ny oppgave', fresh]);
      fresh();
    } },
  { id: 'flaska',
    view({ out, buttons, live, ctx }) {
      const task = bag(SPIN);
      const spin = btn => {
        const names = ctx.names();
        if (names.length < 2) return out.replaceChildren(h('span', {}, 'Flaska trenger minst to å velge mellom. Inviter resten av gjengen først.'));
        const who = pick(names), what = task();
        const done = () => {
          if (!live()) return;
          out.setAttribute('aria-live', 'polite'); btn.disabled = false;
          out.replaceChildren(h('span', { class: 'who' }, who), h('span', {}, `Forslag: ${who} ${what}.`));
        };
        if (ctx.calm()) return done();
        // Navnene ruller forbi og går saktere og saktere, som en flaske som snurrer
        btn.disabled = true; out.setAttribute('aria-live', 'off');
        let i = 0, wait = 50;
        const step = () => {
          if (!live()) return;
          if (++i > 12) return done();
          out.replaceChildren(h('span', { class: 'who spinning', 'aria-hidden': 'true' }, names[i % names.length]));
          wait *= 1.18; setTimeout(step, wait);
        };
        step();
      };
      buttons(['Snurr flaska', spin]);
      out.replaceChildren(h('span', { class: 'face', 'aria-hidden': 'true' }, '🍾'), h('span', {}, 'Trykk for å snurre.'));
    } },
];

/* ------------------------------------------------ montering */
// I appen: alle lekene med en rad for å velge. På en lekeside (ctx.only): bare den ene leken, uten tittel og regler,
// siden siden allerede viser dem.
window.SharePintLeker = {
  mount(root, ctx) {
    let shown = 0;
    const picker = h('div', { class: 'gamepick', role: 'group', 'aria-label': 'Velg lek' });
    const card = h('div', { class: 'gamecard' });
    const show = g => {
      const me = ++shown;
      picker.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.game === g.id)));
      const out = h('div', { class: 'gtext', 'aria-live': 'polite' }), row = h('div', { class: 'row' });
      // Knappene: den første er hovedknappen. Hver knapp får seg selv med, så den kan slås av mens noe ruller.
      const buttons = (...list) => list.map(([text, fn], i) => {
        const b = h('button', { type: 'button', class: i ? '' : 'primary' }, text);
        b.addEventListener('click', () => fn(b)); row.append(b); return b;
      });
      const m = META[g.id];
      card.replaceChildren(...(ctx.only ? [] : [h('h3', {}, `${m.emoji} ${m.name}`), h('p', { class: 'how' }, m.how)]), out, row);
      g.view({ out, buttons, live: () => me === shown, ctx, card });
    };
    if (ctx.only) { root.replaceChildren(card); show(GAMES.find(g => g.id === ctx.only)); return; }
    GAMES.forEach(g => picker.append(h('button', { type: 'button', 'data-game': g.id, 'aria-pressed': 'false', onclick: () => show(g) }, `${META[g.id].emoji} ${META[g.id].name}`)));
    root.replaceChildren(picker, card);
    show(GAMES[0]);
  },
};
}
