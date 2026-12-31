/* The page's sounds. Recordings: page/sounds/<set>/<clip>.mp3 (sources and licences in page/sounds/CREDITS.md).
   A set plays its few recorded notes at other pitches, so a page needs about 100 KB for all its sounds and music.
   To drop a set, delete its line in SOUND_SETS; qw build picks one set per page, like the round's picture. */

/* Notes are MIDI numbers (72 = C5). base: where the climb over the answers starts. main, alt, spark: recorded notes
   as [clip, pitch]. low: the lowest note the music may use. music: tunes as [seconds per step, voice, steps], where
   "_" is a rest and "+" joins notes that sound together. */
const WOOD = { name: 'Warm wood', base: 60, taps: ['tap1', 'tap2', 'tap3', 'tap4'], thuds: ['thud1', 'thud2', 'thud3'],
  main: [['m48', 48.02], ['m59', 59.02], ['m65', 65], ['m72', 72.05], ['m79', 78.98], ['m89', 88.98]],
  alt: [['b72', 71.96], ['b77', 77.03], ['b84', 83.99]], spark: [['m79', 78.98], ['m89', 88.98]],
  music: [
    [[0.15, 'main', '67 72 76 79 _ 76 79 _ 81 _ 79 76 77 74 71 74 72+64 _ 79 _ 72+76+84'], [0.15, 'main', '48 _ _ _ 55 _ _ _ 53 _ _ _ 55 _ _ _ 48 _ 55 _ 48']],
    [[0.17, 'main', '76 _ 76 77 79 _ 72 _ 81 _ 81 83 84 _ 79 _ 76+84'], [0.17, 'main', '48 _ 55 _ 52 _ 55 _ 53 _ 57 _ 55 _ 55 _ 48+60']],
  ] };
const TOYS = { name: 'Playful toys', base: 67, taps: ['tap1', 'tap2', 'tap3', 'tap4'], thuds: ['thud1', 'thud2', 'thud3'],
  main: [['k65', 65.4], ['k73', 73.1], ['k75', 75.13]], alt: [['x72', 72.12], ['x79', 79.14], ['x84', 84.15], ['x91', 91.16]],
  spark: [['g84', 84.12], ['g91', 91.12]],
  music: [
    [[0.16, 'alt', '72 76 79 _ 84 _ 79 79 81 _ 79 _ _ _ 83 _ 72+76+84'], [0.16, 'main', '60 _ 67 _ 64 _ 67 _ 65 _ 67 _ _ _ 67 _ 60'], [0.16, 'spark', '_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ 88 91 96']],
    [[0.14, 'alt', '72 76 79 84 83 79 76 79 81 77 74 77 79 _ 71 _ 72 76 79 84 88'], [0.14, 'main', '60 _ 67 _ 64 _ 67 _ 65 _ 69 _ 67 _ 67 _ 60 _ 67 _ 60+72']],
  ] };
const SYNTH = { name: 'Soft synth', base: 60, taps: ['tap1', 'tap2', 'tap3', 'tap4'], thuds: ['thud1', 'thud2', 'thud3'],
  main: [['f48', 47.99], ['f60', 59.99], ['f68', 67.99], ['f76', 75.99]], alt: [['h72', 72.01], ['h80', 80.03], ['h88', 88.04]],
  spark: [['h80', 80.03], ['h88', 88.04]],
  music: [
    [[0.18, 'main', '48+64 67 71 76 79 _ 57+60 64 69 72 76 _ 53+57 60 64 67 72 _ 48+64+67+72+76'], [0.18, 'alt', '_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ 79 84']],
    [[0.19, 'main', '72 79 76 84 _ 83 79 _ 77 81 84 _ 79 83 86 _ 60+76+79+84'], [0.19, 'main', '48 _ _ _ 52 _ _ _ 53 _ _ _ 55 _ _ _ 48']],
  ] };
export const SOUND_SETS = {
  wood: WOOD,
  toys: TOYS,
  synth: SYNTH,
};

const SCALE = [0, 2, 4, 7, 9]; // five notes that sound well in any order
const CLIMB = 5; // scale steps from the first answer to the last
/* Hits: [seconds, voice, step above the round's own note (or clip number), volume]. */
const run = (n, gap, voice, vol, from = 0) => Array.from({ length: n }, (_, i) => [i * gap, voice, from + i, vol]);
const late = (hits, by) => hits.map(([t, ...rest]) => [t + by, ...rest]);
/* An event's max is its length in seconds. bend moves its taps up or down. fixed: starts at the round's lowest note. */
const EVENTS = {
  pick: { max: 0.4, any: [[0], [0, 2], [1], [2, 1]].map(s => [[0, 'tap', 0, 0.5], ...s.map((d, i) => [i * 0.07, 'main', d, 0.4])]) },
  tick: { max: 0.32, bend: 1.15, any: [2, 3, 4, 1].map(d => [[0, 'tap', 0, 0.55], [0.02, 'alt', d, 0.22]]) },
  untick: { max: 0.32, bend: 0.8, any: [0, 1, -1, -2].map(d => [[0, 'tap', 0, 0.5], [0.02, 'alt', d, 0.16]]) },
  next: { max: 0.4, any: [[0, 1], [0, 2], [1, 2], [1, 3]].map(s => s.map((d, i) => [i * 0.07, 'main', d, 0.28])) },
  back: { max: 0.4, any: [[1, 0], [2, 0], [2, 1], [3, 1]].map(s => s.map((d, i) => [i * 0.07, 'main', d, 0.28])) },
  decided: { max: 0.6, any: [[0, 2, 4], [0, 1, 2], [2, 0, 3], [0, 3, 2], [1, 2, 4]].map(s => [[0, 'tap', 0, 0.4], [0.08, 'thud', 0, 0.6], ...s.map((d, i) => [0.15 + i * 0.08, i < 2 ? 'main' : 'alt', d, 0.45])]) },
  piece: { max: 0.45, any: [[0, 2], [1, 3], [0, 3], [2, 4]].map(([a, b]) => [[0, 'tap', 0, 0.35], [0.04, 'main', a, 0.4], [0.11, 'alt', b, 0.35]]) },
  note: { max: 0.35, any: [[2], [3], [1, 2], [3, 2]].map(s => [[0, 'tap', 0, 0.3], ...s.map((d, i) => [0.03 + i * 0.06, 'alt', d, 0.2])]) },
  half: { max: 1.3, fixed: true, any: [run(5, 0.09, 'main', 0.42), [[0, 'main', 0, 0.42], [0.09, 'main', 2, 0.42], [0.18, 'main', 1, 0.42], [0.27, 'main', 3, 0.42], [0.36, 'main', 5, 0.42]]]
    .map(r => [[0, 'thud', 0, 0.55], ...late(r, 0.1), [0.6, 'alt', 5, 0.38], [0.6, 'main', 2, 0.38]]) },
  last: { max: 1, fixed: true, any: [[4, 5], [3, 5]].map(([a, b]) => [[0, 'thud', 0, 0.45], [0.14, 'thud', 0, 0.55], [0.3, 'main', a, 0.4], [0.44, 'main', b, 0.42], [0.44, 'alt', b, 0.25]]) },
  final: { max: 1.4, fixed: true, any: [run(8, 0.06, 'main', 0.42), run(6, 0.08, 'main', 0.42, 0)].map(r => [[0, 'tap', 0, 0.4], [0.08, 'thud', 0, 0.6], ...late(r, 0.16), [0.7, 'main', 5, 0.42], [0.7, 'alt', 7, 0.38]]) },
  reveal: { max: 0.8, fixed: true, any: [[5, 6, 7, 8, 9], [5, 7, 6, 8, 10], [6, 5, 7, 9, 8]].map(s => s.map((d, i) => [i * 0.06, 'spark', d, 0.22])) },
  compliment: { max: 0.9, fixed: true, any: [[7, 5, 8], [5, 7, 7], [6, 7, 5]].map(s => s.map((d, i) => [i * 0.13, 'alt', d, 0.3])) },
  music: { max: 6 },
};
export const SOUND_EVENTS = Object.keys(EVENTS);

function midiAt(base, step) { const n = SCALE.length, o = Math.floor(step / n); return base + 12 * o + SCALE[step - o * n]; }
function noteHit(set, voice, midi) {
  const [clip, root] = set[voice].reduce((best, x) => (Math.abs(x[1] - midi) < Math.abs(best[1] - midi) ? x : best));
  return { clip, rate: 2 ** ((midi - root) / 12) };
}
/* A number below n, never the one this key got last time. */
function another(n, key, last, random) {
  let i = Math.floor(random() * n);
  if (n > 1 && i === last[key]) i = (i + 1 + Math.floor(random() * (n - 1))) % n;
  last[key] = i; return i;
}
/* Pure but for `last`, the caller's memory of earlier picks. progress: the share of the round that is answered
   (0 to 1); the small sounds climb the scale with it. Gives the hits of one event: {clip, at, rate, gain} and its end. */
export function soundPlan(setId, event, progress, last, random = Math.random) {
  const set = SOUND_SETS[setId], ev = EVENTS[event], step = ev.fixed ? 0 : Math.round(Math.min(1, Math.max(0, progress)) * CLIMB);
  const about = (x, share) => x * (1 + (random() * 2 - 1) * share), hits = [];
  if (event === 'music') {
    for (const [beat, voice, steps] of set.music[another(set.music.length, event, last, random)]) steps.split(' ').forEach((s, i) => {
      if (s !== '_') s.split('+').forEach(m => hits.push({ ...noteHit(set, voice, +m), at: i * beat, gain: about(+m < 60 ? 0.42 : 0.34, 0.08) }));
    });
  } else for (const [at, voice, n, vol] of ev.any[another(ev.any.length, event, last, random)]) {
    const clips = set[voice + 's'];
    hits.push(clips ? { clip: clips[another(clips.length, voice, last, random)], rate: about(ev.bend || 1, 0.05), at, gain: about(vol, 0.12) }
      : { ...noteHit(set, voice, midiAt(set.base + (voice === 'main' ? 0 : 12), step + n)), at, gain: about(vol, 0.12) });
  }
  return { hits, end: Math.min(ev.max, Math.max(...hits.map(h => h.at)) + 1.4) };
}

/* Plays events one at a time: a new one fades the one before it. sounds: {set, clips: {name: base64 mp3}}. */
export function soundPlayer(sounds) {
  const last = {}; let context = null, buffers = null, ready = null, playing = null, asked = 0;
  const Live = globalThis.AudioContext || globalThis.webkitAudioContext, Offline = globalThis.OfflineAudioContext || globalThis.webkitOfflineAudioContext;
  function load() { // decoding needs no tap and makes no sound
    if (ready || !Live || !Offline) return ready;
    const decoder = new Offline(1, 1, 44100);
    const one = async ([name, b64]) => [name, await decoder.decodeAudioData(Uint8Array.from(atob(b64), c => c.charCodeAt(0)).buffer)];
    const leadIn = b => { const d = b.getChannelData(0), i = d.findIndex(x => Math.abs(x) > 0.01); return Math.max(0, i) / b.sampleRate; }; // mp3 decoders add up to 30 ms of silence
    ready = Promise.all(Object.entries(sounds.clips).map(one)).then(all => { buffers = Object.fromEntries(all.map(([name, b]) => [name, { b, lead: leadIn(b) }])); }).catch(e => console.warn('sound', e));
    return ready;
  }
  function stop(fade = 0.04) { // also drops a sound that still waits for its recordings
    asked++; if (!playing) return; const { out, nodes } = playing, t = context.currentTime; playing = null;
    out.gain.cancelScheduledValues(t); out.gain.setTargetAtTime(0, t, fade / 3); nodes.forEach(n => { try { n.stop(t + fade * 2); } catch { /* it has ended */ } });
  }
  /* events: names, played one after another. Call it from the reader's own tap. */
  function play(events, progress = 0) {
    if (!Live) return; stop();
    if (!context) context = new Live();
    if (context.state === 'suspended') context.resume();
    if (!buffers) { const mine = asked, at = Date.now(); load()?.then(() => { if (buffers && mine === asked && Date.now() - at < 500) play(events, progress); }); return; }
    const out = context.createGain(), nodes = []; out.connect(context.destination);
    let t = context.currentTime + 0.01;
    for (const event of events) {
      const { hits, end } = soundPlan(sounds.set, event, progress, last), box = context.createGain(); box.connect(out);
      box.gain.setValueAtTime(1, t + end * 0.6); box.gain.linearRampToValueAtTime(0, t + end);
      for (const h of hits) {
        const src = context.createBufferSource(), g = context.createGain(); const { b, lead } = buffers[h.clip]; src.buffer = b; src.playbackRate.value = h.rate; g.gain.value = h.gain;
        src.connect(g); g.connect(box); src.start(t + h.at, lead); src.stop(t + end); nodes.push(src);
      }
      t += end;
    }
    playing = { out, nodes };
  }
  return { load, play, stop };
}
