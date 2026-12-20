#!/usr/bin/env python3
"""guide_grants: standing grants. The user approves one exact command once, in the guide's dialog, for one stream;
every session on that stream (successors keep their predecessor's stream) may then run it with no new approval until
the grant expires. A typed "yes" in one worker's window dies with that worker; a grant does not.

    guide_title.py grant add --stream <key> --decision N --cmd '<exact command line>' [--hours 12]
    guide_title.py grant list [--all]
    guide_title.py grant revoke <id> [--note "<why>"]

The state is `grants.json` next to the ledger (like streams.json):

    {"grants": [{"id", "stream", "decision", "cmd", "at", "at_ts", "expires_ts", "by", "revoked", "note"}]}

This file only records grants. What honours them is a PreToolUse hook of the user's own (it answers "allow" for a
Bash call whose command line equals a live grant's `cmd`, whitespace aside, from a session on its stream). The hook
must refuse the same kinds of command NEVER_GRANT refuses here; `add` refuses them first so a bad grant is never
written. A grant lasts at most 24 hours and names the FINAL Decision that approved it. Python 3 stdlib only.
"""
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guide_title as gt  # noqa: E402
import guide_streams as gs  # noqa: E402

MAX_HOURS = 24
DEFAULT_HOURS = 12
# Commands no grant may cover: pushes and merges, deletes, process kills, cloud and database admin, network writes,
# session stops, and anything that edits the approval machinery itself. Keep in step with the hook's copy.
NEVER_GRANT = re.compile(
    r"(\bgit\s+push\b|\bgh\s+pr\s+merge\b|\bgh\s+release\b|\bgh\s+api\b|--force|\bpush\s+-f\b|\brm\s+-\w*r|"
    r"\bkill\b|\bpkill\b|\baws\s+(ecs|iam|rds|ec2|lambda|cloudformation)\b|\bpsql\b|\bpg_dump\b|\bterraform\b|"
    r"\bcurl\b|\bwget\b|\bhttp\b|\bclaude\s+(rm|stop)\b|\bsudo\b|\bchmod\b|\bdrop\b|\bdelete\b|\btruncate\b|"
    r"settings(\.local)?\.json|\.agent-guard|standing.approvals|grants\.json)",
    re.I,
)


def path(ledger):
    return os.path.join(os.path.dirname(os.path.abspath(ledger)), "grants.json")


def read(ledger):
    try:
        with open(path(ledger)) as f:
            data = json.load(f)
        grants = data.get("grants") if isinstance(data, dict) else None
        return [g for g in grants if isinstance(g, dict)] if isinstance(grants, list) else []
    except (OSError, ValueError):
        return []


def write(ledger, grants):
    target = path(ledger)
    tmp = target + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"grants": grants}, f, indent=1)
    os.replace(tmp, target)


def norm(cmd):
    return " ".join(cmd.split())


def live(grant, now):
    return not grant.get("revoked") and now < float(grant.get("expires_ts") or 0)


def refusal(cmd, hours, stream, streams):
    """Why a grant can't be written, or ""."""
    if not norm(cmd):
        return "--cmd is empty"
    if "\n" in cmd.strip():
        return "--cmd must be one command line"
    found = NEVER_GRANT.search(cmd)
    if found:
        return "no grant may cover %r (pushes, merges, deletes, kills, cloud or database admin, network writes, " \
               "session stops, the approval machinery): it stays the user's own approval each time" % found.group(0)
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


def cmd_grant(args):
    ledger = os.path.expanduser(args.ledger) if args.ledger else gt.require_ledger()
    now = time.time()
    grants = read(ledger)
    if args.action == "add":
        if not (args.stream and args.decision and args.command_line):
            raise SystemExit("grant add needs --stream, --decision and --cmd")
        hours = DEFAULT_HOURS if args.hours is None else args.hours
        why = refusal(args.command_line, hours, args.stream, gs.read(ledger))
        if why:
            raise SystemExit("not granted: " + why)
        same = [g for g in grants if live(g, now) and g.get("stream") == args.stream and norm(g.get("cmd", "")) ==
                norm(args.command_line)]
        for g in same:  # one live grant per stream and command: the new one replaces it
            g.update(revoked=time.strftime(gt.TIME_FORMAT), note="replaced")
        numbers = [int(str(g.get("id"))[1:]) for g in grants if re.match(r"g\d+$", str(g.get("id")))]
        grant = dict(id="g%d" % (max(numbers or [0]) + 1),
                     stream=args.stream, decision=str(args.decision).lstrip("D"), cmd=norm(args.command_line),
                     at=time.strftime(gt.TIME_FORMAT), at_ts=now, expires_ts=now + hours * 3600,
                     by=os.environ.get("CLAUDE_CODE_SESSION_ID", ""), revoked=None, note=args.note or "")
        grants.append(grant)
        write(ledger, grants)
        print("granted " + line(grant, now))
        print("Log it: - %s grant %s (Decision %s): stream %s may run `%s` until %s" % (
            time.strftime("%m-%d %H:%M"), grant["id"], grant["decision"], grant["stream"], grant["cmd"],
            time.strftime("%m-%d %H:%M", time.localtime(grant["expires_ts"]))))
        return 0
    if args.action == "revoke":
        if not args.id:
            raise SystemExit("grant revoke <id>")
        hit = [g for g in grants if g.get("id") == args.id]
        if not hit:
            raise SystemExit("no grant %s" % args.id)
        hit[0].update(revoked=time.strftime(gt.TIME_FORMAT), note=args.note or hit[0].get("note") or "")
        write(ledger, grants)
        print("revoked " + line(hit[0], now))
        return 0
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
