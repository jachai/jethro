#!/usr/bin/env python3
"""guide_archive: move a ledger's old log lines and closed table rows out of it, so the hook reads less.

    python3 guide_archive.py archive [--days 3] [--dry-run] [--ledger <path>]
    python3 guide_title.py archive [--days 3] [--dry-run] [--ledger <path>]

A guide's ledger grows all day and every prompt reads it (a live one reached 2.4 MB, 3 000 of its lines log lines).
`archive` moves, into `ledger-archive-<date>.md` next to the ledger (appended to when it exists, one `## Archived <time>`
block each time):
  - Log: every `- MM-DD ...` entry older than --days (default 3), with the lines that continue it;
  - Open items: closed rows (DONE / struck / dropped / merged ...) dated older than --days;
  - Results for you: satisfied and dropped rows older than --days, but never fewer than 14 days (guide_audit's
    `unlanded` check reads satisfied rows of the last 14);
  - Verifications: verified and skipped rows older than --days, but never fewer than 7 (the audit's "landed with no
    verification" check reads them);
  - Claims: rows with evidence older than --days, but never fewer than 7.
Nothing else moves: every table keeps its heading, header and separator rows, every open row stays, and so do the
Decisions, Sessions, Streams, Waiting, Handoff and takeover sections. A row with no date stays (its age is unknown). The
archive file is written first; the ledger is rewritten only after that worked, in one atomic replace. One line in the
Log says what moved. `--dry-run` prints the counts and writes nothing. Python 3 stdlib only.
"""
import argparse
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

DEFAULT_DAYS = 3
MIN_DAYS = {"results": 14, "verifications": 7, "claims": 7}  # what other checks still read, in days
LOG_ENTRY = re.compile(r"^-\s*(?:20\d\d-)?(?:0[1-9]|1[0-2])-(?:[0-2]\d|3[01])\b")
TABLES = (("## Open items", "open"), ("## Results for you", "results"), ("## Verifications", "verifications"),
          ("## Claims", "claims"))
CLOSED_RESULT = re.compile(r"^\W*(?:satisfied|dropped)\b", re.I)
CLOSED_VERIFY = ("verified", "skipped")


def gt():
    import guide_title
    return guide_title


def ga():
    import guide_audit
    return guide_audit


def row_age(kind, cells, now):
    """(closed, age in seconds or None) of a table row's cells."""
    t, a = gt(), ga()
    if kind == "open":
        date_cell = bool(re.match(r"\s*(?:20\d\d-)?\d\d-\d\d\b", cells[0])) and len(cells) > 2
        age = a.age_of(cells[0], now) if date_cell else None
        body = cells[1:] if date_cell else cells
        if len(body) < 2 or body[0] in ("Item", ""):
            return False, None
        closed = bool(a.STRUCK.match(body[0]) or body[0].startswith("~~") or any(a.FINISHED.match(c) for c in body[1:]))
        if age is None:
            bare = [a.CHECKED.sub("", c) for c in body]
            age = a.age_of(bare[-1] if len(body) > 2 else "", now)
        if age is None:
            age = a.age_of(" ".join(body), now)
        return closed, age
    if kind == "results" and len(cells) >= 5:
        at = t.line_date(cells[4], now)
        return bool(CLOSED_RESULT.match(cells[4])), None if at is None else max(0.0, now - at)
    if kind == "verifications" and len(cells) >= 4:
        at = t.line_date(cells[3], now)
        return cells[2].lower().replace(" ", "-") in CLOSED_VERIFY, None if at is None else max(0.0, now - at)
    if kind == "claims" and len(cells) >= 5:
        done = cells[4] not in ("", "—", "-")
        at = t.line_date(cells[4], now) or t.line_date(cells[3], now)
        return done, None if at is None else max(0.0, now - at)
    return False, None


def split(ledger_lines, days, now):
    """(kept lines, {section heading: [moved lines]}, {section heading: (header, separator)}) for one ledger's lines."""
    t = gt()
    kept, moved, heads, section, kind = [], {}, {}, "", None
    table_head = []
    i = 0
    while i < len(ledger_lines):
        line = ledger_lines[i]
        if line.startswith("## "):
            section = line.strip()
            kind = "log" if line.startswith("## Log") else next((k for p, k in TABLES if line.startswith(p)), None)
            table_head = []
            kept.append(line)
            i += 1
            continue
        if kind == "log" and LOG_ENTRY.match(line):
            end = i + 1
            while end < len(ledger_lines) and ledger_lines[end].strip() and not ledger_lines[end].startswith(("- ", "## ", "|")):
                end += 1  # the entry's continuation lines
            at = t.line_date(line, now)
            if at is not None and now - at > days * 86400:
                moved.setdefault(section, []).extend(ledger_lines[i:end])
            else:
                kept.extend(ledger_lines[i:end])
            i = end
            continue
        if kind in MIN_DAYS or kind == "open":
            if line.lstrip().startswith("|"):
                cells = t.split_row(line)
                if not table_head or (len(table_head) == 1 and all(set(c) <= set("-: ") for c in cells)):
                    table_head.append(line)  # the table's header row, and its separator row when it has one
                    heads[section] = tuple(table_head)
                    kept.append(line)
                    i += 1
                    continue
                closed, age = row_age(kind, cells, now)
                if closed and age is not None and age > max(days, MIN_DAYS.get(kind, 0)) * 86400:
                    moved.setdefault(section, []).append(line)
                    i += 1
                    continue
        kept.append(line)
        i += 1
    return kept, moved, heads


def archive(ledger, days=DEFAULT_DAYS, now=None, dry_run=False):
    """Move the old lines and closed rows. Returns {"path": archive file or None, "moved": {section: n}, "before":
    bytes, "after": bytes}."""
    now = now or time.time()
    ledger = os.path.abspath(os.path.expanduser(ledger))
    with open(ledger, errors="replace") as f:
        lines = f.read().splitlines(True)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    kept, moved, heads = split(lines, days, now)
    counts = {s: len(rows) for s, rows in moved.items()}
    total = sum(counts.values())
    result = dict(path=None, moved=counts, before=sum(len(l.encode()) for l in lines), after=0, days=days)
    result["after"] = sum(len(l.encode()) for l in kept)
    if not total or dry_run:
        return result
    stamp = time.strftime("%Y-%m-%d", time.localtime(now))
    path = os.path.join(os.path.dirname(ledger), "ledger-archive-%s.md" % stamp)
    block = []
    if not os.path.exists(path):
        block.append("# %s: archive %s\n\n" % (os.path.basename(os.path.dirname(ledger)), stamp))
    block.append("## Archived %s (older than %g days, from %s)\n\n" % (time.strftime("%Y-%m-%d %H:%M", time.localtime(now)), days,
                                                                      os.path.basename(ledger)))
    for section, rows in moved.items():
        block.append("### %s\n" % section.lstrip("# "))
        block.extend(heads.get(section, ()))
        block.extend(rows)
        block.append("\n")
    with open(path, "a") as f:  # first: if this fails the ledger is untouched
        f.write("".join(block))
    note = "- %s: guide_title archive moved %d line(s) older than %g days to %s\n" % (
        time.strftime("%m-%d %H:%M", time.localtime(now)), total, days, os.path.basename(path))
    at = next((n for n, l in enumerate(kept) if l.startswith("## Log")), None)
    if at is not None:
        kept.insert(at + 1, note)
    gt().write_ledger(ledger, kept)
    result.update(path=path, after=sum(len(l.encode()) for l in kept))
    return result


def cmd_archive(args):
    t = gt()
    ledger = os.path.expanduser(args.ledger or t.require_ledger())
    if args.days <= 0:
        raise SystemExit("--days is a positive number of days")
    found = archive(ledger, args.days, dry_run=args.dry_run)
    moved = found["moved"]
    if not moved:
        print("Nothing to archive: no log line or closed row is older than %g days (%d bytes)." % (args.days, found["before"]))
        return 0
    verb = "Would move" if args.dry_run else "Moved"
    print("%s %d line(s) older than %g days: %s." % (verb, sum(moved.values()), args.days,
                                                      ", ".join("%s %d" % (s.lstrip("# ")[:28], n) for s, n in moved.items())))
    print("Ledger %d -> %d bytes%s" % (found["before"], found["after"], "" if args.dry_run else "; archive: " + found["path"]))
    return 0


def add_parser(subparsers):
    p = subparsers.add_parser("archive", help="move the ledger's old log lines and closed rows into ledger-archive-<date>.md")
    p.add_argument("--days", type=float, default=DEFAULT_DAYS, help="older than this many days (default %(default)g)")
    p.add_argument("--dry-run", action="store_true", help="print what would move; write nothing")
    p.add_argument("--ledger")
    return p


def main(argv=None):
    p = argparse.ArgumentParser(description="Archive a guide ledger's old lines.")
    sub = p.add_subparsers(dest="cmd", required=True)
    add_parser(sub)
    args = p.parse_args(argv)
    return cmd_archive(args)


if __name__ == "__main__":
    sys.exit(main())
