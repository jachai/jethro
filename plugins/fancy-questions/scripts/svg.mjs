// What a hand-made drawing may hold. Allow only drawing elements, no script, no event handlers, no external refs.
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
  if (/(href|src)\s*=\s*(?!["']#)/i.test(s)) E(w, 'svg links outside itself (only href="#id" is allowed)');
  if (/javascript:|<!\[CDATA|<!--|url\((?!#)/i.test(s)) E(w, 'svg has script, comments or an external url()');
}
