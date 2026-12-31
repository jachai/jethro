# Changelog

## [0.4.0] - 2026-12-31
- Every page has its own look, picked by chance: `qw theme <dir>` either stores a ready design with random colours and
  shapes in `page.json`, or tells Claude to draw one for the subject. A page without a theme gets a ready design when
  it is built, and keeps it. A page that people already have keeps its look, unless `qw theme <dir> --new` asks. No
  theme has text under 4.5 to 1, and the build keeps away from the last six pages' looks.
- An answer does something: the picked option gets a "Decided" stamp ("To discuss" on a discuss pick), a "Then: …"
  line from the new option field `then` says what happens now, and a receipt grows under the card.
- Each round has a picture (night sky, skyline, garden, sea, balloon sky or forest), and each answer adds a piece. It is
  a wide band on top of the page, with the round's name and the progress; it replaces the old progress bar. The new
  piece flies up from the picked option. While the page is scrolled, a slim strip of it stays on top. From 16
  cards on, each section has its own picture. `qw build` picks it and remembers it in `round-picture.json`: never the last page's.
- The last screen: up to three true and kind facts (faster than the estimate, notes written, answers that differ
  from the recommendation, all in one go), a surprise picture drawn for the page, what starts now, and when the
  reader hears back. New `page.json` field `ending`. Time away from the page is not counted; a slow or partial
  round gets another compliment; a date shows only when it has a source. `qw ending <dir>` previews the picture
  for the sender.
- The page notes, in its own `visits` collection, when each reader first and last opened it and the furthest card
  they reached; a line at the foot of the page says so. Not an answer, and silent for a reader who may not write.
  Collect reports it.
- Sounds are recordings now, in three sets (warm wood, playful toys, soft synth), one per page. Each step of the page
  has its own short sound with several variants, never the same one twice in a row, and they climb a scale as answers
  go on; the last screen plays a few seconds of music. They are inside the page (about 100 KB). All CC0, listed in
  `page/sounds/CREDITS.md`. The firework whistles and bangs are gone.
- `qw build` picks the round's picture, sounds and theme at random. `used.json` in the plugin's data folder remembers the last
  50 pages, so that no page repeats the one before it. A rebuild keeps its picks.
- Fixed: a note typed just before Next (within 0.6 s) was lost, or saved on the next question.
- No limit on the number of cards and no refusal for long texts: hints above 40 cards and above the old lengths.
- Older data still builds; missing `then` lines and `ending.picture` are warnings. Published pages and saved answers
  are not touched.

## [0.3.1] - 2026-12-21
- Collect: a card carried over to the next round keeps its `context` (Background), with its `status` line updated.

## [0.3.0] - 2026-12-20
- New per-card `context` field: a Background block above the question with `what` it is, `source` where it came
  from and `status` where it stands (each ≤ 240 chars, at least one; also allowed on a part). Renders in both
  themes and at phone width. Builds no longer need to patch the built page.

## [0.2.3] - 2026-11-22
- Phone width, summary: the table no longer runs off the screen when cards carry ticket ids. Below 560px a row
  shows the id and the answer on one line with the question under them, and an id breaks only when it is wider
  than its own space.
- Phone width, `table` visual: numbers, dates and short ids stay on one line, and words no longer break in the
  middle. Only a token over 16 characters (a record id, a range) may break, after its own dash or slash first.
  A table too wide for the phone scrolls inside its box.

## [0.2.2] - 2026-11-19
- Moved into the [jethro](https://github.com/jachai/jethro) suite: install with `/plugin marketplace add jachai/jethro`
  and `/plugin install fancy-questions@jethro`. Its own marketplace.json and CI are gone; the suite's CI runs
  `node --test` for it. License is MIT, like the rest of the suite.
- The `ops-11-10` example (a real page) is removed; the build test now covers `minimal` and `synthetic-30`.

## [0.2.1] - 2026-11-16
- Renamed from question-walkthrough to fancy-questions: the repo (github.com/jachai/fancy-questions), the
  marketplace and the plugin. Install with `/plugin marketplace add jachai/fancy-questions` and
  `/plugin install fancy-questions@fancy-questions`; the skills are now `/fancy-questions:build` and
  `/fancy-questions:collect`. The `qw` CLI, the page and its saved data are unchanged.
- Bigger fireworks: a card's burst is about twice as large (70 pieces, faster, ~1.5 s); the last card adds six
  firework shells that rise and burst into rings of sparks over the two-sided confetti (~3.5 s in all).
- Sound, made in the browser (WebAudio, no files): a short pop for each answered card; a pop, then a whistle
  and a bang for each shell, timed to the fireworks, on the last one. It only plays after the reader's own tap.
- A mute button in the top bar (speaker icon); this browser remembers the choice (`qw-sound-v1`). No sound and
  no button under `prefers-reduced-motion` or `#reduce-motion`.
- Banner wording: a refused save (`invalid_argument`) no longer says for certain that the reader can only view
  the page, because the platform uses that code for malformed writes too. If the platform said the reader
  can write, the banner says "the last save was refused". If it said nothing, the banner says the page
  refused the save and that a Viewer or Commenter should ask the author for Contributor. "Only lets you view
  it" now appears only when `can("data.write")` is false.
- Build skill: the publish step points ahead to sharing at Contributor or higher.

## [0.2.0] - 2026-11-15
- More fun to answer. Answering a question pops the check mark and throws a small burst of confetti from the
  option; the last question gets a big two-sided burst (plain canvas, no library, stops itself in ~2 s,
  never blocks a tap).
- Visuals animate as a card opens: bars grow, split bars sweep in, flow / steps / tree items and table rows
  appear one by one, before/after columns slide in from each side, numbers count up (bars, split legends,
  opening stats).
- Cards slide and tilt between questions (the other way going back), options lift on hover (hover devices
  only, so no sticky lift on a phone), the progress bar moves with a small overshoot and bumps on each answer.
- Milestones: a badge at halfway ("3 of 6, halfway there") and at the end ("6 of 6, all done"); the summary
  rows and an all-done check animate in.
- No celebration or milestone for answers restored from this browser or arriving from the store; each
  milestone shows once per visit.
- Everything is off under `prefers-reduced-motion` (the reduce block now also zeroes transition delays) and
  with `#reduce-motion` on the URL (test toggle).
- Fix: the answers summary no longer overflows sideways at 390 px when long option names are answered (the
  answer column wraps).

## [0.1.1] - 2026-11-15
- Page fails loud: when answers cannot reach the author (no db, listener error, store silent 10 s, a refused
  set, or `user.can("data.write") === false`) a red banner names the author and says the answers are NOT
  reaching them; every failed save repeats it. New optional `page.author` (defaults to `discussWith`).
- "Copy all my answers" on every card, the opening (once answered) and the summary: plain text, one line per
  question and part, ready to paste in Slack or email.
- Build skill: pre-share check (one `ArtifactData set` at `as_level: "interact"`, then delete), a share-level
  table (share at Contributor; Viewer, Commenter and outside-org readers cannot save) and a "How to share" line.
- Collect skill: 0 answers some hours after sharing says so and asks for the "Copy all my answers" text; parses
  that text; skips the pre-share check doc.
- Fixes found building the Nov 15 Ops page: a part needs no visual of its own (no warning, no empty figure);
  the progress bar now really hides on the opening screen; no toast before the reader does anything.

## [0.1.0] - 2026-11-10
- Scaffold: plugin manifest, marketplace, `qw` CLI stub, CI.
- Page template (the approved 11-10 page made generic: `page/template.html` + `page/app.js`), visual kinds
  bars, split, flow, tree, beforeAfter, steps, table, image, pair, stack, svg (sanitized).
- `qw build|lint|stats|new` with the data contract in `scripts/lint.mjs`; minimal example; 15 tests.
- Skills `build` and `collect`; `walkthrough-checker` agent (sonnet); reference `schema.md` and
  `visuals.md` (examples linted by the tests).
- Examples `ops-11-10` (golden rebuild of the approved page) and `synthetic-30`.
