# fancy-questions

A Claude Code plugin that turns a set of open questions for someone (Ops, a PM, a customer) into a
claude.ai artifact they walk through one card at a time: the recommendation first, a visual per question,
options plus free text, answers saved in the artifact's shared db, a summary to copy out.

The page is a shipped template. A session writes only question data (`cards/*.json`), and `qw build`
checks it and produces the page.

## What it looks like

The bundled `morning-review` example (an invented bookshop): the review a [session-guide](../session-guide)
guide hands you after away mode. Four cards were answered for you overnight, each with its pick already made
("Taken while you were away": keep it or flip it). Four were held because only you can answer them.
**[Open the live sample](https://claude.ai/artifact/L9sKTSXq7oWjWugr1Qg1K1)**: it is a `demo` page, so your
picks stay in your browser.

<img src="docs/screenshots/walkthrough.gif" width="640" alt="Animated walkthrough: the opening screen with 4 taken and 4 waiting, a taken card kept, another flipped with a note, a tick-some card, a money question in dark mode, a two-part refund question and the summary">

| The opening | A card taken while you were away | The summary, ready to copy |
|---|---|---|
| <img src="docs/screenshots/opening.png" width="260" alt="Opening: Dana, 4 questions left, with counts for taken and waiting cards and the list of eight"> | <img src="docs/screenshots/taken.png" width="260" alt="A pre-answered card: the recommendation, a before and after visual, the Taken while you were away line and the taken option selected"> | <img src="docs/screenshots/summary.png" width="260" alt="Summary: every answer with kept, changed or taken tags, and the copy-all text"> |

More stills: [a flipped pick in dark mode](docs/screenshots/changed.png), [a blocking money question](docs/screenshots/waiting.png),
[a two-part card at phone width](docs/screenshots/phone-parts.png). `python3 scripts/dev/screenshots.py` rebuilds
them all from the example (needs Node, Google Chrome and ffmpeg).

### What a page can carry

- **Interview wrap-up**: questions gathered from several sessions in one page, grouped in sections, the urgent
  ones first, each with the recommendation, today vs after, a worked example and a visual (11 kinds).
- **Away-mode decisions**: `taken` on a card pre-answers it with the option an agent took. The reader sees who took
  it and why, and keeps or flips it; `collect` reports kept, changed and untouched picks.
- **Multi-part and tick-some questions**: `parts` for questions that only make sense together, `picks` for "which of
  these".
- **Sample pages**: `demo: true` keeps answers in the reader's browser, for a page you share publicly.

## Install

```
/plugin marketplace add jachai/jethro
/plugin install fancy-questions@jethro
```

fancy-questions is part of the [jethro](../../README.md) suite. Installed it earlier as
`fancy-questions@fancy-questions`? Uninstall that first, then install `fancy-questions@jethro`.

## Use

- `/fancy-questions:build` (or "turn these questions into a walkthrough for Ops"): asks only what it
  can't work out, has one helper gather the facts into `facts.md`, writes `walkthrough/<slug>/page.json` and
  `cards/*.json`, runs `qw build`, publishes a NEW artifact (shared db + viewer profile), and has the
  `walkthrough-checker` agent look at it in Chrome before calling it ready.
- `/fancy-questions:collect <artifact url>`: reads the saved answers into `answers.md` and
  `decided.json`, which seeds "decided last round" on the next page.

The CLI works on its own too (Node 20+, no dependencies):

```
bin/qw new walkthrough/my-round     # start from the minimal example
bin/qw lint walkthrough/my-round    # check only
bin/qw stats walkthrough/my-round   # cards, minutes, urgent, visuals per kind
bin/qw build walkthrough/my-round   # check + write walkthrough/my-round/index.html
```

- Data contract: `skills/build/reference/schema.md` (enforced by `scripts/lint.mjs`).
- Visual kinds with one example each: `skills/build/reference/visuals.md`.
- Examples: `skills/build/examples/minimal` (2 cards), `morning-review` (8 cards: away mode, a demo page) and
  `synthetic-30` (30 cards, every visual kind).
- Limits: 40 cards per page (split into rounds), 150 KB page warning.

## Develop

`node --test` and `claude plugin validate . --strict` before every commit. The suite CI (`.github/scripts/ci.py test fancy-questions`) runs
them on macOS and Ubuntu.
