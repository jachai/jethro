// Which picture, sounds and look the last pages got, on this computer, so that a new page gets another at random.
import { existsSync, mkdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, join } from 'node:path';

const KEPT = 50;

function recordFile() {
  const claude = process.env.CLAUDE_CONFIG_DIR || join(homedir(), '.claude');
  return join(process.env.CLAUDE_PLUGIN_DATA || join(claude, 'plugins', 'data', 'fancy-questions-jethro'), 'used.json');
}

/* One row per page, the newest last: {slug, audience, picture, sounds, at}. */
export function readUsed() {
  if (!existsSync(recordFile())) return [];
  let rows;
  try { rows = JSON.parse(readFileSync(recordFile(), 'utf8')); } catch (e) { console.error(`warn  ${recordFile()} is unreadable (${e.message}); starting a new one`); }
  return Array.isArray(rows) ? rows.filter(r => r && typeof r === 'object') : [];
}

/* fresh: a new page. A rebuild merges into its page's row, and writes nothing when nothing changed. */
export function remember(entry, fresh) {
  const rows = readUsed(), old = fresh ? undefined : rows.findLast(r => r.slug === entry.slug);
  const row = { ...old, ...entry };
  if (old && JSON.stringify(row) === JSON.stringify(old)) return;
  const next = [...rows.filter(r => r.slug !== entry.slug), { ...row, at: new Date().toISOString() }].slice(-KEPT);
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
