#!/usr/bin/env node
// fancy-questions CLI. Zero dependencies.
//   qw build <dir> [--out file]   check + produce the page (default <dir>/index.html)
//   qw lint <dir>                 check only
//   qw stats <dir>                card count, minutes, cards without a visual
//   qw ending <dir>              <dir>/ending-preview.html: the last screen's picture and note, for the sender
//   qw theme <dir> [--new]        chance decides: a ready design goes into page.json, or Claude is told to draw one
//                                 (--new: also for a page that people already have, which otherwise keeps its look)
//   qw new <dir>                  start a data dir from the minimal example
import { readFileSync, readdirSync, writeFileSync, mkdirSync, existsSync, cpSync } from 'node:fs';
import { join, dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { execFileSync } from 'node:child_process';
import { load, check, CONTEXT_LABELS } from './lint.mjs';
import { RECENT, chooseTheme, rollTheme, themeEntry, themeHTML } from './themes.mjs';
import { pickRandom, readUsed, remember } from './used.mjs';
import { PICTURES, esc, hearBackText, localDay, senderName, surpriseHTML } from '../page/pictures.mjs';
import { SOUND_SETS } from '../page/sounds.mjs';

export const VERSION = '0.4.0';
const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');

const PICTURE_FILE = 'round-picture.json';

// What a round got: {picture, sounds, theme, slug, audience, at}. Older rounds have no sounds or no theme.
function readChoice(dir) {
  try { const r = JSON.parse(readFileSync(join(dir, PICTURE_FILE), 'utf8')); return Object.hasOwn(PICTURES, r.picture) ? r : null; } catch { return null; }
}

// field: 'picture' or 'sounds'. A rebuild keeps its own. A new page gets one at random: never the last page's and, while
// others are left, neither this reader's last one nor `avoid`.
function choose(dir, page, field, all, avoid) {
  const own = readChoice(dir), ids = Object.keys(all);
  if (own && own.slug === page.slug && Object.hasOwn(all, own[field])) return own[field];
  const used = readUsed().filter(r => r[field]);
  const sameReader = used.findLast(r => page.audience && r.audience === page.audience);
  return pickRandom(ids, [used.at(-1)?.[field], sameReader?.[field], avoid]);
}

function soundData(set) {
  const dir = join(ROOT, 'page', 'sounds', set);
  return { set, clips: Object.fromEntries(readdirSync(dir).filter(f => f.endsWith('.mp3')).sort().map(f => [f.slice(0, -4), readFileSync(join(dir, f)).toString('base64')])) };
}

// A page source without the one-line "/* … */" comments that start in the first column: they are for us, not for the reader's download.
const pageSource = name => readFileSync(join(ROOT, 'page', name), 'utf8').replace(/^\/\* .*\*\/\n/gm, '');
const pageModule = name => pageSource(name).replace(/^export /gm, '');

// People have this page from before themes, so it keeps its look. Its own row shows that; a page from before
// the rows shows it by its link or its collected answers. Another slug's row means the folder was copied for a new page.
function alreadyOut(dir, slug) {
  const own = readChoice(dir), has = name => existsSync(join(dir, name));
  if (own) return own.slug === slug && own.theme === undefined;
  return has('answers.md') || has('decided.json') || (has('state.md') && readFileSync(join(dir, 'state.md'), 'utf8').includes('claude.ai/'));
}

const recentThemes = slug => readUsed().filter(r => r.slug !== slug && r.theme).slice(-RECENT).map(r => r.theme);

// The folder was copied from another page, theme included: the new page gets its own.
function copiedTheme(dir, page) {
  const own = readChoice(dir);
  return Boolean(page.theme && own?.theme && own.slug !== page.slug && (page.theme.design || page.theme.name) === own.theme.name);
}

// The ready design goes into page.json, so a rebuild looks the same. The rest of the file stays as it was written.
function storeTheme(dir, chosen) {
  const file = join(dir, 'page.json'), text = readFileSync(file, 'utf8'), line = `"theme": ${JSON.stringify(chosen)}`;
  const page = JSON.parse(text);
  writeFileSync(file, page.theme !== undefined ? JSON.stringify({ ...page, theme: chosen }, null, 2) + '\n' : text.replace(/\s*\}\s*$/, `,\n  ${line}\n}\n`));
}

// Before the page is written: chance says who makes its theme.
function rollForPage(dir, again) {
  const { page, errors } = load(dir);
  if (!page) { report({ warnings: [], errors }); return 1; }
  if (page.theme && !copiedTheme(dir, page)) { console.log('this page has its theme already'); return 0; }
  if (!again && alreadyOut(dir, page.slug)) { console.log('people already have this page: it keeps its look. Only if its maker asks for a new one: qw theme <dir> --new'); return 0; }
  const recent = recentThemes(page.slug), { ready, colour } = rollTheme(recent);
  if (ready) { storeTheme(dir, ready.chosen); console.log(`ready design ${ready.theme.name}, main colour ${ready.theme.light.accent}: stored in page.json, nothing to draw`); return 0; }
  console.log(`draw one for this page. Main colour near ${colour}, unless the subject has its own.${recent.length ? ` Stay away from the last pages: ${recent.map(t => `${t.kind} in ${t.accent}`).join(', ')}.` : ''}`);
  return 0;
}

export function build(dir) {
  const { page, cards, errors: le } = load(dir);
  if (le.length) return { errors: le, warnings: [] };
  const { errors, warnings } = check(page, cards);
  if (errors.length) return { errors, warnings };
  if (copiedTheme(dir, page)) delete page.theme;
  const before = readChoice(dir);
  const plain = !page.theme && alreadyOut(dir, page.slug);
  const { theme, chosen, error } = plain ? {} : chooseTheme(page, before?.slug === page.slug ? before.theme : undefined, recentThemes(page.slug));
  if (error) return { errors: [error], warnings };
  delete page.theme; // the drawing goes into the page once, not into its data too
  if (page.ending?.hearBack) page.ending.hearBack = { by: page.ending.hearBack.by }; // the source is for the builder, not the reader
  const data = { page, cards, contextLabels: CONTEXT_LABELS, picture: choose(dir, page, 'picture', PICTURES, page.lastRound?.picture), sounds: soundData(choose(dir, page, 'sounds', SOUND_SETS)) };
  const json = JSON.stringify(data).replace(/</g, '\\u003c').split(String.fromCharCode(0x2028)).join('\\u2028').split(String.fromCharCode(0x2029)).join('\\u2029');
  const app = pageSource('app.js')
    .replace('/*QW_PICTURES*/', () => pageModule('pictures.mjs'))
    .replace('/*QW_SOUNDS*/', () => pageModule('sounds.mjs'))
    .replace('/*QW_DATA*/null', () => json);
  const title = esc(page.title), { css, art } = themeHTML(theme);
  const html = pageSource('template.html').replace('/*QW_TITLE*/', () => title).replace('/*QW_THEME*/', () => css).replace('<!--QW_ART-->\n', () => art).replace('/*QW_APP*/', () => app);
  return { errors, warnings, html, app, data, theme, chosen, extras: JSON.stringify(data.sounds).length + Buffer.byteLength(css + art) };
}

function stats(data) {
  const parts = data.cards.reduce((n, c) => n + (c.parts ? c.parts.length : 0), 0);
  const min = Math.max(1, Math.round(data.cards.length * (data.page.minutesPerCard || 0.75)));
  const novis = data.cards.filter(q => !q.visual).map(q => q.id); // a part shares its card's screen
  const kinds = {}; data.cards.flatMap(c => [c, ...(c.parts || []).filter(p => p.visual)]).forEach(q => { const k = q.visual ? q.visual.kind : 'none'; kinds[k] = (kinds[k] || 0) + 1; });
  return `${data.cards.length} cards (+${parts} parts), about ${min} min, ${data.cards.filter(c => c.urgent).length} urgent · visuals ${Object.entries(kinds).map(([k, n]) => k + ' ' + n).join(', ')}${novis.length ? ' · no visual: ' + novis.join(', ') : ''}`;
}

// The surprise in the page's own styles, light and dark side by side.
function endingPreview(data, theme) {
  const { picture, starts = '', hearBack } = data.page.ending || {};
  if (!picture) return null;
  const style = readFileSync(join(ROOT, 'page', 'template.html'), 'utf8').match(/<style>[\s\S]*?<\/style>/)[0].replace('/*QW_THEME*/', () => themeHTML(theme).css);
  const frame = mode => `<iframe title="${mode}" style="border:0;width:min(420px,100%);height:520px" srcdoc="${esc(`<html data-theme="${mode}">${style}<body style="padding:16px">${surpriseHTML(picture)}</body></html>`)}"></iframe>`;
  return `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Ending preview</title><body style="font:16px system-ui;margin:16px"><p>${esc(picture.alt)}</p>${frame('light')}${frame('dark')}<p>${esc(starts)}</p><p>${esc(hearBackText(hearBack?.by, localDay(new Date()), senderName(data.page)))}</p></body>`;
}

function report(r) {
  r.warnings.forEach(w => console.error('warn  ' + w));
  r.errors.forEach((e, i) => console.error(`${String(i + 1).padStart(3)}. ${e}`));
}

function main(argv) {
  const [cmd, dir, ...rest] = argv;
  if (cmd === '--version' || cmd === 'version') { console.log('qw ' + VERSION); return 0; }
  if (!dir || !['build', 'lint', 'stats', 'ending', 'theme', 'new'].includes(cmd)) { console.error('usage: qw build <dir> [--out file] | qw theme <dir> [--new] | qw lint|stats|ending|new <dir>'); return 2; }
  if (cmd === 'new') {
    if (existsSync(join(dir, 'page.json'))) { console.error(`${dir}/page.json already exists`); return 1; }
    mkdirSync(dir, { recursive: true });
    cpSync(join(ROOT, 'skills', 'build', 'examples', 'minimal'), dir, { recursive: true });
    console.log(`started ${dir}: edit page.json and cards/*.json, then qw build ${dir}`); return 0;
  }
  if (cmd === 'theme') return rollForPage(dir, rest.includes('--new'));
  const r = build(dir);
  report(r);
  if (r.errors.length) { console.error(`${r.errors.length} error(s); nothing written`); return 1; }
  if (cmd === 'lint') { console.log(`ok · ${stats(r.data)}`); return 0; }
  if (cmd === 'stats') { console.log(stats(r.data)); return 0; }
  if (cmd === 'ending') {
    const html = endingPreview(r.data, r.theme);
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
  const { slug, audience } = r.data.page, chosen = readChoice(dir), fresh = chosen?.slug !== slug || Boolean(r.theme && !chosen.theme); // a first theme counts as a new use
  const entry = { slug, audience, picture: r.data.picture, sounds: r.data.sounds.set, theme: r.theme && themeEntry(r.theme) };
  if (fresh || chosen.picture !== entry.picture || chosen.sounds !== entry.sounds || JSON.stringify(chosen.theme) !== JSON.stringify(entry.theme)) writeFileSync(join(dir, PICTURE_FILE), JSON.stringify({ ...entry, at: new Date().toISOString() }) + '\n');
  if (r.chosen) storeTheme(dir, r.chosen);
  try { remember(entry, fresh); } catch (e) { console.error(`warn  could not record this page's picture, sounds and theme (${e.message}); the next page may repeat them`); }
  const kb = Math.round(Buffer.byteLength(r.html) / 1024), soundKb = Math.round(JSON.stringify(r.data.sounds).length / 1024);
  const ownKb = Math.round((Buffer.byteLength(r.html) - r.extras) / 1024); // sounds and theme have their own limits
  if (ownKb > 150) console.error(`warn  page is ${ownKb} KB without its sounds and theme; over 150 KB loads slowly on phones (images as data URIs?)`);
  console.log(`built ${out} · ${kb} KB (sounds ${soundKb} KB, set ${entry.sounds}) · theme ${r.theme?.name || 'none, people already have this page'} · ${stats(r.data)}`);
  return 0;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) process.exit(main(process.argv.slice(2)));
