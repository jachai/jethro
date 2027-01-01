# Data contract

`scripts/lint.mjs` is the contract; this page documents it. `qw build` fails with a numbered list when a rule
breaks. A data dir holds `page.json` and `cards/*.json` (each file an array of cards, or `{"cards": [...]}`),
merged in file-name order.

## page.json

| field | | what |
|---|---|---|
| `slug` | required | `a-z 0-9 -`, 2-41 chars. Keys the reader's saved answers (`qw-<slug>-answers-v1`). New slug per round. |
| `title` | required | Page and tab title. |
| `sections` | required | `[{id, label}]`, at least one. Cards point at them with `section`. Chips appear when there are 2+. |
| `audience` | | First name of the reader; the opening says "Sam, 6 questions. About 5 minutes." |
| `eyebrow` | | Small line above the heading (defaults to the title). |
| `heading` | | Replaces the computed opening heading. Usually leave it out. |
| `lead` | | One or two sentences under the heading. |
| `whyline`, `thanks`, `notePrompt` | | Override the default help line, the all-done line, and the note placeholder. |
| `discussWith` | | Name used by the standard discuss option: "Park it for a call with Sam." |
| `author` | | Who the answers go to (a first name). The page names them when saving fails: "Your answers are NOT reaching Sam". Defaults to `discussWith`. |
| `lastRound` | | `{url, label, decided, decidedLabel}`: link to the last page and a "5 built · 6 for you" legend. `decided` is a whole number. `picture` (`sky`, `skyline`, `garden`, `sea`, `air`, `forest`): the last page's round picture, so this one gets another; only needed when that page's data dir is not next to this one. |
| `stats` | | `[{value, what, how}]`: counters on the opening screen (`value` is a number). |
| `theme` | | The page's colours and background: one you drew (see "Theme"), or `{design, seed}`, a ready design the build stored. Left out: the build picks one at random and stores it here, except for a page that people already have, which keeps its look. |
| `ending` | warned | `{picture: {svg, alt}, starts, hearBack: {by, source}}`, the last screen. `picture` (warned when missing): a drawing under the rules of the `svg` visual, ≤ 20,000 chars, `alt` ≤ 160; it may not name the audience. `starts` ≤ 240 chars; naming a day there is a warning. `hearBack.by` is `YYYY-MM-DD` and needs a `source`, which stays out of the page; without `hearBack`, or once the day has passed, the page says the author will be in touch. |
| `minutesPerCard` | | Default 0.75; 0-10. Drives "About N minutes". |
| `allowedHosts` | | If set, every URL on the page must be on one of these hosts (or a subdomain). |

## Theme

```
{"name": "bay-weekend", "kind": "scene",
 "light": {"bg": "#FFE3D3", "surface": "#FFFDFB", "surface2": "#FFF1E9", "fg": "#3A1A22", "muted": "#7C5058", "line": "#F3D5CA",
           "accent": "#B8264F", "accentInk": "#FFFFFF", "accentSoft": "#FFE0E4", "art": ["#FFC48A", "#4DB6B5"]},
 "dark":  {"bg": "#2A1326", "surface": "#361B30", "surface2": "#45263D", "fg": "#FBE8EE", "muted": "#D3A9B8", "line": "#5F3A53",
           "accent": "#FF93AC", "accentInk": "#2A1326", "accentSoft": "#5A2140", "art": ["#8A3F4E", "#1D5563"]},
 "svg": "<svg viewBox=\"0 0 1440 900\" preserveAspectRatio=\"xMidYMax slice\"><g class=\"glow\"><circle cx=\"1130\" cy=\"330\" r=\"118\" fill=\"var(--art-1)\"/></g><path d=\"M0 468H1440V900H0z\" fill=\"var(--art-2)\"/></svg>"}
```

- `kind`: `hills`, `waves`, `shapes`, `lines`, `rays`, `dots`, `tiles`, `leaves`, `sky`, `grid`, `pattern`, `papercut` or `scene`.
- `bg` is behind the drawing; `surface` is the card, `surface2` the panels on it. Optional in both modes, with good
  defaults: `yes`, `yesSoft`, `no`, `noSoft`, `discuss`, `discussSoft`.
- Every text, button, stamp and tick box colour must reach 4.5 to 1 on each surface it is used on; the build names the
  pair that fails.
- The drawing uses only `var(--art-1)` and up (the `art` list) and `var(--bg)`. Allowed tags are those of the `svg`
  visual, without text; ids start with `art-`. The whole theme stays under 40 KB; aim for under 10.
- `{"design": "terrazzo", "seed": 1779403456}` is written by the build, never by hand.

## Card

| field | | rule |
|---|---|---|
| `id` | required | `[a-z0-9][a-z0-9_.-]{0,60}`, unique across all cards AND parts. It is the db doc id: never reuse an id for a different question. |
| `section` | required | One of `page.sections[].id`. |
| `short` | required | ≤ 60 chars; the list entry and summary row. |
| `question` | required | ≤ 240 chars, the reader's words. |
| `recommend` | required | ≤ 240 chars; shown as "We recommend: …". |
| `context` | | Background shown above the question: `{what, source, status}`, each a string ≤ 240 chars, at least one. `what` = what it is, `source` = where it came from, `status` = where it stands now (live, built, waiting). Each field you give must have a non-empty string value; plain words, no plan codes. Numbers come from `facts.md` like any other text. Also allowed on a part. |
| `today`, `after` | | `{label?, text}` or a plain string. Labels default to "Today" / "After". |
| `example` | | Worked example. If it has `$` + digit or any 2+ digit number, `facts` must not be empty. |
| `facts` | | `[{text, verified: true\|false}]`. Unverified ones render as an amber "not checked" line. |
| `links` | | `[{label, url}]`, https only. |
| `tickets` | | `[{id, url?}]`. Ticket ids are allowed in text; plan codes are not. |
| `badge` | | Short label ("Needed before Friday") on the card and in the list. |
| `urgent` | | `true` for cards that block work. With > 8 cards the opening offers "Urgent first (n)". Not every card. |
| `visual` | warned | One visual (see visuals.md). A card with no visual builds with a warning. |
| `options` | required | 2-6 options (aim for 2-5), see below. |
| `notePrompt` | | Placeholder for the always-shown free-text box. |
| `parts` | | Up to 3 extra questions on the same screen ("Part 2 of 3"). Each has the question fields (`id, question, recommend, context, today, after, example, facts, links, visual, options, notePrompt`) but no `section`, `short` or `parts`. The card is done only when every part is answered; Next is blocked until then. |

## Option

| field | | rule |
|---|---|---|
| `id` | required | Unique in the question. Saved as `optionId`. |
| `tone` | required | `yes`, `no`, `discuss` or `neutral`. |
| `name` | required | ≤ 70 chars. |
| `sub` | required | ≤ 200 chars, what it means. |
| `impact` | | ≤ 200 chars of text; may use only `<b> <i> <em> <strong>`. |
| `then` | warned | ≤ 120 chars: what happens now because of this answer, shown as "Then: …" under the options once it is picked and again on the last screen. Don't start it with "Then". Every option of a question gets one, equally neutral. |
| `recommended` | | Exactly one option per question, and it must be first. |
| `picks` | | "Tick some": `{label, items[] \| groups[{name, items[]}], min, hint?, always?}`. Items are strings or `{value, label?, detail?}`; values unique. `min` defaults to 1: picking the option with fewer ticks shows "Tick at least N" and does not save. `always: true` (one option per question) shows the switches without picking first; ticking one selects the option, unticking all deletes the answer. Use `groups` for long lists (collapsible, with counts). |

`{"tone": "discuss"}` alone expands to id `discuss`, "Let's discuss", "Park it for a call (with discussWith)",
"Nothing changes until we talk." and the `then` value "this one stays open until you have talked it through." (the page
puts "Then:" in front). Put it last.

## Text rules (every string)

- No plan codes: `D-12`, `D593`, `Decision 12`, `wave B` fail. Say what it is in plain words or use a ticket id.
- Length caps above; they keep a card to one phone screen.
- All text is escaped; HTML only in `impact` (the four tags).

## Limits

- Any number of cards and any length of text: above 40 cards, or over a text length given here, `qw build` prints a
  hint and the page still shows everything. The other limits (options, parts, facts, the picture) are refused.
- Page over 150 KB without its sounds and theme builds with a warning (usually a large `data:image`).

## Saved answer (what `collect` reads)

Doc id = the question id (card or part), collection `answers`:
`{v:1, page, qid, card, part, section, tickets (ids joined with ", "), question, optionId, choice (the tone), label, picks[], note, by, at}`.
`card` is the card id, `part` is 0 for the card itself and 1-3 for parts.

## Opened record (what `collect` reads)

Doc id = the reader's user id, collection `visits`, apart from the answers:
`{v:1, page, by, owner, firstOpened, lastOpened, lastCard (card id, "" = only the overview), lastCardNumber, cards}`.
`lastCard` is the furthest card opened, in page order. `owner: true` is the page's own owner (their checks, not the
reader). A reader who may not save answers leaves no record and sees no message about it. One line at the foot of
the page tells the reader what is noted.

## Round picture and sounds

`qw build` picks one of `sky`, `skyline`, `garden`, `sea`, `air`, `forest` and one of the sound sets in `page/sounds.mjs` (`wood`,
`toys`, `synth`) at random, and writes `{slug, audience, picture, sounds, theme, at}` to `<dir>/round-picture.json`. A
rebuild of the same slug keeps both. A new page never gets what the last page on this computer had; while others are
left, it also avoids this `audience`'s last ones and `lastRound.picture`. The last 50 pages are in `used.json` in
the plugin's data folder. There is nothing to choose and nothing to ask the user.
From 16 cards on, with two or more sections, each section has a picture: the picked one first, then the next in this list.
