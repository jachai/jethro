/* What the page and the CLI share: the round pictures, the ending's surprise picture and its hear-back line. `qw build` puts this file inside app.js (without `export`);
   Node imports it to pick a picture and to draw the sender's preview. No DOM in here. */
export function esc(s){ return String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])); }
export const senderName = page => page.author || page.discussWith || 'the person who sent you this page';
export const PICTURES = {
  sky: {name: 'night sky', piece: 'a star'},
  skyline: {name: 'skyline', piece: 'a building'},
  garden: {name: 'garden', piece: 'a flower'},
  sea: {name: 'sea', piece: 'a fish'}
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
  }
};
const pictureGround = {
  sky: '',
  skyline: '<path d="M0 88.5H360" stroke="var(--muted)" stroke-width="2"/>',
  garden: '<path d="M0 88.5H360" stroke="var(--yes)" stroke-width="3"/>',
  sea: '<path d="M0 22q15-9 30 0t30 0t30 0t30 0t30 0t30 0t30 0t30 0t30 0t30 0t30 0t30 0" fill="none" stroke="var(--accent)" stroke-width="2"/>'
};
/* What appears with the last piece, behind the pieces. */
const pictureFinish = {
  sky: '<path d="M338 10a13 13 0 1 0 12 19a11 11 0 0 1-12-19z" fill="var(--pic-star)"/>',
  skyline: '<circle cx="334" cy="17" r="10" fill="var(--discuss)"/>',
  garden: '<path d="M360 0h-22a22 22 0 0 0 22 22zM332 5l-7 2M338 16l-6 5M349 24l-3 6" fill="var(--discuss)" stroke="var(--discuss)" stroke-width="2"/>',
  sea: '<path d="M300 14h40l-7 9h-26z" fill="var(--no)"/><path d="M319 12V0l13 11z" fill="var(--discuss)"/>'
};
/* The round's picture with the first `count` of `total` pieces; `fresh` makes the newest one pop in. */
export function pictureSVG(id, count, total, fresh){
  const step = (PIC_W - 24) / total, size = Math.min(1, step / 36), x = i => 12 + step * (i + 0.5);
  let pieces = '';
  for(let i = 0; i < count; i++) pieces += `<g${fresh && i === count - 1 ? ' class="fresh"' : ''}>${pictureDrawers[id](i, x, size, step)}</g>`;
  const complete = count >= total;
  return `<svg viewBox="0 0 ${PIC_W} ${PIC_H}" role="img" aria-label="This round's picture: a ${PICTURES[id].name}${complete ? ', complete' : ', still growing'}">${pictureGround[id]}${complete ? `<g${fresh ? ' class="fresh"' : ''}>${pictureFinish[id]}</g>` : ''}${pieces}</svg>`;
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
