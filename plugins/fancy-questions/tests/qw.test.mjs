import { test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { mkdtempSync, cpSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { check, load } from '../scripts/lint.mjs';
import { build, humanTime } from '../scripts/qw.mjs';
const root = new URL('..', import.meta.url).pathname;
const ex = join(root, 'skills/build/examples/minimal');
const qw = (...a) => spawnSync(process.execPath, [join(root, 'scripts/qw.mjs'), ...a], { encoding: 'utf8' });
const fresh = () => { const d = mkdtempSync(join(tmpdir(), 'qw-')); cpSync(ex, d, { recursive: true }); return d; };
const page = () => JSON.parse(readFileSync(join(ex, 'page.json'), 'utf8'));
const card = () => JSON.parse(readFileSync(join(ex, 'cards/01-money.json'), 'utf8'))[0];
const errs = (c, p = page()) => check(p, [c]).errors.join('\n');

test('minimal example builds and the page script parses', () => {
  const d = fresh(); const r = qw('build', d);
  assert.equal(r.status, 0, r.stderr);
  assert.match(r.stdout, /2 cards \(\+1 parts\)/);
  const html = readFileSync(join(d, 'index.html'), 'utf8');
  assert.match(html, /<title>Example Questions Walkthrough<\/title>/);
  assert.ok(!html.includes('/*QW_'), 'markers replaced');
  const js = html.slice(html.lastIndexOf('<script>') + 8, html.lastIndexOf('</script>'));
  writeFileSync(join(d, 'x.js'), js); execFileSync(process.execPath, ['--check', join(d, 'x.js')]);
});
test('data cannot close the script tag', () => {
  const d = fresh(); const p = page(); p.lead = 'x </script><script>alert(1)</script>'; writeFileSync(join(d, 'page.json'), JSON.stringify(p));
  assert.equal(qw('build', d).status, 0);
  const html = readFileSync(join(d, 'index.html'), 'utf8');
  assert.equal(html.split('</script>').length, 2);
});
test('exactly one recommended option, first', () => {
  const c = card(); c.options[0].recommended = false; assert.match(errs(c), /exactly one option/);
  const c2 = card(); c2.options[0].recommended = false; c2.options[1].recommended = true; assert.match(errs(c2), /must come first/);
});
test('plan codes are rejected, ticket ids allowed', () => {
  const c = card(); c.recommend = 'As in D-584, yes.'; assert.match(errs(c), /plan code/);
  const c2 = card(); c2.recommend = 'Yes, see T-101.'; assert.equal(errs(c2), '');
});
test('numbers in the example need facts', () => { const c = card(); c.facts = []; assert.match(errs(c), /no facts/); });
test('picks min defaults to 1', () => { const c = JSON.parse(readFileSync(join(ex, 'cards/02-ops.json'), 'utf8'))[0]; check(page(), [c]); assert.equal(c.options[1].picks.min, 1); });
test('discuss option is filled in with the owner', () => { const c = card(); check(page(), [c]); assert.equal(c.options[2].sub, 'Park it for a call with Sam.'); });
test('duplicate ids across parts fail', () => { const c = card(); c.parts = [Object.assign(card(), { id: 'q-fee', short: undefined, section: undefined, tickets: undefined })]; delete c.parts[0].parts; assert.match(errs(c), /duplicate id q-fee/); });
test('more than 40 cards is refused', () => { const cs = Array.from({ length: 41 }, (_, i) => Object.assign(card(), { id: 'q' + i })); assert.match(check(page(), cs).errors.join('\n'), /at most 40/); });
test('raw svg is sanitized', () => {
  const v = s => { const c = card(); c.visual = { kind: 'svg', svg: s }; return errs(c); };
  assert.equal(v('<svg viewBox="0 0 380 100"><rect class="g" x="0" y="0" width="10" height="10"/></svg>'), '');
  assert.match(v('<svg viewBox="0 0 800 100"></svg>'), /800 wide/);
  assert.match(v('<svg viewBox="0 0 380 100"><script>x</script></svg>'), /<script>/);
  assert.match(v('<svg viewBox="0 0 380 100" onload="x"></svg>'), /event handler/);
  assert.match(v('<svg viewBox="0 0 380 100"><image href="https://x"/></svg>'), /not allowed|links outside/);
  assert.match(v('<svg viewBox="0 0 380 100"><rect fill="#fff"/></svg>'), /raw colour/);
});
test('impact allows only simple tags', () => { const c = card(); c.options[0].impact = '<a href="x">y</a>'; assert.match(errs(c), /impact may only/); });
test('urls must be https and on allowed hosts', () => {
  const c = card(); c.links = [{ label: 'x', url: 'http://a.com' }]; assert.match(errs(c), /https URL/);
  const p = page(); p.allowedHosts = ['linear.app', 'claude.ai']; const c2 = card(); c2.links = [{ label: 'x', url: 'https://evil.com/a' }]; assert.match(errs(c2, p), /not in page.allowedHosts/);
});
test('lint and stats commands', () => { const d = fresh(); assert.match(qw('lint', d).stdout, /^ok · 2 cards/); assert.match(qw('stats', d).stdout, /1 urgent/); });
test('new refuses to overwrite', () => { const d = fresh(); assert.equal(qw('new', d).status, 1); const d2 = join(mkdtempSync(join(tmpdir(), 'qw-')), 'n'); assert.equal(qw('new', d2).status, 0); assert.equal(qw('build', d2).status, 0); });
test('a part without a visual builds without a warning, and draws no empty figure', () => {
  const c = card(); c.parts = [{ id: 'q-fee-2', question: 'And the second half?', recommend: 'Yes.', options: [{ id: 'y', tone: 'yes', recommended: true, name: 'Yes', sub: 'Do it.' }, { tone: 'discuss' }] }];
  const r = check(page(), [c]); assert.deepEqual(r.errors, []); assert.deepEqual(r.warnings, []);
  const c2 = card(); delete c2.visual; assert.match(check(page(), [c2]).warnings.join('\n'), /no visual/);
  assert.match(readFileSync(join(root, 'page/app.js'), 'utf8'), /\$\{q\.visual\|\|q\.example\|\|facts\.length/);
});
test('the progress bar really hides on the opening screen', () => { assert.match(readFileSync(join(root, 'page/template.html'), 'utf8'), /\.bar\[hidden\]\{display:none\}/); });

// v0.3.0: morning-review example, taken, demo, dates
const mr = join(root, 'skills/build/examples/morning-review');
const mrData = () => { const { page, cards } = load(mr); return { page: structuredClone(page), cards: structuredClone(cards) }; };
const mrErrs = f => { const d = mrData(); f(d); return check(d.page, d.cards).errors.join('\n'); };
const byId = (d, id) => d.cards.find(c => c.id === id);
test('morning-review builds clean and carries the dates in the page', () => {
  const r = build(mr);
  assert.deepEqual(r.errors, []); assert.deepEqual(r.warnings, []);
  const created = mrData().page.dates.created; // the example's own stamp (UTC, so the shown time is the same)
  assert.ok(r.html.includes(`data-created="${created}"`));
  assert.match(r.html, new RegExp(`<p class="page-dates" id="dates"[^>]*>Created ${humanTime(created, 'UTC')} · Last modified`));
});
test('humanTime keeps the wall-clock time as written', () => {
  assert.equal(humanTime('2026-12-08T17:58+02:00', 'IST'), 'Dec 8, 2026, 5:58 PM IST');
  assert.equal(humanTime('2026-12-08T00:05+02:00', 'IST'), 'Dec 8, 2026, 12:05 AM IST');
  assert.equal(humanTime('2026-12-08T12:00+02:00', 'IST'), 'Dec 8, 2026, 12:00 PM IST');
  assert.equal(humanTime('2026-12-08T17:58+02:00'), 'Dec 8, 2026, 5:58 PM UTC+02:00');
  assert.equal(humanTime('2026-12-08T17:58Z'), 'Dec 8, 2026, 5:58 PM UTC');
});
test('taken lint: unknown option, discuss option, picks rules', () => {
  assert.match(mrErrs(d => { byId(d, 'menu-icon').taken.optionId = 'nope'; }), /taken.optionId "nope" is not one of/);
  assert.match(mrErrs(d => { byId(d, 'menu-icon').taken.optionId = 'discuss'; }), /taken cannot be the discuss option/);
  assert.match(mrErrs(d => { byId(d, 'menu-icon').taken.picks = ['a']; }), /that option has no picks/);
  assert.match(mrErrs(d => { byId(d, 'notes-contents').taken.picks = ['facets', 'nonsense']; }), /not in that option's picks/);
  assert.match(mrErrs(d => { const c = byId(d, 'notes-contents'); c.options[0].picks.min = 3; c.taken.picks = ['facets']; }), /needs at least 3/);
  assert.match(mrErrs(d => { byId(d, 'menu-icon').taken.by = 'x'.repeat(41); }), /taken.by/);
  assert.equal(mrErrs(() => {}), '');
});
test('demo and dates lint', () => {
  assert.match(mrErrs(d => { d.page.demo = 5; }), /demo must be/);
  assert.match(mrErrs(d => { d.page.dates.created = '2026-12-09T16:30Z'; }), /created is after/);
  assert.match(mrErrs(d => { d.page.dates.modified = 'yesterday'; }), /dates.modified must be/);
  assert.match(mrErrs(d => { d.page.dates.tz = 'not a zone name'; }), /dates.tz/);
});

test('review fixes: duplicate taken picks and impossible dates fail lint', () => {
  assert.match(mrErrs(d => { byId(d, 'notes-contents').taken.picks = ['facets', 'facets']; }), /taken.picks lists a value twice/);
  for (const bad of ['2026-99-99T99:99+99:99', '2026-02-30T10:00Z', '2026-12-08T24:00Z', '2026-12-08T10:00+15:00'])
    assert.match(mrErrs(d => { d.page.dates = { created: bad, modified: '2026-12-08T10:00Z' }; }), /dates.created must be/, bad);
  assert.equal(mrErrs(d => { d.page.dates = { created: '2026-02-28T23:59-08:00', modified: '2026-12-08T10:00Z' }; }), '');
});
