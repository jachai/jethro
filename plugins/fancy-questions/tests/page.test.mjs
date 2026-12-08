// Runs the built page script against a stub DOM and a stub `claude` runtime, to check that a page
// whose answers cannot reach the author says so loudly (v0.1.1) and offers the answers as text.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import { join } from 'node:path';
import { build } from '../scripts/qw.mjs';
import { load, check } from '../scripts/lint.mjs';
const root = new URL('..', import.meta.url).pathname;
const { app } = build(join(root, 'skills/build/examples/minimal'));
const mr = build(join(root, 'skills/build/examples/morning-review'));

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
async function run({ src = app, db = 'ok', can = null, stored = null, docs = [], reduce = true, sound = null } = {}) {
  const els = {}, handlers = {}, writes = [], clip = [], ls = {}, uses = [];
  els.nosave = Object.assign(el(), { hidden: true }); // hidden in the real template
  const document = {
    getElementById: id => (els[id] ||= el()), createElement: () => el(), activeElement: null, title: '',
    addEventListener: (t, fn) => { (handlers[t] ||= []).push(fn); },
  };
  const store = {
    collection: () => ({ onSnapshot: (ok, err) => { setTimeout(() => db === 'listenerError' ? err({ code: 'unavailable' }) : ok({ docs: docs.map(r => ({ id: r.qid, data: () => r })), metadata: { fromCache: false } }), 0); return () => {}; } }),
    doc: path => ({
      set: async r => { if (db === 'refuse') { const e = new Error('no'); e.code = 'invalid_argument'; throw e; } writes.push([path, r]); },
      delete: async () => {},
    }),
  };
  const user = { id: async () => 'u_test', can: async () => can, profiles: async () => ({}) };
  const T = {};
  const ctx = {
    document, window: { scrollTo() {} }, navigator: { clipboard: { writeText: async t => { clip.push(t); } } },
    localStorage: { getItem: k => (k === 'qw-sound-v1' ? sound : stored && /answers/.test(k) ? JSON.stringify(stored) : null), setItem: (k, v) => { ls[k] = v; } }, matchMedia: () => ({ matches: reduce }),
    requestAnimationFrame: f => f(), performance: { now: () => 0 }, setTimeout, clearTimeout, console: { warn() {} },
    claude: { use: async n => (uses.push(n), 0) || n === 'db' ? (db === 'null' ? null : store) : n === 'user' ? user : null },
    __QW_TEST__: T,
  };
  ctx.globalThis = ctx;
  vm.runInNewContext(src, ctx);
  await new Promise(r => setTimeout(r, 20));
  return { els, T: T.api, writes, uses, clip, handlers, document, ls,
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
test('sound: a pop for a card, the fireworks for the last one', async () => {
  const p = await run({ reduce: false });
  await pickFirst(p);
  p.T.go(2); p.T.pick(0, 0); p.T.pick(0, 1);
  assert.deepEqual([...p.T.celebrations], ['card', 'final']);
  assert.deepEqual([...p.T.sounds], ['card', 'final']);
});
test('mute: the button silences the next answers and is remembered in this browser', async () => {
  const p = await run({ reduce: false });
  assert.equal(p.T.muted(), false);
  p.T.toggleSound();
  assert.equal(p.T.muted(), true); assert.equal(p.ls['qw-sound-v1'], 'off'); assert.equal(p.toast(), 'Sound off');
  await pickFirst(p);
  assert.deepEqual([...p.T.celebrations], ['card'], 'still celebrates'); assert.equal(p.T.sounds.length, 0, 'but silently');
  p.T.toggleSound();
  assert.equal(p.ls['qw-sound-v1'], 'on'); assert.deepEqual([...p.T.sounds], ['preview'], 'turning it on plays one pop');
  const again = await run({ reduce: false, sound: 'off' });
  assert.equal(again.T.muted(), true, 'muted on the next visit');
  await pickFirst(again); assert.equal(again.T.sounds.length, 0);
});
test('reduced motion: no fireworks sound, even with sound on', async () => {
  const p = await run({ reduce: true });
  await pickFirst(p);
  assert.deepEqual([...p.T.celebrations], ['card']); assert.equal(p.T.sounds.length, 0);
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

// v0.3.0: sample pages and pre-answered (taken) questions, on the morning-review example
const tick = () => new Promise(r => setTimeout(r, 10));
test('demo page: never touches the db, no banner, answers stay in this browser', async () => {
  const p = await run({ src: mr.app, db: 'null' });
  assert.deepEqual(p.uses, [], 'claude.use is never called');
  assert.equal(p.banner(), false); assert.equal(p.T.broken.size, 0);
  assert.match(p.save(), /Sample page/);
  p.T.go(5); p.T.pick(0, 0); await tick();
  assert.equal(p.banner(), false); assert.equal(p.writes.length, 0);
  assert.equal(JSON.parse(p.ls[Object.keys(p.ls).find(k => /answers/.test(k))])['free-shipping'].optionId, 'before');
});
test('taken question starts answered as an in-memory seed, never written to this browser', async () => {
  const p = await run({ src: mr.app });
  const a = p.T.state().answers['menu-icon'];
  assert.equal(a.seed, true); assert.equal(a.optionId, 'hamburger'); assert.equal(a.at, '');
  assert.equal(p.T.state().answers['free-shipping'], undefined, 'an untaken question starts open');
  p.T.go(5); p.T.pick(0, 0); await tick();
  const saved = JSON.parse(p.ls[Object.keys(p.ls).find(k => /answers/.test(k))]);
  assert.equal(saved['menu-icon'], undefined, 'the seed is filtered out'); assert.ok(saved['free-shipping']);
});
test('taken tag: untouched, changed, then kept; the copy text carries it', async () => {
  const p = await run({ src: mr.app });
  assert.match(p.T.answersText().split('\n')[1], /^1\. .*: .*\(taken by the guide while you were away\)/);
  p.T.go(1); p.T.pick(1, 0); await tick();
  assert.equal(p.T.state().answers['menu-icon'].seed, undefined);
  assert.match(p.T.answersText(), /\(changed from the guide’s pick: [^)]+\)/);
  p.T.pick(0, 0); await tick();
  assert.match(p.T.answersText(), /\(kept the guide’s pick\)/);
  assert.match(p.T.takenHTML({ taken: { optionId: 'a', by: 'the guide' }, options: [{ id: 'a', name: 'A' }] }, { optionId: 'a' }), /Kept/);
});
test('a saved record of a taken question carries taken and no seed', async () => {
  const p = await run({ src: mr.app, db: 'ok' });
  p.T.go(1); p.T.pick(1, 0); await tick();
  assert.equal(p.writes.length, 0, 'demo page: nothing is written');
  const live = await run({ src: mr.app.replace('"demo":', '"x-demo":'), db: 'ok', can: true });
  live.T.go(1); live.T.pick(1, 0); await tick();
  assert.equal(live.writes.length, 1);
  const r = live.writes[0][1];
  assert.equal(r.taken, 'hamburger'); assert.ok(!('seed' in r)); assert.equal(r.optionId, 'tabbar');
});
test('a db record for a taken question replaces the seed', async () => {
  const live = mr.app.replace('"demo":', '"x-demo":');
  const p = await run({ src: live, can: true, docs: [{ qid: 'menu-icon', optionId: 'tabbar', taken: 'hamburger', at: '2026-12-09T08:00:00Z' }] });
  const a = p.T.state().answers['menu-icon'];
  assert.equal(a.optionId, 'tabbar'); assert.ok(!a.seed);
});
