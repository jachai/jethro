// The plugin's own background designs, all drawn for it (no third-party art). Each one gets its colours and shapes from
// a random seed, so the same design never looks the same twice; the same seed always gives the same theme.
const W = 1440, H = 900;
const n = v => +v.toFixed(1);
const art = i => `var(--art-${i})`;
const range = (count, f) => Array.from({ length: count }, (_, i) => f(i)).join('');
function seeded(seed) { return () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; }; }

// A smooth ridge across the page, closed at the bottom.
function ridge(y, height, phase, step = 120) {
  const at = x => y + Math.sin(x / 190 + phase) * height + Math.sin(x / 83 + phase * 2.3) * height * .35;
  let d = `M-60 ${n(at(-60))}`;
  for (let x = -60; x < W + 60; x += step) d += `Q${x + step / 4} ${n(at(x + step / 4))} ${x + step / 2} ${n((at(x + step / 4) + at(x + step * .75)) / 2)}T${x + step} ${n(at(x + step))}`;
  return `${d}V${H + 60}H-60Z`;
}

function hills(r) {
  const tree = (x, y, s) => `<path d="M${x} ${n(y - 58 * s)}l${n(17 * s)} ${n(46 * s)}h${n(-34 * s)}z" fill="${art(5)}"/><path d="M${x} ${n(y - 14 * s)}v${n(16 * s)}" stroke="${art(5)}" stroke-width="${n(4 * s)}"/>`;
  return (`<circle cx="${n(1120 + r() * 220)}" cy="${n(130 + r() * 160)}" r="${n(60 + r() * 60)}" fill="${art(1)}"/>
<g class="drift" fill="${art(2)}"><path d="M90 210h190a34 34 0 0 0-30-52 56 56 0 0 0-104-14 40 40 0 0 0-56 66z"/><path d="M620 120h150a27 27 0 0 0-24-41 44 44 0 0 0-82-11 32 32 0 0 0-44 52z"/></g>
<path d="${ridge(470, 30 + r() * 40, r() * 6)}" fill="${art(2)}"/><path d="${ridge(590, 25 + r() * 30, r() * 6)}" fill="${art(3)}"/><path d="${ridge(705, 26, r() * 6)}" fill="${art(4)}"/>
${range(12, i => tree(n((i < 6 ? 40 : 1130) + (i % 6) * 48 + r() * 24), n(712 + r() * 20), .8 + r() * .8))}${tree(n(520 + r() * 400), 724, .9)}
<path d="${ridge(815, 18, r() * 6)}" fill="${art(5)}"/>`);
}

function waves(r) {
  const height = 26 + r() * 34, x = n(200 + r() * 1040), y = n(110 + r() * 120);
  const band = (top, colour, i) => {
    let d = `M-160 ${top}`;
    for (let at = -160; at < W + 160; at += 160) d += `q40 ${n(-height)} 80 0t80 0`;
    return `<g class="${i % 2 ? 'drift' : 'drift back'}"><path d="${d}V${H + 40}H-160Z" fill="${art(colour)}"/><path d="${d}" fill="none" stroke="${art(5)}" stroke-width="3"/></g>`;
  };
  return (`<g fill="none" stroke="${art(1)}" stroke-width="22">${range(5, i => `<circle cx="${x}" cy="${y}" r="${40 + i * 48}"/>`)}</g>` +
    [[380, 1], [500, 2], [620, 3], [740, 4], [840, 3]].map(([top, c], i) => band(n(top + r() * 40), c, i)).join(''));
}

function terrazzo(r) {
  const scale = 24 + r() * 26;
  const chips = range(120, i => {
    const x = (i % 12) * 124 + r() * 80, y = Math.floor(i / 12) * 92 + r() * 60, size = 14 + r() * scale, corners = 4 + Math.floor(r() * 3), turn = r() * 6;
    const points = Array.from({ length: corners }, (_, k) => { const a = turn + k * 2 * Math.PI / corners, l = size * (.6 + r() * .5); return `${n(x + Math.cos(a) * l)} ${n(y + Math.sin(a) * l)}`; });
    return `<path d="M${points.join('L')}Z" fill="${art(1 + Math.floor(r() * 5))}"/>`;
  });
  return (chips);
}

function contours(r) {
  const ring = (cx, cy, radius, seed) => {
    const points = Array.from({ length: 14 }, (_, k) => { const a = k * Math.PI / 7, l = radius * (1 + .16 * Math.sin(a * 2 + seed) + .1 * Math.sin(a * 3 + seed * 2)); return [cx + Math.cos(a) * l * 1.25, cy + Math.sin(a) * l]; });
    const middle = (a, b) => `${n((a[0] + b[0]) / 2)} ${n((a[1] + b[1]) / 2)}`;
    return `M${middle(points[13], points[0])}` + points.map((p, k) => `Q${n(p[0])} ${n(p[1])} ${middle(p, points[(k + 1) % 14])}`).join('') + 'Z';
  };
  const peak = (cx, cy, count, seed) => `<path d="${ring(cx, cy, count * 38, seed)}" fill="${art(1)}"/><path d="${ring(cx, cy, count * 20, seed)}" fill="${art(2)}"/><g fill="none" stroke="${art(3)}">${range(count, i => `<path d="${ring(cx, cy, 24 + i * 36, seed + i * .07)}" stroke-width="${i % 4 ? 1.8 : 4}"/>`)}</g>`;
  return (`${peak(n(60 + r() * 220), n(180 + r() * 220), 11, r() * 6)}${peak(n(1180 + r() * 220), n(560 + r() * 200), 12, r() * 6)}${peak(n(560 + r() * 300), 850, 5, r() * 6)}
<path d="M-20 ${n(700 + r() * 150)}C210 700 260 560 420 540S700 90 880 60S1200 210 1460 ${n(60 + r() * 120)}" fill="none" stroke="${art(4)}" stroke-width="6" stroke-dasharray="4 18" stroke-linecap="round"/>
<path d="M1168 160l26 26m0-26l-26 26" stroke="${art(4)}" stroke-width="9" stroke-linecap="round"/>`);
}

function rays(r) {
  const x = n(200 + r() * 1040), beams = 9 + Math.floor(r() * 9), size = .7 + r() * .6;
  const beam = i => { const a = Math.PI + i * Math.PI / beams, b = a + Math.PI / beams / 2; return `<path d="M${x} 900L${n(x + Math.cos(a) * 1700)} ${n(900 + Math.sin(a) * 1700)}L${n(x + Math.cos(b) * 1700)} ${n(900 + Math.sin(b) * 1700)}Z"/>`; };
  return (`<g fill="${art(1)}">${range(beams, beam)}</g><g class="glow"><circle cx="${x}" cy="900" r="${n(420 * size)}" fill="${art(2)}"/><circle cx="${x}" cy="900" r="${n(300 * size)}" fill="${art(3)}"/><circle cx="${x}" cy="900" r="${n(180 * size)}" fill="${art(4)}"/></g>`);
}

function dots(r) {
  const slope = r() * 1.2 - .6, middle = 560 + r() * 320;
  const dot = (c, k) => {
    const x = c * 60 + (k % 2) * 30, y = k * 60;
    const size = 3 + 21 * Math.min(1, Math.pow(Math.abs(x - middle + (y - 450) * slope) / 720, 1.4));
    return `<circle cx="${x}" cy="${y}" r="${n(size)}"/>`;
  };
  const grid = range(25, c => range(16, k => dot(c, k)));
  return `<g fill="${art(2)}">${grid}</g><g class="drift"><circle cx="${n(60 + r() * 160)}" cy="${n(180 + r() * 600)}" r="${n(120 + r() * 100)}" fill="${art(3)}"/><circle cx="${n(1230 + r() * 160)}" cy="${n(120 + r() * 640)}" r="${n(90 + r() * 90)}" fill="${art(4)}"/></g>`;
}

function tiles(r) {
  const s = 120;
  return (range(96, i => {
    const x = (i % 12) * s, y = Math.floor(i / 12) * s - 60, a = 1 + Math.floor(r() * 5), b = 1 + (a + Math.floor(r() * 4)) % 5, shape = Math.floor(r() * 5);
    const front = [`<path d="M${x} ${y}h${s}a${s} ${s} 0 0 1-${s} ${s}z" fill="${art(b)}"/>`, `<path d="M${x + s} ${y + s}h-${s}a${s} ${s} 0 0 1 ${s}-${s}z" fill="${art(b)}"/>`, `<circle cx="${x + 60}" cy="${y + 60}" r="38" fill="${art(b)}"/>`, `<path d="M${x} ${y + s}L${x + s} ${y}V${y + s}Z" fill="${art(b)}"/>`, `<path d="M${x} ${y}a60 60 0 0 0 ${s} 0zM${x} ${y + 60}a60 60 0 0 0 ${s} 0z" fill="${art(b)}"/>`][shape];
    return `<path d="M${x} ${y}h${s}v${s}h-${s}z" fill="${art(a)}"/>${front}`;
  }));
}

function leaves(r) {
  const wide = n(44 + r() * 40), lean = r() * 24 - 12;
  const leaf = (x, y, turn, size, colour) => `<g transform="translate(${x} ${y}) rotate(${turn}) scale(${size})"><path d="M0 0C-${wide} -60 -${wide} -170 0 -240C${wide} -170 ${wide} -60 0 0Z" fill="${art(colour)}"/><path d="M0 20V-205M0 -50l-26 -30M0 -50l26 -30M0 -100l-26 -30M0 -100l26 -30M0 -148l-24 -26M0 -148l24 -26" fill="none" stroke="${art(5)}" stroke-width="3.5" stroke-linecap="round"/></g>`;
  const spray = (x, y, turn, size) => [-62, -31, 0, 31, 62].map(t => leaf(x, y, n(turn + t + lean), n(size * (.85 + r() * .3)), 1 + Math.floor(r() * 4))).join('');
  return (`${spray(-10, 910, 32, 1.75)}${spray(1450, 910, -32, 1.75)}${spray(1450, -20, 218, 1.3)}${spray(-10, -20, 142, 1.3)}${spray(720, 960, 0, .95)}`);
}

function night(r) {
  const moon = Math.round(150 + r() * 180), chart = [1010, 1130, 1240, 1350].map(x => [n(x + r() * 60), n(80 + r() * 170)]);
  const stars = range(110, () => `<circle cx="${n(r() * W)}" cy="${n(r() * 620)}" r="${n(1.2 + r() * 2.6)}"/>`);
  return (`<g fill="${art(5)}">${stars}</g><g class="glow"><circle cx="${moon}" cy="190" r="124" fill="${art(1)}"/><circle cx="${moon}" cy="190" r="92" fill="${art(4)}"/></g><circle cx="${moon + 43}" cy="166" r="80" fill="${art(1)}"/>
<path d="M${chart.map(p => p.join(' ')).join('L')}" fill="none" stroke="${art(5)}" stroke-width="2"/><g fill="${art(4)}">${chart.map(([x, y]) => `<path d="M${x} ${y - 14}l4 10 10 4-10 4-4 10-4-10-10-4 10-4z"/>`).join('')}</g>
<path d="${ridge(640, 30 + r() * 40, r() * 6)}" fill="${art(1)}"/><path d="${ridge(735, 34, r() * 6)}" fill="${art(2)}"/><path d="${ridge(825, 20, r() * 6)}" fill="${art(3)}"/>`);
}

function cubes(r) {
  const a = 66, h = 38, cube = (x, y) => `<path d="M${x} ${y}l${a} ${h}-${a} ${h}-${a}-${h}z" fill="${art(1)}"/><path d="M${x - a} ${y + h}l${a} ${h}v${2 * h}l-${a}-${h}z" fill="${art(2)}"/><path d="M${x + a} ${y + h}l-${a} ${h}v${2 * h}l${a}-${h}z" fill="${art(3)}"/>`;
  return (range(9, row => range(12, c => {
    const x = c * 2 * a + (row % 2) * a, y = row * 3 * h - 60, fromMiddle = Math.abs(x - 720) / 720;
    return r() < .25 + fromMiddle * .75 || row > 6 ? cube(x, y) : '';
  })) + `<g class="drift">${[[n(60 + r() * 200), n(100 + r() * 300)], [n(1180 + r() * 200), n(400 + r() * 300)]].map(([x, y]) => `<path d="M${x} ${y}l33 19-33 19-33-19z" fill="${art(4)}"/>`).join('')}</g>`);
}

// `art`: the drawing's colours as [hue 0-2, saturation, lightness in light, lightness in dark].
export const DESIGNS = {
  'paper-hills': { kind: 'hills', draw: hills, art: [[1, 85, 70, 48], [0, 35, 83, 16], [0, 35, 70, 22], [0, 34, 54, 29], [0, 36, 36, 7]] },
  'deep-waves': { kind: 'waves', draw: waves, art: [[1, 55, 86, 17], [0, 55, 76, 23], [0, 50, 59, 31], [0, 58, 42, 38], [0, 60, 97, 50]] },
  'terrazzo': { kind: 'shapes', draw: terrazzo, art: [[0, 72, 64, 45], [1, 75, 78, 34], [2, 38, 32, 37], [1, 72, 58, 45], [2, 28, 66, 38]] },
  'contour-map': { kind: 'lines', draw: contours, art: [[0, 58, 85, 12], [0, 55, 77, 16], [0, 45, 52, 37], [1, 68, 48, 60]] },
  'big-sun': { kind: 'rays', draw: rays, art: [[0, 95, 85, 13], [0, 95, 75, 22], [1, 95, 68, 32], [1, 88, 57, 44]] },
  'halftone': { kind: 'dots', draw: dots, art: [[0, 70, 88, 16], [0, 65, 77, 35], [1, 88, 65, 42], [2, 45, 56, 32]] },
  'studio-tiles': { kind: 'tiles', draw: tiles, art: [[0, 55, 91, 22], [0, 62, 73, 44], [0, 52, 47, 30], [1, 85, 62, 42], [2, 45, 92, 14]] },
  'big-leaves': { kind: 'leaves', draw: leaves, art: [[0, 48, 53, 27], [1, 45, 42, 24], [0, 50, 66, 34], [2, 38, 37, 24], [0, 55, 93, 8]] },
  'star-night': { kind: 'sky', draw: night, art: [[0, 52, 84, 17], [0, 45, 71, 25], [0, 38, 54, 31], [1, 88, 71, 68], [0, 38, 64, 75]] },
  'stacked-cubes': { kind: 'pattern', draw: cubes, art: [[0, 42, 83, 24], [0, 38, 62, 16], [0, 42, 42, 12], [1, 95, 70, 48]] },
};

function hex(hue, saturation, lightness) {
  const s = saturation / 100, l = lightness / 100, reach = s * Math.min(l, 1 - l);
  return '#' + [0, 8, 4].map(k => { const at = (k + hue / 30) % 12; return Math.round(255 * (l - reach * Math.max(-1, Math.min(at - 3, 9 - at, 1)))).toString(16).padStart(2, '0'); }).join('').toUpperCase();
}

/** The whole theme for a design and a seed (a whole number from 1). */
export function makeTheme(name, seed) {
  const { kind, draw, art: colours } = DESIGNS[name], r = seeded(seed);
  r(); // the first number of near seeds is nearly the same
  const main = Math.floor(r() * 360), [second, third] = [[30, 330], [180, 30], [150, 210], [120, 240], [60, 180]][Math.floor(r() * 5)];
  const hues = [main, (main + second) % 360, (main + third) % 360], c = (s, l) => hex(main, s, l);
  const drawn = side => colours.map(([hue, s, ...l]) => hex(hues[hue], side ? s * .7 : s, l[side]));
  // Yellow and green are bright at a lightness where blue is dark: they go further down in light, less far up in dark.
  const bright = main > 24 && main < 200;
  const body = draw(r), flipped = r() < .5;
  return {
    name, kind,
    light: { bg: c(55, 93), surface: c(60, 99), surface2: c(45, 96), fg: c(35, 13), muted: c(18, 34), line: c(35, 86), accent: c(72, bright ? 24 : 37), accentInk: '#FFFFFF', accentSoft: c(70, 92), art: drawn(0) },
    dark: { bg: c(45, 7), surface: c(36, 11), surface2: c(30, 15), fg: c(40, 93), muted: c(22, 73), line: c(28, 29), accent: c(75, bright ? 62 : 77), accentInk: c(45, 7), accentSoft: c(48, 20), art: drawn(1) },
    svg: `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMax slice">${flipped ? `<g transform="translate(${W} 0) scale(-1 1)">${body}</g>` : body}</svg>`,
  };
}
