// A page's theme: its colours, its background drawing, the readability check and the choice of one unlike the last pages'.
import { DESIGNS, makeTheme } from '../page/themes.mjs';
import { pickRandom } from './used.mjs';
import { checkDrawing } from './svg.mjs';

export const ART_KINDS = ['hills', 'waves', 'shapes', 'lines', 'rays', 'dots', 'tiles', 'leaves', 'sky', 'grid', 'pattern', 'papercut', 'scene'];
const MAX_THEME = 40000;
const MAX_ART = 12;
export const RECENT = 6;
const HEX = /^#[0-9a-f]{6}$/i;
const REQUIRED = ['bg', 'surface', 'surface2', 'fg', 'muted', 'line', 'accent', 'accentInk', 'accentSoft'];
// The answer colours: a theme may set its own; these are the template's.
const ANSWERS = {
  light: { yes: '#17714A', yesSoft: '#E3F4EB', no: '#A53D34', noSoft: '#F8E6E3', discuss: '#8C5A0F', discussSoft: '#FBEFDA' },
  dark: { yes: '#4CC38A', yesSoft: '#163227', no: '#E27F74', noSoft: '#3A2220', discuss: '#E2A94E', discussSoft: '#3A2D16' },
};
// Every text or control colour and the surfaces it is drawn on, or the other way round. Nothing is drawn straight on the background design.
const PAIRS = [
  ['fg', ['surface', 'surface2', 'accentSoft', 'yesSoft', 'noSoft', 'discussSoft']],
  ['muted', ['surface', 'surface2', 'accentSoft', 'yesSoft', 'noSoft', 'discussSoft']],
  ['accent', ['surface', 'surface2', 'accentSoft']],
  ['yes', ['surface', 'yesSoft', 'accentSoft']], ['no', ['surface', 'surface2', 'noSoft']], ['discuss', ['surface', 'surface2', 'discussSoft']],
  ['accentInk', ['accent']],
  ['fg', ['water']], ['nightInk', ['night']], // the words on the band on top
];
// The band's own grounds, mixed the way page/template.html mixes them (--pic-water, --night, --night-ink).
const bandColours = c => ({ water: mix(c.accent, c.accentSoft, .14), night: mix(c.accent, '#0F1830', .24), nightInk: '#F3F6FF' });

const channels = hex => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));

const mix = (a, b, share) => { const other = channels(b); return '#' + channels(a).map((v, i) => Math.round(v * share + other[i] * (1 - share)).toString(16).padStart(2, '0')).join(''); };

function luminance(hex) {
  const [r, g, b] = channels(hex).map(v => v / 255).map(v => v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4);
  return .2126 * r + .7152 * g + .0722 * b;
}
export function contrast(a, b) {
  const [high, low] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (high + .05) / (low + .05);
}

function hue(hex) {
  const [r, g, b] = channels(hex), max = Math.max(r, g, b), spread = max - Math.min(r, g, b);
  if (spread < 20) return null; // a grey
  const sixth = max === r ? (g - b) / spread : max === g ? 2 + (b - r) / spread : 4 + (r - g) / spread;
  return (sixth * 60 + 360) % 360;
}
function hueDistance(a, b) {
  const [x, y] = [hue(a), hue(b)];
  if (x === null || y === null) return x === y ? 0 : 180;
  return Math.min(Math.abs(x - y), 360 - Math.abs(x - y));
}

const MAX_SEED = 2147483646;
const isReady = theme => Object.hasOwn(theme, 'design');

export function checkTheme(theme, E) {
  const w = 'page.json theme';
  if (theme === undefined) return;
  if (!theme || typeof theme !== 'object') { E(w, 'must be a drawn theme {name, kind, light, dark, svg}; leave it out for a ready design'); return; }
  if (isReady(theme)) {
    if (!Object.hasOwn(DESIGNS, theme.design) || !Number.isInteger(theme.seed) || theme.seed < 1 || theme.seed > MAX_SEED) E(w, 'is not a design and seed the build wrote; remove it and the build picks another');
    return;
  }
  if (!/^[a-z0-9][a-z0-9-]{1,40}$/.test(theme.name || '')) E(w, 'name must be lowercase letters, digits and dashes');
  else if (Object.hasOwn(DESIGNS, theme.name)) E(w, `name "${theme.name}" belongs to a ready design; give yours its own name`);
  if (!ART_KINDS.includes(theme.kind)) E(w, `kind must be one of ${ART_KINDS.join(', ')}`);
  checkDrawing(theme.svg, w, E);
  if (Buffer.byteLength(JSON.stringify(theme)) > MAX_THEME) E(w, `is over ${MAX_THEME / 1000} KB; simplify the drawing`);
  checkColours(theme, w, E);
}

function checkColours(theme, w, E) {
  const used = Math.max(0, ...[...String(theme.svg).matchAll(/var\(--art-(\d+)\)/g)].map(m => +m[1]));
  for (const mode of ['light', 'dark']) {
    const given = theme[mode];
    if (!given || typeof given !== 'object') { E(w, `${mode} colours are missing`); continue; }
    const colours = { ...ANSWERS[mode], ...given };
    const bad = [...REQUIRED, ...Object.keys(ANSWERS[mode])].filter(k => !HEX.test(colours[k] || ''));
    const known = [...REQUIRED, ...Object.keys(ANSWERS[mode]), 'art'], unknown = Object.keys(given).filter(k => !known.includes(k));
    if (unknown.length) E(w, `${mode} has unknown colours: ${unknown.join(', ')}`);
    if (!Array.isArray(given.art) || given.art.length > MAX_ART || given.art.some(c => !HEX.test(c))) E(w, `${mode}.art must be a list of at most ${MAX_ART} #rrggbb colours`);
    else if (used > given.art.length) E(w, `the drawing uses --art-${used} but ${mode}.art has ${given.art.length} colours`);
    if (bad.length) { E(w, `${mode} needs #rrggbb colours for ${bad.join(', ')}`); continue; }
    Object.assign(colours, bandColours(colours));
    for (const [ink, grounds] of PAIRS) for (const ground of grounds) {
      const ratio = contrast(colours[ink], colours[ground]);
      if (ratio < 4.5) E(w, `${mode}: ${ink} on ${ground} is ${ratio.toFixed(2)} to 1; it needs 4.5`);
    }
  }
}

// The recent theme this one is too close to, or undefined. The last page also bans its main colour on its own.
function tooClose(entry, recent) {
  return recent.find((r, i) => {
    const distance = hueDistance(entry.accent, r.accent);
    return r.name === entry.name || (r.kind === entry.kind && distance < 40) || (i === recent.length - 1 && distance < 25);
  });
}

/** What the record keeps of a theme. */
export const themeEntry = theme => ({ name: theme.name, kind: theme.kind, accent: theme.light.accent });

// Ready designs at random until one is readable and unlike the recent pages; when none is, the last readable one.
function randomTheme(recent) {
  let readable;
  for (let i = 0; i < 300; i++) {
    const chosen = { design: pickRandom(Object.keys(DESIGNS), []), seed: 1 + Math.floor(Math.random() * MAX_SEED) };
    const theme = makeTheme(chosen.design, chosen.seed), errors = [];
    checkColours(theme, 'theme', (_, message) => errors.push(message));
    if (errors.length) continue;
    readable = { theme, chosen };
    if (!tooClose(themeEntry(theme), recent)) break;
  }
  return readable;
}

/** The page's theme. `kept`: this page was built with it before. `recent`: the last pages' entries, oldest first.
 *  {theme, chosen}: `chosen` is a new pick the build must store in page.json. {error}: a drawn theme that is too close. */
export function chooseTheme(page, kept, recent) {
  if (!page.theme) return randomTheme(recent);
  const ready = isReady(page.theme), theme = ready ? makeTheme(page.theme.design, page.theme.seed) : page.theme;
  const entry = themeEntry(theme), close = JSON.stringify(kept) === JSON.stringify(entry) ? undefined : tooClose(entry, recent);
  if (!close) return { theme };
  if (ready) return randomTheme(recent); // page.json was copied from another page
  return { error: `page.json theme: "${theme.name}" (${theme.kind}, ${theme.light.accent}) is too close to a recent page's "${close.name}" (${close.kind}, ${close.accent}); change the main colour or the kind of design` };
}

/** Whether Claude draws the next theme or the build takes a ready design: chance decides, nobody is asked. */
export function rollTheme(recent) {
  if (Math.random() < .5) return { ready: randomTheme(recent) };
  return { colour: randomTheme(recent).theme.light.accent };
}

// Everything readable sits on a surface; the design shows around it. On a phone, room above and under the card shows it.
const LAYOUT = `
.art{position:fixed;inset:0;z-index:-1;overflow:hidden;pointer-events:none}
.art svg{display:block;width:100%;height:100%}
main{margin-top:14px}
.shell{padding-bottom:clamp(90px,20vh,190px)}
.picturebox,.visitline,.page-dates{background:var(--surface);border-radius:14px}
.picturebox{padding:10px;box-shadow:var(--shadow)}
:root{--pic-line:color-mix(in srgb,var(--accent) 40%,#8C9BBD)}
.visitline{width:fit-content;padding:4px 12px}
.page-dates{width:fit-content;max-width:calc(100% - 32px);margin:8px auto!important;padding:4px 12px!important}
.toast{color:var(--surface)}
.prio,.hl li .ok,.cards7 li.done .n{color:var(--surface)}
.opt .mark circle{stroke:var(--muted)}
.urow input.sw{background:var(--muted)}
.art .drift{animation:art-drift 38s ease-in-out infinite alternate}
.art .back{animation-direction:alternate-reverse}
.art .glow{animation:art-glow 9s ease-in-out infinite alternate}
@keyframes art-drift{from{transform:translateX(-24px)}to{transform:translateX(24px)}}
@keyframes art-glow{from{opacity:.82}to{opacity:1}}
@media (prefers-reduced-motion: reduce){.art *{animation:none !important}}
:root[data-motion="reduce"] .art *{animation:none !important}
`;

function variables(mode, colours) {
  const c = { ...ANSWERS[mode], ...colours };
  const names = { bg: 'bg', surface: 'surface', 'surface-2': 'surface2', fg: 'fg', muted: 'muted', line: 'line', accent: 'accent', 'accent-ink': 'accentInk', 'accent-soft': 'accentSoft',
    yes: 'yes', 'yes-soft': 'yesSoft', no: 'no', 'no-soft': 'noSoft', discuss: 'discuss', 'discuss-soft': 'discussSoft', p1: 'no', p2: 'accent', p3: 'muted' };
  return [...Object.entries(names).map(([css, key]) => `--${css}:${c[key]}`), ...c.art.map((colour, i) => `--art-${i + 1}:${colour}`)].join(';');
}
/** {css, art}: what the build puts into the page. Without a theme the page keeps the template's own look. */
export function themeHTML(theme) {
  if (!theme) return { css: '', art: '' };
  const light = variables('light', theme.light), dark = variables('dark', theme.dark);
  return {
    css: `:root{${light}}\n@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){${dark}}}\n:root[data-theme="dark"]{${dark}}${LAYOUT}`,
    art: `<div class="art" aria-hidden="true">${theme.svg}</div>\n`,
  };
}
