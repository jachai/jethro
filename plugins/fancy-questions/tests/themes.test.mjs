import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { cpSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { makeTheme } from '../page/themes.mjs';
const root = new URL('..', import.meta.url).pathname;
const data = mkdtempSync(join(tmpdir(), 'qw-data-'));

function build(slug, theme, built) {
  const dir = built || mkdtempSync(join(tmpdir(), 'qw-'));
  if (!built) {
    cpSync(join(root, 'skills/build/examples/minimal'), dir, { recursive: true });
    const page = JSON.parse(readFileSync(join(dir, 'page.json'), 'utf8'));
    writeFileSync(join(dir, 'page.json'), JSON.stringify({ ...page, slug, theme }));
  }
  const run = spawnSync(process.execPath, [join(root, 'scripts/qw.mjs'), 'build', dir], { encoding: 'utf8', env: { ...process.env, CLAUDE_PLUGIN_DATA: data } });
  return { ...run, dir, html: run.status === 0 ? readFileSync(join(dir, 'index.html'), 'utf8') : '' };
}
const drawn = change => ({ ...makeTheme('deep-waves', 990), name: 'my-bay', ...change });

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
});

test('a page people already have keeps its look until its maker asks for a new one', () => {
  const old = mkdtempSync(join(tmpdir(), 'qw-'));
  cpSync(join(root, 'skills/build/examples/minimal'), old, { recursive: true });
  writeFileSync(join(old, 'state.md'), 'https://claude.ai/artifact/abc\n');
  const theme = (...more) => spawnSync(process.execPath, [join(root, 'scripts/qw.mjs'), 'theme', old, ...more], { encoding: 'utf8', env: { ...process.env, CLAUDE_PLUGIN_DATA: data } }).stdout;
  assert.match(theme(), /keeps its look/);
  for (let i = 0; i < 2; i++) assert.doesNotMatch(build('', undefined, old).html, /class="art"/); // the first build writes the page's row, the second reads it
  assert.match(theme('--new'), /^(ready design|draw one)/);
});

test('the background stands still under reduced motion', () => {
  const { html } = build('still');
  assert.match(html, /class="art" aria-hidden="true"/);
  assert.match(html, /prefers-reduced-motion: reduce\)\{\.art \*\{animation:none !important\}\}/);
});
