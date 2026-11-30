# Contributing

machine-guard is one script, `scripts/machine_guard.py`, using only the standard library and running on Python
3.9+ on macOS and Linux. Keep it that way: no runtime dependencies and no new modules. The hook runs before every
Bash call in every session, so the plain-command path imports only `json`, `os`, `re` and `sys` and does no I/O
beyond reading the event; everything else is imported inside the function that needs it.

## Tests

```sh
python3 -X dev -W error::ResourceWarning -m unittest discover -s tests
uvx pyflakes scripts tests
sh -n bin/guard
claude plugin validate --strict .
```

or from the repo root, `python3 .github/scripts/ci.py test machine-guard`.

Every test sets its own `CLAUDE_CONFIG_DIR` in a temp folder, a fake `claude` (`MACHINE_GUARD_CLAUDE`) that
counts its calls, and stubbed machine state: `MACHINE_GUARD_MEMORY` (JSON with `free_pct`, `swap_pct`,
`total_mb`), `MACHINE_GUARD_PS_FILE` (`ps -axo pid=,ppid=,rss=,etime=,command=` output) and
`MACHINE_GUARD_MEMINFO` (a Linux `/proc/meminfo`). Nothing reads your real `~/.claude` or calls a real model.
New tests do the same.

## Changing what counts as a runner

The shape rules are in `segment_shape()` (one simple command) and `command_shape()` (a whole command line). A
change needs a row in the `Shapes.TABLE` test. When in doubt, call a command plain: a missed runner costs one
unguarded run, a false one costs a model call and a rewrite on a command that never needed it.

## Shared code

The memory and process functions (`read_ps` … `gb`) are a copy of the reference that session-sweep and
session-guide carry too, so no plugin depends on another. Keep names and behaviour identical across the three.
The `running/` registry and the threshold names in `config.json` (`min_free_pct`, `red_free_pct`,
`max_swap_pct`) are read by session-guide when both are installed; keep them stable.
