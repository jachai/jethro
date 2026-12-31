import { after, test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { cpSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { makeTheme } from '../page/themes.mjs';
const root = new URL('..', import.meta.url).pathname;
const home = mkdtempSync(join(tmpdir(), 'qw-themes-')), data = join(home, 'data');
after(() => rmSync(home, { recursive: true, force: true }));

function build(slug, theme, built) {
  const dir = built || mkdtempSync(join(home, 'page-'));
  if (!built) {
    cpSync(join(root, 'skills/build/examples/minimal'), dir, { recursive: true });
    const page = JSON.parse(readFileSync(join(dir, 'page.json'), 'utf8'));
    writeFileSync(join(dir, 'page.json'), JSON.stringify({ ...page, slug, theme }));
  }
  const run = spawnSync(process.execPath, [join(root, 'scripts/qw.mjs'), 'build', dir], { encoding: 'utf8', env: { ...process.env, CLAUDE_PLUGIN_DATA: data } });
  return { ...run, dir, html: run.status === 0 ? readFileSync(join(dir, 'index.html'), 'utf8') : '' };
}
const theme = (dir, ...more) => spawnSync(process.execPath, [join(root, 'scripts/qw.mjs'), 'theme', dir, ...more], { encoding: 'utf8', env: { ...process.env, CLAUDE_PLUGIN_DATA: data } }).stdout;
const drawn = change => ({ ...makeTheme('deep-waves', 991), name: 'my-bay', ...change });

test('a theme with text too faint to read is refused', () => {
  const faint = drawn(); faint.dark.muted = '#4A5A64';
  const run = build('faint', faint);
  assert.equal(run.status, 1);
  assert.match(run.stderr, /dark: muted on surface is [\d.]+ to 1; it needs 4.5/);
});

test('a theme close to a recent one is refused, but its own page may be rebuilt', () => {
  const bay = build('bay', drawn());
  assert.equal(bay.status, 0, bay.stderr);
  assert.equal(build('bay', undefined, bay.dir).status, 0);
  const again = build('other-bay', drawn({ name: 'renamed-bay' }));
  assert.equal(again.status, 1);
  assert.match(again.stderr, /too close to a recent page's "my-bay"/);
});

test('a page without a theme gets a random one unlike the last pages, and keeps it on a rebuild', () => {
  const look = run => run.html.match(/<div class="art"[\s\S]*?<\/div>/)[0];
  const first = build('one'), second = build('two');
  assert.notEqual(look(first), look(second));
  assert.equal(look(build('one', undefined, first.dir)), look(first));
  const file = join(first.dir, 'page.json'), copied = JSON.parse(readFileSync(file, 'utf8'));
  writeFileSync(file, JSON.stringify({ ...copied, slug: 'three' })); // a new round started as a copy of the last one
  assert.match(theme(first.dir), /^(ready design|draw one)/);
  assert.notEqual(look(build('three', undefined, first.dir)), look(first));
});

test('a page people already have keeps its look until its maker asks for a new one', () => {
  const old = mkdtempSync(join(home, 'page-'));
  cpSync(join(root, 'skills/build/examples/minimal'), old, { recursive: true });
  writeFileSync(join(old, 'state.md'), 'https://claude.ai/artifact/abc\n');
  assert.match(theme(old), /keeps its look/);
  for (let i = 0; i < 2; i++) { // the first build writes the page's row, the second reads it
    const run = build('', undefined, old);
    assert.equal(run.status, 0, run.stderr); assert.doesNotMatch(run.html, /class="art"/);
  }
  assert.match(theme(old, '--new'), /^(ready design|draw one)/);
});

test('the background stands still under reduced motion', () => {
  const { html } = build('still');
  assert.match(html, /class="art" aria-hidden="true"/);
  assert.match(html, /prefers-reduced-motion: reduce\)\{\.art \*\{animation:none !important\}\}/);
});
