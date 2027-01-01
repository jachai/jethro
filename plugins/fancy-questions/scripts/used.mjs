// Which picture, sounds and theme the last pages got, on this computer, so that a new page gets another at random.
import { existsSync, mkdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, join } from 'node:path';

const KEPT = 50;

function recordFile() {
  const claude = process.env.CLAUDE_CONFIG_DIR || join(homedir(), '.claude');
  return join(process.env.CLAUDE_PLUGIN_DATA || join(claude, 'plugins', 'data', 'fancy-questions-jethro'), 'used.json');
}

/* One row per page, the newest last: {slug, audience, picture, sounds, theme: {name, kind, accent}, at}. */
export function readUsed() {
  if (!existsSync(recordFile())) return [];
  let rows;
  try { rows = JSON.parse(readFileSync(recordFile(), 'utf8')); } catch (e) { console.error(`warn  ${recordFile()} is unreadable (${e.message}); starting a new one`); }
  return Array.isArray(rows) ? rows.filter(r => r && typeof r === 'object') : [];
}

/* fresh: a new page. A rebuild only updates its page's row, in its place, so the newest row stays the last new page. */
export function remember(entry, fresh) {
  const rows = readUsed(), at = rows.findLastIndex(r => r.slug === entry.slug), merged = { ...rows[at], ...entry };
  if (!fresh && (at < 0 || JSON.stringify(merged) === JSON.stringify(rows[at]))) return;
  const next = fresh
    ? [...rows.filter(r => r.slug !== entry.slug), { ...entry, at: new Date().toISOString() }].slice(-KEPT)
    : rows.map((r, i) => (i === at ? merged : r));
  const file = recordFile(), draft = `${file}.${process.pid}`;
  mkdirSync(dirname(file), { recursive: true });
  writeFileSync(draft, JSON.stringify(next, null, 1) + '\n');
  renameSync(draft, file);
}

/* One of ids at random, none of banned. banned: the most important first; when it leaves nothing, the last ones go. */
export function pickRandom(ids, banned, random = Math.random) {
  for (let n = banned.length; ; n--) {
    const free = ids.filter(id => !banned.slice(0, n).includes(id));
    if (free.length || n === 0) return free[Math.floor(random() * free.length)];
  }
}
