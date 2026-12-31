// Runs the built page script against a stub DOM and a stub `claude` runtime, to check that a page
// whose answers cannot reach the author says so loudly (v0.1.1) and offers the answers as text.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import { join } from 'node:path';
import { cpSync, mkdtempSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { build } from '../scripts/qw.mjs';
import { load, check } from '../scripts/lint.mjs';
import { SOUND_EVENTS, SOUND_SETS, soundPlan } from '../page/sounds.mjs';
const root = new URL('..', import.meta.url).pathname;
const { app } = build(join(root, 'skills/build/examples/minimal'));

function el() {
  const cls = new Set();
  return {
    hidden: false, textContent: '', innerHTML: '', value: '', style: {}, dataset: {},
    classList: { add: c => cls.add(c), remove: c => cls.delete(c), toggle: (c, on) => (on ?? !cls.has(c)) ? cls.add(c) : cls.delete(c), contains: c => cls.has(c) },
    set className(v) { cls.clear(); String(v).split(/\s+/).filter(Boolean).forEach(c => cls.add(c)); }, get className() { return [...cls].join(' '); },
    querySelector: () => el(), querySelectorAll: () => [], addEventListener() {}, appendChild() {}, setAttribute() {}, focus() {}, select() {}, remove() {}, scrollIntoView() {}, matches: () => false, closest: () => null,
  };
}

// db: {mode: 'null' | 'listenerError' | 'refuse' | 'ok'}; can: true|false|null
// reduce: prefers-reduced-motion (true by default, so motion tests opt in); sound: the remembered 'qw-sound-v1' value
// visit: what the store already holds under visits/u_test
async function run({ appSrc = app, db = 'ok', visit = null, now = null, can = null, stored = null, docs = [], reduce = true, sound = null, audio = {} } = {}) {
  const els = {}, handlers = {}, writes = [], clip = [], ls = {}, made = [];
  const document = {
    getElementById: id => (els[id] ||= el()), createElement: () => {
      const element = el();
      made.push(element);
      return element;
    }, activeElement: null, title: '',
    addEventListener: (t, fn) => { (handlers[t] ||= []).push(fn); },
  };
  const store = {
    collection: () => ({ onSnapshot: (ok, err) => { setTimeout(() => db === 'listenerError' ? err({ code: 'unavailable' }) : ok({ docs: docs.map(r => ({ id: r.qid, data: () => ({ ...r }) })), metadata: { fromCache: false } }), 0); return () => {}; } }),
    doc: path => ({
      set: async r => { if (db === 'refuse') { const e = new Error('no'); e.code = 'invalid_argument'; throw e; } writes.push([path, r]); },
      delete: async () => {},
      get: async () => ({ exists: !!visit, data: () => visit, metadata: { fromCache: false } }),
    }),
  };
  const user = { id: async () => 'u_test', can: async () => can, profiles: async () => ({}) };
  const T = {};
  const ctx = {
    ...audio,
    document, window: { scrollTo() {} }, navigator: { clipboard: { writeText: async t => { clip.push(t); } } },
    localStorage: { getItem: k => (k === 'qw-sound-v1' ? sound : stored && /answers/.test(k) ? JSON.stringify(stored) : null), setItem: (k, v) => { ls[k] = v; } }, matchMedia: () => ({ matches: reduce }),
    requestAnimationFrame: f => f(), performance: { now: () => 0 }, setTimeout: (f, ms) => setTimeout(f, ms === 1200 ? 0 : ms), clearTimeout, console: { warn() {} }, ...(now && { Date: now }),
    claude: { use: async n => n === 'db' ? (db === 'null' ? null : store) : n === 'user' ? user : null },
    __QW_TEST__: T,
  };
  ctx.globalThis = ctx;
  vm.runInNewContext(appSrc, ctx);
  await new Promise(r => setTimeout(r, 20));
  return { els, made, T: T.api, clip, get writes() { return writes.filter(w => w[0].startsWith('answers/')); }, get visits() { return writes.filter(w => w[0].startsWith('visits/')); }, handlers, document, ls,
    banner: () => !els.nosave.hidden, text: () => els.nosavetxt.innerHTML, toast: () => els.toast.textContent, save: () => els.savetxt.textContent,
    click: async () => { handlers.click.forEach(h => h({ target: { closest: () => ({}) }, preventDefault() {} })); await new Promise(r => setTimeout(r, 5)); } };
}
const pickFirst = async p => { p.T.go(1); p.T.pick(0, 0); await new Promise(r => setTimeout(r, 10)); };

test('a working store: no banner, the pick is written to answers/<qid>', async () => {
  const p = await run({ db: 'ok', can: true });
  assert.equal(p.banner(), false);
  await pickFirst(p);
  assert.equal(p.banner(), false);
  assert.equal(p.writes.length, 1); assert.equal(p.writes[0][0], 'answers/q-fee');
  assert.match(p.save(), /^Saved/);
});
test('no db: the banner is up before any answer, names the author, and every save repeats it', async () => {
  const p = await run({ db: 'null' });
  assert.equal(p.banner(), true);
  assert.match(p.text(), /NOT reaching Sam/);
  assert.match(p.save(), /NOT sent to Sam/);
  assert.equal(p.toast(), '', 'no toast before the reader does anything');
  await pickFirst(p);
  assert.match(p.toast(), /Not sent to Sam/);
});
test('listener error: banner', async () => {
  const p = await run({ db: 'listenerError' });
  assert.equal(p.banner(), true); assert.match(p.text(), /could not reach/);
});
test('view-only viewer (can data.write false): banner on the first card, before any pick', async () => {
  const p = await run({ db: 'ok', can: false });
  assert.equal(p.banner(), true); assert.match(p.text(), /only lets you view/);
});
test('a refused set (view-only, can() unknown): banner after the pick and nothing written', async () => {
  const p = await run({ db: 'refuse', can: null });
  assert.equal(p.banner(), false);
  await pickFirst(p);
  assert.equal(p.banner(), true); assert.equal(p.writes.length, 0);
  assert.match(p.toast(), /Not sent to Sam/);
  assert.doesNotMatch(p.text(), /only lets you view/, 'can() unknown: no definite view-only claim');
  assert.match(p.text(), /refused the save; if you were shared as Viewer or Commenter, ask Sam to make you a Contributor/);
});
test('a refused set when the platform said the viewer CAN write: a plain refused save, never view-only', async () => {
  const p = await run({ db: 'refuse', can: true });
  await pickFirst(p);
  assert.equal(p.banner(), true); assert.match(p.text(), /the last save was refused/); assert.doesNotMatch(p.text(), /view|Contributor/);
});
test('saveFailReason: invalid_argument is only a possible access problem when can() did not say yes', async () => {
  const { T } = await run();
  const ia = { code: 'invalid_argument' };
  assert.equal(T.saveFailReason(ia, null), 'refused'); assert.equal(T.saveFailReason(ia, true), 'write');
  assert.equal(T.saveFailReason({ code: 'unavailable' }, null), 'write'); assert.equal(T.saveFailReason(null, null), 'write');
});
test('Copy all my answers: plain text, one line per question and part, ready to paste', async () => {
  const p = await run({ db: 'refuse' });
  await pickFirst(p);
  await p.click();
  assert.equal(p.clip.length, 1);
  const lines = p.clip[0].split('\n');
  assert.match(lines[0], /^Example Questions Walkthrough: my answers \(1 of 2 answered/);
  assert.equal(lines.length, 1 + 3 + 1, 'title + 2 cards (+1 part) + page line');
  assert.match(lines[1], /^1\. .+: Yes/);
  assert.match(lines.at(-2), /not answered$/);
  assert.ok(!/[<>]/.test(p.clip[0]), 'no markup');
  // the line shape the collect skill parses
  lines.slice(1, -1).forEach(l => assert.match(l, /^\d+[a-z]?\. .+?( \[[^\]]+\])?: (.+?|not answered)(\. Ticked: .+)?(\. Note: .+)?$/));
  assert.equal(lines.at(-1), 'Page: example-questions');
});
test('every card and the summary carry the copy button', () => {
  const n = (app.match(/\$\{COPYROW\}/g) || []).length;
  assert.ok(n >= 1 && /data-copyall>Copy all my answers<\/button>"?/.test(app));
  assert.match(app, /class="btn primary" data-copyall>Copy all my answers/);
});

// v0.2.0 motion: pure milestone / celebration logic, and no celebration for restored answers
test('milestones: halfway once the count crosses half (4+ cards), done at the last one', async () => {
  const { T } = await run();
  const m = T.milestoneAt;
  assert.equal(m(2, 3, 6), 'half'); assert.equal(m(3, 4, 6), null); assert.equal(m(5, 6, 6), 'done'); assert.equal(m(6, 6, 6), null);
  assert.equal(m(3, 4, 7), 'half'); assert.equal(m(2, 3, 7), null); assert.equal(m(1, 2, 3), null, 'no halfway under 4 cards');
  assert.equal(m(2, 3, 3), 'done'); assert.equal(m(4, 3, 6), null, 'un-answering is no milestone'); assert.equal(m(0, 0, 0), null);
  assert.equal(T.milestoneText('half', 3, 6), '3 of 6, halfway there');
  assert.equal(T.milestoneText('half', 4, 7), '4 of 7, past halfway');
  assert.equal(T.milestoneText('done', 6, 6), '6 of 6, all done');
});
test('celebrateKind: only a card going from open to done, bigger on the last', async () => {
  const { T } = await run();
  assert.equal(T.celebrateKind(false, true, 1, 6), 'card'); assert.equal(T.celebrateKind(false, true, 6, 6), 'final');
  assert.equal(T.celebrateKind(true, true, 3, 6), null, 'changing an answer'); assert.equal(T.celebrateKind(false, false, 2, 6), null, 'a part still open');
});
test('picks celebrate: a card, nothing for a half-done card, the final one at the end, plus the done badge', async () => {
  const p = await run();
  await pickFirst(p);
  assert.deepEqual([...p.T.celebrations], ['card']);
  p.T.go(2); p.T.pick(0, 0);
  assert.deepEqual([...p.T.celebrations], ['card'], 'part 2 still open');
  p.T.pick(0, 1);
  assert.deepEqual([...p.T.celebrations], ['card', 'final']);
  assert.equal(p.T.milestone(), '2 of 2, all done');
});
const restored = [
  { qid: 'q-fee', optionId: 'grace', at: '2026-11-15T10:00:00Z' },
  { qid: 'q-route', optionId: 'nearest', at: '2026-11-15T10:00:00Z' },
];
test('no celebration on load for answers restored from this browser', async () => {
  const p = await run({ stored: Object.fromEntries(restored.map(r => [r.qid, r])) });
  assert.equal(p.T.celebrations.length, 0); assert.equal(p.T.milestone(), '');
  p.T.go(1); p.T.pick(1, 0);
  assert.equal(p.T.celebrations.length, 0, 'changing a restored answer is not a new answer');
});
test('no celebration for answers arriving from the store (page load or another device)', async () => {
  const p = await run({ docs: restored.concat([{ qid: 'q-route-b', optionId: 'x', at: '2026-11-15T10:00:00Z' }]) });
  assert.equal(Object.keys(p.T.state().answers).length, 3);
  assert.equal(p.T.celebrations.length, 0); assert.equal(p.T.milestone(), '');
});

// v0.2.1: bigger fireworks with sound, a remembered mute, nothing under reduced motion
test('shellPlan: n shells launched one after another, bursting inside the top half of the screen', async () => {
  const { T } = await run();
  let k = 0; const rnd = () => [0, 0.5, 0.999][k++ % 3];
  const s = T.shellPlan(6, 390, 800, rnd);
  assert.equal(s.length, 6);
  s.forEach((x, i) => {
    assert.ok(x.x >= 390 * 0.12 - 1 && x.x <= 390 * 0.88 + 1, 'x on screen, off the edges');
    assert.ok(x.y >= 800 * 0.14 - 1 && x.y <= 800 * 0.4 + 1, 'bursts in the upper part');
    assert.ok(x.rise >= 620 && x.rise <= 880);
    if (i) assert.ok(x.at > s[i - 1].at, 'launches in order');
  });
  assert.ok(s[5].at + s[5].rise < 2600, 'the last shell bursts within about 2.6 s');
});
test('sound: each step has its own, the ending music once', async () => {
  const p = await run({ reduce: false });
  await pickFirst(p);
  p.T.go(2); p.T.pick(0, 0); p.T.pick(0, 1);
  assert.deepEqual([...p.T.celebrations], ['card', 'final']);
  p.T.go(3); p.T.go(2); p.T.go(3);
  assert.deepEqual([...p.T.sounds], ['next', 'decided', 'last', 'piece', 'final', 'reveal', 'music', 'compliment', 'back', 'next']);
});
test('mute: the button silences the next answers and is remembered in this browser', async () => {
  const p = await run({ reduce: false });
  assert.equal(p.T.muted(), false);
  p.T.toggleSound();
  assert.equal(p.T.muted(), true); assert.equal(p.ls['qw-sound-v1'], 'off'); assert.equal(p.toast(), 'Sound off');
  await pickFirst(p);
  assert.deepEqual([...p.T.celebrations], ['card'], 'still celebrates'); assert.equal(p.T.sounds.length, 0, 'but silently');
  p.T.toggleSound();
  assert.equal(p.ls['qw-sound-v1'], 'on'); assert.deepEqual([...p.T.sounds], ['pick'], 'turning it on plays one tap');
  const again = await run({ reduce: false, sound: 'off' });
  assert.equal(again.T.muted(), true, 'muted on the next visit');
  await pickFirst(again); assert.equal(again.T.sounds.length, 0);
});
test('reduced motion: no fireworks sound, even with sound on', async () => {
  const p = await run({ reduce: true });
  await pickFirst(p);
  assert.deepEqual([...p.T.celebrations], ['card']); assert.equal(p.T.sounds.length, 0);
});

// v0.4.0: recorded sound sets
test('sounds: no event plays the same variant twice in a row, in any set', () => {
  for (const set of Object.keys(SOUND_SETS)) for (const event of SOUND_EVENTS) {
    const last = {}, random = () => 0.5; // a die that always falls the same way
    const [a, b] = [1, 2].map(() => soundPlan(set, event, 0.4, last, random).hits.map(h => [h.clip, h.at, h.rate].join()).join(' '));
    assert.notEqual(a, b, `${set} ${event}`);
  }
});
test('sounds: no live audio before the first tap', async () => {
  let opened = 0;
  class Offline { async decodeAudioData() { return { sampleRate: 1, getChannelData: () => [] }; } }
  class Live { constructor() { opened++; } currentTime = 0; createGain() { return { gain: { setValueAtTime() {}, linearRampToValueAtTime() {} }, connect() {} }; } createBufferSource() { return { playbackRate: {}, connect() {}, start() { started++; }, stop() {} }; } }
  let started = 0;
  const p = await run({ reduce: false, audio: { AudioContext: Live, OfflineAudioContext: Offline, atob, Uint8Array } });
  assert.equal(opened, 0);
  await pickFirst(p);
  assert.equal(opened, 1); assert.ok(started > 0);
});
test('sounds: every set is small enough for a phone, every recording credited', () => {
  const credits = readFileSync(join(root, 'page/sounds/CREDITS.md'), 'utf8');
  for (const set of Object.keys(SOUND_SETS)) {
    const files = readdirSync(join(root, 'page/sounds', set));
    files.forEach(f => assert.ok(credits.includes(`${set}/${f}`), `${set}/${f}`));
    assert.ok(files.reduce((n, f) => n + statSync(join(root, 'page/sounds', set, f)).size, 0) * 4 / 3 < 150_000, set);
  }
  assert.ok(Buffer.byteLength(app) < 300_000);
});

// phone layout (390px)
const css = build(join(root, 'skills/build/examples/minimal')).html.match(/<style>[\s\S]*?<\/style>/)[0];
const phone = [...css.matchAll(/@media \(max-width:559px\)\{((?:[^{}]*\{[^{}]*\})+)\s*\}/g)].map(m => m[1]).join('\n');
test('table cells: numbers and short ids stay on one line, only a long token may break inside', async () => {
  const { T: { cellHTML } } = await run();
  for (const n of ['6', '$1,234.56', '−$1,000.00', '$10,500.00', '48.5%', '2026-03-01', 'ABC-10425']) assert.equal(cellHTML(n), `<span class="nb">${n}</span>`);
  assert.equal(cellHTML('$4,444.00 per day'), '<span class="nb">$4,444.00</span> per day');
  assert.equal(cellHTML('Install labor'), 'Install labor');
  assert.equal(cellHTML('9Zdef3PkqrT7kXc1VaCD'), '<span class="lb">9Zdef3PkqrT7kXc1VaCD</span>');
  assert.equal(cellHTML('$12,345.00–$13,456.00'), '<span class="nb">$12,345.00–</span><wbr><span class="nb">$13,456.00</span>');
  assert.equal(cellHTML('-----------------------').replace(/<[^>]+>/g, ''), '-----------------------');
  assert.equal(cellHTML('a<b&c 1<2'), 'a&lt;b&amp;c <span class="nb">1&lt;2</span>');
  assert.equal(cellHTML(null), '');
  assert.match(css, /\.qv-table \.nb\{white-space:nowrap\}/);
  assert.match(css, /\.qv-table \.lb\{overflow-wrap:anywhere\}/);
  assert.doesNotMatch(css.match(/\.qv-table td\{[^}]*\}/)[0], /overflow-wrap|word-break/, 'a cell must not let every word break');
});
test('summary: each ticket id is one unit, and a phone row stacks the question under the id and the answer', async () => {
  const html = (await run()).T.summaryHTML();
  assert.ok(html.includes('<td><span class="tid">T-1</span></td>'));
  const { page, cards } = load(join(root, 'skills/build/examples/minimal'));
  check(page, cards); // fills the empty tickets lists
  const bare = cards.find(c => !c.tickets.length);
  assert.ok(html.includes(`<td>${bare.short}</td>`), 'no tickets: the short name');
  assert.match(css, /\.sum \.tid\{display:inline-block;max-width:100%/);
  assert.match(phone, /\.sum tr\{display:grid/);
  assert.match(phone, /\.sum td:nth-child\(2\)\{grid-row:2;grid-column:1\/-1\}/);
  assert.match(phone, /\.sum td,[^{]*\{[^}]*min-width:0;max-width:none/);
  assert.doesNotMatch(phone, /\.sum [^{]*\{[^}]*min-width:[1-9]/, 'a fixed minimum width is what pushed the table off the screen');
});

test('context: a built page shows a Background block above the question for a card and a part, only for the keys given', async t => {
  const dir = mkdtempSync(join(tmpdir(), 'qw-context-'));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  cpSync(join(root, 'skills/build/examples/minimal'), dir, { recursive: true });
  const addContext = (file, addTo) => {
    const cardPath = join(dir, 'cards', file);
    const cards = JSON.parse(readFileSync(cardPath, 'utf8'));
    addTo(cards[0]);
    writeFileSync(cardPath, JSON.stringify(cards));
  };
  addContext('01-money.json', card => { card.context = { what: 'A <b>fee</b> rule.', status: 'Live today.' }; });
  addContext('02-ops.json', card => { card.parts[0].context = { source: 'From the Dec call.' }; });
  const built = build(dir);
  assert.deepEqual(built.errors, []);
  const p = await run({ appSrc: built.app });
  const screenHTML = card => { p.T.go(card); return p.made.map(e => e.innerHTML).filter(h => h.includes('data-part')).pop(); };
  const first = screenHTML(1);
  assert.match(first, /<div class="ctx"><span class="lbl">Background<\/span><p><b>What it is\.<\/b> A &lt;b&gt;fee&lt;\/b&gt; rule\.<\/p><p><b>Where it stands\.<\/b> Live today\.<\/p><\/div><h2>Should a late payment/);
  assert.doesNotMatch(first, /Where it came from/);
  const second = screenHTML(2);
  assert.equal(second.match(/class="ctx"/g).length, 1, 'only the part has context');
  assert.match(second, /data-part="1">\s*<div class="ctx">.*<p><b>Where it came from\.<\/b> From the Dec call\.<\/p><\/div><h2>Should the customer/s);
  const parentPart = second.split('data-part="1"')[0];
  assert.match(parentPart, /<h2>Which crew gets a job/);
  assert.doesNotMatch(parentPart, /class="ctx"/);
});

// v0.4.0: the answer does something, the ending, the opened record
const facts = over => ({ done: 5, total: 5, ms: 130000, estimate: 4, timed: true, away: false, notes: 0, own: 0, talk: 0, ...over });
test('ending facts: only true and kind ones; a slow, interrupted, untimed or partial round gets another compliment', async () => {
  const { T } = await run();
  const said = over => [...T.endingFacts(facts(over))].join(' ');
  assert.match(said(), /about 2 minutes\. We had guessed 4 minutes\..*All in one go/);
  assert.equal(said({ ms: 900000, away: true }), '5 open questions now have an answer.', 'slow: no time, no "one go"');
  assert.equal(said({ timed: false }), '5 open questions now have an answer.', 'answers from another browser were not timed here');
  assert.equal(said({ done: 3 }), '3 open questions now have an answer.');
  assert.match(said({ ms: 900000, notes: 2, own: 1, talk: 1 }), /2 notes.*1 question you saw it differently.*All in one go/);
  assert.equal(T.endingFacts(facts({ notes: 1, own: 1, talk: 1 })).length, 3);
  assert.equal(said({ done: 0 }), '');
  assert.equal(said({ done: 0, started: true }), 'You have made a start, and every answer helps.', 'one part of a card answered');
});
test('answering time: a long time with the page hidden is not counted; a long quiet stretch in view claims no time', async () => {
  let t = 1e12; class Clock extends Date { constructor(...a) { super(...(a.length ? a : [t])); } static now() { return t; } }
  const round = async hide => {
    const p = await run({ now: Clock }), show = hidden => { p.document.hidden = hidden; p.handlers.visibilitychange.forEach(h => h()); };
    p.T.go(1); t += 20000; p.T.pick(0, 0);
    if (hide) show(true);
    t += 3600000;
    if (hide) show(false);
    p.T.go(2); t += 20000; p.T.pick(0, 0); p.T.pick(0, 1);
    return p.T.endingHTML();
  };
  const hidden = await round(true), quiet = await round(false);
  assert.match(hidden, /Done in under a minute/); assert.doesNotMatch(hidden, /one go/);
  assert.doesNotMatch(quiet, /Done in|one go/);
});
test('the ending names what the picked options start, and no day unless a date was given and has not passed', async () => {
  const p = await run();
  await pickFirst(p);
  assert.doesNotMatch(p.T.endingHTML(), /What starts now|surprise/, 'not before the last answer');
  p.T.go(2); p.T.pick(0, 0); p.T.pick(1, 1);
  const html = p.T.endingHTML();
  assert.match(html, /class="surprise"/); assert.match(html, /late fee goes into the billing rules/); assert.match(html, /email says &quot;a crew&quot;/); assert.doesNotMatch(html, /names the crew/);
  assert.match(html, /Sam will be in touch\./);
  assert.equal(p.T.hearBackText('2027-01-05', '2027-01-05', 'Sam'), 'You hear back from Sam by Tuesday, January 5.');
  assert.equal(p.T.hearBackText('2027-01-05', '2027-01-06', 'Sam'), 'Sam will be in touch.');
});
test('the "Then" line opens below the tick boxes, so a tick never moves the next box under the finger', async () => {
  const p = await run();
  p.T.go(1); p.T.go(2);
  const part = p.made.flatMap(e => e.innerHTML.split('class="part"')).find(h => h.includes('data-for='));
  assert.ok(part.indexOf('class="then"') > part.lastIndexOf('data-for='));
});
test('ending: another contributor\'s note and answers are never credited to this reader', async () => {
  const other = { qid: 'q-fee', optionId: 'no', note: 'Ask finance.', by: 'u_other', at: '2026-11-15T10:00:00Z' };
  const p = await run({ docs: [other] });
  assert.doesNotMatch(p.T.endingHTML(), /You /, 'nothing done here yet');
  await pickFirst(p);
  assert.equal(p.T.state().answers['q-fee'].note, 'Ask finance.');
  assert.doesNotMatch(p.T.endingHTML(), /You wrote/);
});
test('a note typed just before Next is saved on its own question, not lost and not on the next one', async () => {
  const p = await run();
  p.T.go(1); p.T.noteTyped({ value: ' Ask finance. ' }, 0);
  p.T.go(2); await new Promise(r => setTimeout(r, 700));
  assert.deepEqual(p.writes.map(([path, r]) => [path, r.note]), [['answers/q-fee', 'Ask finance.']]);
  p.T.noteTyped({ value: 'Nearest.' }, 0); p.T.go(3); p.T.go(0); await new Promise(r => setTimeout(r, 700));
  assert.deepEqual(p.writes.map(([path, r]) => [path, r.note]).at(-1), ['answers/q-route', 'Nearest.']);
});
test('answers that do not reach the author: the ending promises nothing', async () => {
  const p = await run({ db: 'refuse' });
  await pickFirst(p); p.T.go(2); p.T.pick(0, 0); p.T.pick(0, 1); await new Promise(r => setTimeout(r, 10));
  assert.match(p.T.endingHTML(), /id="starts" hidden/);
});
test('answers that were refused before a reload are only in this browser: the ending promises nothing', async () => {
  const kept = Object.fromEntries(['q-fee', 'q-route', 'q-route-b'].map(qid => [qid, { qid, optionId: 'x', at: '2026-11-15T10:00:00Z' }]));
  const p = await run({ stored: kept });
  assert.match(p.T.endingHTML(), /id="starts" hidden/); assert.match(p.T.summaryHTML(), /Not every answer has reached Sam/);
});
test('opened record: an older tab does not turn back what a newer one wrote', async () => {
  const p = await run({ visit: { firstOpened: '2026-12-01T08:00:00.000Z', lastOpened: '2999-01-01T00:00:00.000Z', lastCard: 'q-route', lastCardNumber: 2 } });
  p.T.go(1); await new Promise(r => setTimeout(r, 20));
  assert.equal(p.visits.length, 0);
});
test('opened record: kept apart from the answers, first opened stays, the furthest card counts', async () => {
  const p = await run({ visit: { firstOpened: '2026-12-01T08:00:00.000Z', lastOpened: '2026-12-01T08:00:00.000Z', lastCard: 'q-fee', lastCardNumber: 1 } });
  p.T.go(2); p.T.go(1); await new Promise(r => setTimeout(r, 20));
  const [path, r] = p.visits.at(-1);
  assert.equal(path, 'visits/u_test'); assert.equal(r.firstOpened, '2026-12-01T08:00:00.000Z'); assert.ok(r.lastOpened > r.firstOpened);
  assert.equal(r.lastCard, 'q-route'); assert.equal(r.lastCardNumber, 2);
  assert.equal(p.writes.length, 0); assert.equal(Object.keys(p.T.state().answers).length, 0);
});
test('opened record: a reader who may not write sees no message about it', async () => {
  const p = await run({ db: 'refuse', can: null });
  p.T.go(1); await new Promise(r => setTimeout(r, 20));
  assert.equal(p.visits.length, 0); assert.equal(p.banner(), false); assert.equal(p.toast(), '');
});

test('a long round has a picture per group and the total in front; a short one has a single picture', async t => {
  const dir = mkdtempSync(join(tmpdir(), 'qw-groups-')); t.after(() => rmSync(dir, { recursive: true, force: true }));
  cpSync(join(root, 'skills/build/examples/synthetic-30'), dir, { recursive: true });
  const p = await run({ appSrc: build(dir).app }), scene = () => p.els.scene.className.split(' ')[1];
  p.T.go(1); p.T.pick(0, 0); const first = scene();
  assert.equal(p.els.scenenum.textContent, '1 of 30'); assert.match(p.els.picture.innerHTML, /class="piece fresh"/);
  p.T.go(30);
  assert.notEqual(scene(), first); assert.equal(p.els.scenenum.textContent, '1 of 30'); assert.doesNotMatch(p.els.picture.innerHTML, /piece/);
  const short = await run(); short.T.go(1); const kind = short.els.scene.className; short.T.go(2);
  assert.equal(short.els.scene.className, kind);
});
