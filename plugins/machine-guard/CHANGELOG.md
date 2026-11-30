# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2026-11-30

### Added

- A `PreToolUse` (Bash) hook that spots runner commands (test suites, builds, containers, scripts) and leaves
  plain ones (git, ls, grep, gh…) alone in about 40 ms, most of it Python's own start.
- A learned list per machine: the first time a command shape is seen, one small `claude -p` call (haiku, about
  3 s) guesses its peak memory; `guard run` measures the real peak of the whole process tree and replaces the guess.
- `guard run`: a FIFO queue that starts a heavy job only when free memory stays at or above `min_free_pct` (30%)
  after its estimate and what running heavy jobs still need, and swap is below `max_swap_pct` (90%). A heavy
  command that does not fit right now is moved to the background, so the wait never hits the Bash tool's timeout.
- `guard health`, `guard learned`, `guard forget`, `guard classify`, and a `block` mode that denies busy heavy
  commands instead of rewriting them.
- `guard run --fg` (added by the hook to commands that stay in the foreground): waits in the queue at most
  `fg_wait_s` (90) seconds, then exits 75 telling the caller to rerun in the background.
- Commands are read the way the shell runs them: control words (`if`, `then`, `do`, `while`, `!`, `{`, `(`) are
  stripped, segments joined by `|` or `&` add up their estimates while `&&`, `||`, `;` groups take the largest,
  and parallelism flags (`-n`, `-j`, `--workers`, `--maxWorkers`, `--concurrency`...) stay in every shape.
- A leading `cd DIR &&` stays outside the `guard run` wrapper, so the directory change survives (not when the
  rest holds `;`, `||`, a single `&` or a newline: then the command is wrapped whole).

### Changed

- A job's own estimate counts also with nothing heavy running. A job bigger than the budget starts after waiting
  `alone_wait_s` (600 s) at the head of the queue with nothing heavy running on a healthy machine (free at or
  above `min_free_pct`, swap under `max_swap_pct`); before it started at once, whatever its size.
- A list sent to the background with a single `&` keeps running, so its estimate is added to every later step,
  and a command ending in `&` is no longer read as plain.
- A command with more than one runner run is learned under its own compound key, so its peak is not recorded on
  its costliest shape.
- The hook passes `--wait S` to a foreground `guard run`: at most `fg_wait_s`, and 30 s inside the Bash call's own
  timeout.
- `python <script>` and `node <script>` shapes keep parallelism flags; a valueless `-j`/`--jobs` stays in the
  shape (`make -j` is not `make`).
- A measured peak never lowers a docker or podman estimate (the client's tree is not the container's memory).
- The plain-command path no longer imports `shlex`, also for runner programs with a plain subcommand (`docker ps`).
