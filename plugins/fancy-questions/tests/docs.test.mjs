import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { load, check, KINDS } from '../scripts/lint.mjs';
const root = new URL('..', import.meta.url).pathname;
const ex = join(root, 'skills/build/examples/minimal');
const page = JSON.parse(readFileSync(join(ex, 'page.json'), 'utf8'));
const md = readFileSync(join(root, 'skills/build/reference/visuals.md'), 'utf8');
const blocks = [...md.matchAll(/```json\n([\s\S]*?)```/g)].map(m => JSON.parse(m[1]));

test('every visual kind has a documented example', () => {
  assert.deepEqual([...new Set(blocks.map(b => b.kind))].sort(), [...KINDS].filter(k => k !== 'stack').sort());
});
test('every example in visuals.md passes lint', () => {
  blocks.forEach((visual, i) => {
    const c = JSON.parse(readFileSync(join(ex, 'cards/01-money.json'), 'utf8'))[0];
    c.visual = visual; c.id = 'v' + i;
    const r = check(page, [c]);
    assert.deepEqual(r.errors, [], `${visual.kind}: ${r.errors.join('; ')}`);
  });
});
import { build } from '../scripts/qw.mjs';
test('minimal builds clean; synthetic-30, written before 0.4.0, still builds and is only told about the new fields', () => {
  const newFields = [/no ending\.picture/, /option\(s\) have no then line/];
  for (const [d, n, warned] of [['minimal', 2, []], ['synthetic-30', 30, newFields]]) {
    const r = build(join(root, 'skills/build/examples', d));
    assert.deepEqual(r.errors, [], d); assert.equal(r.warnings.length, warned.length, d);
    warned.forEach((w, i) => assert.match(r.warnings[i], w));
    assert.equal(r.data.cards.length, n, d);
    assert.ok(Buffer.byteLength(r.html) - JSON.stringify(r.data.sounds).length < 150 * 1024, d);
  }
});
const skill = n => readFileSync(join(root, 'skills', n, 'SKILL.md'), 'utf8');
test('build skill: pre-share check writes at as_level interact, then deletes', () => {
  const s = skill('build');
  const step = s.slice(s.indexOf('Pre-share check'), s.indexOf('Check before done'));
  assert.match(step, /action:"set"[^\n]*collection:"answers"[^\n]*as_level:"interact"/);
  assert.match(step, /action:"delete"[^\n]*doc_id:"qw-preshare-check"[^\n]*if_version/);
});
test('build skill: share at Contributor, using only the share menu level names', () => {
  const s = skill('build');
  assert.match(s, /\*\*How to share:\*\*.*\*\*Contributor\*\* \(not Viewer or Commenter\)/);
  const named = new Set([...s.matchAll(/\b(Owner|Editor|Contributor|Commenter|Viewer|Member|Collaborator|Participant|Reader|Writer)s?\b/g)].map(m => m[1]));
  assert.deepEqual([...named].filter(n => !['Owner', 'Editor', 'Contributor', 'Commenter', 'Viewer'].includes(n)), []);
});
test('collect skill: zero answers after sharing asks for the Copy all my answers text', () => {
  const s = skill('collect');
  assert.match(s, /\*\*Zero answers:\*\*[\s\S]*hours after sharing[\s\S]*Copy all my answers/);
  assert.match(s, /qw-preshare-check/);
  assert.match(s, /Never write pasted answers into\s+the artifact's db/);
});

test('collect skill: a carried-over card keeps its context and updates its status', () => {
  assert.match(skill('collect'), /carried-over card keeps its `context`[\s\S]*`status` line updated/);
});

test('context field lint: partial objects pass, every bad shape names its error', () => {
  const { page, cards } = load(join(root, 'skills/build/examples/minimal'));
  const errs = ctx => { cards[0].context = ctx; return check(page, cards).errors.join('\n'); };
  assert.equal(errs({ what: 'A fee rule.', source: 'Raised in the Dec call.', status: 'Live today.' }), '');
  assert.equal(errs({ status: 'Only a status.' }), '');
  assert.match(errs({}), /at least one of what, source, status/);
  assert.match(errs({ what: 'x'.repeat(241) }), /context\.what is 241 chars \(max 240\)/);
  assert.match(errs({ what: 'ok', why: 'x' }), /context\.why is not a field/);
  assert.match(errs({ what: 'ok', constructor: 'x' }), /context\.constructor is not a field/);
  assert.match(errs({ what: 'ok', source: null }), /context\.source is required/);
  assert.match(errs({ what: 'ok', source: '' }), /context\.source is required/);
  assert.match(errs({ what: 5 }), /context\.what must be a string/);
  assert.match(errs(null), /context must be an object/);
  assert.match(errs('text'), /context must be an object/);
  delete cards[0].context; cards[1].parts[0].context = { what: 'x'.repeat(241) };
  assert.match(check(page, cards).errors.join('\n'), /parts\[0\]: context\.what is 241/);
});
