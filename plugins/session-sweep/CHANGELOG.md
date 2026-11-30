# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.5] - 2026-11-30

### Added

- `stop-held [--apply] [--json]`: stops (never removes) background sessions whose name starts with "✅" or contains "(retired)" and that still hold a process, once they were first seen held `held_grace_minutes` ago (default 0: the first pass that sees it), however active they have been since (recorded in `held_seen.json`). Dry run without `--apply`.
- `tick`, now what the scheduled job runs: `stop-held --apply` every `stop_interval_minutes` (default 30), then the full `run --apply --spawn-interview` only when the last run is older than `interval_minutes`. Set `stop_interval_minutes` to 0 to go back to a plain 12-hour `run`.
- Resident MB per session (the process and its children) in `scan`, and a closing line `Held: N closed sessions, X GB` in `scan` and `status`. `scan --json` rows gain `mb` and `held`.
- `orphans [--json] [--min-mb N]`: heavy runner processes (python, node, pytest, docker and so on) with no Claude session above them, working inside a session's folder or detached from a dead parent (folder `?`). `orphan_min_mb` applies to the whole tree, one row per tree root. A run from your own terminal is not listed. A tree is skipped when any ancestor is also listed, and counts as detached when only plain shells or wrappers (sh, bash, zsh, nohup, env ...) sit between it and init. It kills nothing; `scan` adds a one-line count. New `orphan_min_mb` setting (default 300).

### Changed

- An installed job from an older version is reinstalled by `schedule ensure`, `schedule status` and `status` (`job_version` in `schedule.json`). A job you uninstalled stays uninstalled.

## [0.1.4] - 2026-11-18

### Changed

- Moved into the [jethro](https://github.com/jachai/jethro) suite. Install with
  `/plugin marketplace add jachai/jethro` and `/plugin install session-sweep@jethro`.
- `install.sh` is deprecated; it prints a notice but still installs, and `--uninstall` works as before.

## [0.1.3] - 2026-11-15

### Changed

- In a Claude session the skill no longer runs `run --apply` or `schedule ensure` when the scheduled job is installed: it records `decide close`, stops sessions with `claude stop` (one per call) and leaves `claude rm` to the job, so permission checks stop blocking it.

## [0.1.2] - 2026-11-09

### Fixed

- Closing a session no longer loses its `tmp/` folder: it is copied to `archive/<id>/tmp/` first (files over 50 MB and symlinks skipped and listed in the manifest), `restore` prints where it is, and the 30-day pruning covers it.

## [0.1.1] - 2026-11-03

### Fixed

- A session marked working whose process is gone now honours a recorded `decide close` / `decide keep` instead of always asking, so `run --apply` closes it.

## [0.1.0] - 2026-10-22

### Added

- The `close-stale-sessions` skill, packaged as the `session-sweep` Claude Code plugin and marketplace, plus `install.sh` for a plain skill install.
- `session_sweep.py` (stdlib only, Python 3.9+): `scan`, `run`, `decide`, `restore`, `status` and `schedule`.
- Handoff detection: a newer session's opening prompt reusing the old session's final message (rare 8-word runs, so shared templates don't count), naming the same handoff doc, or naming the old session's id.
- CLOSE, ASK (with a suggestion) and KEEP verdicts, remembered answers, and a refused `claude rm` turned into a question.
- Archive before every close (state, timeline, transcript hard link), kept 30 days, with `restore`.
- The scheduled job, every 12 hours by default (launchd, systemd user timer or cron) installs itself on the skill's first run, and an uninstall is remembered. It starts one interview session when there are new questions.
- `config.json` settings, a run lock, a unittest suite on temp config dirs, CI on Ubuntu and macOS with Python 3.9 and 3.14, `scripts/demo.py` and issue templates.
