import { after, test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { mkdtempSync, cpSync, readFileSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { check } from '../scripts/lint.mjs';
const data = mkdtempSync(join(tmpdir(), 'qw-data-')); process.env.CLAUDE_PLUGIN_DATA = data; // never the real record
after(() => rmSync(data, { recursive: true, force: true }));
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
test('a long round and long texts build, with a hint', () => {
  const cs = Array.from({ length: 41 }, (_, i) => Object.assign(card(), { id: 'q' + i })); cs[0].question = 'x'.repeat(410);
  const { errors, warnings } = check(page(), cs); assert.deepEqual(errors, []);
  assert.match(warnings.join('\n'), /41 cards is a long round/); assert.match(warnings.join('\n'), /question is 410 chars/);
});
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
  const c = card(); c.parts = [{ id: 'q-fee-2', question: 'And the second half?', recommend: 'Yes.', options: [{ id: 'y', tone: 'yes', recommended: true, name: 'Yes', sub: 'Do it.', then: 'it is done.' }, { tone: 'discuss' }] }];
  const r = check(page(), [c]); assert.deepEqual(r.errors, []); assert.deepEqual(r.warnings, []);
  const c2 = card(); delete c2.visual; assert.match(check(page(), [c2]).warnings.join('\n'), /no visual/);
  assert.match(readFileSync(join(root, 'page/app.js'), 'utf8'), /\$\{q\.visual\|\|q\.example\|\|facts\.length/);
});
test('the progress bar really hides on the opening screen', () => { assert.match(readFileSync(join(root, 'page/template.html'), 'utf8'), /\.bar\[hidden\]\{display:none\}/); });

test('round picture and sounds: a rebuild keeps them; a new round never repeats the last page or this reader\'s last one', t => {
  const parent = mkdtempSync(join(tmpdir(), 'qw-rounds-')); t.after(() => rmSync(parent, { recursive: true, force: true })); let lastSounds; const used = [], readers = ['Sam', 'Ana', 'Sam', 'Ana', 'Ana', 'Sam', 'Lee', 'Sam'];
  readers.forEach((audience, i) => {
    const d = join(parent, 'round-' + i); cpSync(ex, d, { recursive: true });
    if (i === 4) cpSync(join(parent, 'round-3', 'round-picture.json'), join(d, 'round-picture.json')); // a round started as a copy of the last one
    writeFileSync(join(d, 'page.json'), JSON.stringify({ ...page(), slug: 'round-' + i, audience }));
    const file = join(d, 'round-picture.json'), read = () => JSON.parse(readFileSync(file, 'utf8'));
    assert.equal(qw('build', d).status, 0); const first = read(); qw('build', d); assert.deepEqual(read(), first);
    assert.notEqual(first.picture, used.at(-1)); assert.notEqual(first.sounds, lastSounds); lastSounds = first.sounds; const before = readers.slice(0, i).lastIndexOf(audience); if (before >= 0) assert.notEqual(first.picture, used[before], 'the same reader');
    used.push(first.picture);
  });
});
test('ending lint: a date needs a source, the picture is a safe drawing that does not name the reader', () => {
  const ending = e => { const p = page(); p.ending = { ...p.ending, ...e }; return errs(card(), p); };
  assert.equal(ending({}), '');
  assert.match(ending({ hearBack: { by: '2027-01-05' } }), /hearBack\.source is required/);
  assert.match(ending({ hearBack: { by: '2027-01-05', source: '  ' } }), /hearBack\.source is required/);
  assert.doesNotMatch((() => { const p = page(); p.audience = 'Lin'; return errs(card(), p); })(), /names the reader/, '"blink" is not Lin');
  assert.match(ending({ hearBack: { by: '2027-02-30', source: 'x' } }), /must be a real date/);
  assert.match(ending({ picture: { alt: 'A dog', svg: '<svg viewBox="0 0 10 10"><script/></svg>' } }), /not allowed/);
  assert.match(ending({ picture: { alt: 'Sam as a dog', svg: '<svg viewBox="0 0 10 10"></svg>' } }), /names the reader/);
});
