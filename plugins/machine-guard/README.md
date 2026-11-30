# machine-guard

Keeps heavy Bash commands from running your machine out of memory when several Claude Code sessions work at
once. Four parallel test suites on a 16 GB laptop is enough to make macOS kill processes; machine-guard queues
the fourth until there is room.

It is a `PreToolUse` hook on Claude's Bash tool plus one command, `guard`:

- **Plain commands are left alone.** `git`, `ls`, `grep`, `gh`, `cat`, `sed` and the like pass straight through.
  The hook costs about 40 ms on them, most of it Python starting.
- **Runner commands get a shape.** `pytest -n 4 tests/test_a.py` is `pytest -n 4`; `venv/bin/python manage.py
  test app --keepdb` is `manage.py test`; `npm run build -- --prod` is `npm run build`. Parallelism flags (`-n`,
  `-j`, `--jobs`, `--workers`, `--maxWorkers`, `--parallel`, `--concurrency`) stay in the shape, with their
  values and in every shape (also after `--`, also for `python <script>` and `node <script>`), because they
  change how much memory a run takes: `npm test -- --workers=1` and `--workers=16` are different shapes, and so
  are `make` and `make -j` (no value: as many jobs as it likes).
- **A new shape is guessed once.** The first time a shape is seen, one `claude -p` call on `haiku` (about 3 s,
  through your own login) estimates its peak memory. The guess is cached in `learned.json`.
- **Then it is measured.** `guard run` samples the whole process tree's memory every second and keeps the peak.
  The measured peak (the highest of the last 5 runs) replaces the guess. A shape guessed light is wrapped once so
  it gets measured too.
- **Heavy jobs queue.** A shape whose estimate is 1 GB or more is rewritten to `guard run --est <MB> --shape
  '<shape>' -- '<your command>'`. It starts when free memory stays at or above 30% after its estimate (plus what
  heavy jobs already running have not taken yet) and swap is under 90%. If it would have to wait, the hook also
  moves it to the background, so the wait never runs into the Bash tool's timeout, and tells you what it is
  queued behind. A job too big for the budget starts once it has waited `alone_wait_s` (10 minutes) at the head
  of the queue with nothing else heavy running on a healthy machine (free memory at or above 30%, swap under
  90%), so it never waits forever.
- **A foreground run cannot hang.** The hook's choice is a preflight, so two hooks can both pick foreground. A
  command that stays in the foreground is rewritten with `--fg`: `guard run --fg` waits in the queue for at most
  `fg_wait_s` (90) seconds, or the Bash call's own timeout less 30 s when that is shorter (the hook passes
  `--wait S`), then drops its ticket and exits 75 with "still queued after 90 s behind <job>; rerun this command
  with run_in_background: true".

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
| `guard run [--est MB] [--shape S] [--fg [--wait S]] -- CMD` | Waits for room (with `--fg`, at most `--wait` or `fg_wait_s` seconds, then exit 75), runs CMD (one argument runs through your `$SHELL -c`), records its peak, exits with its code |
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
| `fg_wait_s` | `90` | How long a foreground `guard run --fg` waits in the queue before it exits 75 |
| `alone_wait_s` | `600` | A job bigger than the budget starts after waiting this long with nothing heavy running on a healthy machine |

## How it decides

- Free memory is macOS's `memory_pressure` free percentage, or `MemAvailable / MemTotal` from `/proc/meminfo` on
  Linux. Swap is `sysctl vm.swapusage` used/total, or `SwapTotal - SwapFree` on Linux.
- A command line is split on `&&`, `||`, `;`, `|`, `&` and newlines; here-document bodies are skipped. Leading
  `VAR=value`, `cd`, shell control words (`if`, `then`, `do`, `while`, `!`, `{`, `(`; a `for x in ...` line is
  plain) and wrappers (`rtk`, `timeout N`, `nice`, `env`, `time`, `uv run`, `poetry run`…) are stripped.
  `bash -c '<cmd>'` is read inside.
- Segments joined by `|` run at the same time, so their estimates add up; steps joined by `&&`, `||`, `;` or a
  newline run one after another, so the command's estimate is the largest step. A list sent to the background
  with a single `&` keeps running, so its estimate is added to every later step (`pytest & true; pytest` counts
  two pytests). The reported shape is the costliest segment.
- A command with more than one runner run is learned under its own compound key (`pytest -n 2 ; make`, members
  of a pipe joined by ` | `, a background list marked ` &`), so its measured peak is not recorded on one of its
  shapes. Once the compound is measured, its own peak decides.
- Docker and podman: the client's process tree is not the container's memory, so a measured peak never lowers
  their learned estimate (it is still recorded). Detached containers (`up -d`, `run -d`) keep running after the
  client exits and are not tracked after that.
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
  Hooks run in parallel on the same input, so if RTK also rewrites a runner command the two rewrites cannot be
  composed by either hook; Claude Code applies one of them and the command still runs. machine-guard sees through
  an `rtk` prefix when RTK's rewrite runs first, in a later call.
- **Block mode** (`"mode": "block"`) lets a command that fits run without registering it, so other sessions do
  not see it in `running/`; the live free-memory reading still sees it once it runs.
- **A leading `cd DIR &&`** stays outside the wrapper (`cd DIR && guard run ... -- '<rest>'`), so the directory
  change carries over to the next Bash call. When the rest holds `;`, `||`, a single `&` or a newline, the shell
  would group `cd DIR && a` apart from what follows, so the whole command is wrapped. A `cd` anywhere else inside a
  wrapped command happens in `guard run`'s child shell and does not carry over.
- **Background runs end with the session.** `guard run` keeps its child in the same process group and forwards
  SIGINT, SIGTERM and SIGHUP. Don't detach heavy runs with `nohup`, `&` or `setsid`: they would outlive the session
  and the queue would not see them.

## Limits

- `case` arms and other shell syntax that needs a real parser are read as plain segments: a runner inside a
  `case ... in a) pytest ;; esac` arm may be missed.
- Inside `bash -c "a | b"` only the first runner shape is used; the overlap of the inner pipe is not added up.
- Container memory: the guard measures the `docker`/`podman` client's process tree, not the container. Reading a
  container's own memory needs the container runtime's API; the live free-memory reading still sees it.

## Uninstall

`/plugin uninstall machine-guard@jethro`, then delete `~/.claude/machine-guard/`.
