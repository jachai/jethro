/* What the page and the CLI share: the round pictures, the ending's surprise picture and its hear-back line. `qw build` puts this file inside app.js (without `export`);
   Node imports it to pick a picture and to draw the sender's preview. No DOM in here. */
export function esc(s){ return String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])); }
export const senderName = page => page.author || page.discussWith || 'the person who sent you this page';
export const PICTURES = {
  sky: {name: 'night sky', piece: 'a star'},
  skyline: {name: 'skyline', piece: 'a building'},
  garden: {name: 'garden', piece: 'a flower'},
  sea: {name: 'sea', piece: 'a fish'},
  air: {name: 'balloon sky', piece: 'a balloon'},
  forest: {name: 'forest', piece: 'a tree'}
};
const PIC_W = 360, PIC_H = 96;
const PIC_TONES = ['var(--accent)', 'var(--discuss)', 'var(--yes)', 'var(--no)'];
/* Spreads whole numbers evenly over 0..1, so a piece keeps its place on every redraw. */
const picSpread = (i, seed) => (i * 0.618034 + seed) % 1;
const pictureDrawers = {
  sky(i, x, size){
    const starY = k => 16 + picSpread(k, 0.21) * 60, y = starY(i), r = 3 + 6 * size;
    const line = i ? `<path d="M${x(i - 1).toFixed(1)} ${starY(i - 1).toFixed(1)}L${x(i).toFixed(1)} ${y.toFixed(1)}" stroke="var(--pic-line)" stroke-width="1"/>` : '';
    const point = (dx, dy) => `${(x(i) + dx * r).toFixed(1)} ${(y + dy * r).toFixed(1)}`;
    return `${line}<path d="M${point(0, -1)}L${point(.25, -.25)}L${point(1, 0)}L${point(.25, .25)}L${point(0, 1)}L${point(-.25, .25)}L${point(-1, 0)}L${point(-.25, -.25)}Z" fill="var(--pic-star)"/>`;
  },
  skyline(i, x, size, step){
    const w = Math.min(46, step * 0.86), h = 26 + picSpread(i, 0.45) * 46, left = x(i) - w / 2, top = 88 - h;
    let windows = '';
    for(let y = top + 7; y < 80; y += 11) for(const k of [0.2, 0.6]) windows += `<rect x="${(left + w * k).toFixed(1)}" y="${y.toFixed(1)}" width="${(w * 0.2).toFixed(1)}" height="5" fill="var(--pic-star)"/>`;
    return `<rect x="${left.toFixed(1)}" y="${top.toFixed(1)}" width="${w.toFixed(1)}" height="${h.toFixed(1)}" rx="2" fill="${PIC_TONES[i % 4]}"/>${windows}`;
  },
  garden(i, x, size){
    const top = 26 + picSpread(i, 0.12) * 30, r = 2.5 + 4 * size, cx = x(i);
    const petals = [0, 72, 144, 216, 288].map(a => `<circle cx="${(cx + Math.sin(a * Math.PI / 180) * r).toFixed(1)}" cy="${(top - Math.cos(a * Math.PI / 180) * r).toFixed(1)}" r="${(r * .8).toFixed(1)}" fill="${PIC_TONES[(i * 3 + 1) % 4]}"/>`).join('');
    return `<path d="M${cx.toFixed(1)} 88V${top.toFixed(1)}" stroke="var(--yes)" stroke-width="2"/>${petals}<circle cx="${cx.toFixed(1)}" cy="${top.toFixed(1)}" r="${(r * .6).toFixed(1)}" fill="var(--surface)"/>`;
  },
  sea(i, x, size){
    const y = 38 + picSpread(i, 0.33) * 42, l = 5 + 9 * size, cx = x(i), d = i % 3 === 1 ? -1 : 1;
    return `<path d="M${(cx - d * l * .7).toFixed(1)} ${y.toFixed(1)}l${(-d * l * .8).toFixed(1)} ${(-l * .5).toFixed(1)}v${l.toFixed(1)}z" fill="${PIC_TONES[(i + 1) % 4]}"/><ellipse cx="${cx.toFixed(1)}" cy="${y.toFixed(1)}" rx="${l.toFixed(1)}" ry="${(l * .55).toFixed(1)}" fill="${PIC_TONES[(i + 1) % 4]}"/><circle cx="${(cx + d * l * .5).toFixed(1)}" cy="${(y - l * .12).toFixed(1)}" r="1.4" fill="var(--surface)"/>`;
  },
  air(i, x, size){
    const r = 5 + 7 * size, cx = x(i), y = 18 + picSpread(i, 0.4) * 34, at = (dx, dy) => `${(cx + dx * r).toFixed(1)} ${(y + dy * r).toFixed(1)}`;
    return `<path d="M${at(-.45, .8)}L${at(-.2, 1.5)}M${at(.45, .8)}L${at(.2, 1.5)}" stroke="var(--muted)" stroke-width="1"/><path d="M${at(-1, 0)}A${r} ${r} 0 0 1 ${at(1, 0)}Q${at(.9, .6)} ${at(.4, 1)}H${(cx - .4 * r).toFixed(1)}Q${at(-.9, .6)} ${at(-1, 0)}Z" fill="${PIC_TONES[(i + 3) % 4]}"/><ellipse cx="${cx.toFixed(1)}" cy="${y.toFixed(1)}" rx="${(r * .38).toFixed(1)}" ry="${(r * .98).toFixed(1)}" fill="var(--pic-star)"/><rect x="${(cx - r * .25).toFixed(1)}" y="${(y + r * 1.5).toFixed(1)}" width="${(r * .5).toFixed(1)}" height="${(r * .35).toFixed(1)}" rx="1" fill="var(--muted)"/>`;
  },
  forest(i, x, size){
    const cx = x(i), h = 34 + picSpread(i, 0.2) * 34, w = 6 + 8 * size, top = 88 - h, tier = (y, k, height) => `M${cx.toFixed(1)} ${y.toFixed(1)}l${(w * k).toFixed(1)} ${height.toFixed(1)}h${(-2 * w * k).toFixed(1)}z`;
    return `<path d="M${cx.toFixed(1)} 89v-12" stroke="var(--discuss)" stroke-width="${(1.5 + 2 * size).toFixed(1)}"/><path d="${tier(top, .6, h * .4)}${tier(top + h * .2, .8, h * .4)}${tier(top + h * .42, 1, h * .43)}" fill="${['var(--yes)', 'var(--accent)'][i % 2]}"/>`;
  }
};
/* The ground under the pieces, `w` units wide. --ground is the page's: the band's lower edge has the same colour. */
const picWave = (w, y) => `M-8 ${y}` + 'q15-9 30 0t30 0'.repeat(Math.ceil(w / 60) + 1);
const picLand = (w, rise) => `<path d="M0 88Q${w * .25} ${88 - rise} ${w * .5} 88T${w} 88V97H0Z" fill="var(--ground)"/>`;
const pictureGround = {
  sky: w => picLand(w, 7),
  skyline: w => picLand(w, 0),
  garden: w => picLand(w, 0),
  sea: w => `<path d="${picWave(w, 15)}V97H-8Z" fill="var(--pic-water)"/><path d="${picWave(w, 15)}" fill="none" stroke="var(--accent)" stroke-width="2"/>${picLand(w, 5)}`,
  air: w => picLand(w, 6),
  forest: w => picLand(w, 0)
};
/* What appears with the last piece, behind the pieces, at the right end. */
const pictureFinish = {
  sky: '<path d="M326 10a13 13 0 1 0 12 19a11 11 0 0 1-12-19z" fill="var(--pic-star)"/>',
  skyline: '<circle cx="334" cy="17" r="10" fill="var(--discuss)"/>',
  garden: '<circle cx="332" cy="15" r="11" fill="var(--discuss)"/>',
  sea: '<path d="M300 12h40l-7 8h-26z" fill="var(--no)"/><path d="M319 11V1l12 9z" fill="var(--discuss)"/>',
  air: '<circle cx="332" cy="15" r="11" fill="var(--discuss)"/>',
  forest: '<path d="M296 14q5-7 10 0q5-7 10 0M318 24q5-7 10 0q5-7 10 0" fill="none" stroke="var(--accent)" stroke-width="2"/>'
};
/* The picture with the first `count` of `total` pieces; `fresh` makes the newest one pop in. `w` is the width in units
   (the height is always 96); the pieces stand between x0 and x1. */
export function pictureSVG(id, count, total, fresh, {w = PIC_W, x0 = 12, x1 = w - 12} = {}){
  const step = (x1 - x0) / total, size = Math.min(1.4, step / 36), x = i => x0 + step * (i + 0.5);
  let pieces = '';
  for(let i = 0; i < count; i++) pieces += `<g${fresh && i === count - 1 ? ' class="piece fresh"' : ''}>${pictureDrawers[id](i, x, size, step)}</g>`;
  const complete = count >= total;
  return `<svg viewBox="0 0 ${w.toFixed(1)} ${PIC_H}" role="img" aria-label="The picture: a ${PICTURES[id].name}${complete ? ', complete' : ', still growing'}">${pictureGround[id](w)}${complete ? `<g transform="translate(${(x1 - 348).toFixed(1)} 0)"><g${fresh ? ' class="fresh"' : ''}>${pictureFinish[id]}</g></g>` : ''}${pieces}</svg>`;
}
/* The surprise at the end: the page's own drawing (checked by lint) with its alt text. */
export function surpriseHTML(picture){
  return `<figure class="surprise" role="img" aria-label="${esc(picture.alt)}"><div aria-hidden="true">${picture.svg}</div></figure>`;
}
/* A date only when the page was built with one that has not passed; otherwise no promise of a day. */
export function hearBackText(by, today, author){
  const who=author.charAt(0).toUpperCase()+author.slice(1);
  return by&&by>=today ? `You hear back from ${author} by ${new Date(by+'T12:00:00').toLocaleDateString('en-US',{weekday:'long',month:'long',day:'numeric'})}.` : `${who} will be in touch.`;
}
export const localDay = d => `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
