#!/usr/bin/env node
// fancy-questions CLI. Zero dependencies.
//   qw build <dir> [--out file]   check + produce the page (default <dir>/index.html)
//   qw lint <dir>                 check only
//   qw stats <dir>                card count, minutes, cards without a visual
//   qw ending <dir>              <dir>/ending-preview.html: the last screen's picture and note, for the sender
//   qw new <dir>                  start a data dir from the minimal example
import { readFileSync, readdirSync, writeFileSync, mkdirSync, existsSync, cpSync } from 'node:fs';
import { join, dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { execFileSync } from 'node:child_process';
import { load, check, CONTEXT_LABELS } from './lint.mjs';
import { PICTURES, esc, hearBackText, localDay, senderName, surpriseHTML } from '../page/pictures.mjs';
import { SOUND_SETS } from '../page/sounds.mjs';

export const VERSION = '0.4.0';
const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');

const PICTURE_FILE = 'round-picture.json';

// What a round got: {picture, sounds, slug, audience, at}. Rounds from before the sound sets have no sounds.
function readChoice(dir) {
  try { const r = JSON.parse(readFileSync(join(dir, PICTURE_FILE), 'utf8')); return Object.hasOwn(PICTURES, r.picture) ? r : null; } catch { return null; }
}

// field: 'picture' or 'sounds'. A rebuild keeps its own. A new round takes the one used longest ago in the walkthroughs
// next to it, never the last page's, never this reader's last one, never lastRound.picture, while others are left.
function choose(dir, page, field, all) {
  const own = readChoice(dir), ids = Object.keys(all);
  if (own && own.slug === page.slug && Object.hasOwn(all, own[field])) return own[field];
  const parent = dirname(resolve(dir));
  const earlier = readdirSync(parent, { withFileTypes: true }).filter(e => e.isDirectory()).map(e => readChoice(join(parent, e.name)))
    .filter(Boolean).sort((a, b) => String(b.at).localeCompare(String(a.at)));
  const sameReader = earlier.find(r => page.audience && r.audience === page.audience);
  const banned = [earlier[0]?.[field], sameReader?.[field], page.lastRound?.[field]];
  const lastUse = id => { const i = earlier.findIndex(r => r[field] === id); return i < 0 ? Infinity : i; };
  const start = [...page.slug].reduce((n, c) => n + c.charCodeAt(0), 0), turned = ids.map((_, i) => ids[(i + start) % ids.length]);
  const free = turned.filter(id => !banned.includes(id));
  return (free.length ? free : turned).reduce((best, id) => lastUse(id) > lastUse(best) ? id : best);
}

function soundData(set) {
  const dir = join(ROOT, 'page', 'sounds', set);
  return { set, clips: Object.fromEntries(readdirSync(dir).filter(f => f.endsWith('.mp3')).sort().map(f => [f.slice(0, -4), readFileSync(join(dir, f)).toString('base64')])) };
}

const pageModule = name => readFileSync(join(ROOT, 'page', name), 'utf8').replace(/^export /gm, '');

export function build(dir) {
  const { page, cards, errors: le } = load(dir);
  if (le.length) return { errors: le, warnings: [] };
  const { errors, warnings } = check(page, cards);
  if (errors.length) return { errors, warnings };
  if (page.ending?.hearBack) page.ending.hearBack = { by: page.ending.hearBack.by }; // the source is for the builder, not the reader
  const data = { page, cards, contextLabels: CONTEXT_LABELS, picture: choose(dir, page, 'picture', PICTURES), sounds: soundData(choose(dir, page, 'sounds', SOUND_SETS)) };
  const json = JSON.stringify(data).replace(/</g, '\\u003c').split(String.fromCharCode(0x2028)).join('\\u2028').split(String.fromCharCode(0x2029)).join('\\u2029');
  const app = readFileSync(join(ROOT, 'page', 'app.js'), 'utf8')
    .replace('/*QW_PICTURES*/', () => pageModule('pictures.mjs'))
    .replace('/*QW_SOUNDS*/', () => pageModule('sounds.mjs'))
    .replace('/*QW_DATA*/null', () => json);
  const title = esc(page.title);
  const html = readFileSync(join(ROOT, 'page', 'template.html'), 'utf8').replace('/*QW_TITLE*/', () => title).replace('/*QW_APP*/', () => app);
  return { errors, warnings, html, app, data };
}

function stats(data) {
  const parts = data.cards.reduce((n, c) => n + (c.parts ? c.parts.length : 0), 0);
  const min = Math.max(1, Math.round(data.cards.length * (data.page.minutesPerCard || 0.75)));
  const novis = data.cards.filter(q => !q.visual).map(q => q.id); // a part shares its card's screen
  const kinds = {}; data.cards.flatMap(c => [c, ...(c.parts || []).filter(p => p.visual)]).forEach(q => { const k = q.visual ? q.visual.kind : 'none'; kinds[k] = (kinds[k] || 0) + 1; });
  return `${data.cards.length} cards (+${parts} parts), about ${min} min, ${data.cards.filter(c => c.urgent).length} urgent · visuals ${Object.entries(kinds).map(([k, n]) => k + ' ' + n).join(', ')}${novis.length ? ' · no visual: ' + novis.join(', ') : ''}`;
}

// The surprise in the page's own styles, light and dark side by side.
function endingPreview(data) {
  const { picture, starts = '', hearBack } = data.page.ending || {};
  if (!picture) return null;
  const style = readFileSync(join(ROOT, 'page', 'template.html'), 'utf8').match(/<style>[\s\S]*?<\/style>/)[0];
  const frame = theme => `<iframe title="${theme}" style="border:0;width:min(420px,100%);height:520px" srcdoc="${esc(`<html data-theme="${theme}">${style}<body style="padding:16px">${surpriseHTML(picture)}</body></html>`)}"></iframe>`;
  return `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Ending preview</title><body style="font:16px system-ui;margin:16px"><p>${esc(picture.alt)}</p>${frame('light')}${frame('dark')}<p>${esc(starts)}</p><p>${esc(hearBackText(hearBack?.by, localDay(new Date()), senderName(data.page)))}</p></body>`;
}

function report(r) {
  r.warnings.forEach(w => console.error('warn  ' + w));
  r.errors.forEach((e, i) => console.error(`${String(i + 1).padStart(3)}. ${e}`));
}

function main(argv) {
  const [cmd, dir, ...rest] = argv;
  if (cmd === '--version' || cmd === 'version') { console.log('qw ' + VERSION); return 0; }
  if (!dir || !['build', 'lint', 'stats', 'ending', 'new'].includes(cmd)) { console.error('usage: qw build|lint|stats|ending|new <dir> [--out file]'); return 2; }
  if (cmd === 'new') {
    if (existsSync(join(dir, 'page.json'))) { console.error(`${dir}/page.json already exists`); return 1; }
    mkdirSync(dir, { recursive: true });
    cpSync(join(ROOT, 'skills', 'build', 'examples', 'minimal'), dir, { recursive: true });
    console.log(`started ${dir}: edit page.json and cards/*.json, then qw build ${dir}`); return 0;
  }
  const r = build(dir);
  report(r);
  if (r.errors.length) { console.error(`${r.errors.length} error(s); nothing written`); return 1; }
  if (cmd === 'lint') { console.log(`ok · ${stats(r.data)}`); return 0; }
  if (cmd === 'stats') { console.log(stats(r.data)); return 0; }
  if (cmd === 'ending') {
    const html = endingPreview(r.data);
    if (!html) { console.error('page.json has no ending.picture'); return 1; }
    writeFileSync(join(dir, 'ending-preview.html'), html); console.log(`wrote ${join(dir, 'ending-preview.html')}`); return 0;
  }
  const oi = rest.indexOf('--out'); const out = oi >= 0 ? rest[oi + 1] : join(dir, 'index.html');
  const tmp = join(dir, '.qw-app.check.js');
  writeFileSync(tmp, r.app);
  try { execFileSync(process.execPath, ['--check', tmp], { stdio: 'pipe' }); }
  catch (e) { console.error('page script failed node --check:\n' + String(e.stderr || e.message).split('\n').slice(0, 6).join('\n')); return 1; }
  finally { try { execFileSync('rm', ['-f', tmp]); } catch {} }
  writeFileSync(out, r.html);
  const { slug, audience } = r.data.page, chosen = readChoice(dir), { picture, sounds } = r.data;
  if (!chosen || chosen.slug !== slug || chosen.picture !== picture || chosen.sounds !== sounds.set) writeFileSync(join(dir, PICTURE_FILE), JSON.stringify({ picture, sounds: sounds.set, slug, audience, at: new Date().toISOString() }) + '\n');
  const kb = Math.round(Buffer.byteLength(r.html) / 1024), soundKb = Math.round(JSON.stringify(sounds).length / 1024);
  if (kb - soundKb > 150) console.error(`warn  page is ${kb - soundKb} KB without its sounds; over 150 KB loads slowly on phones (images as data URIs?)`);
  console.log(`built ${out} · ${kb} KB (sounds ${soundKb} KB, set ${sounds.set}) · ${stats(r.data)}`);
  return 0;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) process.exit(main(process.argv.slice(2)));
