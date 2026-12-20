#!/usr/bin/env python3
"""guide_grants: standing grants. The user approves one exact command once, in the guide's dialog, for one stream;
every session on that stream (successors keep their predecessor's stream) may then run it with no new approval until
the grant expires. A typed "yes" in one worker's window dies with that worker; a grant does not.

    guide_title.py grant add --stream <key> --decision N --cmd '<exact command line>' [--hours 12]
    guide_title.py grant list [--all]
    guide_title.py grant revoke <id> [--note "<why>"]

Only the ledger's live guide may add a grant; anyone may revoke one. The state is `grants.json` next to the ledger
(like streams.json):

    {"grants": [{"id": "g1", "stream": "billing", "decision": "2801", "cmd": "python3 ~/bin/upload-shots a.png",
                 "at": "2026-12-20 18:05", "at_ts": 1797818700.0, "expires_ts": 1797861900.0,
                 "by": "<guide session id>", "revoked": null, "note": ""}]}

`cmd` is the command line exactly as approved, surrounding whitespace aside; a call matches only when it is the same
string. This file only records grants. What honours them is a PreToolUse hook of the user's own (it answers "allow"
for a Bash call whose command equals a live grant's `cmd`, from a session on its stream). The hook must apply the same
`refusal` check before it honours one; `add` applies it first so a bad grant is never written. A grant lasts at most
24 hours and names the FINAL Decision that approved it. Python 3 stdlib only.
"""
import json
import os
import re
import shlex
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guide_title as gt  # noqa: E402
import guide_streams as gs  # noqa: E402

MAX_HOURS = 24
DEFAULT_HOURS = 12
# What no grant may cover, wherever it sits in the command line (global options between a program and its
# subcommand don't hide it): pushes and merges, deletes, process kills, cloud and database admin, network calls,
# session stops, and anything that touches the approval machinery itself. Keep in step with the hook's copy.
NEVER_WORDS = {"push", "kill", "pkill", "killall", "sudo", "chmod", "chown", "psql", "pg_dump", "pg_restore",
               "terraform", "curl", "wget", "http", "https", "ssh", "scp", "rsync", "drop", "delete", "truncate",
               "--force", "--force-with-lease", "--delete", "--mirror"}
NEVER_PAIRS = {"gh": {"merge", "close", "reopen", "release", "api", "repo", "secret"}, "claude": {"rm", "stop"},
               "aws": {"ecs", "iam", "rds", "ec2", "lambda", "cloudformation", "s3", "s3api", "secretsmanager"},
               "git": {"reset", "clean", "branch", "tag", "update-ref", "filter-branch", "merge", "rebase"}}
NEVER_TEXT = re.compile(r"settings(\.local)?\.json|\.agent-guard|standing.approvals|grants\.json|[`$<>|;&]", re.I)


def path(ledger):
    return os.path.join(os.path.dirname(os.path.abspath(ledger)), "grants.json")


def load(ledger):
    """The grants list. A missing file is an empty list; an unreadable or malformed one raises ValueError/OSError."""
    try:
        with open(path(ledger), encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return []
    grants = data.get("grants") if isinstance(data, dict) else None
    if not isinstance(grants, list) or not all(isinstance(g, dict) for g in grants):
        raise ValueError("no \"grants\" list of objects")
    for g in grants:
        if not all(isinstance(g.get(k), str) for k in ("id", "stream", "cmd")) or not all(
                isinstance(g.get(k), (int, float)) for k in ("at_ts", "expires_ts")):
            raise ValueError("grant %r lacks id/stream/cmd text or at_ts/expires_ts numbers" % g.get("id"))
    return grants


def read(ledger):
    """The grants list for reading: unreadable means none."""
    try:
        return load(ledger)
    except (OSError, ValueError):
        return []


def live(grant, now):
    return not grant.get("revoked") and now < float(grant.get("expires_ts") or 0)


def refusal(cmd):
    """Why no grant may cover this command line, or ""."""
    text = (cmd or "").strip()
    if not text:
        return "the command is empty"
    if "\n" in text:
        return "it must be one command line"
    found = NEVER_TEXT.search(text)
    if found:
        return "it has %r (shell operators, or the approval machinery itself)" % found.group(0)
    try:
        words = shlex.split(text)
    except ValueError:
        return "it can't be split into words"
    if "/" in words[0] and not words[0].startswith(("/", "~/")):
        return "its program %r is a relative path (it could be other code in another worktree)" % words[0]
    names = [os.path.basename(w).lower() for w in words]
    lowered = [w.lower() for w in words]
    hit = next((w for w in lowered + names if w in NEVER_WORDS), "")  # names: /usr/bin/psql is psql
    if hit:
        return "it has %r" % hit
    for program, subcommands in NEVER_PAIRS.items():
        if program in names:
            sub = next((w for w in lowered if w in subcommands), "")
            if sub:
                return "it has %r %r" % (program, sub)
    if "rm" in names and any(re.match(r"-\w*[rR]|--recursive$", w) for w in words):
        return "it has a recursive rm"
    if "git" in names and "-f" in words:
        return "it has git -f"
    return ""


def check(cmd, hours, stream, streams, decision):
    """Why a grant can't be written, or ""."""
    why = refusal(cmd)
    if why:
        return "no grant may cover this command (%s): it stays the user's own approval each time" % why
    if not re.fullmatch(r"[Dd]?\d+", str(decision or "")):
        return "--decision must be a Decision number (2801 or D2801)"
    if not 0 < hours <= MAX_HOURS:
        return "--hours must be more than 0 and at most %d" % MAX_HOURS
    if stream not in streams:
        return "no stream %r: `stream list` shows them" % stream
    if streams[stream].get("state") != "open":
        return "stream %r is not open" % stream
    return ""


def line(grant, now):
    left = float(grant.get("expires_ts") or 0) - now
    state = "revoked" if grant.get("revoked") else ("%.1f h left" % (left / 3600) if left > 0 else "expired")
    return "%s  %s  Decision %s  %s  `%s`" % (grant.get("id"), grant.get("stream"), grant.get("decision"), state,
                                             grant.get("cmd"))


def save(ledger, grants):
    gs.save(path(ledger), json.dumps({"grants": grants}, ensure_ascii=False, indent=1) + "\n")


def add(args, ledger, grants, now):
    if not (args.stream and args.decision and args.command_line):
        raise SystemExit("grant add needs --stream, --decision and --cmd")
    if not gt.is_guide_of(ledger):
        raise SystemExit("not granted: only this ledger's live guide adds grants (the user approves them in its dialog)")
    hours = DEFAULT_HOURS if args.hours is None else args.hours
    why = check(args.command_line, hours, args.stream, gs.read(ledger), args.decision)
    if why:
        raise SystemExit("not granted: " + why)
    cmd = args.command_line.strip()
    for g in grants:  # one live grant per stream and command: the new one replaces it
        if live(g, now) and g.get("stream") == args.stream and g.get("cmd") == cmd:
            g.update(revoked=time.strftime(gt.TIME_FORMAT), note="replaced")
    numbers = [int(str(g.get("id"))[1:]) for g in grants if re.match(r"g\d+$", str(g.get("id")))]
    grant = dict(id="g%d" % (max(numbers or [0]) + 1), stream=args.stream, decision=str(args.decision).lstrip("Dd"),
                 cmd=cmd, at=time.strftime(gt.TIME_FORMAT), at_ts=now, expires_ts=now + hours * 3600,
                 by=os.environ.get("CLAUDE_CODE_SESSION_ID", ""), revoked=None, note=args.note or "")
    grants.append(grant)
    save(ledger, grants)
    print("granted " + line(grant, now))
    print("Log it: - %s grant %s (Decision %s): stream %s may run `%s` until %s" % (
        time.strftime("%m-%d %H:%M"), grant["id"], grant["decision"], grant["stream"], grant["cmd"],
        time.strftime("%m-%d %H:%M", time.localtime(grant["expires_ts"]))))


def revoke(args, ledger, grants, now):
    if not args.id:
        raise SystemExit("grant revoke <id>")
    hit = [g for g in grants if g.get("id") == args.id]
    if not hit:
        raise SystemExit("no grant %s" % args.id)
    hit[0].update(revoked=time.strftime(gt.TIME_FORMAT), note=args.note or hit[0].get("note") or "")
    save(ledger, grants)
    print("revoked " + line(hit[0], now))


def cmd_grant(args):
    ledger = os.path.expanduser(args.ledger) if args.ledger else gt.require_ledger()
    now = time.time()
    if args.action in ("add", "revoke"):
        with gs.locked(path(ledger)):
            try:
                grants = load(ledger)
            except (OSError, ValueError) as error:
                raise SystemExit("%s can't be read (%s); fix or move it first, nothing was changed" % (path(ledger),
                                                                                                    error))
            (add if args.action == "add" else revoke)(args, ledger, grants, now)
        return 0
    try:
        grants = load(ledger)
    except (OSError, ValueError) as error:
        raise SystemExit("%s can't be read (%s): no grant in it is honoured until it is fixed" % (path(ledger), error))
    shown = [g for g in grants if args.all or live(g, now)]
    for g in shown:
        print(line(g, now))
    if not shown:
        print("no live grants" if not args.all else "no grants")
    return 0


def add_parser(sub):
    p = sub.add_parser("grant", help="standing grants: one exact command, approved once, for every session on a stream")
    p.add_argument("action", nargs="?", default="list", choices=("add", "list", "revoke"))
    p.add_argument("id", nargs="?", help="revoke: the grant's id (g1, g2, ...)")
    p.add_argument("--stream", help="add: the stream key")
    p.add_argument("--decision", help="add: the FINAL Decision number that approved it")
    p.add_argument("--cmd", dest="command_line", help="add: the exact command line")
    p.add_argument("--hours", type=float, help="add: how long it lasts (default %d, at most %d)" % (DEFAULT_HOURS,
                                                                                                    MAX_HOURS))
    p.add_argument("--note", help="add / revoke: a note")
    p.add_argument("--all", action="store_true", help="list: also expired and revoked grants")
    p.add_argument("--ledger", help="any ledger (default: this guide's)")
