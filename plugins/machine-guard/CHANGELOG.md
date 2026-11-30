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
