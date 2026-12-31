// The data contract: load page.json + cards/*.json, normalize, and check every rule.
// This file IS the schema (one source of truth); reference/schema.md documents it.
import { readFileSync, readdirSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { PICTURES } from '../page/pictures.mjs';
import { checkTheme } from './themes.mjs';

export const MAX_CARDS = 40;
export const KINDS = ['bars', 'split', 'flow', 'tree', 'beforeAfter', 'steps', 'table', 'image', 'pair', 'stack', 'svg'];
export const TONES = ['yes', 'no', 'discuss', 'neutral'];
const VTONES = ['yes', 'no', 'discuss', 'muted', 'accent', ''];
const PLAN_CODE = /\b(D-?\d{2,4}|Decision\s+\d+|wave\s+[A-Z]\b)/;
const NAMES_A_DAY = /\b(today|tonight|tomorrow|(mon|tues|wednes|thurs|fri|satur|sun)day|next (week|month)|(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d{1,2}|\d{4}-\d{2}-\d{2})\b/i;
const MAX_ENDING_SVG = 20000;
const ID = /^[a-z0-9][a-z0-9_.-]{0,60}$/i;
const LIMITS = { question: 240, recommend: 240, short: 60, name: 70, sub: 200, 'context.what': 240, 'context.source': 240, 'context.status': 240, then: 120, 'ending.starts': 240, 'ending.picture.alt': 160 };
// The one definition of the context fields: lint checks these keys, the page shows these labels (qw.mjs injects them).
export const CONTEXT_LABELS = { what: 'What it is', source: 'Where it came from', status: 'Where it stands' };

export function load(dir) {
  const errors = [];
  const read = f => { try { return JSON.parse(readFileSync(f, 'utf8')); } catch (e) { errors.push(`${f}: ${e.message}`); return null; } };
  const page = read(join(dir, 'page.json'));
  const cdir = join(dir, 'cards');
  const files = existsSync(cdir) ? readdirSync(cdir).filter(f => f.endsWith('.json')).sort() : [];
  if (!files.length) errors.push(`${cdir}: no card files (cards/*.json)`);
  const cards = [];
  for (const f of files) {
    const d = read(join(cdir, f));
    if (d == null) continue;
    const list = Array.isArray(d) ? d : d.cards;
    if (!Array.isArray(list)) { errors.push(`cards/${f}: expected an array of cards or {"cards": [...]}`); continue; }
    list.forEach(c => { if (c && typeof c === 'object') Object.defineProperty(c, '_file', { value: `cards/${f}` }); cards.push(c); });
  }
  return { page, cards, errors };
}

export function check(page, cards) {
  const errors = [], warnings = [];
  const E = (where, msg) => errors.push(`${where}: ${msg}`);
  const W = (where, msg) => warnings.push(`${where}: ${msg}`);
  const str = (v, where, field, req = true) => {
    if (v == null || v === '') { if (req) E(where, `${field} is required`); return false; }
    if (typeof v !== 'string') { E(where, `${field} must be a string`); return false; }
    if (LIMITS[field] && v.length > LIMITS[field]) E(where, `${field} is ${v.length} chars (max ${LIMITS[field]})`);
    if (PLAN_CODE.test(v)) E(where, `${field} contains a plan code ("${v.match(PLAN_CODE)[0]}"); use plain words or a ticket id`);
    return true;
  };
  const url = (u, where, field) => {
    if (typeof u !== 'string' || !/^https:\/\/[^\s"'<>]+$/.test(u)) { E(where, `${field} must be an https URL`); return; }
    const hosts = page && page.allowedHosts;
    if (Array.isArray(hosts) && hosts.length) { const h = new URL(u).host; if (!hosts.some(x => h === x || h.endsWith('.' + x))) E(where, `${field} host ${h} is not in page.allowedHosts`); }
  };

  // page
  if (!page || typeof page !== 'object') { E('page.json', 'missing or not an object'); return { errors, warnings }; }
  if (!/^[a-z0-9][a-z0-9-]{1,40}$/.test(page.slug || '')) E('page.json', 'slug must be lowercase letters, digits and dashes (it keys saved answers)');
  str(page.title, 'page.json', 'title');
  ['eyebrow', 'lead', 'audience', 'heading', 'whyline', 'thanks', 'notePrompt', 'discussWith', 'author'].forEach(f => str(page[f], 'page.json', f, false));
  checkTheme(page.theme, E);
  if (!Array.isArray(page.sections) || !page.sections.length) E('page.json', 'sections must list at least one {id, label}');
  const secIds = new Set((page.sections || []).map(s => s && s.id));
  (page.sections || []).forEach((s, i) => { if (!s || !ID.test(s.id || '') || !s.label) E('page.json', `sections[${i}] needs id and label`); });
  if (page.lastRound) { if (page.lastRound.url) url(page.lastRound.url, 'page.json', 'lastRound.url'); if (page.lastRound.decided != null && !(Number.isInteger(page.lastRound.decided) && page.lastRound.decided >= 0)) E('page.json', 'lastRound.decided must be a whole number'); }
  if (page.lastRound && page.lastRound.picture != null && !Object.hasOwn(PICTURES, page.lastRound.picture)) E('page.json', `lastRound.picture must be one of ${Object.keys(PICTURES).join(', ')}`);
  checkEnding(page, str, E, W);
  (page.stats || []).forEach((s, i) => { if (!s || typeof s.value !== 'number' || !s.what) E('page.json', `stats[${i}] needs a numeric value and what`); });
  if (page.minutesPerCard != null && !(page.minutesPerCard > 0 && page.minutesPerCard <= 10)) E('page.json', 'minutesPerCard must be between 0 and 10');

  // cards
  if (cards.length > MAX_CARDS) E('cards', `${cards.length} cards; one page holds at most ${MAX_CARDS}. Split into rounds (one page per round).`);
  if (!cards.length) E('cards', 'no cards');
  const seen = new Map();
  let noThen = 0;
  const checkQ = (q, where, isPart) => {
    if (!q || typeof q !== 'object') { E(where, 'not an object'); return; }
    if (!ID.test(q.id || '')) E(where, 'id is required (letters, digits, - _ .); it is the saved-answer key, never reuse it for another question');
    else if (seen.has(q.id)) E(where, `duplicate id ${q.id} (also in ${seen.get(q.id)})`); else seen.set(q.id, where);
    if (!isPart) {
      str(q.short, where, 'short');
      if (!secIds.has(q.section)) E(where, `section "${q.section}" is not in page.sections`);
      if (!Array.isArray(q.tickets)) q.tickets = [];
      q.tickets.forEach((t, i) => { if (!t || !t.id) E(where, `tickets[${i}] needs id`); else if (t.url) url(t.url, where, `tickets[${i}].url`); });
      str(q.badge, where, 'badge', false);
      if (q.urgent != null && typeof q.urgent !== 'boolean') E(where, 'urgent must be true or false');
    } else if (q.parts) E(where, 'a part cannot have parts');
    str(q.question, where, 'question');
    str(q.recommend, where, 'recommend');
    for (const f of ['today', 'after']) if (q[f] != null) { if (typeof q[f] === 'string') q[f] = { text: q[f] }; str(q[f].text, where, `${f}.text`); str(q[f].label, where, `${f}.label`, false); }
    if (q.context !== undefined) {
      const keys = q.context && typeof q.context === 'object' && !Array.isArray(q.context) ? Object.keys(q.context) : null;
      if (!keys) E(where, 'context must be an object with what, source and/or status');
      else {
        if (!keys.length) E(where, 'context needs at least one of what, source, status');
        for (const k of keys) {
          if (!Object.hasOwn(CONTEXT_LABELS, k)) E(where, `context.${k} is not a field (use ${Object.keys(CONTEXT_LABELS).join(', ')})`);
          else str(q.context[k], where, `context.${k}`);
        }
      }
    }
    str(q.example, where, 'example', false);
    str(q.notePrompt, where, 'notePrompt', false);
    q.facts = q.facts || [];
    q.facts.forEach((f, i) => { if (!f || !str(f.text, where, `facts[${i}].text`)) return; if (typeof f.verified !== 'boolean') E(where, `facts[${i}].verified must be true or false`); });
    if (q.example && /\$\s?\d|\d{2,}/.test(q.example) && !q.facts.length) E(where, 'example has numbers but no facts[] entry saying where they came from (use verified:false for anything not read from the source)');
    (q.links || []).forEach((l, i) => { if (!l || !l.label) E(where, `links[${i}] needs label`); url(l && l.url, where, `links[${i}].url`); });
    if (!q.visual) { if (!isPart) W(where, 'no visual; every approved card had one'); }
    else checkVisual(q.visual, where, E, url);
    // options
    if (!Array.isArray(q.options) || q.options.length < 2 || q.options.length > 6) { E(where, 'options must have 2 to 6 entries'); return; }
    q.options = q.options.map((o, i) => normalizeOption(o, i, page));
    const ids = new Set();
    q.options.forEach((o, i) => {
      const ow = `${where} options[${i}]`;
      if (!ID.test(o.id || '')) E(ow, 'id is required'); else if (ids.has(o.id)) E(ow, `duplicate option id ${o.id}`); else ids.add(o.id);
      if (!TONES.includes(o.tone)) E(ow, `tone must be one of ${TONES.join(', ')}`);
      str(o.name, ow, 'name'); str(o.sub, ow, 'sub');
      if (!o.then) noThen++;
      if (str(o.then, ow, 'then', false) && /^then\b/i.test(o.then)) E(ow, 'then must not start with "Then"; the page adds it');
      if (o.impact != null) { if (typeof o.impact !== 'string') E(ow, 'impact must be a string'); else { if (/<(?!\/?(b|i|em|strong)>)/i.test(o.impact)) E(ow, 'impact may only use <b> <i> <em> <strong>'); str(o.impact.replace(/<[^>]+>/g, ''), ow, 'impact'); } }
      if (o.picks) {
        const p = o.picks; if (!p.label) E(ow, 'picks.label is required');
        const items = p.groups ? p.groups.flatMap(g => { if (!g.name || !Array.isArray(g.items)) E(ow, 'picks.groups need name and items'); return g.items || []; }) : p.items;
        if (!Array.isArray(items) || !items.length) E(ow, 'picks needs items or groups');
        const vals = (items || []).map(it => typeof it === 'string' ? it : it && it.value);
        if (vals.some(v => !v)) E(ow, 'every pick item needs a value');
        if (new Set(vals).size !== vals.length) E(ow, 'pick values must be unique');
        p.min = p.min == null ? 1 : p.min;
        if (!(Number.isInteger(p.min) && p.min >= 0 && p.min <= vals.length)) E(ow, 'picks.min must be a whole number up to the item count');
      }
    });
    const recs = q.options.filter(o => o.recommended);
    if (recs.length !== 1) E(where, `exactly one option needs recommended:true (found ${recs.length})`);
    else if (!q.options[0].recommended) E(where, 'the recommended option must come first');
    if (q.options.filter(o => o.picks && o.picks.always).length > 1) E(where, 'only one option per question can have always-shown picks');
  };
  cards.forEach((c, i) => {
    const where = `${c && c._file || 'cards'}#${c && c.id || i}`;
    checkQ(c, where, false);
    if (c && c.parts != null) {
      if (!Array.isArray(c.parts) || c.parts.length > 3) E(where, 'parts must be an array of at most 3 extra questions');
      else c.parts.forEach((p, j) => checkQ(p, `${where} parts[${j}]`, true));
    }
  });
  if (noThen) W('cards', `${noThen} option(s) have no then line (what happens now because of that answer)`);
  const urg = cards.filter(c => c && c.urgent).length;
  if (urg && urg === cards.length && cards.length > 1) W('cards', 'every card is urgent; mark only the ones that block something');
  return { errors, warnings };
}

// page.ending: the surprise picture, what starts now, and when the reader hears back. A date needs its source.
function checkEnding(page, str, E, W) {
  const w = 'page.json', ending = page.ending === undefined ? {} : page.ending;
  if (!ending || typeof ending !== 'object' || Array.isArray(ending)) { E(w, 'ending must be an object with picture, starts and/or hearBack'); return; }
  for (const k of Object.keys(ending)) if (!['picture', 'starts', 'hearBack'].includes(k)) E(w, `ending.${k} is not a field (use picture, starts, hearBack)`);
  if (str(ending.starts, w, 'ending.starts', false) && NAMES_A_DAY.test(ending.starts)) W(w, `ending.starts names a day ("${ending.starts.match(NAMES_A_DAY)[0]}"); a promised date belongs in ending.hearBack with its source`);
  if (ending.hearBack !== undefined) {
    const { by, source } = ending.hearBack || {};
    const day = new Date(`${by}T12:00:00Z`);
    if (!/^\d{4}-\d{2}-\d{2}$/.test(by || '') || isNaN(day) || day.toISOString().slice(0, 10) !== by) E(w, 'ending.hearBack.by must be a real date, YYYY-MM-DD; leave hearBack out when no date is known');
    str(typeof source === 'string' ? source.trim() : source, w, 'ending.hearBack.source');
  }
  const picture = ending.picture;
  if (picture === undefined) { W(w, 'no ending.picture; the last screen has no surprise'); return; }
  if (!picture || typeof picture !== 'object') { E(w, 'ending.picture needs svg and alt'); return; }
  str(picture.alt, w, 'ending.picture.alt');
  checkSvg(picture, `${w} ending.picture`, E);
  const plain = s => s.toLowerCase().split(/[^\p{L}\p{N}]+/u).join(' ').trim();
  const words = plain(`${String(picture.svg).replace(/<[^>]*>/g, ' ')} ${picture.alt}`);
  const reader = typeof page.audience === 'string' ? plain(page.audience) : '';
  if (typeof picture.svg === 'string' && picture.svg.length > MAX_ENDING_SVG) E(w, `ending.picture.svg is ${picture.svg.length} chars (max ${MAX_ENDING_SVG})`);
  if (reader && ` ${words} `.includes(` ${reader} `)) E(w, 'ending.picture names the reader; it must say nothing about them');
}

function normalizeOption(o, i, page) {
  if (!o || typeof o !== 'object') return { id: '', tone: '' };
  if (o.tone === 'discuss' && !o.name) {
    const who = page.discussWith ? ` with ${page.discussWith}` : '';
    return Object.assign({ id: o.id || 'discuss', name: 'Let’s discuss', sub: `Park it for a call${who}.`, impact: 'Nothing changes until we talk.', then: 'this one stays open until you have talked it through.' }, o);
  }
  return o;
}

function checkVisual(v, where, E, url) {
  const w = `${where} visual`;
  if (!v || !KINDS.includes(v.kind)) { E(w, `kind must be one of ${KINDS.join(', ')}`); return; }
  const arr = (a, f, min, max) => { if (!Array.isArray(a) || a.length < min || a.length > max) { E(w, `${v.kind}.${f} needs ${min}-${max} entries`); return false; } return true; };
  const tone = (t, f) => { if (t != null && !VTONES.includes(t)) E(w, `${f} tone must be one of ${VTONES.filter(Boolean).join(', ')}`); };
  switch (v.kind) {
    case 'bars': if (arr(v.rows, 'rows', 1, 10)) v.rows.forEach((r, i) => { if (!r || !r.label || typeof r.value !== 'number' || r.value < 0) E(w, `rows[${i}] needs label and a value ≥ 0`); else tone(r.tone, `rows[${i}]`); if (r && r.label && r.label.length > 18) E(w, `rows[${i}].label is ${r.label.length} chars; bars labels fit 18 at phone width (use table for longer)`); }); break;
    case 'split': if (arr(v.parts, 'parts', 2, 6)) v.parts.forEach((p, i) => { if (!p || !p.label || typeof p.value !== 'number') E(w, `parts[${i}] needs label and value`); else tone(p.tone, `parts[${i}]`); }); break;
    case 'flow': if (arr(v.steps, 'steps', 2, 8)) v.steps.forEach((s, i) => { if (!s || !s.label) E(w, `steps[${i}] needs label`); else tone(s.tone, `steps[${i}]`); }); break;
    case 'steps': if (arr(v.items, 'items', 2, 10)) v.items.forEach((s, i) => { if (!s || !s.label) E(w, `items[${i}] needs label`); else tone(s.tone, `items[${i}]`); }); break;
    case 'tree': {
      const node = (n, d) => { if (typeof n === 'string') return; if (!n || (!n.ask && !n.label)) { E(w, 'tree nodes need ask (with branches) or label'); return; }
        if (n.ask) { if (d > 3) E(w, 'tree is deeper than 3'); if (!Array.isArray(n.branches) || n.branches.length < 2 || n.branches.length > 4) E(w, 'each ask needs 2-4 branches'); else n.branches.forEach(b => { if (!b || !b.when) E(w, 'each branch needs when'); else node(b.then, d + 1); }); } else tone(n.tone, 'leaf'); };
      node(v.root, 1); break; }
    case 'beforeAfter': for (const s of ['before', 'after']) { const c = v[s]; if (!c || !c.label || !Array.isArray(c.lines) || !c.lines.length) E(w, `${s} needs label and lines`); } break;
    case 'table': if (arr(v.cols, 'cols', 1, 5) && arr(v.rows, 'rows', 1, 12)) v.rows.forEach((r, i) => { if (!Array.isArray(r) || r.length !== v.cols.length) E(w, `rows[${i}] must have ${v.cols.length} cells`); }); break;
    case 'image': if (!v.alt) E(w, 'image needs alt text'); if (!/^(https:\/\/|data:image\/(png|jpeg|webp|gif);base64,)/.test(v.src || '')) E(w, 'image src must be https or a base64 data:image URI'); else if (v.src.startsWith('https')) url(v.src, w, 'src'); break;
    case 'pair': if (!v.a || !v.b) E(w, 'pair needs a and b'); else { checkVisual(v.a, where, E, url); checkVisual(v.b, where, E, url); } break;
    case 'stack': if (arr(v.items, 'items', 2, 3)) v.items.forEach(x => checkVisual(x, where, E, url)); break;
    case 'svg': checkSvg(v, w, E); break;
  }
}

// Raw SVG escape hatch: allow only drawing elements, no script, no event handlers, no external refs.
const SVG_TAGS = new Set(['svg', 'g', 'path', 'rect', 'circle', 'ellipse', 'line', 'polyline', 'polygon', 'text', 'tspan', 'title', 'desc', 'defs', 'marker', 'lineargradient', 'stop', 'use', 'clippath']);
export function checkSvg(v, w, E) {
  const s = v.svg;
  if (typeof s !== 'string' || !/^\s*<svg[\s>]/.test(s)) { E(w, 'svg must start with <svg'); return; }
  const vb = s.match(/viewBox="\s*[-\d.]+\s+[-\d.]+\s+([\d.]+)\s+([\d.]+)\s*"/);
  if (!vb) E(w, 'svg needs a viewBox'); else if (+vb[1] > 420) E(w, `svg viewBox is ${vb[1]} wide; keep it ≤ 420 so 13px text stays readable on a phone`);
  checkSafe(s, w, E);
  if (/fill="#|stroke="#|fill:\s*#|stroke:\s*#/i.test(s)) E(w, 'svg uses a raw colour; use var(--fg), var(--muted), var(--accent), var(--yes), var(--no), var(--line) or the .ico classes so both themes work');
}

/** A theme's background drawing: page-sized, and coloured only by the theme's own art colours. */
export function checkDrawing(s, w, E) {
  if (typeof s !== 'string' || !/^\s*<svg\s[^>]*viewBox="0 0 1440 900"[^>]*>[\s\S]*<\/svg>\s*$/.test(s)) { E(w, 'svg must be one <svg viewBox="0 0 1440 900" preserveAspectRatio="xMidYMax slice">'); return; }
  if (/<(text|title|desc)[\s>]/i.test(s)) E(w, 'svg holds text; the background must have none');
  if (/<style|\sstyle\s*=/i.test(s)) E(w, 'svg has its own styles; use fill and stroke');
  for (const m of s.matchAll(/(?:fill|stroke|stop-color)\s*=\s*["']([^"']*)["']/g)) if (!/^(none|var\(--(art-\d+|bg)\)|url\(#art-[\w-]+\))$/.test(m[1])) { E(w, `svg uses the colour ${m[1]}; use var(--art-1) and up, or var(--bg)`); break; }
  for (const m of s.matchAll(/\sid\s*=\s*["']([^"']*)["']/g)) if (!m[1].startsWith('art-')) { E(w, `svg id "${m[1]}" must start with art-`); break; }
  checkSafe(s, w, E);
}

function checkSafe(s, w, E) {
  for (const m of s.matchAll(/<\/?\s*([a-zA-Z][\w:-]*)/g)) if (!SVG_TAGS.has(m[1].toLowerCase())) { E(w, `svg uses <${m[1]}>, which is not allowed`); break; }
  if (/\son\w+\s*=/i.test(s)) E(w, 'svg has an event handler attribute');
  if (/(href|src)\s*=\s*"(?!#)/i.test(s)) E(w, 'svg links outside itself (only href="#id" is allowed)');
  if (/javascript:|<!\[CDATA|<!--|url\((?!#)/i.test(s)) E(w, 'svg has script, comments or an external url()');
}
