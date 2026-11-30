# machine-guard

Keeps heavy Bash commands from running your machine out of memory when several Claude Code sessions work at
once. Four parallel test suites on a 16 GB laptop is enough to make macOS kill processes; machine-guard queues
the fourth until there is room.

It is a `PreToolUse` hook on Claude's Bash tool plus one command, `guard`:

- **Plain commands are left alone.** `git`, `ls`, `grep`, `gh`, `cat`, `sed` and the like pass straight through.
  The hook costs about 40 ms on them, most of it Python starting.
- **Runner commands get a shape.** `pytest -n 4 tests/test_a.py` is `pytest -n 4`; `venv/bin/python manage.py
  test app --keepdb` is `manage.py test`; `npm run build -- --prod` is `npm run build`. Parallelism flags (`-n`,
  `-j`, `--workers`) stay in the shape because they change how much memory a run takes.
- **A new shape is guessed once.** The first time a shape is seen, one `claude -p` call on `haiku` (about 3 s,
  through your own login) estimates its peak memory. The guess is cached in `learned.json`.
- **Then it is measured.** `guard run` samples the whole process tree's memory every second and keeps the peak.
  The measured peak (the highest of the last 5 runs) replaces the guess. A shape guessed light is wrapped once so
  it gets measured too.
- **Heavy jobs queue.** A shape whose estimate is 1 GB or more is rewritten to `guard run --est <MB> --shape
  '<shape>' -- '<your command>'`. It starts when free memory stays at or above 30% after its estimate (plus what
  heavy jobs already running have not taken yet) and swap is under 90%. If it would have to wait, the hook also
  moves it to the background, so the wait never runs into the Bash tool's timeout, and tells you what it is
  queued behind. A job too big for the budget still runs once nothing else heavy is running.

```
$ guard health
green · free 43% · swap 75% · heavy jobs 1 · queue 1
  running pytest -n 4 pid 51234 since 10:12, 2.1 GB now, est 2.6 GB, 4m
  waiting manage.py test pid 51410, est 1.8 GB

$ guard learned
heavy    2.6 GB  measured pytest -n 4
light    0.3 GB  measured python scripts/report.py
heavy    1.5 GB  model    docker compose up

$ guard classify 'cd api && rtk pytest -n 4 -q'
heavy pytest -n 4 (2.6 GB, measured), wrapped in guard run
```

## Install

```
/plugin marketplace add jachai/jethro
/plugin install machine-guard@jethro
```

It also comes with the `jethro@jethro` bundle. Open a new Claude Code window afterwards: a running session keeps
the hooks it started with. The plugin's `bin/` is on PATH for Claude's Bash tool, which is where `guard` comes
from; in your own shell run it as `python3 <plugin dir>/scripts/machine_guard.py`.

## Commands

| Command | What it does |
|---|---|
| `guard run [--est MB] [--shape S] -- CMD` | Waits for room, runs CMD (one argument runs through your `$SHELL -c`), records its peak, exits with its code |
| `guard health [--json]` | Free memory, swap, level (green, yellow under 30% free, red under 15% or swap over 90%), heavy jobs, queue |
| `guard learned [--json]` | Every shape this machine knows, with its estimate and where it came from (model, fallback, measured) |
| `guard forget SHAPE` | Drops one shape, so the next run asks again |
| `guard classify CMD [--ask] [--json]` | What the hook would do with CMD. No model call unless `--ask` |

## Settings

`~/.claude/machine-guard/config.json` (or under `$CLAUDE_CONFIG_DIR`); every key is optional:

| Key | Default | Meaning |
|---|---|---|
| `enabled` | `true` | `false` turns the hook off |
| `mode` | `"rewrite"` | `"block"`: never rewrite; deny a heavy command while it doesn't fit, with "busy: <job> pid N since HH:MM; run `guard run -- <cmd>` in the background" |
| `min_free_pct` | `30` | Free memory a heavy start must leave |
| `red_free_pct` | `15` | Below this the machine is red |
| `max_swap_pct` | `90` | No heavy start while swap is above this |
| `heavy_mb` | `1024` | An estimate at or above this is heavy |
| `poll_s` | `5` | How often a queued job looks again |
| `model` | `"haiku"` | Model for the first guess |
| `model_timeout_s` | `20` | The hook gives up on the model after this and uses its fallback rules |
| `reask_fallback_h` | `24` | A fallback guess is asked again after this |
| `measure_light` | `true` | Wrap a light guess once so it gets measured |

## How it decides

- Free memory is macOS's `memory_pressure` free percentage, or `MemAvailable / MemTotal` from `/proc/meminfo` on
  Linux. Swap is `sysctl vm.swapusage` used/total, or `SwapTotal - SwapFree` on Linux.
- A command line is split on `&&`, `||`, `;`, `|` and newlines; here-document bodies are skipped. Leading
  `VAR=value`, `cd`, and wrappers (`rtk`, `timeout N`, `nice`, `env`, `time`, `uv run`, `poetry run`…) are
  stripped. `bash -c '<cmd>'` is read inside. The command's estimate is its costliest runner segment.
- When the model call fails: `pytest -n N` is N × 700 MB, `docker compose up/run/build` and scripts named like
  gates, regression, record, e2e or eval are 2 GB, anything else is 300 MB. The model is asked again a day later.
- The model's `claude -p` call runs with no tools, no MCP servers, no session file, no settings and a 5-cent cap,
  and with `MACHINE_GUARD_CHILD=1` so its own hooks don't run machine-guard again.
- State: `learned.json`, `queue/` (one file per waiting job, FIFO by start time; a ticket whose process died is
  dropped), `running/` (one file per running job, read by `guard health` and by session-guide's health line).
  Writes take an `fcntl` lock and replace files atomically. Nothing leaves your machine except the one model call
  per new shape.

## Good to know

- **Permissions.** The rewritten command starts with `guard run`, and Claude Code checks permissions on the
  rewritten command. In auto mode the classifier sees the whole command. With allow rules, a rule like
  `Bash(pytest:*)` no longer matches, so you are asked. Don't add a blanket `Bash(guard run:*)` rule: it would
  allow anything wrapped.
- **RTK and other rewrite hooks.** machine-guard reads the command as Claude wrote it and strips a leading `rtk`.
  When two hooks rewrite the same call, Claude Code applies one of them; either way the command still runs.
- **A `cd` inside a wrapped command** happens in `guard run`'s child shell, so it does not carry over to the next
  Bash call.
- **Background runs end with the session.** `guard run` keeps its child in the same process group and forwards
  SIGINT, SIGTERM and SIGHUP. Don't detach heavy runs with `nohup`, `&` or `setsid`: they would outlive the session
  and the queue would not see them.

## Uninstall

`/plugin uninstall machine-guard@jethro`, then delete `~/.claude/machine-guard/`.
