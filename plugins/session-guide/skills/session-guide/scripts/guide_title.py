#!/usr/bin/env python3
"""guide_title: keep the guide session's title pinned, with live counts from its ledger, and mark guided workers.

    python3 guide_title.py mark <ledger.md> [--session <id>]   this session is a guide
    python3 guide_title.py unmark [--session <id>]             it no longer is
    python3 guide_title.py retire [<id>] [--to <uds:socket>] [--force | --check]
                                                               it handed over: faded red title, never red again
    python3 guide_title.py guided [<id>]                       a MANAGED worker: orange blocks + "(g) " first
    python3 guide_title.py launch [--watched] [--allow-ask] [--lean] [--force] -- <claude args…>
                                                               start a worker with `claude --bg`, marked guided at once,
                                                               AskUserQuestion denied (--allow-ask: kept; --lean: also
                                                               Artifact, Workflow, SendFeedback, ReportFindings);
                                                               refuses on a red machine unless --force
                                     [--stream <key> | --successor-of <id>] [--ledger <ledger.md>]
                                                               its stream (project) icon, or the one its predecessor
                                                               had; --ledger is the guide's, for a launch by a worker
    python3 guide_title.py stream add | assign | end | list …  streams and their icons (guide_streams.py)
    python3 guide_title.py reconcile [--ledger <ledger.md>]    open rows whose session ended, blocked or handed off
    python3 guide_title.py watched [<id>]                      a WATCHED session: light gray blocks first
    python3 guide_title.py active [<id>]                       running, not managed or watched: blue blocks first
    python3 guide_title.py unguided [<id>]                     no longer managed or watched: the prefix comes off
    python3 guide_title.py unwatched [<id>]                    the same as unguided
    python3 guide_title.py done [<id> | --closable]            closed: "✅ " before its title, never orange again
    python3 guide_title.py sweep [<ledger>] [--hours 12] [--defaults]   list recently active sessions the ledger doesn't
                                                               have; --defaults gives the old ones their default level
    python3 guide_title.py working [<ledger>]                  the MANAGED workers working right now
    python3 guide_title.py finished [--ledger <ledger.md>] [--hours 24] [--reviewed [<id> ...]]
                                                               sessions nobody manages that ended on their own, one
                                                               look at each final message (guide_finished.py);
                                                               --reviewed marks the clean ones, or the ids given
    python3 guide_title.py settle [<ledger>] [--idle-hours 2]  which sessions aren't settled, which reminders are due
    python3 guide_title.py waiting <id> "<what the user does>" it waits on the user: a reminder, due now
    python3 guide_title.py waiting ask "<question>" [--hours N | --at "YYYY-MM-DD HH:MM"]
                                                               the guide owes the user a question: a reminder row
                                     [--closes pr:#N | result:<artifact id> | ticket:<ID> | session:<id8>] ...
                                                               (either form) the reminder closes itself when it happens
    python3 guide_title.py archive [--days 3] [--dry-run]       move the ledger's old log lines and closed rows into
                                                               ledger-archive-<date>.md next to it (guide_archive.py)
    python3 guide_title.py claim merge | run | done | list ... merges and commands asked of someone (guide_claims.py)
    python3 guide_title.py sleep <id> [<hours>] | --due [<hours>]   put that reminder (or every due one) off; the hours
                                                               default to SESSION_GUIDE_SLEEP_HOURS (2)
    python3 guide_title.py unwait <id>                         it no longer waits on the user: the reminder goes
    python3 guide_title.py result "<deliverable>" <link> [--from "<title [id6]>"]
                                                               a finished deliverable for the user: asks for a verdict
    python3 guide_title.py result-answer "<deliverable>" <satisfied | change | drop | not-looked> [--note "…"]
                                                               [--every <hours>] [--landed "<evidence>" | --landing-row
                                                               <key>]   the user's verdict (not-looked: ask again);
                                                               satisfied on a branch / draft / local deliverable prints
                                                               "not landed" until one of the two is given
    python3 guide_title.py results-defer [--ledger <path>]     every due result: not looked yet, at its own cadence
    python3 guide_title.py followups [<ledger>] [--days 3] [--reviewed]   recent fixes/deployments with no verification
    python3 guide_title.py verification <thing> <result> ["<evidence>"]   record one: proposed, running, verified,
                                                               not-exercised (re-check in 24 h), broken or skipped
    python3 guide_title.py hook                                UserPromptSubmit / SessionStart hook (JSON on stdin)

A marked session gets this title on every prompt and every start, so a rename (by hand or by another titling hook)
is undone on the next turn:

    🟥🟥 Sessions Manager [8ac54e54] · release-guide (9 working · 2 need you · 3 to review · 1 in background · 15 managed · 1 watched · 3 active · 1 new) 🟥🟥

working, need you and to review are the live counts `claude agents` shows as Working, Needs input and Ready for
review, over every background job on this machine (from `claude agents --json`, else ~/.claude/jobs/*/state.json,
which always gives the worktree and the tasks in flight): state `working`; state `blocked`;
state `done` while a process still holds the session and its worktree exists. in background counts the other `done`
jobs whose live process still runs a background task (a shell or an agent, not only a monitor): the agents view files
them under Completed, but they are between task notifications, not finished. need you, to review and in background are left out at 0. managed, watched and active count those rows in the ledger's `## Sessions` table (active only while the session
runs: a live process, and a job that is not done); new is the live count of sessions
active in the last 12 hours with no row there (see sweep). To pick your own format, set SESSION_GUIDE_TITLE (for
hooks: in settings.json "env") with {working}, {needs}, {review} and {background} (or {needs_note}, {review_note}
and {background_note}: " · 2 need you", " · 3 to review", " · 1 in background", empty at 0), {managed}, {watched}, {active}, {new} and {tracked} (managed +
watched) placeholders, {id} (this session's id8, as claude-top's ID column shows it), {idle_note} (" · 15 idle 4d" when the last audit found decided work with no worker, else empty; or
{idle} and {oldest} on their own), {held_note} (" · 🧠 4.1 GB held" when closed sessions still hold more than
SESSION_GUIDE_HELD_GB, default 1, else empty; or {held_gb} on its own: "4.1"), plus {slug} (the ledger's folder name) and {host} (this machine's short host name), which tell two
guides apart when Remote Control shows another machine's sessions too. A format without them still works. Avoid `*`: some title tools strip markdown. Keep
the "🟥🟥 Sessions Manager" start if you use claude-top: it falls back to it for a session without a marker. The
marker is
$CLAUDE_CONFIG_DIR/session-guide/guides/<session id> (default ~/.claude), holding the ledger path. The hook fails
open: an unmarked session, a missing or unreadable ledger, or bad input prints nothing and exits 0.

Every title kind has its own color, so the agents view reads at a glance:

    🟥🟥 Sessions Manager (...) 🟥🟥              the active guide
    🎟️🎟️ Sessions Manager [8ac54e54] (retired) 🎟️🎟️ a retired guide (no pale red square exists; closest)
    ⬜⬜ [5c1d22aa] design spike · Reading the diff          a WATCHED session: not managed, only watched
    🟦🟦 [0e9b7f13] notes cleanup · Tidying the index        an ACTIVE session: running, not managed or watched
    🟧🟧 (g) [3fa9c1d0] billing lead · Waiting on CI         a MANAGED (guided) session

A retired guide (one that handed over to a new guide) gets RETIRED_TITLE instead, on its next prompt and from then on
(override: SESSION_GUIDE_RETIRED_TITLE). Its marker holds `retired`, so the hook can't turn it red again, and on every
prompt the hook tells it that it is retired: forward each message it gets to the new guide's socket (`--to`, else the
caller's own socket when the new guide retires the old one, else the live guide of the same ledger) and do not act.
`retire` is a gate: it runs reconcile (guide_reconcile.py) on the guide's ledger and exits 1, retiring nothing, while
any open row needs the guide (a handoff with no successor, an ended or blocked worker, an undelivered or inbox
report). `--force` retires anyway and writes those rows into the ledger's `## Handoff` table for the next guide;
`--check` only runs the gate. Either way it prints GUIDE_CHANGE, the one line to send each MANAGED worker.

`launch` starts a worker so that its marker is in place before its first tool call (agent-guard reads the marker to
tell a guide-managed session from any other). `claude --bg` picks its own session id (it ignores --session-id, and
--resume of an unknown id fails), so for a new session the marker is written the moment `claude --bg` prints the id,
while the worker's first model call is still in flight; with `--resume <id>` it is written before the command runs.
A resumed worker is named with its prefix like a new one, several flags glued into one argument are refused, and a
job that dies before init ("exit 1 before init") prints FAILED, not launched.

A guided worker is launched with AskUserQuestion denied (`--disallowedTools=AskUserQuestion` first in its claude
arguments, or added as the first value of the --disallowedTools / --disallowed-tools flag already there): a dialog in a
background worker waits for nobody. `--allow-ask` skips that for a session the user will drive; `--lean` also denies
Artifact, Workflow, SendFeedback and ReportFindings. A worker may start its own successor: `launch --successor-of <id>
--ledger <the guide's ledger>` writes <ledger folder>/successors/<new id8>.json (of, id, name, model, effort, by, at)
and, when the caller is not that ledger's guide, ends with the line "Now send your guide: HANDED OFF: successor ..."
for it to send; reconcile (guide_reconcile.py) shows a SUCCESSOR STARTED flag from the note until the row exists. It
warns, and starts anyway, when the prompt names no `uds:` socket or the folder is not one Claude Code trusts.

Before it starts anything, `launch` reads the machine's memory (guide_machine.py): free memory under 15% or swap over
90% (machine-guard's config.json thresholds, when it exists) refuses with exit 1 unless `--force`; under 30% free only
warns. Both name the closed sessions that still hold memory, largest first, as one `claude stop a && claude stop b`
line. `done <id>` prints `claude stop <id8>` for a closed session a live process still holds, and `done --closable`
one combined line for all of them: CLOSE changes the title, only `claude stop` frees the memory. The hook shows a
guide `machine: 🟡 ...` (🔴 when red) when the machine is yellow or red, from a 60-second cache
($CLAUDE_CONFIG_DIR/session-guide/machine.json); on red it also orders one PushNotification, at most every 30 minutes.

Every prompt of a live guide starts with "Now: <local date, time and zone>": a guide's own guess of the time drifts.

A guided worker (marker `guided`) keeps its own title with GUIDED_PREFIX in front (override:
SESSION_GUIDE_GUIDED_PREFIX), so the user can tell at a glance which sessions don't need them. The hook prefixes the
title the session has now and prints nothing once it is prefixed. Repeated prefixes collapse to one, and a title
still carrying the bare "(g) " of older versions is upgraded. A watched session (marker `watched`) gets WATCHED_PREFIX
the same way (override: SESSION_GUIDE_WATCHED_PREFIX), and so does an active one (marker `active`, ACTIVE_PREFIX,
override: SESSION_GUIDE_ACTIVE_PREFIX); `guided`, `watched` and `active` swap one prefix for another. `unguided`
(marker `unguided`) takes any of them off on the next prompt, after which the hook drops the marker. A guide or a
retired guide is never prefixed: all three refuse them, and `mark` replaces their markers.

sweep lists sessions whose transcript changed in the window and that have no row in the ledger's `## Sessions` table,
leaving out this session, closed sessions, guides and `claude -p` runs. On every prompt the hook gives a guide that
list as additionalContext, until each session has a row, so a new session can't slip by unasked. A session that has
had no word from the user for SESSION_GUIDE_NEW_SESSION_MINUTES (default 15; 0 = ask about every one, as before)
takes its default level: MANAGED for a guided marker, WATCHED for a watched one, else ACTIVE. The guide's hook (and
`sweep --defaults`) writes it: the marker (guided and watched kept, else active) and a Sessions row, padded to the table's width.
A session nobody manages that already ended (no row or an ACTIVE one; a `claude -p` job that failed) gets one look at
its final message: the hook lists it as "session-guide finished:" until `finished --reviewed` marks it
(guide_finished.py), so a prompt fired and forgotten is not missed. An ACTIVE session is still never messaged.
The hook also tells a guide how many MANAGED workers are working right now (`working` prints the same): their reports
queue behind any open dialog, so while one works the guide asks only what blocks someone, one question to a call.

A closed session (marker `done`, from `done <id>`: the guide closed a finished or obsolete worker) gets DONE_PREFIX in
place of the guided prefix (override: SESSION_GUIDE_DONE_PREFIX), the same way. `guided`, `watched`, `active` and `mark`
refuse it, so it is never orange, gray, blue or red again; `done` refuses a guide or a retired guide (retire a guide instead).
A session on a stream (`stream assign`, `launch --stream`; guide_streams.py, its docstring is the spec) has the stream's
icon right after its prefix: "🟧🟧 (g) 🏠 billing lead". A session on no stream keeps the same title as without streams.
The session-titles plugin answers the same hook events later and its title wins, so the prefix also goes into its
stored origin ($CLAUDE_CONFIG_DIR/session-titles/<session id>.json), whenever a marker is written and on every prompt:
then both hooks give the same title. Guides and retired guides get its `off` flag instead. No state file, no change.

Every MANAGED or WATCHED session has to settle: either it waits on the user (a row in the ledger's `## Waiting on ...`
table, whose Remind at says when to ask again; `sleep` moves it) or it is closed (`done`, which also removes that row).
settle lists the sessions quiet for --idle-hours that are neither, and the reminders that are due; the hook gives a guide
both on every prompt. A running session, and one whose reminder sleeps, is left alone. Quiet is the slow signal; the
fast one is reconcile (guide_reconcile.py, its docstring is the spec): a MANAGED or WATCHED row whose job ended more
than 3 minutes ago handed off with no successor row, is blocked with no Waiting row, or (MANAGED) just ended, and the
reports workers left in the ledger's inbox/ folder. The hook, `settle`, `mark` (first, before the audit) and `retire`
print it; `reconcile --ledger <path>` prints it for any ledger and never writes.

Decided work must not sit idle either: guide_audit.py (next to this script; its docstring is the spec) lists the Open
items and queue rows with no worker, the landings nobody verified and the sessions that never finished, ranked, 10
rows at a time. `mark` runs its full audit and prints the table, `settle` ends with it, `retire` refreshes its
STATE.md, the title shows its idle count, and the hook nags a guide whose idle items got no question to the user.

A question the guide owes the user ("ask this afternoon") is a reminder too: `waiting ask "<question>"` writes a row
keyed "owed question [<6 hex chars of the question>]" in the same table, due now or at --hours / --at, so a new guide's
`settle` finds it after a handoff. `sleep` and `unwait` take that key like a session id. `--closes <event>` (either
form, repeatable) appends a "· closes: …" tag that guide_audit.close_tagged() reads: once every event has happened
(the PR merged, the Results row satisfied, the ticket closed in a Decision or Results row, the session DONE) the next
audit removes the reminder and the hook says so. A due reminder that later rows already cover is listed as "likely
done" (the audit's covered() check) in place of the ask, in the hook and in `settle` alike. Whenever this script
writes a Waiting or Results row, or closes a Sessions row, it prints the open rows that share an id with it ("open
rows sharing ids: … Does this replace them?").

results: a finished deliverable the user asked for (a doc, a deck or slide, a review, a report, a release, a PR ready
for them) goes in the ledger's `## Results for you` table with `result`, and stays unanswered until `result-answer`
records the user's verdict: satisfied, change (the worker gets the change; a repeat `result` resets the row), drop, or
not-looked (asked again every --every hours, default 1, until answered). settle and the hook list the unanswered ones
like due reminders. `done` on the worker never removes the row: the deliverable, not the session, waits for the answer.

followups reads the ledger's dated lines from the last --days (a bullet takes the date above it) and what the ledger's
sessions said in their transcripts since then, and lists every PR (#N, or a /pull/N link) and version (vX.Y.Z) a clause
says is ON PROD, on staging, deployed, merged, or (versions only) tagged, released or pushed, unless a "not yet", "once",
"asked" or the like comes just before. Anything with a row in the ledger's `## Verifications` table is left out, except
a "not-exercised" row whose Re-check time has come, which is listed to re-check. The review's cadence is
SESSION_GUIDE_FOLLOWUP_HOURS (default 24, 0 turns it off): `followups --reviewed` writes "Last review:" in that
section, and until the next one is due the hook stays quiet; when it is due and the ledger alone shows something, the
hook tells the guide. `verification` writes or updates the row for a thing (keyed by its first PR or version).

--session (and the <id> of retire / guided / watched / unguided) defaults to $CLAUDE_CODE_SESSION_ID and may be an id
prefix.
Python 3 stdlib only.
"""
import argparse
import calendar
import copy
import glob
import json
import os
import re
import socket
import sys
import time

TITLE = ("\U0001f7e5\U0001f7e5 Sessions Manager [{id}] \u00b7 {slug} ({working} working{needs_note}{review_note}{background_note}"
         " \u00b7 {managed} managed \u00b7 {watched} watched"
         " \u00b7 {active} active \u00b7 {new} new{idle_note}{held_note}) \U0001f7e5\U0001f7e5")
RETIRED_TITLE = ("\U0001f39f\ufe0f\U0001f39f\ufe0f Sessions Manager [{id}] (retired)"
                 " \U0001f39f\ufe0f\U0001f39f\ufe0f")
GUIDED_PREFIX = "\U0001f7e7\U0001f7e7 (g) "
WATCHED_PREFIX = "\u2b1c\u2b1c "
ACTIVE_PREFIX = "\U0001f7e6\U0001f7e6 "
DONE_PREFIX = "\u2705 "
RETIRED = "retired"  # marker content for a retired guide, in place of a ledger path
GUIDED, UNGUIDED = "guided", "unguided"  # marker content for a MANAGED worker, and for one that just left
WATCHED, ACTIVE = "watched", "active"  # marker content for a WATCHED session and for an ACTIVE one
WORKER_MARKERS = (GUIDED, WATCHED, ACTIVE, UNGUIDED)
DONE = "done"  # marker content for a session the guide closed
AGENTS_TIMEOUT = 2  # seconds for `claude agents --json` in the title's live counts (less when the hook has less left)
PASSIVE_TASKS = ("monitor", "artifact_watch")  # in-flight task kinds that wait passively: not background work
LAUNCH_SETTLE_SECONDS = 3  # how long `launch` watches a new job for "exit 1 before init" (SESSION_GUIDE_LAUNCH_SETTLE)
WORKING_QUIET_SECONDS = 120  # an interactive session whose transcript changed this recently is working
IDLE_HOURS = 2  # a MANAGED or WATCHED session quiet this long has to settle
SLEEP_HOURS = (1, 2, 8, 12, 24, 48)  # the periods the guide offers; `sleep` takes any positive number
SLEEP_DEFAULT_HOURS = 2  # `sleep` with no hours (SESSION_GUIDE_SLEEP_HOURS)
# A session with no row gets its default level after this long (SESSION_GUIDE_NEW_SESSION_MINUTES, 0 = off).
NEW_SESSION_MINUTES = 15
LEAN_DENIED = ("Artifact", "Workflow", "SendFeedback", "ReportFindings")  # `launch --lean` denies these too
TIME_FORMAT = "%Y-%m-%d %H:%M"  # Asked and Remind at: local time
WAITING_TABLE = ["| Session [id6] | What the user needs to do | Asked | Remind at |\n", "|---|---|---|---|\n"]
OWED = "owed question"  # first cell of a waiting row for a question the guide owes the user, then "[<hash6>]"
RESULTS_SECTION = "## Results for you"
RESULTS_TABLE = ["| Deliverable | Link | Delivered | Asked | Answer |\n", "|---|---|---|---|---|\n"]
ANSWERS = ("satisfied", "change", "drop", "not-looked")
# A deliverable that is not yet where the user will use it: a branch, a draft or open PR, a local commit, a localhost
# page. `result-answer ... satisfied` on such a row says so, and guide_audit's `unlanded` check looks for the same words.
LANDING_WORDS = re.compile(r"\b(?:pushed|no pr|draft (?:pr|pull)|(?:as|in|is) (?:a )?draft|nothing (?:was )?merged|"
                           r"not merged|no merge|local[- ]only|localhost|side branch|local commit|not pushed)\b|file://",
                           re.I)
LANDING_HINT = re.compile(r"\bbranch\b|\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b|127\.0\.0\.1|\bdraft\b|\blocal\b", re.I)
RESULT_HOURS = 1  # "haven't looked yet": ask again this often, unless the user picks another cadence
UNANSWERED = "\u2014"  # the Answer cell until the user answers
ASK_AGAIN = re.compile(r"ask again (\d{4}-\d\d-\d\d \d\d:\d\d)(?: \(every ([\d.]+) h\))?")
# What the outgoing guide sends each MANAGED worker, word for word: reports never stop going to the socket.
GUIDE_CHANGE = "Guide changing. Keep sending to this socket; the old guide forwards until the new one introduces itself."
HELD_GB = 1.0  # the title shows what closed sessions still hold above this many GB (SESSION_GUIDE_HELD_GB)
HANDOFF_SECTION = "## Handoff"
HANDOFF_TABLE = ["| Session [id6] | Kind | What is open | Written |\n", "|---|---|---|---|\n"]


def config_dir():
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")


def marker(session_id):
    return os.path.join(config_dir(), "session-guide", "guides", session_id)


def resolve_session(given):
    """A full session id from `given` (an id or id prefix), or this session's own id when no id was passed at all.

    An empty id (say, from a failed lookup) is an error, never this session. A prefix is looked up in every project
    folder, worktree folders included, since a worker that ran EnterWorktree keeps its transcript there.
    """
    sid = (os.environ.get("CLAUDE_CODE_SESSION_ID", "") if given is None else given).strip()
    if not sid:
        raise SystemExit("empty session id" if given is not None else "no session id: pass one")
    hits = {os.path.basename(p)[:-6] for p in glob.glob(os.path.join(config_dir(), "projects", "*", sid + "*.jsonl"))}
    if len(sid) == 36:
        return sid
    if not hits:
        raise SystemExit("no session starts with %s: check the id (peek.py lists them)" % sid)
    if len(hits) != 1:
        raise SystemExit("session %s matches %d sessions; pass the full id" % (sid, len(hits)))
    return hits.pop()


def row_id(cell):
    """The id6 (or longer) in a Sessions row's first cell, as `[3fa9c1]`: its first 6 characters, or None."""
    ids = re.findall(r"\[([0-9a-fA-F]{6,36})\]", cell)
    return ids[-1][:6].lower() if ids else None


def closed_ids():
    """The first 6 characters of every session whose marker says `done`."""
    found = set()
    for path in glob.glob(os.path.join(config_dir(), "session-guide", "guides", "*")):
        try:
            if open(path).read().strip() == DONE:
                found.add(os.path.basename(path)[:6].lower())
        except OSError:
            pass
    return found


def counts(ledger, session_id=""):
    """{managed, watched, active, new, tracked} from the ledger, or None when it has no ## Sessions table.

    managed / watched / active count the Sessions table's rows by Level; new is the live count from untracked();
    tracked is managed + watched. A row whose session is closed (marker `done`) doesn't count, and a session named by
    several rows counts once, at the topmost row's Level. A row with no [id] always counts. An ACTIVE row counts only
    while its session runs: a live process holds it and its job, if it has one, is not `done`. The guide never closes
    an ACTIVE session (it is not the guide's), so one that ended would otherwise count for ever.
    """
    managed = watched = active = 0
    in_sessions, seen = False, False
    closed, named, live = closed_ids(), set(), None
    for line in open(ledger, errors="replace"):
        if line.startswith("## "):
            in_sessions = line.strip() == "## Sessions"
            continue
        if not in_sessions or not line.lstrip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 2:
            continue
        seen = True
        rid = row_id(cells[0])
        if rid and (rid in closed or rid in named):
            continue
        named.add(rid)
        level = cells[1].split()[0] if cells[1] else ""
        managed += level == "MANAGED"
        watched += level == "WATCHED"
        if level == "ACTIVE":
            live = live_session_ids() if live is None else live
            sid = next((s for s in live if s.startswith(rid)), None) if rid else None
            active += not rid or (sid is not None and job_state(sid) != "done")
    if not seen:
        return None
    idle, oldest = idle_counts(ledger)
    live = job_buckets()
    return dict(live, needs_note=" \u00b7 %d need you" % live["needs"] if live["needs"] else "",
                review_note=" \u00b7 %d to review" % live["review"] if live["review"] else "",
                background_note=" \u00b7 %d in background" % live["background"] if live["background"] else "",
                managed=managed, watched=watched, active=active, new=len(untracked(ledger, session_id)),
                tracked=managed + watched, idle=idle, oldest=oldest,
                idle_note=" \u00b7 %d idle %s" % (idle, oldest) if idle else "")


def audit_module():
    """guide_audit, which lives next to this script and imports it back; None when it can't be loaded."""
    try:
        sys.modules.setdefault("guide_title", sys.modules[__name__])
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import guide_audit
        return guide_audit
    except Exception:
        return None


def reconcile_module():
    """guide_reconcile, which lives next to this script and imports it back; None when it can't be loaded."""
    try:
        sys.modules.setdefault("guide_title", sys.modules[__name__])
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import guide_reconcile
        return guide_reconcile
    except Exception:
        return None


def claims_module():
    """guide_claims (merge and run claims), next to this script; None when it can't be loaded."""
    try:
        sys.modules.setdefault("guide_title", sys.modules[__name__])
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import guide_claims
        return guide_claims
    except Exception:
        return None


def archive_module():
    """guide_archive (move a ledger's old lines and closed rows out), next to this script; None when it can't be loaded."""
    try:
        sys.modules.setdefault("guide_title", sys.modules[__name__])
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import guide_archive
        return guide_archive
    except Exception:
        return None


def streams_module():
    """guide_streams (streams and their icons), next to this script; None when it can't be loaded."""
    try:
        sys.modules.setdefault("guide_title", sys.modules[__name__])
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import guide_streams
        return guide_streams
    except Exception:
        return None


def grants_module():
    """guide_grants (standing grants), next to this script; None when it can't be loaded."""
    try:
        sys.modules.setdefault("guide_title", sys.modules[__name__])
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import guide_grants
        return guide_grants
    except Exception:
        return None


def away_module():
    """guide_away (away mode), next to this script; None when it can't be loaded."""
    try:
        sys.modules.setdefault("guide_title", sys.modules[__name__])
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import guide_away
        return guide_away
    except Exception:
        return None


def machine_module():
    """guide_machine (memory, process trees, closed sessions that still hold them), next to this script; None when it
    can't be loaded."""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import guide_machine
        return guide_machine
    except Exception:
        return None


def needs_module():
    """guide_needs (when needs-input items go into the interview), next to this script; None when it can't be loaded."""
    try:
        sys.modules.setdefault("guide_title", sys.modules[__name__])
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import guide_needs
        return guide_needs
    except Exception:
        return None


def needs_rows(ledger, session_id="", settling=None):
    """The due Waiting rows the guide would ask about: settle_status's due rows of open sessions and owed questions
    (`settling` when the caller has it), without the ones a later ledger row already covers (split_due)."""
    settling = settling or settle_status(ledger, session_id)
    return split_due(settling["due"], reminder_notes(ledger))[0]


def needs_sentence(ledger, rows, prompt=None, count=False):
    """The workers line's 'open the interview now' part: overdue needs-input items among `rows` (needs_rows; counting
    this turn when `count`) or a typed prompt that asks for the interview; "" on any error (fail open)."""
    try:
        needs = needs_module()
        items = needs.tick(ledger, rows) if count else needs.overdue(ledger, rows)
        return needs.sentence(items, needs.asked_for(prompt))
    except (Exception, SystemExit):
        return ""


def away_context(ledger, prompt=None, event="UserPromptSubmit"):
    """(the hook's away line or None, away now); (None, False) on any error."""
    try:
        return away_module().context(ledger, prompt, event)
    except (Exception, SystemExit):  # fail open, also when a writer refuses an unreadable ledger
        return None, False


def away_lines(ledger):
    """STATE.md's Away mode section, or []."""
    try:
        return away_module().state_lines(ledger)
    except Exception:
        return []


def with_icon(ledger, text, *more):
    """`text` with its stream's icon in front, for a line that is shown (never for a cell that is stored)."""
    try:
        return streams_module().shown(ledger, text, *more)
    except Exception:  # an icon is never worth an error
        return text


def without_icon(ledger, text):
    """`text` without a stream icon in front, for a cell whose key is made from its text."""
    try:
        return streams_module().unmarked(ledger, text)
    except Exception:
        return text


def streams_context(ledger):
    try:
        return streams_module().context(ledger)
    except Exception:  # fail open
        return None


def stream_lines(ledger):
    """STATE.md's Streams section, or []."""
    try:
        return streams_module().state_lines(ledger)
    except Exception:
        return []


def claims_context(ledger):
    try:
        lines = claims_module().hook_lines(ledger)
    except Exception:  # fail open, like the rest of the hook
        return None
    return "session-guide claims:\n%s" % "\n".join("- " + l for l in lines) if lines else None


def reminder_notes(ledger):
    """{id6: note} from the last audit for the due reminders: "likely done: …" (later rows cover it: confirm, don't
    ask) or "checked <date>: still open because …" (ask, with this). {} when there is no audit."""
    try:
        return audit_module().reminder_checks(ledger) or {}
    except Exception:
        return {}


def split_due(rows, notes):
    """(to ask, likely done) of the due reminders; each row gets its audit note as `note`."""
    ask, covered = [], []
    for row in rows:
        note = (notes.get(row["id"]) or "").strip()
        (covered if note.startswith("likely done") else ask).append(dict(row, note=note))
    return ask, covered


def shared_note(ledger, text, key=None):
    """Print which open rows share an id with a row just written, so the guide closes the ones it replaces."""
    try:
        keys = audit_module().shared_ids(ledger, text, exclude=tuple(k for k in (key,) if k))
    except Exception:
        return
    if keys:
        print("open rows sharing ids: %s. Does this replace them?" % ", ".join(keys))


CLOSES_VALUE = re.compile(r"^(?:pr:#?\d{1,6}|result:[\w-]{6,64}|ticket:[A-Za-z][A-Za-z0-9]{0,9}-\d{1,6}|"
                          r"session:[0-9a-fA-F]{6,36})$")


def closes_tag(values):
    """The ` · closes: …` tag guide_audit.close_tagged() reads, from --closes values; "" for none."""
    values = [v.strip() for v in values or [] if v.strip()]
    bad = [v for v in values if not CLOSES_VALUE.match(v)]
    if bad:
        raise SystemExit("--closes takes pr:#N, result:<artifact id>, ticket:<ID> or session:<id8>, not %s"
                         % ", ".join(map(repr, bad)))
    return " · closes: " + " ".join(values) if values else ""


def finished_module():
    """guide_finished (sessions that ended with nobody managing them), next to this script; None when it can't load."""
    try:
        sys.modules.setdefault("guide_title", sys.modules[__name__])
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import guide_finished
        return guide_finished
    except Exception:
        return None


def finished_context(ledger, me=""):
    module = finished_module()
    return module.context(ledger, me, "python3 " + os.path.abspath(__file__)) if module else None


def reconcile_lines(ledger, me="", strict=False):
    """(flags, one line each) from reconcile. ([], []) when it fails, since it must never break a prompt; `strict`
    (the retire gate) raises instead, so a failure never reads as "nothing open"."""
    try:
        module = reconcile_module()
        if module is None:
            raise RuntimeError("guide_reconcile.py could not be loaded from %s" % os.path.dirname(os.path.abspath(__file__)))
        flags = module.reconcile(ledger, me=me)
        return flags, [module.describe(f, "python3 " + os.path.abspath(__file__)) for f in flags]
    except Exception:
        if strict:
            raise
        return [], []


def reconcile_context(ledger, me=""):
    flags, lines = reconcile_lines(ledger, me)
    if not lines:
        return None
    return ("session-guide reconcile: %d ledger row(s) disagree with their sessions' real state. Act on these first, "
            "in this turn; each line comes back on every prompt until its row changes:\n%s"
            % (len(lines), "\n".join("- " + l for l in lines)))


def now_line():
    return time.strftime("Now: %a %Y-%m-%d %H:%M %Z (UTC%z). Use this, never a guess, for every time you write.")


def idle_counts(ledger):
    """(how many decided items sit idle, the oldest one's age as "9h" / "4d") from the last audit; (0, "") with none."""
    try:
        found = audit_module().cached(ledger)
        age = found.get("oldest")
        return found.get("idle", 0), "" if age is None else "%dh" % (age // 3600) if age < 36 * 3600 else "%dd" % (age // 86400)
    except Exception:
        return 0, ""


def audit_context(ledger):
    try:
        return audit_module().hook_context(ledger)
    except Exception:  # fail open, like the rest of the hook
        return None


def refresh_audit(ledger, full=False):
    """Run the audit (quick unless `full`), which rewrites STATE.md, and return its one-line summary, or None."""
    try:
        module = audit_module()
        queues = (module.load_state(ledger).get("quick") or {}).get("queues") or ()
        found = module.run(ledger, full=full, queues=queues)
        if not found["rows"] and not found["counts"]["stale"]:
            return None  # nothing idle, unverified or stuck: say nothing
        return module.summary(found), module.render(found), module.state_paths(ledger)[1]
    except Exception:
        return None


def iso_epoch(text):
    """Epoch of an ISO time such as 2026-11-19T15:59:55.617Z (UTC), or None (also for a non-string)."""
    try:
        return calendar.timegm(time.strptime(str(text)[:19], "%Y-%m-%dT%H:%M:%S"))
    except (ValueError, TypeError):
        return None


def transcript_facts(path):
    """(entrypoint, latest title, started) of a transcript, from its first lines and its last 256 KB. `started` is the
    epoch of the first "timestamp" in its first lines, else the file's birth (ctime where there is none)."""
    entrypoint, title, started = "", "", None
    with open(path, "rb") as f:
        for _ in range(40):
            line = f.readline()
            found = re.search(rb'"entrypoint":\s*"([^"]+)"', line)
            entrypoint = entrypoint or (found.group(1).decode(errors="replace") if found else "")
            found = re.search(rb'"timestamp":\s*"([^"]+)"', line)
            started = started or (iso_epoch(found.group(1).decode(errors="replace")) if found else None)
            if (entrypoint and started) or not line:
                break
        f.seek(0, os.SEEK_END)
        f.seek(max(0, f.tell() - 256 * 1024))
        for line in f.read().splitlines():
            if b'"customTitle"' in line:
                try:
                    title = json.loads(line).get("customTitle") or title
                except ValueError:  # the cut-off first line of the tail
                    pass
    if started is None:
        stat = os.stat(path)
        started = getattr(stat, "st_birthtime", None) or stat.st_ctime
    return entrypoint, title, started


def untracked(ledger, session_id="", hours=12):
    """[{id, age, title, started, marker}], newest first: recently active sessions with no row in the ledger's
    ## Sessions table. `started` is an epoch; `marker` is the session's marker content, or None."""
    known, in_sessions = set(), False
    for line in open(ledger, errors="replace"):
        if line.startswith("## "):
            in_sessions = line.strip() == "## Sessions"
        elif in_sessions:
            known.update(re.findall(r"\b[0-9a-f]{6,8}\b", line))
    now, found = time.time(), []
    for path in glob.glob(os.path.join(config_dir(), "projects", "*", "*.jsonl")):
        try:
            age = now - os.path.getmtime(path)
            sid = os.path.basename(path)[:-6]
            if (age > hours * 3600 or sid == session_id or not os.path.getsize(path)
                    or any(sid.startswith(k) for k in known)):
                continue
            content = marker_content(sid)
            if guide_or_closed(content):
                continue
            entrypoint, title, started = transcript_facts(path)
            if not entrypoint.startswith("sdk"):  # `claude -p` runs are scripts, not sessions to manage
                found.append(dict(id=sid, age=age, title=title, started=started, marker=content))
        except OSError:  # a transcript removed while we read
            continue
    return sorted(found, key=lambda s: s["age"])


def describe(session):
    note = ", marked %s" % {GUIDED: "guided", WATCHED: "watched"}[session["marker"]] \
        if session["marker"] in (GUIDED, WATCHED) else ""
    return "'%s' [%s], active %dm ago%s" % (
        session["title"] or "no title yet", session["id"][:8], session["age"] // 60, note)


def env_number(name, default):
    """A non-negative number from the environment variable `name`, or `default` when it is unset or not a number."""
    try:
        return max(0.0, float(os.environ.get(name, default)))
    except ValueError:
        return float(default)


def new_session_minutes():
    """How long a session with no row waits for the user's word before it takes its default level; 0 = never."""
    try:
        return max(0.0, float(os.environ.get("SESSION_GUIDE_NEW_SESSION_MINUTES", NEW_SESSION_MINUTES)))
    except ValueError:
        return float(NEW_SESSION_MINUTES)


def default_level(session):
    """The Level an unanswered new session takes: MANAGED for a guided marker, WATCHED for watched, else ACTIVE."""
    return {GUIDED: "MANAGED", WATCHED: "WATCHED"}.get(session["marker"], "ACTIVE")


def default_marker(session):
    """The marker an unanswered new session takes: the one it has when guided or watched, else active."""
    return session["marker"] if session["marker"] in (GUIDED, WATCHED) else ACTIVE


def default_at(session, minutes):
    return session["started"] + minutes * 60


def working_workers(ledger, session_id=""):
    """[{id, session}] of the MANAGED Sessions rows (not closed, not this session) with a live process that is
    working: job state `working`; job state `done` with a background task in flight (background_busy: it is between
    task notifications and will report again); or, for an interactive session with no job folder, a transcript that
    changed in the last WORKING_QUIET_SECONDS. Their reports queue behind any dialog the guide opens. `session` is the row's first
    cell."""
    found, closed = [], closed_ids()
    for rid, (level, cell) in session_levels(ledger).items():
        seen = last_write(rid) if level == "MANAGED" and rid not in closed and rid != session_id[:6].lower() else None
        info = job_info(seen[0]) if seen else {}
        state = info.get("state") or ""
        if seen and (job_busy(info) or (not state and seen[1] < WORKING_QUIET_SECONDS)) and session_alive(seen[0]):
            found.append(dict(id=rid, session=cell))
    return found


def workers_sentence(ledger, working, away=False, needs=""):
    """The hook's line on the workers running now (and the full-interview line when none is). While the user is away
    there is no interview: the line only names the workers. `needs` (needs_sentence) is added while workers work."""
    if away:
        named = ", ".join(with_icon(ledger, w["session"]) for w in working[:6]) or "none"
        return ("session-guide workers: %d MANAGED worker(s) working right now (%s). The user is away: act on every "
                "worker message and relay first, and ask nothing." % (len(working), named))
    if not working:
        return ("session-guide workers: no MANAGED worker is working right now, so the full interview (up to 4 "
                "questions a call) holds nobody up.")
    named = ", ".join(with_icon(ledger, w["session"]) for w in working[:6])
    named += ", and %d more" % (len(working) - 6) if len(working) > 6 else ""
    return ("session-guide workers: %d MANAGED worker(s) working right now (%s). Their reports queue while a dialog is "
            "open. This turn: act on every worker message and relay first; put only a question that a worker or the "
            "user's own next step is blocked on in AskUserQuestion, ONE question in the call; every other question "
            "goes in your text under **Needs you now**, with a last line `needs input: <what>` and a `waiting ask` "
            "row, and into a dialog once no worker is working, or sooner when this line says to open the interview "
            "now." % (len(working), named) + needs)


def sweep_context(found, minutes, defaulted=()):
    """The hook's sweep paragraphs for the sessions with no row. With `minutes` > 0 the hook has already defaulted the
    ones past the default (`defaulted`: [(session, level)], see default_new) and the younger ones are only named; with 0
    the guide asks about all of them."""
    out = []
    if defaulted:
        shown = ["- '%s' [%s] -> %s" % (s["title"] or "no title yet", s["id"][:8], level) for s, level in defaulted[:8]]
        shown += ["- and %d more" % (len(defaulted) - 8)] * (len(defaulted) > 8)
        out.append("session-guide sweep: %d session(s) had no row for %g min and took their default level (rows "
                   "written, markers set):\n%s\nTell the user in ONE text line, ask nothing. A level the user names "
                   "wins: run `guided` / `watched` / `unguided` on it and edit its row."
                   % (len(defaulted), minutes, "\n".join(shown)))
    if not found:
        return out
    script, now = os.path.abspath(__file__), time.time()

    def lines(rows, at=False):
        shown = ["- " + describe(s) + (", %s at %s" % (default_level(s), time.strftime("%H:%M", time.localtime(
            default_at(s, minutes)))) if at else "") for s in rows[:8]]
        return "\n".join(shown + ["- and %d more" % (len(rows) - 8)] * (len(rows) > 8))

    head = ("session-guide sweep: %d session(s) active in the last 12 h have no row in the ledger's Sessions table:\n"
            "%s\n")
    if minutes <= 0:
        return [head % (len(found), lines(found)) +
                "Run `python3 %s active <id>` on each one not marked guided or watched, then ask about them in this "
                "turn with AskUserQuestion (Manage / Watch / Leave active / Ignore), and give each a row at the level "
                "the user picks." % script]
    past = [s for s in found if now >= default_at(s, minutes)]
    young = [s for s in found if s not in past]
    if past:
        out.append(head % (len(past), lines(past)) +
                   "Past the default (%g min): run `python3 %s sweep --defaults`: each gets its default level and a "
                   "row; tell the user in ONE text line, ask nothing. A level the user names wins." % (minutes, script))
    if young:
        out.append(head % (len(young), lines(young, at=True)) +
                   "Each takes its default level at the time shown unless the user says otherwise: name them in your "
                   "text, ask nothing.")
    return out


def health_context():
    """The machine's health line (and, when red, the PushNotification order) for a guide's prompt; "" when the machine
    is green or unreadable. Reads the 60-second cache, so the hook stays fast."""
    try:
        machine = machine_module()
        return machine.health_context(config_dir(), machine.snapshot(config_dir(), live_sessions()))
    except Exception:
        return ""


def guide_context(session_id, prompt=None, event="UserPromptSubmit"):
    """What a guide should hear on this prompt: the sessions it hasn't asked about, the ones whose rows are DONE but
    are still marked, and the closed ones a running process keeps at their old title. None when there are none.

    Closed sessions whose process has ended are renamed here too, so a guide's prompts finish what `done` couldn't."""
    content = marker_content(session_id)
    if not content or content in WORKER_MARKERS + (RETIRED, DONE):
        return None
    ledger = os.path.expanduser(content)
    if not os.path.isfile(ledger) or not any(l.strip() == "## Sessions" for l in open(ledger, errors="replace")):
        return None  # no ledger to guide by: fail open, say nothing
    parts = [now_line()]  # the clock, away mode and reconcile first: nothing that can call gh comes before them
    away, away_now = away_context(ledger, prompt, event)
    if away:
        parts.append(away)
    reconciled = reconcile_context(ledger, session_id)
    if reconciled:
        parts.append(reconciled)
    working = working_workers(ledger, session_id)
    parts.append(workers_sentence(ledger, working, away_now))
    workers_at = len(parts) - 1  # it gains the needs-input part once the audit has settled the due reminders
    health = health_context()
    if health:
        parts.append(health)
    streams = streams_context(ledger)  # small local files
    if streams:
        parts.append(streams)
    late = []
    # The audit closes rows whose closes: tag happened and checks the due reminders, so it runs before settle; it
    # (and claims, below) may ask gh, so each runs within what is left of the hook's time.
    audit = in_time(audit_context, ledger, late=late, name="audit")
    found, shut, held = untracked(ledger, session_id), closable(ledger), settle_closed()
    settling = settle_status(ledger, session_id)
    if working and not away_now:
        parts[workers_at] = workers_sentence(ledger, working, needs=needs_sentence(
            ledger, needs_rows(ledger, settling=settling), prompt, count=event == "UserPromptSubmit"))
    if held:
        parts.append("session-guide sweep: %d closed session(s) still have a running process, so their titles stay "
                     "orange until a prompt reaches them. SendMessage each the CLOSE message: %s. Then, in the same "
                     "turn, stop each one, in a Bash call of its own: %s"
                     % (len(held), ", ".join(s[:8] for s in held), " && ".join("claude stop " + s[:8] for s in held)))
    found, defaulted = default_new(ledger, found)
    parts.extend(sweep_context(found, new_session_minutes(), defaulted))
    finished = periodic(ledger, "finished", finished_context, ledger, session_id, late=late)
    if finished:
        parts.append(finished)
    if shut:
        parts.append("session-guide sweep: %d session(s) have only DONE rows in the ledger but are still marked, so "
                     "their titles stay orange. Run `python3 %s done --closable` to close them all: %s"
                     % (len(shut), os.path.abspath(__file__), ", ".join(s[:8] for s in shut)))
    if settling["unsettled"]:
        rows = settling["unsettled"]
        lines = ["- " + describe_unsettled(s, ledger) for s in rows[:8]] + ["- and %d more" % (len(rows) - 8)] * (len(rows) > 8)
        parts.append("session-guide settle: %d session(s) have gone quiet and aren't settled:\n%s\n"
                     "Peek each. Finished, nothing left on it or its subject: close it (`python3 %s done <id>`; ask the "
                     "user first if it is WATCHED or you aren't sure). Still needs the user: `python3 %s waiting <id> "
                     "\"<exact action, full link or command>\"`. More work for it: send it the next step."
                     % (len(rows), "\n".join(lines), os.path.abspath(__file__), os.path.abspath(__file__)))
    ask, covered = split_due(settling["due"], reminder_notes(ledger))
    if covered:
        lines = ["- %s: %s -> %s" % (with_icon(ledger, r["session"], r["what"]), r["what"], r["note"])
                 for r in covered[:8]]
        lines += ["- and %d more" % (len(covered) - 8)] * (len(covered) > 8)
        parts.append("session-guide settle: %d due reminder(s) look done already; later ledger rows cover them. Do not "
                     "ask the user: confirm each from its evidence, then close it as its line says:\n%s"
                     % (len(covered), "\n".join(lines)))
    if ask:
        rows = ask
        lines = ["- %s: %s (asked %s)%s" % (with_icon(ledger, r["session"], r["what"]), r["what"], r["asked"],
                                            "; " + r["note"] if r["note"] else "") for r in rows[:8]]
        lines += ["- and %d more" % (len(rows) - 8)] * (len(rows) > 8)
        parts.append("session-guide settle: %d reminder(s) due:\n%s\n"
                     "Check each still applies (peek, PR state). Then ONE multi-select question for the round "
                     "(\"Tick what is settled\"), one option per item, repeating the full action: \"Done: <action>\". "
                     "Ticked: verify it, then close the session (`python3 %s done <id>`) or `python3 %s unwait <id>`. "
                     "Not ticked: `python3 %s sleep --due` puts every one of them off by the default, with no second "
                     "question (if some were not shown, only the shown, unticked ones, one by one with `sleep <id>`). "
                     "Change it / Drop it come as the user's own words. While workers are working, this list "
                     "goes in your text, not a dialog. Afterwards keep a wake scheduled for the next reminder that "
                     "`settle` prints: over 60 minutes away, a one-shot CronCreate rather than chained wakeups."
                     % (len(rows), "\n".join(lines), os.path.abspath(__file__), os.path.abspath(__file__),
                        os.path.abspath(__file__)))
    results = results_status(ledger)["due"]
    if results:
        lines = ["- " + describe_result(r, ledger) for r in results[:8]] + ["- and %d more" % (len(results) - 8)] * (len(results) > 8)
        parts.append("session-guide results: %d finished deliverable(s) have no verdict from the user:\n%s\n"
                     "List each under **Results for you** with its link and one line on the result. Put them in the "
                     "round's ONE multi-select question (\"Tick what is settled\", option \"Satisfied: <deliverable>\"). "
                     "Ticked: `python3 %s result-answer \"<deliverable>\" satisfied`. Not ticked: `python3 %s "
                     "results-defer` asks again at each row's own cadence (no second question, and no verdict "
                     "written); if some were not shown, only the shown, unticked ones, one by one: `result-answer "
                     "<it> not-looked`. Change it / Drop it come as the user's own words: `result-answer ... "
                     "change|drop`. "
                     "While workers are working, this list goes in your text, not a dialog. A deliverable is DONE, "
                     "and its stream's loose ends close, only on the user's Satisfied."
                     % (len(results), "\n".join(lines), os.path.abspath(__file__), os.path.abspath(__file__)))
    due = followup_due(ledger)
    if due:
        last = last_review(ledger)
        parts.append("session-guide follow-ups: the review of recent fixes and deployments is due (last review %s), "
                     "and the ledger alone shows %d with no verification recorded. When nothing more urgent is in this "
                     "turn, run `python3 %s followups` and follow SKILL §7 Follow-ups: propose a read-only 'verify "
                     "<thing>' session for each in the interview, record each with `verification`, and stamp the "
                     "review with `followups --reviewed`."
                     % (time.strftime(TIME_FORMAT, time.localtime(last)) if last else "never", due,
                        os.path.abspath(__file__)))
    claims = periodic(ledger, "claims", claims_context, ledger, late=late)
    if claims:
        parts.append(claims)
    if audit:
        parts.append(audit)
    if late:
        parts.append("session-guide: the %s check ran past this prompt's time budget (%g s) and was skipped; it runs "
                     "again on the next prompt." % (" and ".join(late), hook_seconds()))
    return "\n".join(parts)


HOOK_SECONDS = 6.0  # what the hook may spend in all (its timeout is 10 s): SESSION_GUIDE_HOOK_SECONDS
CHECK_MINUTES = 5.0  # the claims and finished checks run at most this often, in the hook: SESSION_GUIDE_HOOK_CHECK_MINUTES
HOOK_STARTED = [None]  # when cmd_hook began; None outside the hook (no deadline)


def hook_seconds():
    try:
        return float(os.environ.get("SESSION_GUIDE_HOOK_SECONDS", HOOK_SECONDS))
    except ValueError:
        return HOOK_SECONDS


def hook_left():
    """Seconds left of the hook's budget; None outside the hook (no deadline)."""
    return None if HOOK_STARTED[0] is None else HOOK_STARTED[0] + hook_seconds() - time.time()


def in_time(fn, *args, **kw):
    """fn(*args) when it returns within what is left of the hook's time, else None (its name goes into `late`).
    Outside the hook it simply runs. An exception is None too: a slow or broken gh check never costs the prompt the
    lines already made."""
    late, name = kw.pop("late", None), kw.pop("name", getattr(fn, "__name__", "check"))
    if HOOK_STARTED[0] is None:
        try:
            return fn(*args)
        except Exception:
            return None
    left = hook_left()
    box = []

    def run():
        try:
            box.append(fn(*args))
        except Exception:
            box.append(None)
    import threading
    worker = threading.Thread(target=run)
    worker.daemon = True  # a check still running when the hook answers dies with the process
    worker.start()
    worker.join(max(0.0, left))
    if not box:
        if late is not None:
            late.append(name)
        return None
    return box[0]


def check_minutes():
    try:
        return max(0.0, float(os.environ.get("SESSION_GUIDE_HOOK_CHECK_MINUTES", CHECK_MINUTES)))
    except ValueError:
        return CHECK_MINUTES


def checks_path(ledger):
    return os.path.join(os.path.dirname(os.path.abspath(ledger)), "hook-checks.json")


def periodic(ledger, name, fn, *args, **kw):
    """in_time(fn, *args) for the hook's slower checks (claims, finished): skipped (None) when the same check last ran
    to its end less than check_minutes() ago, so a burst of prompts pays for it once. The time is kept in
    hook-checks.json next to the ledger. A check that ran out of time is not marked, so the next prompt retries it.
    Outside the hook (no deadline) it always runs."""
    if HOOK_STARTED[0] is None or check_minutes() <= 0:
        return in_time(fn, *args, name=name, **kw)
    try:
        with open(checks_path(ledger)) as f:
            stamps = json.load(f)
        stamps = stamps if isinstance(stamps, dict) else {}
    except (OSError, ValueError):
        stamps = {}
    now = time.time()
    if 0 <= now - float(stamps.get(name) or 0) < check_minutes() * 60:
        return None
    late = kw.get("late")
    before = len(late) if late is not None else 0
    found = in_time(fn, *args, name=name, **kw)
    if late is None or len(late) == before:
        stamps[name] = now
        try:
            tmp = "%s.%d.tmp" % (checks_path(ledger), os.getpid())
            with open(tmp, "w") as f:
                json.dump(stamps, f)
            os.replace(tmp, checks_path(ledger))
        except OSError:
            pass
    return found


def start_watchdog():
    """A hook that overruns is killed by Claude Code at its 10 s timeout, which the user sees as an error on every
    prompt. This timer ends the process quietly (exit 0, no output) 1.5 s after the hook's own budget, well before that."""
    import threading

    def stop():
        os._exit(0)
    timer = threading.Timer(hook_seconds() + 1.5, stop)
    timer.daemon = True
    timer.start()
    return timer


def gh_budget():
    """Give this process one overall gh budget (guide_gh.set_budget: SESSION_GUIDE_GH_BUDGET, default 3 s), so the
    audit's and the claims' gh calls can't run the hook past its timeout. Ignored when guide_gh or set_budget is
    missing."""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import guide_gh
        guide_gh.set_budget()
    except Exception:
        pass


def forward_path(session_id):
    """Where `retire` notes a retired guide's ledger and the new guide's socket. Not in guides/: agent-guard and the
    title read a marker's whole content, and a retired marker holds exactly `retired`."""
    return os.path.join(config_dir(), "session-guide", "retired", session_id + ".json")


def socket_of(session_id):
    """The `uds:` address of the live process that holds this session, or None."""
    for path in glob.glob(os.path.join(config_dir(), "sessions", "*.json")):
        try:
            with open(path) as f:
                info = json.load(f)
            if info.get("sessionId") == session_id and info.get("messagingSocketPath"):
                try:
                    os.kill(int(info["pid"]), 0)
                except PermissionError:
                    pass  # the process exists, it is just not ours
                return "uds:" + info["messagingSocketPath"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return None


def live_guide(ledger, but=""):
    """The session id of the newest guide marker naming `ledger` (not `but`), or None."""
    found = []
    for path in glob.glob(os.path.join(config_dir(), "session-guide", "guides", "*")):
        sid = os.path.basename(path)
        content = marker_content(sid)
        if sid != but and content and content not in WORKER_MARKERS + (RETIRED, DONE) and \
                os.path.abspath(os.path.expanduser(content)) == os.path.abspath(ledger):
            found.append((os.path.getmtime(path), sid))
    return max(found)[1] if found else None


def retired_context(session_id):
    """What a retired guide hears on every prompt: it is retired, where to forward, and not to act."""
    try:
        with open(forward_path(session_id)) as f:
            note = json.load(f)
    except (OSError, ValueError):
        note = {}
    to, ledger = note.get("to"), note.get("ledger")
    if not to and ledger:
        new = live_guide(ledger, session_id)
        to = socket_of(new) if new else None
    where = to or ("the new guide's socket (the Scope line of %s)" % ledger if ledger else "the new guide's socket")
    return ("session-guide: you are a RETIRED guide%s. Do not act as guide: no relays, starts, closes, interviews or "
            "ledger edits. Forward every message a worker sends you, unchanged, to %s by SendMessage, and tell its "
            "sender to send there from now on; tell the user to talk to the new guide." % (" since %s" % note["at"] if note.get("at") else "", where))


def marker_content(session_id):
    path = marker(session_id)
    return open(path).read().strip() if os.path.isfile(path) else None


def guided_prefix():
    return os.environ.get("SESSION_GUIDE_GUIDED_PREFIX") or GUIDED_PREFIX


def watched_prefix():
    return os.environ.get("SESSION_GUIDE_WATCHED_PREFIX") or WATCHED_PREFIX


def done_prefix():
    return os.environ.get("SESSION_GUIDE_DONE_PREFIX") or DONE_PREFIX


def active_prefix():
    return os.environ.get("SESSION_GUIDE_ACTIVE_PREFIX") or ACTIVE_PREFIX


ID_TAG = re.compile(r"\[[0-9a-f]{8}\](?=\s|$)")  # "[7358b73d]": the session's id8, as claude-top's ID column shows it
GUIDED_TAG = re.compile(r"\(g(?:\u00b7[^()\s]+)?\)")  # "(g)", or "(g·hub)" from a guide with a scope of its own


def worker_title(content, current, icon="", old=(), sid=""):
    """The guided / watched / active / unguided / done title for `current`, or None when it is already right (or there is none
    yet). `icon` (its stream's) goes right after the prefix; it and the `old` ones come off wherever they are in front.
    With `sid`, the session's id8 follows them as "[7358b73d]" (ID_TAG), early enough to survive the agents view's and
    claude-top's truncation. Only the session's own tag comes off, wherever it is, so it is never doubled and a user's
    "(g) [deadbeef] fix" keeps its own (predecessor_name passes the predecessor's id to drop its tag); only a plugin level (guided, watched, active, done) gets one, not `unguided` or no
    marker. With no level (content None) and no icons the title is left alone."""
    if content is None and not icon and not old:
        return None
    marks = [guided_prefix().strip(), watched_prefix().strip(), active_prefix().strip(), GUIDED_PREFIX.strip(),
             WATCHED_PREFIX.strip(), ACTIVE_PREFIX.strip(), "\U0001f7e7\U0001f7e7", "(g)"] + [done_prefix().strip()] * (content == DONE)
    icons = [i for i in (icon,) + tuple(old) if i]
    bare = current
    while True:
        tag = GUIDED_TAG.match(bare)
        mark = next((m for m in marks if m and bare.startswith(m)), None) or tag and tag.group()
        mark = mark or next((i for i in icons if bare == i or bare.startswith(i + " ")), None)
        tagged = ID_TAG.match(bare)
        own = "[%s]" % sid[:8] if sid else ""
        if not mark and tagged and tagged.group() == own:
            mark = own  # its own id tag; another session's tag is part of the title
        if not mark:
            break
        bare = bare[len(mark):].lstrip()
    if sid and "[%s]" % sid[:8] in bare.split(" "):
        bare = " ".join(word for word in bare.split(" ") if word != "[%s]" % sid[:8]).strip()
    front = (icon + " " if icon else "") + ("[%s] " % sid[:8] if sid and content in (GUIDED, WATCHED, ACTIVE, DONE) else "")
    bare = front + bare if bare else bare
    want = {GUIDED: guided_prefix() + bare, WATCHED: watched_prefix() + bare, ACTIVE: active_prefix() + bare,
            DONE: done_prefix() + bare}.get(content, bare)
    return want if bare and want != current else None


def title_icons(session_id):
    """(its stream's icon, the icons to take off its title); ("", ()) for a session on no stream, or on any error."""
    try:
        return streams_module().title_icons(session_id)
    except Exception:
        return "", ()


def title_for(session_id, current=""):
    content = marker_content(session_id)
    if content in WORKER_MARKERS + (DONE, None):
        return worker_title(content, current, *title_icons(session_id), sid=session_id)
    if content == RETIRED:
        return (os.environ.get("SESSION_GUIDE_RETIRED_TITLE") or RETIRED_TITLE).replace("{id}", session_id[:8])
    ledger = os.path.expanduser(content)
    found = counts(ledger, session_id)
    if found is None:
        return None
    found = dict(found, id=session_id[:8], slug=os.path.basename(os.path.dirname(os.path.abspath(ledger))),
                 host=socket.gethostname().split(".")[0], **held_fields())
    return away_title((os.environ.get("SESSION_GUIDE_TITLE") or TITLE).format(**found), ledger)


def held_fields():
    """{held_gb, held_note} for the title: what closed sessions still hold, from the hook's 60-second cache."""
    none = dict(held_gb="0.0", held_note="")
    try:
        machine = machine_module()
        total = sum(i[2] for i in machine.held_of(machine.snapshot(config_dir(), live_sessions()))) / 1024.0
        return dict(held_gb="%.1f" % total,
                    held_note=" \u00b7 \U0001f9e0 %.1f GB held" % total if total > env_number("SESSION_GUIDE_HELD_GB", HELD_GB) else "")
    except Exception:
        return none


def away_title(title, ledger):
    """The guide's title with "💤 until 09:16 · " after its leading level blocks while the user is away."""
    try:
        note = away_module().title_note(ledger)
    except Exception:
        note = ""
    if not note:
        return title
    blocks = "\U0001f7e5\U0001f7e5 "
    return blocks + note + " \u00b7 " + title[len(blocks):] if title.startswith(blocks) else note + " \u00b7 " + title


def cmd_hook():
    try:
        event = json.load(sys.stdin)
        sid = event["session_id"]
        current = (event.get("session_title") or "").strip()
        HOOK_STARTED[0] = time.time()
        watchdog = start_watchdog()
        gh_budget()  # before the audit and the claims, which may call gh
        if marker_content(sid) or any(title_icons(sid)):
            sync_session_titles(sid, marker_content(sid))
        # first: it refreshes the audit counts the title shows, and ends an away window that is over
        context = guide_context(sid, event.get("prompt"), event.get("hook_event_name", "UserPromptSubmit"))
        if marker_content(sid) == RETIRED:
            context = retired_context(sid)
        title = title_for(sid, current)
        if marker_content(sid) == UNGUIDED and current and not title:
            os.remove(marker(sid))  # the prefix is off: nothing left to undo
        if current and not title and any(title_icons(sid)):
            streams_module().forget_stripped(sid)
        output = {"hookEventName": event.get("hook_event_name", "UserPromptSubmit")}
        if title:
            output["sessionTitle"] = title
        if context:
            output["additionalContext"] = context
        watchdog.cancel()  # never cut off mid-answer
        if title or context:
            json.dump({"hookSpecificOutput": output}, sys.stdout)  # ASCII-escaped: any locale
    except Exception:  # fail open: a broken guide title must never block a prompt
        pass
    try:
        watchdog.cancel()
    except Exception:
        pass
    HOOK_STARTED[0] = None
    return 0


def cmd_mark(args):
    sid = resolve_session(args.session)
    ledger = os.path.abspath(os.path.expanduser(args.ledger))
    if counts(ledger) is None:
        raise SystemExit("%s has no ## Sessions table" % ledger)
    if marker_content(sid) in (RETIRED, DONE):
        raise SystemExit("%s is %s; a new guide needs a fresh session"
                         % (sid[:8], "a retired guide" if marker_content(sid) == RETIRED else "closed"))
    flags, lines = reconcile_lines(ledger, sid)  # first: what ended under the last guide outranks the whole audit
    for line in lines:
        print("Reconcile: " + line)
    if lines:
        print("Act on the %d reconcile line(s) above before the audit table: they are sessions that ended, handed off or "
              "wait on you right now." % len(lines))
    write_marker(sid, ledger)
    found = refresh_audit(ledger, full=True)  # a takeover starts from the whole body of work, not from the reminders
    print("%s is a guide; title from its next prompt: %s" % (sid[:8], title_for(sid)))
    if found:
        print("Audit: %s\n%s\nLive state (read this, not the ledger's log): %s\nPut the table into your first "
              "interview; `guide_audit.py audit` prints all of it." % found)
    return 0


def cmd_unmark(args):
    sid = resolve_session(args.session)
    if os.path.exists(marker(sid)):
        os.remove(marker(sid))
        print("%s is no longer a guide; its title is left as it is" % sid[:8])
    else:
        print("%s was not marked" % sid[:8])
    return 0


def cmd_retire(args):
    sid = resolve_session(args.session)
    old = marker_content(sid)
    caller = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    ledger = None
    if old and old not in WORKER_MARKERS + (RETIRED, DONE) and os.path.isfile(os.path.expanduser(old)):
        ledger = os.path.abspath(os.path.expanduser(old))
    elif old == RETIRED:
        try:
            with open(forward_path(sid)) as f:
                ledger = json.load(f).get("ledger")
        except (OSError, ValueError):
            pass
    try:
        found = zip(*reconcile_lines(ledger, caller, strict=True)) if ledger else ()
    except Exception as error:  # the gate can't see the rows: refuse, unless the user said --force
        print("Reconcile failed on %s: %s: %s" % (ledger, type(error).__name__, error))
        if args.check or not args.force:
            print("Not retired: the open rows could not be checked. Fix the error, or run `retire --force` to retire "
                  "without the check.")
            return 1
        found = ()
    pairs = [(flag, line) for flag, line in found if flag["id"] != sid[:6].lower()]  # never the guide's own row
    lines = [line for _, line in pairs]
    for line in lines:
        print("Reconcile: " + line)
    if lines and (args.check or not args.force):
        print("Not retired: %d open row(s) above need a guide. Act on each now (start the successor, answer or record "
              "the worker, close it), or run `retire --force` to hand them to the next guide in the ledger's %s table."
              % (len(lines), HANDOFF_SECTION))
    print("Send each MANAGED worker this line by SendMessage, word for word: \"%s\"" % GUIDE_CHANGE)
    if args.check or (lines and not args.force):
        return 1 if lines else 0
    if lines:
        now = time.strftime(TIME_FORMAT)
        for flag, line in pairs:
            write_row(ledger, HANDOFF_SECTION, HANDOFF_SECTION + " (open at the last guide change)", HANDOFF_TABLE,
                      lambda cells: (row_id(cells[0]), cells[1]) if cells else None, (flag["id"], flag["kind"]),
                      [flag["session"], flag["kind"], line, now], before=("## Streams", "## Sessions"))
        print("%d row(s) written to the %s table of %s for the next guide" % (len(lines), HANDOFF_SECTION, ledger))
    to = args.to or (socket_of(caller) if caller and caller != sid else None)
    if not to and ledger:
        new = live_guide(ledger, sid)
        to = socket_of(new) if new else None
    write_marker(sid, RETIRED)
    os.makedirs(os.path.dirname(forward_path(sid)), exist_ok=True)
    with open(forward_path(sid), "w") as f:
        json.dump(dict(ledger=ledger, to=to, at=time.strftime(TIME_FORMAT)), f)
    print("%s is retired; title from its next prompt: %s" % (sid[:8], title_for(sid)))
    print("Its prompts now say: you are retired, forward to %s, do not act." % (to or "the new guide's socket (pass "
                                                                                     "--to uds:<socket> to name it)"))
    print("Keep it running while it forwards. Once the new guide has introduced itself to every MANAGED worker and "
          "nothing has come through this one since, stop it (a Bash call of its own; it stays resumable, do not remove "
          "it): claude stop %s" % sid[:8])
    if ledger:
        found = refresh_audit(ledger)  # the handoff leaves the live state current
        if found:
            print("Handed over: %s\nLive state for the next guide: %s" % (found[0], found[2]))
    return 0


def set_level(args, level, prefix):
    sid = resolve_session(args.session)
    content = marker_content(sid)
    if content == DONE:
        raise SystemExit("%s is closed; a closed session gets no new level" % sid[:8])
    if guide_or_closed(content):
        raise SystemExit("%s is a guide%s; guides get no prefix" % (sid[:8], " (retired)" * (content == RETIRED)))
    write_marker(sid, level)
    print("%s is %s; %r goes before its title from its next prompt" % (sid[:8], level, prefix))
    return 0


def closable(ledger):
    """[(id, title)] of sessions still marked managed / watched / active whose every row in the ledger is DONE: the
    guide closed them in the ledger but never ran `done`. Their job state alone says nothing: a worker's state turns
    done at every final message and the guide can resume it, so only a DONE row counts."""
    levels, in_sessions = {}, False
    for line in open(ledger, errors="replace"):
        if line.startswith("## "):
            in_sessions = line.strip() == "## Sessions"
        elif in_sessions and line.lstrip().startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            rid = row_id(cells[0]) if len(cells) > 1 else None
            if rid:
                levels.setdefault(rid, []).append(cells[1].split()[0] if cells[1] else "")
    found = []
    for path in glob.glob(os.path.join(config_dir(), "session-guide", "guides", "*")):
        sid = os.path.basename(path)
        if marker_content(sid) in (GUIDED, WATCHED, ACTIVE) and levels.get(sid[:6].lower()) and \
                all(level == "DONE" for level in levels[sid[:6].lower()]):
            found.append(sid)
    return sorted(found)


def split_row(line):
    """The cells of a table row. `\\|` is a pipe inside a cell: reminders hold shell commands."""
    return [c.strip() for c in re.split(r"(?<!\\)\|", line.strip()[1:-1])]


_MEMO = {"stamp": None, "rows": {}}  # what -> parsed rows of the ledger version `stamp`, for this process only
MEMO_QUIET_SECONDS = 2.0  # a ledger written this recently is read afresh: two writes can share one mtime


def memoized(what, ledger, build, copy_rows=True):
    """build() for `what` of `ledger`, parsed once per process while the ledger file stays as it is (keyed on its path,
    mtime and size). One hook run reads the same 2 MB ledger for the sessions, the reminders and the results a dozen
    times; this makes it one parse each. A ledger changed in the last MEMO_QUIET_SECONDS is never cached. The rows
    come back as copies (callers may edit them) unless `copy_rows` is False."""
    try:
        st = os.stat(ledger)
    except OSError:
        return build()
    if time.time() - st.st_mtime < MEMO_QUIET_SECONDS:
        return build()
    stamp = (os.path.abspath(ledger), st.st_mtime_ns, st.st_size)
    if _MEMO["stamp"] != stamp:
        _MEMO.update(stamp=stamp, rows={})  # one ledger version at a time
    if what not in _MEMO["rows"]:
        _MEMO["rows"][what] = build()
    return copy.deepcopy(_MEMO["rows"][what]) if copy_rows else _MEMO["rows"][what]


def session_levels(ledger):
    return memoized("levels", ledger, lambda: _session_levels(ledger))


def _session_levels(ledger):
    """{id6: (level, first cell)} from the ## Sessions table; a session on several rows takes its topmost row's Level."""
    found, in_sessions = {}, False
    for line in open(ledger, errors="replace"):
        if line.startswith("## "):
            in_sessions = line.strip() == "## Sessions"
        elif in_sessions and line.lstrip().startswith("|"):
            cells = split_row(line)
            rid = row_id(cells[0]) if len(cells) > 1 else None
            ids = re.findall(r"\[([0-9a-fA-F]{6,36})\]", cells[0])
            if len(ids) > 1:  # a title can quote other refs, say "[065020] (ListAgents [fa18dd])": take the real session
                rid = next((i[:6].lower() for i in reversed(ids) if last_write(i[:6].lower())), rid)
            if rid:
                found.setdefault(rid, (re.match(r"[A-Za-z]*", cells[1]).group(), cells[0]))
    return found


def waiting_rows(ledger):
    return memoized("waiting", ledger, lambda: _waiting_rows(ledger))


def _waiting_rows(ledger):
    """{id6: {session, what, asked, remind, owed}} from the table in the ledger's `## Waiting on ...` section. `owed`
    rows are questions the guide owes the user (`waiting ask`), keyed by a hash of the question, not a session."""
    found, inside = {}, False
    for line in open(ledger, errors="replace"):
        if line.startswith("## "):
            inside = line.startswith("## Waiting on")
        elif inside and line.lstrip().startswith("|"):
            cells = split_row(line)
            rid = row_id(cells[0])
            if rid and len(cells) >= 4:
                found[rid] = dict(session=cells[0], what=cells[1].replace("\\|", "|"), asked=cells[2], remind=cells[3],
                                  owed=cells[0].lower().startswith(OWED))
    return found


def owed_key(question):
    """The 6 hex characters that key an owed question's reminder row: the same question gives the same row."""
    import hashlib
    return hashlib.sha1(" ".join(question.lower().split()).encode()).hexdigest()[:6]


def reminder_key(given, ledger):
    """The id6 of a waiting row: an owed question's key when `given` is one, else the session `given` names."""
    key = (given or "").strip().lower()
    row = waiting_rows(ledger).get(key) if len(key) == 6 else None
    if row and row["owed"]:
        return key
    return resolve_session(given)[:6].lower()


def read_time(text):
    """Epoch of a `YYYY-MM-DD HH:MM` cell, or 0 (due) when it can't be read."""
    try:
        return time.mktime(time.strptime(text.strip(), TIME_FORMAT))
    except ValueError:
        return 0


def write_ledger(ledger, lines):
    with open(ledger + ".tmp", "w") as f:
        f.write("".join(lines))
    os.replace(ledger + ".tmp", ledger)


def section_span(lines, section, title, before):
    """(start, end) line indexes of the first section whose heading starts with `section`. When it is missing, adds it
    as `title` before the `before` heading (else at the end) and returns where it now is."""
    start = next((i for i, l in enumerate(lines) if l.startswith(section)), None)
    if start is None:
        at = next((i for i, l in enumerate(lines) if l.startswith(before)), len(lines))
        if at == len(lines) and lines and not lines[-1].endswith("\n"):
            lines[-1] += "\n"
        lines[at:at] = [title + "\n", "\n"]
        start = at
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    return start, end


def write_row(ledger, section, title, head, key_of, key, row, before="## Open items"):
    """Set the row whose key_of(cells) is `key`, in the table of the first section whose heading starts with `section`,
    to `row` (its cells), or remove it when `row` is None. True when the ledger changed. Adds the section (`title`)
    and its table (`head`) when they are missing; the table goes first in the section, and anything else there stays."""
    lines = open(ledger, errors="replace").read().splitlines(True)
    if row is None and not any(l.startswith(section) for l in lines):
        return False
    text = row and "| %s |\n" % " | ".join(c.replace("\n", " ").replace("|", "\\|") for c in row)
    start, end = section_span(lines, section, title, before)
    table = [i for i in range(start + 1, end) if lines[i].lstrip().startswith("|")]
    mine = [i for i in table if key_of(split_row(lines[i])) == key]
    if mine:
        lines[mine[0]:mine[0] + 1] = [text] if row else []
    elif row is None:
        return False
    elif table:
        lines.insert(table[-1] + 1, text)
    else:
        blank = [] if lines[start + 1:start + 2] == ["\n"] and end == start + 2 else ["\n"]
        lines[start + 1:start + 1] = head + [text] + blank
    write_ledger(ledger, lines)
    return True


def write_waiting(ledger, rid, row):
    """Set session `rid`'s row in the waiting table to `row` (its 4 cells), or remove it when `row` is None (and its
    needs-input count with it, so a row written again later counts from zero)."""
    done = write_row(ledger, "## Waiting on", "## Waiting on the user", WAITING_TABLE, lambda cells: row_id(cells[0]),
                     rid, row)
    if row is None:
        try:
            needs_module().forget(ledger, rid)
        except Exception:  # a count is never worth an error
            pass
    return done


def last_write(rid):
    """(full session id, seconds since its transcript last changed), or None when it has no transcript any more."""
    paths = glob.glob(os.path.join(config_dir(), "projects", "*", rid + "*.jsonl"))
    if not paths:
        return None
    path = max(paths, key=os.path.getmtime)
    return os.path.basename(path)[:-6], time.time() - os.path.getmtime(path)


def job_buckets():
    """{working, needs, review, background}: the background jobs on this machine the way `claude agents` sorts them.
    working: state `working` (its Working list); needs: state `blocked` (Needs input); review: state `done` while a
    process still holds the session and its worktree exists (Ready for review: claude-top's merge_live uses the same
    rule); background: the other `done` jobs whose live process still runs a background task (background_busy), which
    the agents view lists as Completed though they are not finished. The states come from `claude agents --json` (the
    view's own live list; state.json catches up later), else from ~/.claude/jobs/*/state.json; the worktree and the
    tasks in flight always come from state.json."""
    found, live = dict(working=0, needs=0, review=0, background=0), None
    listed = agents_json()
    for info in (listed if listed is not None else all_job_states()):
        if listed is not None:
            info = dict(job_info(info.get("sessionId") or ""), state=info.get("state"), sessionId=info.get("sessionId"))
        state = info.get("state")
        if state == "working":
            found["working"] += 1
        elif state == "blocked":
            found["needs"] += 1
        elif state == "done":
            live = live_session_ids() if live is None else live
            if info.get("sessionId") not in live:
                continue
            if live_worktree(info):
                found["review"] += 1
            elif background_busy(info):
                found["background"] += 1
    return found


def live_worktree(info):
    """The job's worktree path when that folder still exists, else "" (a removed or never-made worktree)."""
    tree = info.get("worktreePath")
    return tree if tree and os.path.isdir(tree) else ""


def guide_or_closed(content):
    """True for a marker no worker level replaces: a guide's (also retired) or a closed (done) session's."""
    return content not in (None,) + WORKER_MARKERS


def agents_json():
    """`claude agents --json` (the live sessions, as the agents view shows them) as a list, or None when it can't be
    run in AGENTS_TIMEOUT seconds, or in what is left of the hook's time when that is less (no claude on PATH, an older one). SESSION_GUIDE_AGENTS=0 skips it, and so does a
    CLAUDE_CONFIG_DIR other than ~/.claude (tests, a second profile): the list would not be that folder's."""
    import subprocess
    own = os.environ.get("CLAUDE_CONFIG_DIR")
    if os.environ.get("SESSION_GUIDE_AGENTS", "1") == "0" or (
            own and os.path.realpath(own) != os.path.realpath(os.path.expanduser("~/.claude"))):
        return None
    left = hook_left()
    left = AGENTS_TIMEOUT if left is None else min(AGENTS_TIMEOUT, left)
    if left < 0.2:  # the hook's budget is spent: state.json answers at once
        return None
    try:
        out = subprocess.run(["claude", "agents", "--json"], capture_output=True, text=True, timeout=left)
        rows = json.loads(out.stdout) if out.returncode == 0 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else None


def all_job_states():
    """Every readable ~/.claude/jobs/*/state.json, as dicts."""
    found = (read_state(p) for p in glob.glob(os.path.join(config_dir(), "jobs", "*", "state.json")))
    return [info for info in found if info is not None]


def job_busy(info):
    """True when a job is at work: state `working`, or `done` with a background task in flight (background_busy)."""
    state = info.get("state") if isinstance(info, dict) else None
    return state == "working" or (state == "done" and background_busy(info))


def background_busy(info):
    """True when a job's state.json says a background task other than a monitor is in flight (a shell, an agent): the
    session goes idle between its task notifications, and the agents view then shows it as done. Monitors and
    artifact watches alone don't count (PASSIVE_TASKS; session-sweep also reads artifact watches as passive): a
    finished session can keep one for days."""
    flight = info.get("inFlight") if isinstance(info, dict) else None
    if not isinstance(flight, dict):
        return False
    kinds = flight.get("kinds") or []
    return bool(flight.get("tasks") or flight.get("queued")) and any(k not in PASSIVE_TASKS for k in kinds)


def read_state(path):
    """A state.json file as a dict, or None when it is missing, unreadable or not an object."""
    try:
        with open(path) as f:
            info = json.load(f)
    except (OSError, ValueError):
        return None
    return info if isinstance(info, dict) else None


def job_info(session_id):
    """The job's state.json as a dict, or {} for a session with no job (interactive) or an unreadable one."""
    return read_state(os.path.join(config_dir(), "jobs", session_id[:8], "state.json")) or {}


def job_state(session_id):
    return job_info(session_id).get("state") or ""


def settle_status(ledger, session_id="", idle_hours=IDLE_HOURS):
    """What is left to settle: {unsettled, due, asleep}.

    unsettled: MANAGED and WATCHED sessions, quiet for idle_hours and not running, with no waiting row and not closed.
    due / asleep: waiting rows of open sessions, by Remind at. A row whose time can't be read is due: never forgotten."""
    levels, rows, closed = session_levels(ledger), waiting_rows(ledger), closed_ids()
    unsettled, due, asleep = [], [], []
    for rid, (level, cell) in levels.items():
        if level not in ("MANAGED", "WATCHED") or rid in closed or rid in rows or rid == session_id[:6].lower():
            continue
        seen = last_write(rid)
        if seen is None:
            unsettled.append(dict(id=rid, session=cell, level=level, idle=None, state=""))
            continue
        sid, idle = seen
        content, info = marker_content(sid), job_info(sid)
        if content is not None and content not in WORKER_MARKERS:  # a guide: guides settle by handing over
            continue
        if idle >= idle_hours * 3600 and not (job_busy(info) and session_alive(sid)):  # the cheap check first
            unsettled.append(dict(id=rid, session=cell, level=level, idle=idle, state=info.get("state") or ""))
    for rid, row in rows.items():
        if not row["owed"] and (rid in closed or levels.get(rid, ("", ""))[0] not in ("MANAGED", "WATCHED", "ACTIVE")):
            continue
        at = read_time(row["remind"])
        (due if at <= time.time() else asleep).append(dict(row, id=rid, at=at))
    return dict(unsettled=unsettled, due=sorted(due, key=lambda r: r["at"]), asleep=sorted(asleep, key=lambda r: r["at"]))


def result_key(deliverable):
    return " ".join(deliverable.lower().split())


def results_rows(ledger):
    return memoized("results", ledger, lambda: _results_rows(ledger))


def _results_rows(ledger):
    """{key: {deliverable, link, delivered, asked, answer}} from the ledger's Results for you table."""
    found, inside = {}, False
    for line in open(ledger, errors="replace"):
        if line.startswith("## "):
            inside = line.startswith(RESULTS_SECTION)
        elif inside and line.lstrip().startswith("|"):
            cells = split_row(line)
            if len(cells) >= 5 and not set(cells[0]) <= set("-: ") and cells[0] != "Deliverable":
                found[result_key(cells[0])] = dict(zip(("deliverable", "link", "delivered", "asked", "answer"),
                                                       (c.replace("\\|", "|") for c in cells)))
    return found


def find_result(rows, text):
    """(key, row) of the one Results row `text` names: its full name, else a unique prefix or part; else (None, None)."""
    want = result_key(text)
    keys = [want] if want in rows else [k for k in rows if k.startswith(want)] or [k for k in rows if want in k]
    if len(keys) > 1:
        raise SystemExit("%r matches more than one deliverable in Results for you: %s" % (text, "; ".join(sorted(keys))))
    return (keys[0], rows[keys[0]]) if keys else (None, None)


def write_result(ledger, key, row):
    return write_row(ledger, RESULTS_SECTION, RESULTS_SECTION, RESULTS_TABLE, lambda cells: result_key(cells[0]), key,
                     row, before=("## Waiting on", "## Open items", "## Verifications", "## Log"))


def results_status(ledger, now=None):
    """{due, asleep}: the Results rows with no answer yet (due), or "not looked yet" ones by their ask-again time."""
    now, due, asleep = now or time.time(), [], []
    for key, row in results_rows(ledger).items():
        answer = row["answer"].strip()
        if answer in ("", UNANSWERED):
            due.append(dict(row, key=key, at=0))
            continue
        again = ASK_AGAIN.search(answer)
        if answer.lower().startswith("not looked") or again:
            at = read_time(again.group(1)) if again else 0
            (due if at <= now else asleep).append(dict(row, key=key, at=at))
    return dict(due=sorted(due, key=lambda r: r["at"]), asleep=sorted(asleep, key=lambda r: r["at"]))


def describe_result(row, ledger=None):
    text = "%s %s (delivered %s, asked %s)" % (row["deliverable"], row["link"], row["delivered"], row["asked"])
    return with_icon(ledger, text) if ledger else text


def describe_unsettled(row, ledger=None):
    session = with_icon(ledger, row["session"]) if ledger else row["session"]
    if row["idle"] is None:
        return "%s, %s: its transcript is gone, so set its row's Level to DONE by hand" % (session, row["level"])
    return "%s, %s: quiet %.0f h%s" % (session, row["level"], row["idle"] / 3600,
                                       ", job state " + row["state"] if row["state"] else "")


def require_ledger():
    ledger = guide_ledger()
    if ledger is None:
        raise SystemExit("no single guide ledger found: run this from the guide")
    return ledger


def cmd_settle(args):
    ledger = os.path.expanduser(args.ledger or require_ledger())
    audit = refresh_audit(ledger)  # first: it closes rows whose closes: tag happened and checks the due reminders
    found = settle_status(ledger, os.environ.get("CLAUDE_CODE_SESSION_ID", ""), args.idle_hours)
    ask, covered = split_due(found["due"], reminder_notes(ledger))
    for line in reconcile_lines(ledger, os.environ.get("CLAUDE_CODE_SESSION_ID", ""))[1]:
        print("Reconcile: " + line)  # first: these ended minutes ago, not hours
    for row in found["unsettled"]:
        print("Unsettled: " + describe_unsettled(row, ledger))
    for row in covered:
        print("Likely done: %s: %s -> %s" % (with_icon(ledger, row["session"], row["what"]), row["what"], row["note"]))
    for row in ask:
        print("Due: %s: %s (asked %s)%s" % (with_icon(ledger, row["session"], row["what"]), row["what"], row["asked"],
                                             "; " + row["note"] if row["note"] else ""))
    for row in found["asleep"]:
        print("Asleep until %s: %s: %s" % (row["remind"], with_icon(ledger, row["session"], row["what"]), row["what"]))
    results = results_status(ledger)
    for row in results["due"]:
        print("Unanswered result: " + describe_result(row, ledger))
    for row in results["asleep"]:
        print("Result asleep until %s: %s %s" % (time.strftime(TIME_FORMAT, time.localtime(row["at"])),
                                                  row["deliverable"], row["link"]))
    print("%d unsettled, %d due, %d asleep" % (len(found["unsettled"]), len(ask), len(found["asleep"]))
          + (", %d likely done" % len(covered) if covered else "")
          + (", %d result(s) unanswered" % len(results["due"]) if results["due"] else ""))
    print_next_reminder(ledger, found, results)
    for line in held_lines():
        print(line)
    if audit:  # a wake with nothing due still has this to work on
        print("Audit: %s\n%s" % audit[:2])
        if not found["due"] and not found["unsettled"] and not results["due"]:
            print("Nothing is due, so this wake works the table above: propose a start for each idle item, and run "
                  "`guide_audit.py audit` when the full look back is due.")
    return 0


def print_next_reminder(ledger, found=None, results=None):
    """The earliest sleeping reminder or not-looked result, as "Next reminder: <time>", when there is one."""
    found, results = found or settle_status(ledger), results or results_status(ledger)
    times = [r["at"] for r in found["asleep"]] + [r["at"] for r in results["asleep"]]
    if times:
        print("Next reminder: " + time.strftime(TIME_FORMAT, time.localtime(min(times))))


def cmd_waiting(args):
    ledger = require_ledger()
    what = " ".join(args.what.split())
    if not what:
        raise SystemExit("say what the user needs to do")
    if args.at and args.hours:
        raise SystemExit("pass --hours or --at, not both")
    if args.session == "ask":
        return owed_question(ledger, without_icon(ledger, what), args)
    if args.at or args.hours:
        raise SystemExit("--hours and --at are for `waiting ask`; a session's reminder is due now, then `sleep` it")
    sid = resolve_session(args.session)
    level, cell = session_levels(ledger).get(sid[:6].lower(), ("", ""))
    if level not in ("MANAGED", "WATCHED", "ACTIVE") or marker_content(sid) == DONE:
        raise SystemExit("%s has no open row in ## Sessions (level %r); give it one first" % (sid[:8], level))
    now = time.strftime(TIME_FORMAT)
    old = waiting_rows(ledger).get(sid[:6].lower())
    what = tagged(what, args, old)
    write_waiting(ledger, sid[:6].lower(), [cell, what, old["asked"] if old else now, old["remind"] if old else now])
    print("%s waits on the user; reminder at %s" % (sid[:8], old["remind"] if old else now))
    shared_note(ledger, what, sid[:6].lower())
    return 0


def tagged(what, args, old=None):
    """`what` with the closes: tag of --closes, or the one its old row had when no --closes is given."""
    tag = closes_tag(getattr(args, "closes", None))
    if not tag and old:
        found = re.search(r"\s*\u00b7?\s*\bcloses:.*$", old["what"])
        tag = " \u00b7 " + found.group().strip(" \u00b7") if found else ""
    return what + tag


def owed_question(ledger, question, args):
    """A reminder row for a question the guide owes the user, due now, in --hours, or at --at."""
    if args.hours is not None and args.hours <= 0:
        raise SystemExit("--hours is a positive number of hours")
    if args.at and not read_time(args.at):
        raise SystemExit("--at is local time as %s" % TIME_FORMAT.replace("%Y", "YYYY").replace("%m", "MM")
                         .replace("%d", "DD").replace("%H", "HH").replace("%M", "MM"))
    now = time.time()
    remind = (time.strftime(TIME_FORMAT, time.localtime(read_time(args.at))) if args.at
              else time.strftime(TIME_FORMAT, time.localtime(now + (args.hours or 0) * 3600)))
    key = owed_key(question)
    old = waiting_rows(ledger).get(key)
    question = tagged(question, args, old)
    write_waiting(ledger, key, ["%s [%s]" % (OWED, key), question, old["asked"] if old else
                                time.strftime(TIME_FORMAT, time.localtime(now)), remind])
    print("owed question [%s] is in the waiting table; ask at %s (sleep / unwait it as `%s`)" % (key, remind, key))
    shared_note(ledger, question, key)
    return 0


def sleep_hours():
    """How long `sleep` puts a reminder off when no hours are given: SESSION_GUIDE_SLEEP_HOURS, default 2."""
    try:
        hours = float(os.environ.get("SESSION_GUIDE_SLEEP_HOURS", SLEEP_DEFAULT_HOURS))
    except ValueError:
        return float(SLEEP_DEFAULT_HOURS)
    return hours if hours > 0 else float(SLEEP_DEFAULT_HOURS)


def sleep_row(ledger, key, row, hours):
    remind = time.strftime(TIME_FORMAT, time.localtime(time.time() + hours * 3600))
    write_waiting(ledger, key, [row["session"], row["what"], row["asked"], remind])
    print("%s sleeps until %s" % (key, remind))


def cmd_sleep(args):
    ledger = require_ledger()
    session, hours = args.session, args.hours
    if args.due and hours is None and session:
        try:  # `sleep --due 3`: the number lands in the session slot
            session, hours = None, float(session)
        except ValueError:
            pass
    hours = sleep_hours() if hours is None else hours
    if hours <= 0:
        raise SystemExit("sleep for a positive number of hours; the guide offers %s" % ", ".join(map(str, SLEEP_HOURS)))
    if args.due:
        if session:
            raise SystemExit("`sleep --due` takes no session: it puts off every due reminder")
        ask = split_due(settle_status(ledger, os.environ.get("CLAUDE_CODE_SESSION_ID", ""))["due"],
                        reminder_notes(ledger))[0]
        for row in ask:
            sleep_row(ledger, row["id"], row, hours)
        if not ask:
            print("No reminder is due to put off.")
        print_next_reminder(ledger)
        return 0
    if not session:
        raise SystemExit("pass the session (or an owed question's key) to put off, or --due for every due reminder")
    key = reminder_key(session, ledger)
    row = waiting_rows(ledger).get(key)
    if not row:
        raise SystemExit("%s has no reminder; run `waiting` first" % key)
    sleep_row(ledger, key, row, hours)
    print_next_reminder(ledger)
    return 0


def cmd_unwait(args):
    ledger = require_ledger()
    key = reminder_key(args.session, ledger)
    gone = write_waiting(ledger, key, None)
    print("%s %s" % (key, "no longer waits on the user" if gone else "had no reminder"))
    return 0


def cmd_result(args):
    ledger = os.path.expanduser(args.ledger or require_ledger())
    deliverable, link = without_icon(ledger, " ".join(args.deliverable.split())), " ".join(args.link.split())
    if not deliverable or not link:
        raise SystemExit("say what was delivered and give its link, the exact one the user opens")
    rows = results_rows(ledger)
    key, old = find_result(rows, deliverable) if rows else (None, None)
    if old and not args.source:
        deliverable = old["deliverable"]  # the row keeps its name (and the session noted on it)
    elif args.source:
        deliverable += " (%s)" % without_icon(ledger, " ".join(args.source.split()))
    now = time.strftime(TIME_FORMAT)
    write_result(ledger, key or result_key(deliverable), [deliverable, link, now, now, UNANSWERED])
    shared_note(ledger, "%s %s" % (deliverable, link))
    print("%s: %s is in Results for you, unanswered%s; ask the user now: Satisfied / Change it / Drop it / Haven't "
          "looked yet" % (deliverable, link, " again (it was %s)" % old["answer"] if old else ""))
    return 0


def cmd_result_answer(args):
    ledger = os.path.expanduser(args.ledger or require_ledger())
    answer = args.answer.lower().replace("_", "-").replace(" ", "-")
    answer = {"change-it": "change", "drop-it": "drop", "haven't-looked": "not-looked", "havent-looked": "not-looked",
              "not-looked-yet": "not-looked", "later": "not-looked"}.get(answer, answer)
    if answer not in ANSWERS:
        raise SystemExit("answer is one of: %s" % ", ".join(ANSWERS))
    if args.every is not None and args.every <= 0:
        raise SystemExit("--every is a positive number of hours")
    key, row = find_result(results_rows(ledger), args.deliverable)
    if not row:
        raise SystemExit("no deliverable in Results for you matches %r" % args.deliverable)
    now = time.time()
    stamp = time.strftime(TIME_FORMAT, time.localtime(now))
    note = " ".join((args.note or "").split())
    asked = row["asked"]
    if answer == "not-looked":
        again = ASK_AGAIN.search(row["answer"])
        every = args.every or (float(again.group(2)) if again and again.group(2) else RESULT_HOURS)
        at = time.strftime(TIME_FORMAT, time.localtime(now + every * 3600))
        text, asked = "not looked yet; ask again %s (every %g h)" % (at, every), stamp
        said = "asleep until then"
    else:
        text = {"satisfied": "satisfied", "change": "change it", "drop": "dropped"}[answer] + " " + stamp
        text += ": " + note if note else ""
        said = {"satisfied": "the stream can close its loose ends", "change": "send the change to its worker; a repeat "
                "`result` asks again", "drop": "dropped"}[answer]
        if answer == "satisfied":
            said = landing_note(ledger, row, note, args)
            if getattr(args, "landed", None):
                text += " [landed: %s]" % " ".join(args.landed.split())  # the audit's `unlanded` check reads this
    write_result(ledger, key, [row["deliverable"], row["link"], row["delivered"], asked, text])
    print("%s: %s; %s" % (row["deliverable"], text, said))
    return 0


def landing_note(ledger, row, note, args):
    """What `result-answer ... satisfied` says about where the deliverable lives. "Satisfied" covers what the user saw,
    not where it lives: a deliverable on a branch, a draft or open PR, a local commit or a localhost page needs a 'land
    it' Open items row (owner + closes:) in the same turn, and this prints that until --landed or --landing-row says
    otherwise. It never refuses the verdict: that is the user's."""
    if getattr(args, "landed", None):
        return "the stream can close its loose ends: landed (%s)" % " ".join(args.landed.split())
    if getattr(args, "landing_row", None):
        want = args.landing_row.strip().lower()
        audit = audit_module()
        rows = audit.open_rows(ledger) if audit else []
        hit = next((r for r in rows if r[1].lower() == want or want in r[2].lower()), None)
        if not hit:
            raise SystemExit("--landing-row %r matches no open Open items row or reminder; write the row first" % want)
        return "the stream waits on its landing row %s: %s" % (hit[1], " ".join(hit[2].split())[:90])
    text = " ".join((row["deliverable"], row["link"], note))
    if LANDING_WORDS.search(text) or LANDING_HINT.search(text):
        return ("not landed: write the landing Open item now (owner + closes:), 'land %s: <next step>', then say so with "
                "--landing-row <key> (or --landed \"<evidence>\" when it is already where the user will use it); the "
                "stream does not close its loose ends until then" % row["deliverable"][:50])
    return ("the stream can close its loose ends only if the deliverable is already where the user will use it; if it "
            "is a branch, a draft or open PR, a local commit or a localhost page, write its 'land it' Open item now "
            "(owner + closes:)")


def cmd_results_defer(args):
    """Every due Results row becomes not-looked-yet at its own cadence, as `result-answer <it> not-looked` does. It
    never writes a verdict: the user's Satisfied / Change / Drop is theirs to give."""
    ledger = os.path.expanduser(args.ledger or require_ledger())
    due = results_status(ledger)["due"]
    for row in due:
        cmd_result_answer(argparse.Namespace(ledger=ledger, deliverable=row["deliverable"], answer="not-looked",
                                             every=None, note=None, landed=None, landing_row=None))
    if not due:
        print("No result is due.")
    return 0


FOLLOWUP_HOURS = 24  # the guide reviews recent fixes and deployments this often (SESSION_GUIDE_FOLLOWUP_HOURS, 0 = off)
FOLLOWUP_DAYS = 3  # how far back a review looks
RECHECK_HOURS = 24  # a fix not exercised yet comes back for a re-check this much later
RESULTS = ("proposed", "running", "verified", "not-exercised", "broken", "skipped")
VERIFY_SECTION = "## Verifications"
VERIFY_TABLE = ["| Thing | Where | Result | Checked | Evidence / session | Re-check |\n", "|---|---|---|---|---|---|\n"]
REVIEW_STAMP = "Last review: "
REF = re.compile(r"(?<![\w#])#(\d{2,6})\b|/pull/(\d{1,6})\b|(?<![\w.])(v\d+\.\d+\.\d+)\b")
DATE = re.compile(r"(?<![\d-])(?:(20\d\d)-)?(0[1-9]|1[0-2])-([0-2]\d|3[01])(?![\d-])")
# Where a clause says a fix went, strongest first. "released" counts for versions only: a pushed branch isn't a deploy.
WHERE = [("prod", re.compile(r"\bon prod(?:uction)?\b|\b(?:deployed|released|live|shipped|promoted) (?:to|on|in) "
                             r"prod(?:uction)?\b|\bprod(?:uction)? deploy(?:ed)?\b|\bprod since\b|\bpromoted\b", re.I)),
         ("staging", re.compile(r"\bon staging\b|\b(?:deployed|live) (?:to|on) staging\b|\bstaging deploy(?:ed)?\b"
                                r"|\bstaging since\b", re.I)),
         ("deployed", re.compile(r"\bdeployed\b|\bdeploy to cluster\b", re.I)),
         ("released", re.compile(r"\breleased\b|\btag(?:ged)?\b|\bpushed\b", re.I)),
         ("merged", re.compile(r"\bmerged\b", re.I))]
RANK = {"merged": 1, "released": 2, "deployed": 2, "staging": 3, "prod": 4}
# Words just before a marker that make it a plan, a wish or a denial ("not yet merged", "once #12 is merged").
NOT_YET = re.compile(r"(?:\b(?:not|no|nothing|never|before|once|until|unless|if|when|will|wait(?:s|ing)?|ask(?:ed)?|"
                     r"after|to be)"
                     r"\b|n't\b)[^.;]*$", re.I)
CLAUSE = re.compile(r"(?<=[.;!?])\s+|\n|\s+[—–]\s+|\s+(?:->|→)\s+")


def ref_key(match):
    pr, pull, version = match.groups()
    return version or "#" + (pr or pull)


def thing_key(text):
    """What a Verifications row (or a `verification` argument) is about: its first PR (#N) or version, else its words."""
    found = REF.search(text)
    return ref_key(found) if found else " ".join(text.lower().split())


def line_date(text, now):
    """Epoch noon of the first MM-DD (or YYYY-MM-DD) in `text`, or None. A date without a year more than 2 days ahead
    is last year's."""
    found = DATE.search(text)
    if not found:
        return None
    year = int(found.group(1) or time.localtime(now).tm_year)
    at = time.mktime((year, int(found.group(2)), int(found.group(3)), 12, 0, 0, 0, 0, -1))
    if not found.group(1) and at > now + 2 * 86400:
        at = time.mktime((year - 1, int(found.group(2)), int(found.group(3)), 12, 0, 0, 0, 0, -1))
    return at


def clause_hits(text, date, source):
    """[{key, where, date, evidence, source}]: the PRs and versions each clause of `text` says reached somewhere."""
    hits = []
    for clause in CLAUSE.split(text):
        refs = list(REF.finditer(clause))
        if not refs:
            continue
        for where, pattern in WHERE:
            said = [m for m in pattern.finditer(clause) if not NOT_YET.search(clause[max(0, m.start() - 30):m.start()])]
            keys = [ref_key(r) for r in refs if where != "released" or r.group(3)]
            if said and keys:
                evidence = " ".join(clause.strip(" -|*").split())
                hits += [dict(key=k, where=where, date=date, evidence=evidence[:220], source=source) for k in keys]
                break
    return hits


def ledger_lines(ledger):
    """The ledger's lines, then those of the `ledger-archive-<date>.md` files `guide_title archive` moved out of it (a
    `### Section` heading there stands for the ledger's `## Section`, and the archive's own headings are left out)."""
    with open(ledger, errors="replace") as f:
        yield from f
    for path in sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(ledger)), "ledger-archive-*.md"))):
        try:
            with open(path, errors="replace") as f:
                for line in f:
                    if line.startswith("### "):
                        yield line[1:]
                    elif not line.startswith("#"):
                        yield line
        except OSError:
            continue


def ledger_hits(ledger, since, now):
    """Deployment hits in the ledger's lines dated since `since` (archived lines too), Verifications left out. A bullet
    with no date of its own takes the last date above it in its section (a heading's date counts); a table row only its
    own. Undated lines don't count: there's no telling how old they are."""
    hits, carried, skip = [], None, False
    for line in ledger_lines(ledger):
        if line.startswith("## "):
            skip, carried = line.startswith(VERIFY_SECTION), line_date(line, now)
            continue
        if skip or not line.strip():
            continue
        own = line_date(line, now)
        date = own if line.lstrip().startswith("|") else (own or carried)
        if own and not line.lstrip().startswith("|"):
            carried = own
        if date is not None and date >= since:
            hits += clause_hits(line.rstrip("\n"), date, "ledger")
    return hits


def transcript_texts(path, since):
    """(epoch, text) of each assistant text and SendMessage report in a transcript, newer than `since`."""
    with open(path, "rb") as f:
        for raw in f:
            if b'"assistant"' not in raw or not re.search(rb"(?i)merged|prod|staging|deploy|releas|tag|pushed", raw):
                continue
            try:
                d = json.loads(raw)
                at = calendar.timegm(time.strptime(d.get("timestamp", "")[:19], "%Y-%m-%dT%H:%M:%S"))
            except ValueError:
                continue
            if d.get("type") != "assistant" or d.get("isSidechain") or at < since:
                continue
            for b in (d.get("message") or {}).get("content") or []:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "text":
                    yield at, b.get("text") or ""
                elif b.get("type") == "tool_use" and b.get("name") == "SendMessage":
                    yield at, str((b.get("input") or {}).get("message") or "")


def transcript_hits(ledger, since):
    """Deployment hits in what the ledger's sessions (not ignored, not guides) said since `since`."""
    hits = []
    for rid, (level, cell) in session_levels(ledger).items():
        if level in ("IGNORED", "RETIRED"):
            continue
        paths = [p for p in glob.glob(os.path.join(config_dir(), "projects", "*", rid + "*.jsonl"))
                 if os.path.getmtime(p) >= since]
        for path in paths:
            content = marker_content(os.path.basename(path)[:-6])
            if content is not None and content not in WORKER_MARKERS + (DONE,):  # a guide: the ledger has its words
                continue
            name = re.sub(r"\s*\[[0-9a-fA-F]{6,36}\].*", "", cell)
            name = re.sub(r"^(?:[^\w(']+)?(?:\(g\)\s*)?", "", name).strip("' ") or "untitled"
            for at, text in transcript_texts(path, since):
                hits += clause_hits(text, at, "'%s' [%s]" % (name, rid))
    return hits


def verification_rows(ledger):
    """{key: {thing, where, result, checked, evidence, recheck}} from the ledger's Verifications table."""
    found, inside = {}, False
    for line in open(ledger, errors="replace"):
        if line.startswith("## "):
            inside = line.startswith(VERIFY_SECTION)
        elif inside and line.lstrip().startswith("|"):
            cells = split_row(line)
            if len(cells) >= 6 and not set(cells[0]) <= set("-: ") and cells[0] != "Thing":
                found[thing_key(cells[0])] = dict(zip(("thing", "where", "result", "checked", "evidence", "recheck"),
                                                      cells))
    return found


def last_review(ledger):
    inside = False
    for line in open(ledger, errors="replace"):
        if line.startswith("## "):
            inside = line.startswith(VERIFY_SECTION)
        elif inside and line.startswith(REVIEW_STAMP):
            try:
                return time.mktime(time.strptime(line[len(REVIEW_STAMP):].strip(), TIME_FORMAT))
            except ValueError:
                return None
    return None


def stamp_review(ledger):
    lines = open(ledger, errors="replace").read().splitlines(True)
    start, end = section_span(lines, VERIFY_SECTION, VERIFY_SECTION, "## Log")
    text = REVIEW_STAMP + time.strftime(TIME_FORMAT) + "\n"
    old = [i for i in range(start + 1, end) if lines[i].startswith(REVIEW_STAMP)]
    if old:
        lines[old[0]] = text
    else:
        at = end
        while at > start + 1 and not lines[at - 1].strip():
            at -= 1
        lines.insert(at, text)
    write_ledger(ledger, lines)


def followups(ledger, days=FOLLOWUP_DAYS, transcripts=True, now=None):
    """{propose, recheck}: things that reached prod, staging or a merge in the last `days` with no Verifications row,
    and rows left "not-exercised" whose Re-check time has come. Strongest place first, then newest."""
    now = now or time.time()
    since = now - days * 86400
    hits = ledger_hits(ledger, since, now) + (transcript_hits(ledger, since) if transcripts else [])
    things = {}
    for h in hits:
        t = things.setdefault(h["key"], dict(h, sources=[]))
        if (RANK[h["where"]], h["date"] or 0) > (RANK[t["where"]], t["date"] or 0):
            t.update(where=h["where"], date=h["date"], evidence=h["evidence"])
        if h["source"] not in t["sources"]:
            t["sources"].append(h["source"])
    rows, recheck = verification_rows(ledger), []
    for key, row in rows.items():
        if row["result"].lower().replace(" ", "-") not in ("not-exercised", "not-exercised-yet"):
            continue
        try:
            due = time.mktime(time.strptime(row["recheck"], TIME_FORMAT)) <= now
        except ValueError:
            due = True
        if due:
            recheck.append(row)
    propose = [t for key, t in things.items() if key not in rows]
    propose.sort(key=lambda t: (-RANK[t["where"]], -(t["date"] or 0)))
    return dict(propose=propose, recheck=recheck)


def followup_hours():
    try:
        return float(os.environ.get("SESSION_GUIDE_FOLLOWUP_HOURS", FOLLOWUP_HOURS))
    except ValueError:
        return FOLLOWUP_HOURS


def followup_due(ledger):
    """How many things a review would find in the ledger alone, when a review is due; else 0. Off at 0 hours."""
    hours, last = followup_hours(), last_review(ledger)
    if hours <= 0 or (last and time.time() - last < hours * 3600):
        return 0
    found = followups(ledger, transcripts=False)
    return len(found["propose"]) + len(found["recheck"])


def describe_followup(t):
    when = time.strftime("%m-%d", time.localtime(t["date"])) if t["date"] else "undated"
    return "%s %s, seen %s (%s): %s" % (t["key"], "on " + t["where"] if t["where"] in ("prod", "staging") else t["where"],
                                       when, "; ".join(t["sources"][:3]), t["evidence"][:180])


def cmd_followups(args):
    ledger = os.path.expanduser(args.ledger or require_ledger())
    found = followups(ledger, args.days, not args.ledger_only)
    for t in found["propose"][:args.limit]:
        print("Follow-up: " + describe_followup(t))
    if len(found["propose"]) > args.limit:
        print("... and %d more (--limit)" % (len(found["propose"]) - args.limit))
    for row in found["recheck"]:
        print("Re-check: %s on %s: not exercised yet at %s (%s)" % (row["thing"], row["where"], row["checked"],
                                                                   row["evidence"]))
    last = last_review(ledger)
    if args.reviewed:
        stamp_review(ledger)
        last = time.time()
    hours = followup_hours()
    nxt = ("off" if hours <= 0 else time.strftime(TIME_FORMAT, time.localtime(last + hours * 3600)) if last else "now")
    print("%d to propose, %d to re-check; last review %s; next review %s"
          % (len(found["propose"]), len(found["recheck"]),
             time.strftime(TIME_FORMAT, time.localtime(last)) if last else "never", nxt))
    return 0


def cmd_verification(args):
    ledger = os.path.expanduser(args.ledger or require_ledger())
    result = args.result.lower().replace(" ", "-").replace("_", "-")
    result = "not-exercised" if result == "not-exercised-yet" else result
    if result not in RESULTS:
        raise SystemExit("result is one of: %s" % ", ".join(RESULTS))
    thing = " ".join(args.thing.split())
    if not thing:
        raise SystemExit("say what was verified, for example '#5560 box default fix'")
    key, now = thing_key(thing), time.time()
    old = verification_rows(ledger).get(key, {})
    seen = [h for h in ledger_hits(ledger, 0, now) if h["key"] == key]
    where = args.where or old.get("where") or (max(seen, key=lambda h: RANK[h["where"]])["where"] if seen else "—")
    evidence = " ".join((args.evidence or "").split()) or old.get("evidence") or "—"
    recheck = (time.strftime(TIME_FORMAT, time.localtime(now + args.recheck_hours * 3600))
               if result == "not-exercised" else "—")
    write_row(ledger, VERIFY_SECTION, VERIFY_SECTION, VERIFY_TABLE, lambda cells: thing_key(cells[0]), key,
              [thing, where, result, time.strftime(TIME_FORMAT, time.localtime(now)), evidence, recheck], before="## Log")
    print("%s: %s (%s)%s" % (thing, result, where, "; re-check from " + recheck if result == "not-exercised" else ""))
    return 0


def cmd_sweep(args):
    ledger = args.ledger or marker_content(resolve_session(None))
    if not ledger or not os.path.isfile(os.path.expanduser(ledger)):
        raise SystemExit("no ledger: pass its path, or run this from the guide")
    ledger = os.path.expanduser(ledger)
    found = untracked(ledger, os.environ.get("CLAUDE_CODE_SESSION_ID", ""), args.hours)
    minutes = new_session_minutes()
    if args.defaults and minutes > 0:
        apply_defaults(ledger, found, minutes)
    else:
        for session in found:
            print(describe(session))
        print("New: %d" % len(found))
    for sid in closable(os.path.expanduser(ledger)):
        print("Closable: [%s] has only DONE rows but is still marked; run `done %s`" % (sid[:8], sid))
    settle_closed()  # renames the ones whose process has ended
    items = held_now()
    for sid, _pid, mb in items:
        print("Held: [%s] is closed but a process still holds it (%s): stop it with claude stop %s"
              % (sid[:8], machine_module().mb_text(mb), sid[:8]))
    for line in held_lines(items):
        print(line)
    return 0


SESSIONS_TABLE = ["| Title [id6] | Level | Role / stream | Worktree @ sha | Address | Ctx | Last seen |\n",
                  "|---|---|---|---|---|---|---|\n"]


def sessions_columns(ledger):
    """How many cells the ## Sessions table's header has (the default table's 7 when there is none)."""
    inside = False
    for line in open(ledger, errors="replace"):
        if line.startswith("## "):
            inside = line.strip() == "## Sessions"
        elif inside and line.lstrip().startswith("|"):
            return len(split_row(line))
    return len(SESSIONS_TABLE[0].strip().strip("|").split("|"))


def default_new(ledger, found):
    """(still new, [(session, level)] defaulted): the guide hook's own `sweep --defaults`. A session with no row past
    the default (SESSION_GUIDE_NEW_SESSION_MINUTES, 0 = never) gets its default level now, so the user's own sessions
    (a Ghostty or Zed tweak, a standup) become ACTIVE rows instead of staying "new" for as long as the guide model
    doesn't run the command the hook asked for. A failed write leaves them new: the hook still names them."""
    minutes = new_session_minutes()
    if minutes <= 0 or not found:
        return found, []
    past = [s for s in found if time.time() >= default_at(s, minutes)]
    if not past:
        return found, []
    try:
        done = apply_defaults(ledger, past, minutes, quiet=True)
    except OSError:
        return found, []
    taken = {s["id"] for s, _level in done}
    return [s for s in found if s["id"] not in taken], done


def apply_defaults(ledger, found, minutes, quiet=False):
    """`sweep --defaults`: every session with no row that is older than `minutes` gets its default marker (guided and
    watched are kept) and a Sessions row, padded to the header's width; younger ones are only announced (not when
    `quiet`). Returns [(session, level)] of the ones defaulted."""
    width, now, stamp, done = sessions_columns(ledger), time.time(), time.strftime(TIME_FORMAT), []
    for session in found:
        level = default_level(session)
        title = (session["title"] or "no title yet").replace("'", "")
        if now < default_at(session, minutes):
            if not quiet:
                print("New: '%s' [%s] defaults to %s at %s" % (title, session["id"][:8], level, time.strftime(
                    "%H:%M", time.localtime(default_at(session, minutes)))))
            continue
        write_marker(session["id"], default_marker(session))
        note = "default level %s (no word in %g min)" % (stamp, minutes)
        row = ["'%s' [%s]" % (title, session["id"][:6]), level, note] + [""] * max(0, width - 3)
        write_row(ledger, "## Sessions", "## Sessions", SESSIONS_TABLE, lambda cells: row_id(cells[0]), session["id"][:6],
                  row, before="## Decisions")
        done.append((session, level))
        if not quiet:
            print("Defaulted: '%s' [%s] -> %s" % (title, session["id"][:8], level))
    return done


def cmd_working(args):
    ledger = os.path.expanduser(args.ledger or require_ledger())
    working = working_workers(ledger, os.environ.get("CLAUDE_CODE_SESSION_ID", ""))
    for worker in working:
        print("Working: " + with_icon(ledger, worker["session"]))
    away = bool(away_module() and away_module().away_now(away_module().read(ledger)))
    needs = needs_sentence(ledger, needs_rows(ledger, os.environ.get("CLAUDE_CODE_SESSION_ID", ""))) \
        if working and not away else ""
    print(workers_sentence(ledger, working, away, needs))
    return 0


def cmd_finished(args):
    """The sessions that ended on their own, or `--reviewed`: mark them looked at. Only `--reviewed` writes (and a
    listing remembers `claude -p` runs that ended well), in <ledger dir>/finished.json."""
    module = finished_module()
    if module is None:
        raise SystemExit("guide_finished.py can't be loaded from %s" % os.path.dirname(os.path.abspath(__file__)))
    return module.print_finished(os.path.expanduser(args.ledger or require_ledger()), args.hours, args.reviewed,
                                 os.environ.get("CLAUDE_CODE_SESSION_ID", ""))


def cmd_reconcile(args):
    """Print reconcile's flags for a ledger. Reads only, so it runs against any ledger without being its guide."""
    ledger = os.path.expanduser(args.ledger or require_ledger())
    module = reconcile_module()
    if module is None:
        raise SystemExit("guide_reconcile.py is missing next to %s" % os.path.abspath(__file__))
    if not os.path.isfile(ledger):
        raise SystemExit("no ledger at %s" % ledger)
    flags = module.reconcile(ledger, grace_minutes=args.grace_minutes, me=os.environ.get("CLAUDE_CODE_SESSION_ID", ""))
    for flag in flags:
        print(module.describe(flag, "python3 " + os.path.abspath(__file__)))
    print("%d to reconcile" % len(flags) if flags else "Nothing to reconcile: every open row matches its session.")
    for line in held_lines():
        print(line)
    return 0


def full_id(id8, wait=5.0):
    """The full session id behind the short id `claude --bg` prints: its job's state.json, else its transcript's name.
    Waits up to `wait` seconds for either to appear; None when neither does."""
    end = time.time() + wait
    while True:
        try:
            with open(os.path.join(config_dir(), "jobs", id8, "state.json")) as f:
                sid = json.load(f).get("sessionId") or ""
            if sid.startswith(id8):
                return sid
        except (OSError, ValueError):
            pass
        hits = glob.glob(os.path.join(config_dir(), "projects", "*", id8 + "*.jsonl"))
        if len(hits) == 1:
            return os.path.basename(hits[0])[:-6]
        if time.time() >= end:
            return None
        time.sleep(0.05)


def cmd_launch(args):
    """Start a worker with `claude --bg <args>` and mark it guided (or watched) before its first tool call.

    `claude --bg` ignores --session-id, and --resume of an unknown id fails, so a new session's id is known only once
    the command prints it ("backgrounded · <id8>"); the marker is written right then, while the command may still run
    and the worker's first model call is in flight. With `--resume <id>` the id is known first, so the marker is
    written before the command runs. SESSION_GUIDE_CLAUDE names another binary (tests)."""
    import shlex
    import subprocess
    level = WATCHED if args.watched else GUIDED
    extra = list(args.claude_args)
    if extra[:1] == ["--"]:
        extra = extra[1:]
    if not extra:
        raise SystemExit("pass the claude arguments after --, for example: launch -- --model sonnet \"<brief>\"")
    joined = joined_flags(extra)
    if joined:
        raise SystemExit("not launching: %r is several flags in ONE argument, and claude would stop with \"unknown "
                         "option\" before it starts. In zsh an unquoted $VAR holding flags is not split: write ${=VAR}, "
                         "or put the flags in an array, or pass them one by one." % joined)
    if not launch_check(args.force):
        return 1
    ledger = launch_ledger(args)
    before = resolve_session(args.successor_of) if args.successor_of else None
    stream = launch_stream(args, ledger, before)  # first: a wrong key starts nothing
    for warning in launch_warnings(args, extra):
        print(warning)
    asked = list(extra)  # what the caller passed: the successor note and its HANDED OFF line name that, not our title
    resuming = resumes(extra)  # an existing session (--resume, -r, --continue, -c): never claude rm it
    given = flag_value(extra + [""] if extra[-1].startswith("-") else extra, "--resume", "-r") if resuming else ""
    sid = resolve_session(given) if given else None
    if sid and guide_or_closed(marker_content(sid)):
        raise SystemExit("%s is a guide or closed; it is not launched as a worker" % sid[:8])
    extra = launch_named(extra, level, stream, before, args, sid or "")
    extra = prompt_to_file(extra, ledger or (os.path.expanduser(args.ledger) if args.ledger else guide_ledger()))
    extra = deny_tools(extra, ([] if args.allow_ask else ["AskUserQuestion"]) + (list(LEAN_DENIED) if args.lean else []))
    command = shlex.split(os.environ.get("SESSION_GUIDE_CLAUDE") or "claude")
    command += [] if "--bg" in extra or "--background" in extra else ["--bg"]
    command += extra
    resumed, was = sid, marker_content(sid) if sid else None
    if resumed:
        write_marker(sid, level)  # before the command: the resumed session's first tool call already sees it
        put_on_stream(stream, sid)
    try:
        proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    except OSError as error:
        if resumed:
            restore_marker(sid, was)
        raise SystemExit("could not run %s: %s; nothing started" % (command[0], error))
    printed, refused = None, False
    for line in proc.stdout:
        sys.stdout.write(line)
        sys.stdout.flush()
        found = re.search(r"\bbackgrounded\W+([0-9a-f]{8})\b", line)
        if found and not printed:
            printed = found.group(1)
            if not (sid and sid.startswith(printed)):
                sid = full_id(printed)
                was = marker_content(sid) if sid and resuming else was  # --continue: known only now
                refused = bool(sid and resuming and guide_or_closed(was))
                if refused:
                    print("[%s] is a guide or closed: it keeps its level, not marked %s" % (sid[:8], level))
                elif sid:
                    write_marker(sid, level)  # now, while the worker's first model call is still in flight
                    put_on_stream(stream, sid)
    code = proc.wait()
    if not printed:
        if resumed:
            restore_marker(sid, was)
        print("claude exited %d without printing a session id; %s" % (
            code, "[%s] did not start: its level is set back; resume it again" % sid[:8] if resumed else "nothing marked for it"))
        return code or 1
    failed, job = launch_failure(printed)
    if code and not failed:
        print("claude exited %d after printing job [%s], whose state does not say failed: check it with peek.py before "
              "doing anything to it." % (code, printed))
        return code
    if failed and resuming:
        if sid and not refused:  # its level goes back to what it was; the session itself never started
            restore_marker(sid, was)
        print("FAILED: the resume of [%s] ended before it started: %s. Its level is set back and the session stays "
              "resumable (do not remove it): fix the arguments and resume it again."
              % (sid[:8] if sid else printed, failed))
        return 1
    tree = live_worktree(job)  # the same record the failure was read from
    if failed and tree:
        print("FAILED: job [%s] ended: %s. It has a worktree (%s): look at it before removing anything." % (printed, failed, tree))
        return 1
    if failed and "before init" not in failed:  # it may have run: only a job that never started is safe to remove
        print("FAILED: job [%s] ended: %s. Check it with peek.py before doing anything to it." % (printed, failed))
        return 1
    if failed:
        print("FAILED: job [%s] ended before it started: %s. Nothing runs; fix the arguments and launch again%s."
              % (printed, failed, ", then close [%s] with `done %s`" % (sid[:8], sid[:8]) if sid else ""))
        print("Take its row out of the agents view (a Bash call of its own; it has no worktree, nothing is lost): "
              "claude rm %s" % printed)
        return 1
    if not sid:
        print("launched [%s] but found no full session id for it in 5 s: run `python3 %s %s %s` now"
              % (printed, os.path.abspath(__file__), level, printed))
        return 1
    if refused:  # --continue picked a guide or closed session: no level, so no Sessions row and no successor note
        print("launched [%s]; a guide or closed session: not marked, no row" % sid[:8])
        return 0
    said = "launched [%s] %s, marked %s the moment it started." % (sid[:8], sid, level)
    if not before:
        print("%s Give it its Sessions row now: | <title> [%s] | %s | ... |"
              % (said, sid[:6], "WATCHED" if args.watched else "MANAGED"))
        return 0
    note = write_successor_note(ledger, before, sid, asked)
    if is_guide_of(ledger):
        print("%s Give it its Sessions row now: | <title> [%s] | %s | ... |"
              % (said, sid[:6], "WATCHED" if args.watched else "MANAGED"))
    else:
        print(said)
        print("Now send your guide: HANDED OFF: successor '%s' [%s] started (%s/%s)"
              % (note["name"], sid[:8], note["model"] or "default", note["effort"] or "default"))
    return 0


def restore_marker(session_id, content):
    """Put a session's marker back as it was before a launch that did not start (None: no marker)."""
    if content:
        write_marker(session_id, content)
    elif os.path.isfile(marker(session_id)):
        os.remove(marker(session_id))


def joined_flags(extra):
    """The first argument that is several flags glued into one ("--disallowedTools A B --mcp-config x", what zsh passes
    for an unquoted $FLAGS), or "": it starts with "-", has whitespace, and no "=" before that whitespace. An "--opt=..."
    argument is never flagged, since its value may hold anything ("--append-system-prompt=Use --help first"). The last
    argument (the prompt) counts only when it starts with a long option, as a lone "--model sonnet --resume abc" does."""
    for n, arg in enumerate(extra):
        words = arg.split()
        if n == len(extra) - 1 and not re.match(r"--[A-Za-z]", arg):
            continue
        if arg.startswith("-") and len(words) > 1 and "=" not in words[0]:
            return arg
    return ""


def launch_failure(id8):
    """(detail, job state) when `claude --bg` printed an id but the job's state is `failed` (most often "exit 1 before
    init - error: unknown option ..."), watched for SESSION_GUIDE_LAUNCH_SETTLE seconds (default 3); else ("", {}). Such a job shows in the agents view as a completed row with no prefix, so it must not read "launched"."""
    end = time.time() + env_number("SESSION_GUIDE_LAUNCH_SETTLE", LAUNCH_SETTLE_SECONDS)
    while True:
        info = job_info(id8)
        if info.get("state") == "failed":
            return str(info.get("detail") or "state failed").strip(), info
        if time.time() >= end:
            return "", {}
        time.sleep(0.1)


def launch_check(force):
    """True when a launch may go on. Red memory (free under 15%, swap over 90%) refuses unless `force`; yellow (free
    under 30%) warns. Both say which closed sessions to stop first. Memory that can't be read: no check."""
    machine = machine_module()
    try:
        mem = machine.memory_state()
        lvl = machine.level(mem, **machine.thresholds(config_dir()))
    except Exception:
        return True
    if lvl == "green":
        return True
    items = held_now()
    how = ("%s%% of memory is free" % ("%d" % round(mem["free_pct"]) if mem.get("free_pct") is not None else "?")
           + (", swap %d%% used" % round(mem["swap_pct"]) if mem.get("swap_pct") is not None else ""))
    stop = ("Stop the closed sessions that still hold memory first (one Bash call of its own, largest first): %s"
            % machine.stop_line(items)) if items else "No closed session holds memory: wait for a heavy job to end."
    if lvl == "red" and not force:
        print("Not launching: %s. %s\nOr pass --force to start anyway." % (how, stop))
        return False
    print("%s: %s. %s" % ("Warning" if lvl == "yellow" else "Launching anyway (--force)", how, stop))
    return True


def flag_value(args, *names):
    """The value after the first of `names` in a claude argument list (`--name x` or `--name=x`), or "". The last
    argument is the prompt, never a value."""
    for n, arg in enumerate(args[:-1]):
        for name in names:
            if arg == name:
                return args[n + 1]
            if arg.startswith(name + "="):
                return arg[len(name) + 1:]
    return ""


BRIEF_NAME = re.compile(r"\A\s*You are '([^'\n]{1,80})'")  # the first words of a worker brief: "You are 'billing lead (3)', ..."


def launch_named(extra, level, stream, before, args, resumed=""):
    """`extra` with a `--name` that already carries the level prefix and the stream icon, so the worker's title is right
    from its first moment, whether or not a hook gets to run or the marker is written yet.

    Claude Code gives a session started with no --name its own title (nameSource "auto") only after its first turn, and
    the hooks can't prefix a title that is not there yet: successors started that way never got the prefix or the icon.
    So with none passed the name is taken from the brief ("You are '<name>'"), else from the predecessor's own title;
    with neither, a warning says to pass one. A session resumed by id (`--resume <id>`) is named the same way, since
    Claude Code otherwise brings back its old title with no prefix ("notes helper tests" for 'notes lead'): from
    --name, its brief, its Sessions row in the guide's ledger, or its own last title, in that order. `--continue`
    names no session, so it is left alone. `resumed` is the resumed session's full id (cmd_launch resolves every
    spelling: --resume, --resume=, -r, a prefix). The hook still prefixes later renames, and strips the same prefix
    when the level changes."""
    if resumes(extra) and not resumed:
        return extra
    name = flag_value(extra, "--name", "-n")
    bare, how = name, ""
    if not bare:
        found = BRIEF_NAME.match(extra[-1]) if extra else None
        bare = found.group(1).strip() if found else ""
        how = " (from its brief)"
    if not bare and before:
        bare, how = predecessor_name(before), " (its predecessor's)"
    if not bare and resumed:
        bare, how = ledger_row_name(args, resumed), " (its Sessions row)"
    if not bare and resumed:
        bare, how = predecessor_name(resumed), " (its own title)"
    if not bare:
        print("warning: no --name, and none to be found in the brief (\"You are '<name>'\"): the worker gets no prefix or "
              "icon until Claude Code names it, and may never. Pass --name.")
        return extra
    icon = ""
    if stream:
        try:
            streams = streams_module()
            icon = streams.read(stream[0]).get(stream[1], {}).get("icon", "") if streams.enabled() else ""
        except Exception:
            icon = ""
    title = worker_title(level, bare, icon, sid=resumed) or bare
    if not name:
        print("naming it %r%s: no --name was passed" % (title, how))
        return ["--name", title] + extra
    given = [n for n, arg in enumerate(extra[:-1]) if arg in ("--name", "-n") or arg.startswith("--name=")]
    out = list(extra)
    n = given[0]
    if out[n].startswith("--name="):
        out[n] = "--name=" + title
    else:
        out[n + 1] = title
    return out


def ledger_row_name(args, session_id):
    """The title in the guide's Sessions row for session_id, without its [id6], or "" (no ledger, no row)."""
    try:
        ledger = os.path.expanduser(args.ledger) if getattr(args, "ledger", None) else guide_ledger()
        cell = session_levels(ledger)[session_id[:6].lower()][1] if ledger else ""
    except (OSError, KeyError):
        return ""
    return re.sub(r"\s*\[[0-9a-fA-F]{6,36}\]", "", cell).strip()


RESUME_FLAGS = ("--resume", "-r", "--continue", "-c")


def resumes(extra):
    """True when the claude args resume or continue a session (any flag form; the last arg is the prompt unless it is a flag)."""
    flags = extra if extra and extra[-1].startswith("-") else extra[:-1]
    return any(a in RESUME_FLAGS or a.startswith("--resume=") for a in flags)


def predecessor_name(session_id):
    """The bare name of the session a successor takes over from: its job's name with the level, closed mark and icon off."""
    name = str(job_info(session_id).get("name") or "").strip()
    if not name:
        return ""
    closed = done_prefix().strip()  # worker_title takes the closed mark off only when it is putting one on
    if closed and name.startswith(closed):
        name = name[len(closed):].lstrip()
    icons = title_icons(session_id)
    return worker_title(None, name, "", (icons[0],) + tuple(icons[1]) + ("\0",), sid=session_id) or name


def write_successor_note(ledger, before, sid, claude_args):
    """<ledger folder>/successors/<new id8>.json: what a guide needs to give the new session its row. Returns it."""
    note = dict(of=before, id=sid, name=flag_value(claude_args, "--name", "-n"), model=flag_value(claude_args, "--model"),
                effort=flag_value(claude_args, "--effort"), by=os.environ.get("CLAUDE_CODE_SESSION_ID", ""),
                at=time.strftime(TIME_FORMAT))
    folder = os.path.join(os.path.dirname(os.path.abspath(ledger)), "successors")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, sid[:8] + ".json"), "w") as f:
        json.dump(note, f, indent=1)
    return note


def is_guide_of(ledger):
    """True when this session ($CLAUDE_CODE_SESSION_ID) is a live guide marked with `ledger`."""
    content = marker_content(os.environ.get("CLAUDE_CODE_SESSION_ID") or "-")
    return bool(content) and content not in WORKER_MARKERS + (RETIRED, DONE) and \
        os.path.abspath(os.path.expanduser(content)) == os.path.abspath(ledger)


def folder_trusted(path):
    """True / False from Claude Code's config (`projects[<path>].hasTrustDialogAccepted` for the folder or a parent),
    None when it can't be told (no readable config, or no `projects` in it)."""
    home = os.environ.get("CLAUDE_CONFIG_DIR")
    config = os.path.join(home, ".claude.json") if home and os.path.isfile(os.path.join(home, ".claude.json")) \
        else os.path.expanduser("~/.claude.json")
    try:
        with open(config) as f:
            projects = json.load(f)["projects"]
        if not isinstance(projects, dict):
            return None
    except (OSError, ValueError, KeyError, TypeError):
        return None
    here = os.path.abspath(path)
    while True:
        entry = projects.get(here)
        if isinstance(entry, dict) and entry.get("hasTrustDialogAccepted") is True:
            return True
        if os.path.dirname(here) == here:
            return False
        here = os.path.dirname(here)


def launch_warnings(args, claude_args):
    """Lines to print before a launch starts; never a failure."""
    found = []
    if args.successor_of and "uds:" not in claude_args[-1]:
        found.append("warning: the prompt names no uds: socket, so the successor won't know where to report")
    if claude_args and not is_flag(claude_args[-1]):
        for where, text in stale_merge_lines(claude_args[-1])[:3]:
            found.append("warning: %s says a stage-branch merge waits for an approval in the worker's own window "
                         "(\"%s\"). If a FINAL decision lets leads merge stage branches, fix that line (and the resume "
                         "file it came from): it copies itself into every successor." % (where,
                                                                                         " ".join(text.split())[:140]))
    if folder_trusted(os.getcwd()) is False:
        found.append("warning: %s is not a trusted folder; a --bg session started here stops at the trust dialog. "
                     "Launch from the folder your own session runs in and give the worktree as an absolute path."
                     % os.getcwd())
    return found


PROMPT_FILE_BYTES = 2048  # SESSION_GUIDE_PROMPT_FILE_BYTES: a longer prompt goes to a file (0: never)


def prompt_to_file(claude_args, ledger):
    """`claude_args` with a long prompt (the last argument, over PROMPT_FILE_BYTES) written to
    <ledger folder>/prompts/<name>-<time>-<random>.md (no ledger: <config>/session-guide/prompts/) and replaced by a short one
    that keeps the brief's "You are '<name>'" and says to read and follow that file. Long inline prompts made
    `claude --bg` exit before init (a 7 KB pasted RESUME, 12-20), and every byte of them sits in the worker's context
    from its first turn."""
    try:
        limit = int(os.environ.get("SESSION_GUIDE_PROMPT_FILE_BYTES", PROMPT_FILE_BYTES))
    except ValueError:
        limit = PROMPT_FILE_BYTES
    if not claude_args or is_flag(claude_args[-1]) or not limit or (
            len(claude_args) > 1 and claude_args[-2] in VALUE_FLAGS):  # the last word is an option's value, no brief
        return claude_args
    prompt = claude_args[-1]
    size = len(prompt.encode("utf-8"))
    if size <= limit:
        return claude_args
    folder = os.path.join(os.path.dirname(os.path.abspath(ledger)) if ledger else
                          os.path.join(config_dir(), "session-guide"), "prompts")
    found = BRIEF_NAME.match(prompt)
    name = found.group(1) if found else (flag_value(claude_args, "--name", "-n") or "worker")
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:48] or "worker"
    os.makedirs(folder, exist_ok=True)
    import tempfile  # a name no other launch can have, even two of the same worker in the same second
    handle, target = tempfile.mkstemp(prefix="%s-%s-" % (slug, time.strftime("%Y%m%d-%H%M%S")), suffix=".md",
                                      dir=folder)
    with os.fdopen(handle, "w", encoding="utf-8") as f:
        f.write(prompt if prompt.endswith("\n") else prompt + "\n")
    short = ("You are '%s'. " % found.group(1) if found else "") + \
        "Your full brief is in %s (%.1f KB): read all of it with the Read tool first, then follow it exactly." % (
            target, size / 1024.0)
    print("prompt is %.1f KB: written to %s; the worker gets a %d-byte prompt that points to it" % (
        size / 1024.0, target, len(short.encode("utf-8"))))
    return claude_args[:-1] + [short]


# claude options that take a value as the next word: a launch with no brief can end in one of them.
VALUE_FLAGS = {"--append-system-prompt", "--system-prompt", "--model", "--effort", "--name", "-n", "--mcp-config",
               "--settings", "--resume", "-r", "--permission-mode", "--add-dir", "--allowedTools",
               "--disallowedTools", "--agents", "--fallback-model", "--session-id"}


def is_flag(arg):
    """True for a claude option ("-c", "--model", "--name=x"), False for a prompt, even one that starts with a
    Markdown bullet ("- step 1 ...")."""
    return bool(re.match(r"-{1,2}[A-Za-z][\w-]*(=|$)", arg))


# A brief (or a file it names) that still says a merge into a stage branch waits for the user's approval in the
# worker's own window. When a FINAL decision has since let leads merge stage branches, that line is stale and copies
# itself into every successor's resume file. Merges into the main branches are left alone.
# Not such a rule: one that lifts the approval ("without", "no longer"), or a merge into a main branch.
STAGE_RULE_EXEMPT = re.compile(r"\bwithout\s+(an?\s+)?in-window\b|\b(no longer|not needed|needn't|doesn't need|don't "
                               r"need)\b|"
                               r"\binto\s+(main|master|develop|release\S*)\b", re.I)
IN_WINDOW_STAGE = re.compile(r"stage[^.\n]{0,200}\bin-window\b|\bin-window\b[^.\n]{0,200}stage", re.I)
IN_WINDOW_MERGE = re.compile(r"merg\w*[^.\n]{0,160}\b(approv\w*|permission|says? yes|typed?|ok)\b[^.\n]{0,80}\b(in|from)\s+(your|its|the "
                             r"(lead|worker)'?s?)\s+(own\s+)?window", re.I)
IN_WINDOW_FIRST = re.compile(r"\b(approv\w*|permission)\b[^.\n]{0,80}\b(in|from)\s+(your|its|the (lead|worker)'?s?)\s+"
                             r"(own\s+)?window[^.\n]{0,80}\bmerg", re.I)


def stage_merge_rules(text):
    """The matched text of each sentence in `text` that makes a stage-branch merge wait for the user's approval in
    the worker's own window."""
    found = []
    # A sentence may wrap over lines; a blank line or a list item starts a new one.
    for sentence in re.split(r"(?<=[.!?])\s+|\n\s*\n|\n\s*(?:[-*]|\d+[.)])\s", text):
        sentence = " ".join(sentence.split())
        low = sentence.lower()
        if "stage" not in low or "merg" not in low or STAGE_RULE_EXEMPT.search(sentence):
            continue
        hit = IN_WINDOW_MERGE.search(sentence) or IN_WINDOW_FIRST.search(sentence) or IN_WINDOW_STAGE.search(sentence)
        if hit:
            found.append(hit.group(0))
    return found


def stale_merge_lines(prompt):
    """(where, matched text) for each sentence in the prompt, and in the .md files it names by absolute path (at most
    5, each under 200 KB), that makes a stage-branch merge wait for an approval in the worker's own window."""
    found = [("prompt", text) for text in stage_merge_rules(prompt)]
    for path in re.findall(r"(/[^\s'\"`]+\.md)\b", prompt)[:5]:
        try:
            if not os.path.isfile(path) or os.path.getsize(path) > 200 * 1024:
                continue
            with open(path, errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        found += [(path, hit) for hit in stage_merge_rules(text)]
    return found


DISALLOWED = ("--disallowedTools", "--disallowed-tools")


def deny_tools(claude_args, tools):
    """`claude_args` with `tools` denied: added as the first value of the first --disallowedTools / --disallowed-tools
    flag (separate or `=` form, comma or space separated values) when one is there and lacks them, else as one
    `--disallowedTools=<tools>` token first (the `=` form is a single value, so it can't swallow the prompt)."""
    args, flags, have = list(claude_args), [], set()
    for n, arg in enumerate(args):
        name = arg.split("=", 1)[0]
        if name not in DISALLOWED:
            continue
        flags.append(n)
        if "=" in arg:
            values = [arg.split("=", 1)[1]]
        else:
            end = next((i for i in range(n + 1, len(args)) if args[i].startswith("-")), len(args))
            values = args[n + 1:min(end, len(args) - 1)]
        have.update(v for value in values for v in re.split(r"[,\s]+", value) if v)
    missing = [t for t in tools if t not in have]
    if not missing:
        return args
    joined = ",".join(missing)
    if not flags:
        return ["--disallowedTools=" + joined] + args
    n = flags[0]
    if "=" in args[n]:
        name, value = args[n].split("=", 1)
        args[n] = "%s=%s" % (name, joined + ("," + value if value else ""))
    else:
        args.insert(n + 1, joined)
    return args


def launch_ledger(args):
    """The guide's ledger for --stream / --successor-of: --ledger, else this guide's own; None for a plain launch."""
    if not args.stream and not args.successor_of:
        return None
    if args.ledger:
        ledger = os.path.expanduser(args.ledger)
        if not os.path.isfile(ledger):
            raise SystemExit("no ledger at %s" % ledger)
        return ledger
    ledger = guide_ledger()
    if ledger is None and args.successor_of:
        raise SystemExit("pass --ledger <the guide's ledger path from your contract>")
    return os.path.expanduser(require_ledger())


def launch_stream(args, ledger, before=None):
    """(ledger, key) of the stream `launch` puts the worker on, or None. SystemExit when the stream can't be had: nothing
    has started yet. A predecessor on no stream (or on one that ended) gives none, with a line that says so."""
    if not ledger:
        return None
    streams = streams_module()
    if streams is None:
        raise SystemExit("guide_streams.py can't be loaded; launch without --stream / --successor-of")
    key = args.stream
    if not key:
        key = streams.stream_key_of(ledger, before)
        found = streams.read(ledger).get(key) if key else None
        if not found or found["state"] != "open":
            print("warning: %s is on no open stream, so its successor starts with no icon; `stream assign <key> "
                  "<new id>` gives it one" % before[:8])
            return None
    if streams.stream(streams.read(ledger), key)["state"] != "open":
        raise SystemExit("stream %s has ended; `stream add %s` reopens it" % (key, key))
    return ledger, key


def put_on_stream(stream, session_id):
    """Best effort: the worker runs already, so a failure is a line to act on, never a stop."""
    if stream:
        try:
            print(streams_module().assign(stream[0], stream[1], session_id))
        except (Exception, SystemExit) as error:
            print("no stream icon for %s: %s" % (session_id[:8], error))


def cmd_unguided(args):
    sid = resolve_session(args.session)
    content = marker_content(sid)
    if content is not None and content not in WORKER_MARKERS:
        print("%s is %s, not a guided or watched worker; left as it is"
              % (sid[:8], "closed" if content == DONE else "a guide"))
        return 0
    write_marker(sid, UNGUIDED)
    print("%s is unmanaged; the prefix comes off its title on its next prompt" % sid[:8])
    return 0


def guide_ledger():
    """The ledger in this session's guide marker, else the one ledger all guide markers name, else None."""
    own = marker(os.environ.get("CLAUDE_CODE_SESSION_ID") or "-")
    found = set()
    for path in [own] + glob.glob(os.path.join(config_dir(), "session-guide", "guides", "*")):
        content = open(path).read().strip() if os.path.isfile(path) else ""
        if content and content not in WORKER_MARKERS + (RETIRED, DONE) and os.path.isfile(os.path.expanduser(content)):
            if path == own:
                return os.path.expanduser(content)
            found.add(os.path.expanduser(content))
    return found.pop() if len(found) == 1 else None


def close_rows(ledger, session_id):
    """Set the Level of every Sessions row naming `session_id` to DONE; how many rows changed."""
    want, changed, in_sessions, out = session_id[:6].lower(), 0, False, []
    for line in open(ledger, errors="replace").read().splitlines(True):
        if line.startswith("## "):
            in_sessions = line.strip() == "## Sessions"
        elif in_sessions and line.lstrip().startswith("|"):
            parts = line.split("|")
            if len(parts) > 3 and row_id(parts[1]) == want and parts[2].split()[:1] not in ([], ["DONE"]):
                parts[2] = re.sub(r"\S+", "DONE", parts[2], count=1)
                line, changed = "|".join(parts), changed + 1
        out.append(line)
    if changed:
        with open(ledger + ".tmp", "w") as f:
            f.write("".join(out))
        os.replace(ledger + ".tmp", ledger)
    return changed


def live_session_ids():
    """The session ids a running Claude process holds (~/.claude/sessions/<pid>.json with a live pid)."""
    return set(live_sessions())


def live_sessions():
    """{session id: pid} for every session a running Claude process holds (~/.claude/sessions/<pid>.json, live pid)."""
    found = {}
    for path in glob.glob(os.path.join(config_dir(), "sessions", "*.json")):
        try:
            with open(path) as f:
                info = json.load(f)
            sid, pid = info["sessionId"], int(info["pid"])
        except (OSError, ValueError, KeyError, TypeError):  # unreadable, half written or not a process file
            continue
        try:
            os.kill(pid, 0)
        except PermissionError:
            pass  # the process exists, it is just not ours
        except OSError:
            continue
        found[sid] = pid
    return found


def held_now(fresh=True):
    """[(session id, pid, tree MB)] of closed sessions a live process still holds, largest first; [] when unreadable."""
    try:
        machine = machine_module()
        if fresh:  # the CLI commands read the machine as it is now and write nothing
            return machine.held(config_dir(), live_sessions())
        return machine.held_of(machine.snapshot(config_dir(), live_sessions()))
    except Exception:
        return []


def held_lines(items=None):
    """The `Held: N closed sessions, X GB` summary and the one `claude stop a && claude stop b` line; [] when none."""
    items = held_now() if items is None else items
    if not items:
        return []
    machine = machine_module()
    return [machine.summary(items), "Stop them now (one Bash call of its own): " + machine.stop_line(items)]


def session_alive(session_id):
    """True when a running Claude process holds this session."""
    return session_id in live_session_ids()


def retitle_stopped_job(session_id, content=DONE):
    """Put the closed title (or the one for `content`) into the job's state.json `name`, which is what `claude agents` and claude-top show, when
    no process holds the session. Returns a line to print, or None when there is nothing to do.

    Claude Code has no command that renames a session without running a turn in it (the hook answer and /rename both
    need a live session), so for a session that is already over this one-key edit is the only way. A live session is
    never touched: its own process owns the file, and its next prompt applies the hook's title."""
    path = os.path.join(config_dir(), "jobs", session_id[:8], "state.json")
    try:
        with open(path) as f:
            state = json.load(f)
        if state.get("sessionId") != session_id or not state.get("name"):
            return None
        if session_alive(session_id):
            return ("its process is still running: its title changes on its next prompt (send it CLOSE), or at a guide's "
                    "next prompt after the process ends")
        name = worker_title(content, state["name"], *title_icons(session_id), sid=session_id)
        if not name:
            return None
        state["name"] = name
        with open(path + ".tmp", "w") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
        os.replace(path + ".tmp", path)
        return "no process holds it, so its job name was set to %r (an edit of state.json's name; no command renames a finished session)" % name
    except (OSError, ValueError):
        return None


def settle_closed():
    """Finish `done` for every closed session whose job still has its old name: rename it if its process has ended.

    `done` can't rename a session a process still holds, and a closed session never gets another prompt on its own, so
    the rename has to be retried. Returns the ids a running process holds at a title with something to take off (a
    prefix, or only the session's own [id8] tag); only a prompt can change those. One with nothing to take off
    isn't returned, since a check mark isn't worth a turn: it is renamed when it ends."""
    held = []
    for path in glob.glob(os.path.join(config_dir(), "session-guide", "guides", "*")):
        sid = os.path.basename(path)
        if marker_content(sid) != DONE:
            continue
        try:
            with open(os.path.join(config_dir(), "jobs", sid[:8], "state.json")) as f:
                state = json.load(f)
        except (OSError, ValueError):
            continue
        if state.get("sessionId") != sid or not worker_title(
                DONE, state.get("name") or "", *title_icons(sid), sid=sid):
            continue
        if not session_alive(sid):
            retitle_stopped_job(sid)
        else:
            watch_closed(sid)  # a plain title included: the check mark lands the moment its process ends
            # it has something to take off: a prefix, or with sid also just its own [id8] tag (UNGUIDED drops both)
            if worker_title(UNGUIDED, state["name"], sid=sid):
                held.append(sid)
    return sorted(held)


SETTLE_POLL_SECONDS = 10  # how often a closed session's watcher looks for its process to end (SESSION_GUIDE_SETTLE_POLL)
SETTLE_WAIT_HOURS = 12  # how long it waits (SESSION_GUIDE_SETTLE_HOURS)


def watch_closed(session_id):
    """Start `settle-wait` for a closed session a process still holds, detached; one per session (the watcher takes a lock).

    Claude Code takes a title from a hook only in the answer to a prompt or a session start (UserPromptSubmit and
    SessionStart; no other event has the field), so while a process holds the session only a prompt can retitle it. The
    watcher covers the other half: the moment the process ends (a `claude stop`, or its own exit), it writes the closed
    title into the job, instead of waiting for a guide's next prompt. Best effort; returns True when one was started."""
    import subprocess
    if not env_number("SESSION_GUIDE_SETTLE_HOURS", SETTLE_WAIT_HOURS):
        return False  # switched off
    try:
        subprocess.Popen([sys.executable, os.path.abspath(__file__), "settle-wait", session_id], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
                         env=dict(os.environ, CLAUDE_CONFIG_DIR=config_dir()))
        return True
    except OSError:
        return False


def cmd_settle_wait(args):
    """Wait for a closed session's process to end, then give its job the closed title. One watcher per session."""
    import fcntl
    sid = resolve_session(args.session)
    folder = os.path.join(config_dir(), "session-guide", "settle-wait")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, sid + ".lock"), "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return 0  # another watcher has it
        end = time.time() + env_number("SESSION_GUIDE_SETTLE_HOURS", SETTLE_WAIT_HOURS) * 3600
        while marker_content(sid) == DONE and time.time() < end:
            if not session_alive(sid):
                retitle_stopped_job(sid)
                return 0
            time.sleep(max(0.05, env_number("SESSION_GUIDE_SETTLE_POLL", SETTLE_POLL_SECONDS)))
    return 0


def cmd_done(args):
    if args.closable:
        if args.session:
            raise SystemExit("`done --closable` takes no session: it closes every closable one")
        shut = closable(require_ledger())
        for sid in shut:
            print("Closing [%s]" % sid[:8])
            close_session(sid, stop_note=False)
        if not shut:
            print("Nothing closable: no marked session has only DONE rows.")
        items = held_now()
        if items:
            print("Stop them now (one Bash call of its own): " + machine_module().stop_line(items))
        return 0
    return close_session(resolve_session(args.session))


def close_session(sid, stop_note=True):
    content = marker_content(sid)
    if content is not None and content not in WORKER_MARKERS + (DONE,):
        raise SystemExit("%s is a %sguide; retire it instead" % (sid[:8], "retired " * (content == RETIRED)))
    write_marker(sid, DONE)
    print("%s is closed; %r goes before its title" % (sid[:8], done_prefix()))
    note = retitle_stopped_job(sid)
    print(note or "its title changes on its next prompt")
    if session_alive(sid) and watch_closed(sid):
        print("a watcher is waiting for its process to end: the %r title lands then, with no prompt needed" % done_prefix())
    if stop_note and sid in live_sessions():
        print("Stop it now (one Bash call of its own): claude stop %s" % sid[:8])
    ledger = guide_ledger()
    if ledger is None:
        print("no single guide ledger found: set its row's Level to DONE yourself")
    else:
        row = " ".join(l for l in open(ledger, errors="replace") if l.lstrip().startswith("|") and
                       row_id(split_row(l)[0]) == sid[:6].lower())
        print("%d row(s) in %s set to DONE" % (close_rows(ledger, sid), ledger))
        write_waiting(ledger, sid[:6].lower(), None)
        shared_note(ledger, row, sid[:6].lower())
    return 0


def write_marker(session_id, content):
    os.makedirs(os.path.dirname(marker(session_id)), exist_ok=True)
    with open(marker(session_id), "w") as f:
        f.write(content + "\n")
    sync_session_titles(session_id, content)


PINNED_KEEP = 32  # bare titles kept in session-titles' state["pinned"], outside its own history cap of 8


def pin(state, title):
    """state["pinned"] plus `title`: session-titles keeps these past the cap on its own history of 8 titles."""
    pinned = [t for t in (state.get("pinned") or []) if t != title] + [title]
    return pinned[-PINNED_KEEP:]


def sync_session_titles(session_id, content):
    """Make session-titles give the title we want, since its hook's answer overrides ours. Best effort."""
    home = os.path.join(config_dir(), "session-titles")
    path = os.path.join(home, session_id + ".json")
    if not os.path.isfile(path):
        return
    try:
        import fcntl  # not on Windows: the except below skips the sync there
        os.makedirs(os.path.join(home, "locks"), exist_ok=True)
        with open(os.path.join(home, "locks", session_id + ".lock"), "w") as lock:  # the one session-titles takes
            fcntl.flock(lock, fcntl.LOCK_EX)
            with open(path) as f:
                state = json.load(f)
            before = json.dumps(state)
            if content in WORKER_MARKERS + (DONE, None):
                icons = title_icons(session_id)
                state["origin"] = (worker_title(content, state.get("origin") or "", *icons, sid=session_id)
                                   or state.get("origin") or "")
                last_set = worker_title(content, state.get("last_set") or "", *icons, sid=session_id)
                if last_set:  # a resume restores last_set; keep the old one known, so it isn't read as a rename
                    state["history"] = (state.get("history") or []) + [last_set]
                    state["pinned"] = pin(state, last_set)
                    state["last_set"] = last_set
                # `launch -- --name X` makes Claude Code set the bare name after our prefixed title: that flip must read
                # as ours, not as a rename the plugin adopts as the origin (and so loses the icon for good)
                for n, title in enumerate((state["origin"], state.get("last_set") or "")):
                    bare = worker_title(None, title, "", (icons[0],) + icons[1] + ("\0",), sid=session_id)  # "\0": strip with no icons
                    if n == 0:  # what a manual rename keeps in front of the new name: the prefix and stream icon
                        front = title[:-len(bare)] if bare and title.endswith(bare) else ""
                        state["decoration"] = front if front and not front[-1].isalnum() else ""
                    if bare and bare not in (state.get("pinned") or []):
                        if bare not in (state.get("history") or []):
                            state["history"] = (state.get("history") or []) + [bare]
                        state["pinned"] = pin(state, bare)
            else:
                state["off"] = True
            if json.dumps(state) != before:
                with open(path + ".tmp", "w") as f:
                    json.dump(state, f, ensure_ascii=False, indent=1)
                os.replace(path + ".tmp", path)
    except Exception:  # fail open, like the hook: a title is never worth an error
        pass


def main(argv=None):
    p = argparse.ArgumentParser(description="Pin the guide session's title and mark guided workers.")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("hook", help="run as a UserPromptSubmit / SessionStart hook")
    mark = sub.add_parser("mark", help="mark a session as the guide of a ledger")
    mark.add_argument("ledger")
    mark.add_argument("--session")
    unmark = sub.add_parser("unmark", help="unmark a guide session")
    unmark.add_argument("--session")
    wait = sub.add_parser("settle-wait", help="(started by `done`) retitle a closed session's job once its process ends")
    wait.add_argument("session")
    retire = sub.add_parser("retire", help="retire a guide that handed over (faded red title)")
    retire.add_argument("session", nargs="?")
    retire.add_argument("--to", help="the new guide's uds: socket, for the retired guide to forward to")
    retire.add_argument("--force", action="store_true",
                        help="retire although open rows need a guide; they go into the ledger's ## Handoff table")
    retire.add_argument("--check", action="store_true", help="only run the gate: exit 1 while open rows need a guide")
    launch = sub.add_parser("launch", help="start a worker with `claude --bg`, marked guided before its first tool call")
    launch.add_argument("--watched", action="store_true", help="mark it watched, not guided")
    launch.add_argument("--stream", metavar="KEY", help="the stream (project) it works on: its icon goes into the title")
    launch.add_argument("--successor-of", metavar="ID", help="it takes over from this session, and keeps its stream")
    launch.add_argument("--ledger", metavar="PATH", help="the guide's ledger, for a launch run by a session that is not "
                                                         "the guide (--stream, --successor-of)")
    launch.add_argument("--allow-ask", action="store_true", help="a session the user will drive: keep AskUserQuestion")
    launch.add_argument("--force", action="store_true", help="start even when the machine is low on memory (red)")
    launch.add_argument("--lean", action="store_true",
                        help="also deny Artifact, Workflow, SendFeedback and ReportFindings")
    launch.add_argument("claude_args", nargs=argparse.REMAINDER, help="-- then the claude arguments")
    rec = sub.add_parser("reconcile", help="open rows whose session ended, is blocked or handed off; never writes")
    rec.add_argument("--ledger", help="any ledger (default: this guide's)")
    rec.add_argument("--grace-minutes", type=float, default=None,
                     help="leave jobs that ended this recently alone (default SESSION_GUIDE_GRACE_MINUTES or 3)")
    guided = sub.add_parser("guided", help='a MANAGED worker: orange blocks and "(g) " before its title')
    guided.add_argument("session", nargs="?")
    watched = sub.add_parser("watched", help="a WATCHED session: light gray blocks before its title")
    watched.add_argument("session", nargs="?")
    active = sub.add_parser("active", help="running, not managed or watched: blue blocks before its title")
    active.add_argument("session", nargs="?")
    sweep = sub.add_parser("sweep", help="list recently active sessions the ledger has no row for")
    sweep.add_argument("ledger", nargs="?")
    sweep.add_argument("--hours", type=float, default=12)
    sweep.add_argument("--defaults", action="store_true",
                       help="give every session past SESSION_GUIDE_NEW_SESSION_MINUTES its default level and a row")
    settle = sub.add_parser("settle", help="list sessions that aren't settled and reminders that are due")
    settle.add_argument("ledger", nargs="?")
    settle.add_argument("--idle-hours", type=float, default=IDLE_HOURS)
    working = sub.add_parser("working", help="the MANAGED workers working right now")
    working.add_argument("ledger", nargs="?")
    fin = sub.add_parser("finished", help="sessions nobody manages that ended on their own, with their result")
    fin.add_argument("--ledger", help="any ledger (default: this guide's)")
    fin.add_argument("--hours", type=float, default=None, help="how far back (default SESSION_GUIDE_FINISHED_HOURS or 24)")
    fin.add_argument("--reviewed", nargs="*", metavar="ID", default=None,
                     help="mark as looked at: every clean finish, or the listed sessions")
    waiting = sub.add_parser("waiting", help="this session waits on the user: a reminder, due now; or `ask`: a "
                                             "question the guide owes the user")
    waiting.add_argument("session", help="a session id, or `ask` for an owed question")
    waiting.add_argument("what")
    waiting.add_argument("--hours", type=float, help="`ask` only: ask in this many hours (default: now)")
    waiting.add_argument("--at", help="`ask` only: ask at this local time, YYYY-MM-DD HH:MM")
    waiting.add_argument("--closes", action="append", metavar="EVENT",
                         help="repeatable: pr:#N, result:<artifact id>, ticket:<ID> or session:<id8>; the audit closes "
                              "the reminder itself once every one has happened")
    sleep = sub.add_parser("sleep", help="put a session's reminder off")
    sleep.add_argument("session", nargs="?", help="a session id or owed question's key (not with --due)")
    sleep.add_argument("hours", nargs="?", type=float,
                       help="default SESSION_GUIDE_SLEEP_HOURS or %g" % SLEEP_DEFAULT_HOURS)
    sleep.add_argument("--due", action="store_true", help="put off every due reminder that is not likely done")
    unwait = sub.add_parser("unwait", help="it no longer waits on the user: the reminder goes")
    unwait.add_argument("session")
    unguided = sub.add_parser("unguided", help="no longer managed or watched: the prefix comes off")
    unguided.add_argument("session", nargs="?")
    unwatched = sub.add_parser("unwatched", help="the same as unguided")
    unwatched.add_argument("session", nargs="?")
    done = sub.add_parser("done", help='closed: "\u2705 " before its title, never orange, gray, blue or red again')
    done.add_argument("session", nargs="?")
    done.add_argument("--closable", action="store_true",
                      help="close every session whose rows are all DONE but is still marked")
    follow = sub.add_parser("followups", help="recent fixes and deployments with no verification recorded")
    follow.add_argument("ledger", nargs="?")
    follow.add_argument("--days", type=float, default=FOLLOWUP_DAYS)
    follow.add_argument("--ledger-only", action="store_true", help="skip the sessions' transcripts")
    follow.add_argument("--limit", type=int, default=12, help="print at most this many to propose")
    follow.add_argument("--reviewed", action="store_true", help="stamp the review as done now")
    verify = sub.add_parser("verification", help="record a verification of a fix or deployment")
    verify.add_argument("thing")
    verify.add_argument("result", help=" | ".join(RESULTS))
    verify.add_argument("evidence", nargs="?", default="")
    verify.add_argument("--where", help="prod, staging, merged, ... (default: what the ledger says)")
    verify.add_argument("--recheck-hours", type=float, default=RECHECK_HOURS)
    verify.add_argument("--ledger")
    result = sub.add_parser("result", help="a finished deliverable for the user, with its link: asks for a verdict")
    result.add_argument("deliverable", help='for example "deck slide 4: pricing"')
    result.add_argument("link", help="the exact link the user opens")
    result.add_argument("--from", dest="source", help="the session that delivered it, as 'title [id6]'")
    result.add_argument("--ledger")
    answer = sub.add_parser("result-answer", help="the user's verdict on a deliverable")
    answer.add_argument("deliverable")
    answer.add_argument("answer", help=" | ".join(ANSWERS))
    answer.add_argument("--note", help="what to change, or why it was dropped")
    answer.add_argument("--every", type=float, help="not-looked: ask again every this many hours (default %s)"
                                                    % RESULT_HOURS)
    answer.add_argument("--landed", help="satisfied: the evidence the deliverable is already where the user will use it "
                                         "(merged PR, deployed URL)")
    answer.add_argument("--landing-row", help="satisfied: the key or words of the open Open items row that lands it")
    answer.add_argument("--ledger")
    defer = sub.add_parser("results-defer", help="every due Results row becomes not-looked-yet at its own cadence")
    defer.add_argument("--ledger")
    claims = claims_module()
    if claims is not None:
        claims.add_parser(sub)
    streams = streams_module()
    if streams is not None:
        streams.add_parser(sub)
    away = away_module()
    if away is not None:
        away.add_parser(sub)
    archive = archive_module()
    if archive is not None:
        archive.add_parser(sub)
    grants = grants_module()
    if grants is not None:
        grants.add_parser(sub)
    args = p.parse_args(argv)
    commands = {"hook": lambda a: cmd_hook(), "mark": cmd_mark, "unmark": cmd_unmark, "retire": cmd_retire,
                "guided": lambda a: set_level(a, GUIDED, guided_prefix()),
                "watched": lambda a: set_level(a, WATCHED, watched_prefix()),
                "active": lambda a: set_level(a, ACTIVE, active_prefix()),
                "unguided": cmd_unguided, "unwatched": cmd_unguided, "done": cmd_done, "sweep": cmd_sweep,
                "settle": cmd_settle, "waiting": cmd_waiting, "sleep": cmd_sleep, "unwait": cmd_unwait,
                "followups": cmd_followups, "verification": cmd_verification, "result": cmd_result,
                "result-answer": cmd_result_answer, "results-defer": cmd_results_defer, "working": cmd_working,
                "finished": cmd_finished, "launch": cmd_launch, "settle-wait": cmd_settle_wait, "reconcile": cmd_reconcile,
                "claim": lambda a: claims.cmd_claim(a), "stream": lambda a: streams.cmd_stream(a),
                "away": lambda a: away.cmd_away(a), "archive": lambda a: archive.cmd_archive(a),
                "grant": lambda a: grants.cmd_grant(a)}
    return commands[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
