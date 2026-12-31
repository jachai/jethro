// What the build chose at random for each page (theme, sounds, ...), so that the next page gets something else.
// One row per page slug, oldest first, in the plugin's own data folder: it covers pages in every project.
import { existsSync, mkdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, join } from 'node:path';

const KEPT = 50;

function recordFile() {
  const claude = process.env.CLAUDE_CONFIG_DIR || join(homedir(), '.claude');
  return join(process.env.CLAUDE_PLUGIN_DATA || join(claude, 'plugins', 'data', 'fancy-questions-jethro'), 'choices.json');
}

/** All rows, oldest first: {slug, at, <field>: <what was chosen>}. A damaged file counts as empty, with a warning. */
export function readChoices() {
  if (!existsSync(recordFile())) return [];
  try {
    const rows = JSON.parse(readFileSync(recordFile(), 'utf8'));
    if (Array.isArray(rows)) return rows.filter(r => r && typeof r.slug === 'string');
    throw new Error('not a list');
  } catch (e) { console.error(`warn  ${recordFile()} is unreadable (${e.message}); starting a new record`); return []; }
}

/** What the last `count` other pages got for one field, oldest first. */
export function recentChoices(field, slug, count) {
  return readChoices().filter(r => r.slug !== slug && r[field] !== undefined).slice(-count).map(r => r[field]);
}

/** Adds fields to this page's row. A rebuild with the same choices leaves the row where it is. */
export function rememberChoices(slug, fields) {
  const rows = readChoices(), own = rows.find(r => r.slug === slug), row = { ...own, slug, ...fields };
  if (own && JSON.stringify(row) === JSON.stringify(own)) return;
  const file = recordFile(), draft = `${file}.${process.pid}`;
  try {
    mkdirSync(dirname(file), { recursive: true });
    writeFileSync(draft, JSON.stringify([...rows.filter(r => r !== own), { ...row, at: new Date().toISOString() }].slice(-KEPT), null, 1) + '\n');
    renameSync(draft, file);
  } catch (e) { console.error(`warn  could not record this page's choices (${e.message}); a later page may repeat them`); }
}

/** One item at random among those allowed, or among all when none is. */
export function pickRandom(items, allowed = () => true) {
  const open = items.filter(allowed), from = open.length ? open : items;
  return from[Math.floor(Math.random() * from.length)];
}
