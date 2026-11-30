"""session-sweep tests.

Every test builds its own Claude config dir under a temp HOME and points SESSION_SWEEP_CLAUDE at a
fake `claude` that serves `agents --json`, deletes job dirs on `rm` and records `--bg` calls, so
nothing reads your real ~/.claude or runs the real CLI.

    python -m unittest discover -s tests
"""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import textwrap
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "skills/close-stale-sessions/scripts/session_sweep.py"
spec = importlib.util.spec_from_file_location("session_sweep", SCRIPT)
cs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cs)

H = 3600
NOW = time.time()

FAKE_CLAUDE = textwrap.dedent("""\
    #!%s
    import json, os, shutil, sys
    cfg = os.environ["CLAUDE_CONFIG_DIR"]
    args = sys.argv[1:]
    with open(os.path.join(cfg, "fake-calls.jsonl"), "a") as f:
        f.write(json.dumps(args) + "\\n")
    if args[:1] == ["agents"]:
        print(open(os.path.join(cfg, "fake-agents.json")).read())
    elif args[:1] == ["rm"]:
        if args[1] in os.environ.get("FAKE_REFUSE", "").split(","):
            print("refusing: worktree has unpushed commits"); sys.exit(1)
        shutil.rmtree(os.path.join(cfg, "jobs", args[1]))
    elif args[:1] == ["--bg"]:
        print("started abcd1234")
""") % sys.executable


def iso(epoch):
    return datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat()


class Env(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.cfg = self.tmp / ".claude"
        (self.cfg / "jobs").mkdir(parents=True)
        (self.cfg / "projects").mkdir()
        fake = self.tmp / "claude"
        fake.write_text(FAKE_CLAUDE)
        fake.chmod(0o755)
        self.agents = []
        (self.tmp / "ps.txt").write_text("")
        env = {"HOME": str(self.tmp), "CLAUDE_CONFIG_DIR": str(self.cfg), "SESSION_SWEEP_CLAUDE": str(fake),
               "SESSION_SWEEP_SCHEDULER": "none", "CLAUDE_JOB_DIR": "",
               "SESSION_SWEEP_PS_FILE": str(self.tmp / "ps.txt"), "SESSION_SWEEP_CWD_FILE": str(self.tmp / "cwd.json")}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def session(self, sid, state="done", idle_h=48, created_h=None, intent="do a thing", texts=(), detail="",
                pid=None, kind="background", worktree=None, in_flight=None, name=None):
        sdir = self.cfg / "jobs" / sid
        sdir.mkdir()
        last = NOW - idle_h * H
        created = NOW - (created_h if created_h is not None else idle_h + 1) * H
        transcript = self.cfg / "projects" / (sid + ".jsonl")
        transcript.write_text("{}\n")
        os.utime(transcript, (last, last))
        st = {"state": state, "detail": detail, "name": name or "session " + sid, "intent": intent,
              "sessionId": sid + "-0000-uuid", "cwd": "/work", "createdAt": iso(created), "updatedAt": iso(last),
              "linkScanPath": str(transcript)}
        if worktree:
            st["worktreePath"] = worktree
        if in_flight:
            st["inFlight"] = in_flight
        (sdir / "state.json").write_text(json.dumps(st))
        (sdir / "timeline.jsonl").write_text("".join(json.dumps({"state": state, "text": t}) + "\n" for t in texts))
        entry = {"id": sid, "kind": kind, "state": state, "name": st["name"], "sessionId": st["sessionId"]}
        if pid:
            entry.update(pid=pid, status="idle")
        self.agents.append(entry)
        return sid

    def write_agents(self):
        (self.cfg / "fake-agents.json").write_text(json.dumps(self.agents))

    def rows(self, decisions=None):
        self.write_agents()
        return {r["id"]: r for r in cs.classify(cs.load_sessions(), decisions or {})}

    def run_cli(self, *argv):
        self.write_agents()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cs.main(list(argv))
        return out.getvalue()

    def ps(self, *procs):
        """Fake `ps` output from (pid, ppid, rss_mb, command) tuples, and a cwd map for `orphans`."""
        (self.tmp / "ps.txt").write_text("".join("%d %d %d 01:00:00 %s\n" % (p, pp, mb * 1024, c) for p, pp, mb, c in procs))

    def cwds(self, **by_pid):
        (self.tmp / "cwd.json").write_text(json.dumps({k[4:]: v for k, v in by_pid.items()}))

    def stops(self):
        return [c[1] for c in self.calls() if c[:1] == ["stop"]]

    def calls(self):
        path = self.cfg / "fake-calls.jsonl"
        return [json.loads(l) for l in path.read_text().splitlines()] if path.exists() else []


HANDOFF = ("Resume prompt: continue the billing export rewrite on branch feat/billing-export. Wave two "
           "is done and pushed at 4f2a91c; next run the reconciliation script against the March ledger "
           "and fix the rounding drift in invoice totals before opening the pull request.")


class Successors(Env):
    def test_newer_session_started_from_the_handoff_prompt(self):
        self.session("old00001", state="blocked", idle_h=30, texts=["work done", HANDOFF])
        self.session("new00001", state="working", idle_h=1, created_h=29, pid=11, intent=HANDOFF + " Go.")
        r = self.rows()["old00001"]
        self.assertEqual(r["verdict"], "close")
        self.assertIn("new00001 started from its handoff prompt", r["reason"])

    def test_session_started_before_the_handoff_is_not_a_successor(self):
        self.session("old00002", state="blocked", idle_h=30, texts=[HANDOFF])
        self.session("new00002", state="done", idle_h=40, created_h=31, intent=HANDOFF)
        self.assertEqual(self.rows()["old00002"]["verdict"], "ask")

    def test_shared_boilerplate_does_not_link_sessions(self):
        boiler = "Read the handoff doc and follow the house rules for every change you make in this repository today"
        for i in range(5):
            self.session("bp%06d" % i, state="blocked", idle_h=50 - i * 5, texts=[boiler + " task %d" % i])
        self.session("newer000", state="working", idle_h=1, created_h=2, pid=5, intent=boiler)
        self.assertTrue(all(r["verdict"] == "ask" for k, r in self.rows().items() if k.startswith("bp")))

    def test_resumed_the_same_handoff_doc(self):
        self.session("old00003", state="blocked", idle_h=30, texts=["Wrote .agent-handoff/feat__export.md"])
        self.session("new00003", state="done", idle_h=3, created_h=20, intent="resume from .agent-handoff/feat__export.md")
        self.assertIn("resumed its handoff doc", self.rows()["old00003"]["reason"])

    def test_newer_session_names_the_old_id(self):
        self.session("old00004", state="blocked", idle_h=30)
        self.session("new00004", state="done", idle_h=3, created_h=20, intent="take over from session old00004")
        self.assertIn("names it", self.rows()["old00004"]["reason"])

    def test_link_survives_the_successor_being_closed_first(self):
        self.session("old00005", state="blocked", idle_h=60, texts=[HANDOFF])
        arch = self.cfg / "session-sweep/archive/gone0005"
        arch.mkdir(parents=True)
        (arch / "state.json").write_text(json.dumps({"name": "gone", "createdAt": iso(NOW - 50 * H), "intent": HANDOFF}))
        self.assertIn("gone0005", self.rows()["old00005"]["reason"])


class Verdicts(Env):
    def test_completed_and_idle_a_day_closes(self):
        self.session("done0001", idle_h=30)
        self.assertEqual(self.rows()["done0001"]["verdict"], "close")

    def test_recently_completed_is_kept(self):
        self.session("done0002", idle_h=5)
        self.assertEqual(self.rows()["done0002"]["verdict"], "keep")

    def test_active_in_the_last_two_hours_is_kept_even_if_superseded(self):
        self.session("old00006", state="blocked", idle_h=1, created_h=5, texts=[HANDOFF])
        self.session("new00006", state="working", idle_h=0.1, created_h=0.9, pid=3, intent=HANDOFF)
        self.assertEqual(self.rows()["old00006"]["verdict"], "keep")

    def test_waiting_on_input_asks_with_a_suggestion(self):
        self.session("wait0001", state="blocked", idle_h=10, detail="should I merge?")
        self.session("wait0002", state="blocked", idle_h=24 * 9, detail="should I merge?")
        self.session("wait0003", state="blocked", idle_h=10, texts=["start a fresh session with the prompt above"])
        rows = self.rows()
        self.assertEqual((rows["wait0001"]["verdict"], rows["wait0001"]["suggest"]), ("ask", "keep"))
        self.assertEqual(rows["wait0002"]["suggest"], "close")
        self.assertEqual(rows["wait0003"]["suggest"], "close")

    def test_completed_with_a_worktree_asks(self):
        self.session("wt000001", idle_h=30, worktree="/repo/.claude/worktrees/fix-x")
        self.assertEqual(self.rows()["wt000001"]["verdict"], "ask")

    def test_stopped_and_failed_ask(self):
        self.session("stop0001", state="stopped", idle_h=30)
        self.session("fail0001", state="failed", idle_h=30)
        rows = self.rows()
        self.assertEqual({rows["stop0001"]["suggest"], rows["fail0001"]["suggest"]}, {"close"})

    def test_working_with_a_live_process_is_kept(self):
        self.session("work0001", state="working", idle_h=30, pid=99)
        self.assertEqual(self.rows()["work0001"]["verdict"], "keep")

    def test_working_without_a_process_asks(self):
        self.session("work0002", state="working", idle_h=30)
        self.assertEqual(self.rows()["work0002"]["verdict"], "ask")

    def test_decision_on_a_working_row_without_a_process_is_honoured(self):
        self.session("work0003", state="working", idle_h=30)
        last = cs.load_sessions({})[0]["last_act"]
        self.assertEqual(self.rows({"work0003": {"decision": "close"}})["work0003"]["verdict"], "close")
        self.assertEqual(self.rows({"work0003": {"decision": "keep", "last_act": last}})["work0003"]["verdict"], "keep")
        self.assertEqual(self.rows({"work0003": {"decision": "keep", "last_act": last - 600}})["work0003"]["verdict"], "ask")

    def test_leftover_in_flight_on_an_exited_session_is_ignored(self):
        self.session("left0001", idle_h=30, in_flight={"tasks": 1, "kinds": ["local_bash"]})
        self.session("watch001", idle_h=30, pid=7, in_flight={"tasks": 1, "kinds": ["artifact_watch"]})
        self.session("busy0001", idle_h=30, pid=8, in_flight={"tasks": 1, "kinds": ["local_bash"]})
        rows = self.rows()
        self.assertEqual(rows["left0001"]["verdict"], "close")
        self.assertEqual(rows["watch001"]["verdict"], "close")
        self.assertEqual(rows["busy0001"]["verdict"], "keep")

    def test_interactive_and_own_sessions_are_kept(self):
        self.session("term0001", idle_h=30, kind="interactive")
        self.session("self0001", idle_h=30)
        with mock.patch.dict(os.environ, {"CLAUDE_JOB_DIR": str(self.cfg / "jobs/self0001")}):
            rows = self.rows()
        self.assertEqual((rows["term0001"]["verdict"], rows["self0001"]["verdict"]), ("keep", "keep"))

    def test_keep_decision_holds_until_new_activity(self):
        self.session("wait0004", state="blocked", idle_h=30)
        last = cs.load_sessions({})[0]["last_act"]
        self.assertEqual(self.rows({"wait0004": {"decision": "keep", "last_act": last}})["wait0004"]["verdict"], "keep")
        self.assertEqual(self.rows({"wait0004": {"decision": "keep", "last_act": last - 600}})["wait0004"]["verdict"], "ask")

    def test_config_file_changes_thresholds(self):
        self.session("done0003", idle_h=5)
        (self.cfg / "session-sweep").mkdir()
        (self.cfg / "session-sweep/config.json").write_text(json.dumps({"done_idle_hours": 4}))
        self.assertEqual(self.rows()["done0003"]["verdict"], "close")


class Closing(Env):
    def test_run_without_apply_changes_nothing(self):
        self.session("done0004", idle_h=30)
        self.assertIn("dry run", self.run_cli("run"))
        self.assertTrue((self.cfg / "jobs/done0004").exists())

    def test_run_apply_archives_then_removes(self):
        self.session("done0005", idle_h=30)
        transcript = self.cfg / "projects/done0005.jsonl"
        self.assertIn("closed 1 of 1", self.run_cli("run", "--apply"))
        self.assertFalse((self.cfg / "jobs/done0005").exists())
        arch = self.cfg / "session-sweep/archive/done0005"
        self.assertTrue((arch / "state.json").exists())
        self.assertEqual(os.stat(arch / "transcript.jsonl").st_ino, os.stat(transcript).st_ino)
        self.assertIn(["rm", "done0005"], self.calls())

    def test_close_keeps_a_copy_of_job_tmp(self):
        self.session("tmp00001", idle_h=30)
        tmp = self.cfg / "jobs/tmp00001/tmp"
        (tmp / "sub").mkdir(parents=True)
        (tmp / "notes.txt").write_text("hello")
        (tmp / "sub/deep.txt").write_text("deep")
        (tmp / "link").symlink_to(tmp / "notes.txt")
        (tmp / "big.bin").write_bytes(b"0" * 10)
        real_max = cs.TMP_MAX_BYTES
        cs.TMP_MAX_BYTES = 5
        self.addCleanup(setattr, cs, "TMP_MAX_BYTES", real_max)
        self.run_cli("run", "--apply")
        self.assertFalse((self.cfg / "jobs/tmp00001").exists())
        arch = self.cfg / "session-sweep/archive/tmp00001"
        self.assertEqual((arch / "tmp/sub/deep.txt").read_text(), "deep")
        self.assertEqual((arch / "tmp/notes.txt").read_text(), "hello")
        self.assertFalse((arch / "tmp/link").exists() or (arch / "tmp/link").is_symlink())
        self.assertFalse((arch / "tmp/big.bin").exists())
        skipped = cs.load_json(arch / "manifest.json", {})["tmp_skipped"]
        self.assertIn("link (symlink)", skipped)
        self.assertIn("big.bin (over 50 MB)", skipped)
        self.assertIn("job tmp/ files kept at %s" % (arch / "tmp"), self.run_cli("restore", "tmp00001"))

    def test_refused_rm_becomes_a_question(self):
        self.session("wt000002", idle_h=30)
        with mock.patch.dict(os.environ, {"FAKE_REFUSE": "wt000002"}):
            self.run_cli("run", "--apply")
        r = self.rows(cs.load_json(self.cfg / "session-sweep/decisions.json", {}))["wt000002"]
        self.assertEqual(r["verdict"], "ask")
        self.assertIn("unpushed", r["reason"])

    def test_decide_close_then_run(self):
        self.session("wait0005", state="blocked", idle_h=30)
        self.run_cli("decide", "close", "wait0005")
        self.run_cli("run", "--apply")
        self.assertFalse((self.cfg / "jobs/wait0005").exists())

    def test_restore_relinks_a_deleted_transcript(self):
        self.session("done0006", idle_h=30)
        self.run_cli("run", "--apply")
        (self.cfg / "projects/done0006.jsonl").unlink()
        out = self.run_cli("restore", "done0006")
        self.assertTrue((self.cfg / "projects/done0006.jsonl").exists())
        self.assertIn("claude --resume done0006-0000-uuid", out)

    def test_interview_starts_once_for_new_questions(self):
        self.session("wait0006", state="blocked", idle_h=30)
        self.run_cli("run", "--apply", "--spawn-interview")
        self.run_cli("run", "--apply", "--spawn-interview")
        bg = [c for c in self.calls() if c[:1] == ["--bg"]]
        self.assertEqual(len(bg), 1)
        self.assertIn("session-sweep interview (1 to review)", bg[0])

    def test_interview_can_be_turned_off(self):
        self.session("wait0007", state="blocked", idle_h=30)
        (self.cfg / "session-sweep").mkdir()
        (self.cfg / "session-sweep/config.json").write_text(json.dumps({"interview": False}))
        self.run_cli("run", "--apply", "--spawn-interview")
        self.assertFalse([c for c in self.calls() if c[:1] == ["--bg"]])


class Schedule(Env):
    def test_first_ensure_installs_and_uninstall_is_remembered(self):
        self.assertIn("first run: installed", self.run_cli("schedule", "ensure"))
        self.assertTrue((self.cfg / "session-sweep/session_sweep.py").exists())
        self.assertIn("is installed", self.run_cli("schedule", "ensure"))
        self.run_cli("schedule", "uninstall")
        self.assertIn("uninstalled earlier", self.run_cli("schedule", "ensure"))

    def test_job_definitions_point_at_the_stable_copy(self):
        cfg = dict(cs.DEFAULTS, stop_interval_minutes=0, interval_minutes=60)
        plist = cs.launchd_plist(cfg)
        self.assertEqual(plist["StartInterval"], 3600)
        self.assertFalse(plist["RunAtLoad"])
        self.assertEqual(plist["ProgramArguments"][1:], [str(cs.stable_script()), "run", "--apply", "--spawn-interview"])
        self.assertEqual(plist["EnvironmentVariables"]["CLAUDE_CONFIG_DIR"], str(self.cfg))
        service, timer = cs.systemd_units(cfg)
        self.assertIn("OnUnitActiveSec=60min", timer)
        self.assertIn(str(cs.stable_script()), service)
        self.assertTrue(cs.cron_line(cfg).startswith("17 */1 * * * "))
        self.assertTrue(cs.cron_line(cs.DEFAULTS).endswith("# session-sweep"))

    def test_default_is_the_thirty_minute_tick(self):
        plist = cs.launchd_plist(cs.DEFAULTS)
        self.assertEqual(plist["StartInterval"], 30 * 60)
        self.assertEqual(plist["ProgramArguments"][1:], [str(cs.stable_script()), "tick"])
        service, timer = cs.systemd_units(cs.DEFAULTS)
        self.assertIn("OnUnitActiveSec=30min", timer)
        self.assertIn('"tick"', service)
        line = cs.cron_line(cs.DEFAULTS)
        self.assertTrue(line.startswith("*/30 * * * * "))
        self.assertIn('"tick"', line)

    def test_stop_pass_off_goes_back_to_the_twelve_hour_run(self):
        cfg = dict(cs.DEFAULTS, stop_interval_minutes=0)
        self.assertEqual(cs.launchd_plist(cfg)["StartInterval"], 12 * 3600)
        self.assertIn("OnUnitActiveSec=720min", cs.systemd_units(cfg)[1])
        self.assertTrue(cs.cron_line(cfg).startswith("17 */12 * * * "))
        self.assertIn("run", cs.job_command(cfg))
        self.assertNotIn("tick", cs.job_command(cfg))
        self.assertEqual([cs.every(m) for m in (720, 60, 90)], ["every 12 hours", "every hour", "every 90 minutes"])


class Upgrade(Env):
    def write_schedule(self, **kw):
        cs.save_json(self.cfg / "session-sweep/schedule.json", dict(backend="none", **kw))

    def test_ensure_upgrades_an_old_install(self):
        for old in ({"state": "installed"}, {"state": "installed", "job_version": 1}):
            self.write_schedule(**old)
            with mock.patch.object(cs, "schedule_install") as inst:
                out = self.run_cli("schedule", "ensure")
            inst.assert_called_once()
            self.assertIn("upgraded the scheduled job: stops closed sessions every 30 minutes, "
                          "full sweep every 12 hours", out)

    def test_current_and_declined_installs_are_left_alone(self):
        self.write_schedule(state="installed", job_version=cs.JOB_VERSION)
        with mock.patch.object(cs, "schedule_install") as inst:
            self.assertIn("is installed", self.run_cli("schedule", "ensure"))
        self.write_schedule(state="declined")
        with mock.patch.object(cs, "schedule_install") as inst2:
            self.assertIn("uninstalled earlier", self.run_cli("schedule", "ensure"))
            self.run_cli("status")
        inst.assert_not_called()
        inst2.assert_not_called()

    def test_status_upgrades_too_and_install_records_the_version(self):
        self.write_schedule(state="installed", job_version=1)
        self.assertIn("upgraded the scheduled job", self.run_cli("status"))
        self.assertEqual(cs.load_json(self.cfg / "session-sweep/schedule.json", {})["job_version"], cs.JOB_VERSION)

    def test_schedule_status_upgrades_an_old_job_but_not_a_current_or_declined_one(self):
        self.write_schedule(state="installed", job_version=1)
        with mock.patch.object(cs, "schedule_install", side_effect=lambda: self.write_schedule(
                state="installed", job_version=cs.JOB_VERSION)) as inst:
            out = self.run_cli("schedule", "status")
        inst.assert_called_once()
        self.assertIn("upgraded the scheduled job", out)
        self.assertIn('"job_version": %d' % cs.JOB_VERSION, out)
        for sched in ({"state": "installed", "job_version": cs.JOB_VERSION}, {"state": "declined"}):
            self.write_schedule(**sched)
            with mock.patch.object(cs, "schedule_install") as inst:
                self.assertNotIn("upgraded", self.run_cli("schedule", "status"))
            inst.assert_not_called()


class StopHeld(Env):
    def held(self, sid, name="✅ finished work", idle_h=1, **kw):
        return self.session(sid, state="working", idle_h=idle_h, name=name, pid=kw.pop("pid", 100), **kw)

    def seen(self, **minutes_ago):
        """Record when the sweep first saw each session held: seen(done0001=40)."""
        cs.save_json(self.cfg / "session-sweep/held_seen.json", {k: time.time() - m * 60 for k, m in minutes_ago.items()})

    def grace(self, minutes):
        (self.cfg / "session-sweep").mkdir(exist_ok=True)
        (self.cfg / "session-sweep/config.json").write_text(json.dumps({"held_grace_minutes": minutes}))

    def test_stops_only_closed_and_retired_background_sessions_with_a_pid_past_the_grace(self):
        self.grace(10)
        self.held("done0001", pid=101)
        self.held("old00001", name="Guide (retired)", pid=102)
        self.held("fresh001", idle_h=0.05, pid=103)                        # inside the 10 minute grace
        self.held("plain001", name="still working", pid=104)               # not closed
        self.held("nopid001", pid=105)
        self.agents[-1].pop("pid")
        self.held("term0001", kind="interactive", pid=106)
        self.held("self0001", pid=107)
        self.seen(done0001=40, old00001=40, fresh001=1, plain001=40, nopid001=40, term0001=40, self0001=40)
        with mock.patch.dict(os.environ, {"CLAUDE_JOB_DIR": str(self.cfg / "jobs/self0001")}):
            out = self.run_cli("stop-held", "--apply")
        self.assertEqual(sorted(self.stops()), ["done0001", "old00001"])
        self.assertIn("stopped 2 of 2", out)
        self.assertFalse([c for c in self.calls() if c[:1] == ["rm"]])
        events = [json.loads(l)["event"] for l in (self.cfg / "session-sweep/log.jsonl").read_text().splitlines()]
        self.assertEqual(events.count("stopped"), 2)

    def test_grace_counts_from_first_seen_held_not_from_idle_time(self):
        self.grace(10)
        self.held("busy0001", idle_h=1 / 60.0, pid=301)          # idle 1 minute: it keeps waking
        self.held("new00001", idle_h=5, pid=302)                  # long idle but only just closed
        self.held("open0001", name="still going", pid=303)
        self.seen(busy0001=40, open0001=40, gone0001=40)
        out = self.run_cli("stop-held")
        self.assertIn("busy0001", out)
        self.assertNotIn("new00001", out)
        seen = cs.load_json(self.cfg / "session-sweep/held_seen.json", {})
        self.assertEqual(sorted(seen), ["busy0001", "new00001"])  # recorded new, pruned the no longer held
        self.assertEqual(self.stops(), [])
        self.run_cli("stop-held", "--apply")
        self.assertEqual(self.stops(), ["busy0001"])

    def test_default_grace_is_zero_so_a_newly_seen_held_session_is_stopped_at_once(self):
        self.held("first001", pid=401)
        self.assertIn("first001", self.run_cli("stop-held"))
        self.run_cli("stop-held", "--apply")
        self.assertEqual(self.stops(), ["first001"])

    def test_dry_run_stops_nothing_and_reports_mb(self):
        self.held("done0002", pid=200)
        self.seen(done0002=40)
        self.ps((200, 1, 700, "claude --bg"), (201, 200, 324, "node server.js"))
        out = self.run_cli("stop-held")
        self.assertEqual(self.stops(), [])
        self.assertIn("done0002", out)
        self.assertIn("1024 MB", out)
        self.assertIn("dry run", out)

    def test_a_failed_stop_is_logged(self):
        self.held("done0003")
        self.seen(done0003=40)
        real = cs.claude

        def claude(*args, **kw):
            if args[0] == "stop":
                raise OSError("boom")
            return real(*args, **kw)
        with mock.patch.object(cs, "claude", claude):
            out = self.run_cli("stop-held", "--apply")
        self.assertIn("stopped 0 of 1", out)
        self.assertIn('"stop_failed"', (self.cfg / "session-sweep/log.jsonl").read_text())

    def test_tick_runs_the_full_sweep_only_when_due(self):
        self.held("done0004")
        self.seen(done0004=40)
        self.session("done0005", idle_h=30)
        out = self.run_cli("tick")
        self.assertEqual(self.stops(), ["done0004"])
        self.assertIn("closed 1 of 1", out)                  # no run in the log yet
        self.session("done0006", idle_h=30)
        out = self.run_cli("tick")
        self.assertNotIn("closed", out)                      # last run was a moment ago
        self.assertTrue((self.cfg / "jobs/done0006").exists())
        (self.cfg / "session-sweep").mkdir(exist_ok=True)
        (self.cfg / "session-sweep/config.json").write_text(json.dumps({"interval_minutes": 0}))
        self.assertIn("closed 1 of 1", self.run_cli("tick"))


class Memory(Env):
    def test_held_summary_and_row_mb(self):
        self.session("done0007", state="working", idle_h=1, name="✅ one", pid=10)
        self.session("done0008", state="working", idle_h=1, name="Guide (retired)", pid=20)
        self.session("live0001", state="working", idle_h=1, name="busy", pid=30)
        self.ps((10, 1, 2048, "claude"), (11, 10, 1024, "node x"), (20, 1, 1024, "claude"), (30, 1, 500, "claude"))
        rows = self.rows()
        self.assertEqual((rows["done0007"]["mb"], rows["done0007"]["held"]), (3072, True))
        self.assertEqual((rows["live0001"]["mb"], rows["live0001"]["held"]), (500, False))
        out = self.run_cli("scan", "--all")
        self.assertIn("3072 MB", out)
        self.assertTrue(out.rstrip().endswith("Held: 2 closed sessions, 4.0 GB"))
        self.assertIn("Held: 2 closed sessions, 4.0 GB", self.run_cli("status"))
        self.assertIn("mb", json.loads(self.run_cli("scan", "--json", "--all"))[0])

    def test_no_held_line_without_held_sessions(self):
        self.session("done0009", idle_h=30)
        self.assertNotIn("Held:", self.run_cli("scan"))


class Orphans(Env):
    def setUp(self):
        super().setUp()
        self.session("wt000003", idle_h=1, worktree="/repo/.claude/worktrees/fix-y")
        self.session("wt000004", idle_h=1, worktree="/repo/.claude/worktrees/fix-z")

    def test_finds_runners_with_no_claude_above_them_inside_a_session_dir(self):
        self.ps((10, 1, 5, "claude"), (11, 10, 900, "pytest -n 4"),                    # under a claude process
                (20, 1, 700, "/usr/bin/python3 -m pytest tests"), (21, 20, 500, "python worker.py"),   # orphan tree
                (30, 1, 900, "node server.js"),                                          # detached, no session dir: "?"
                (40, 1, 50, "python tiny.py"),                                           # too small
                (50, 1, 900, "/usr/bin/vim notes.txt"))                                  # not a runner
        self.cwds(pid_11="/repo/.claude/worktrees/fix-y", pid_20="/repo/.claude/worktrees/fix-y/tests",
                  pid_21="/repo/.claude/worktrees/fix-y", pid_30="/elsewhere", pid_40="/repo/.claude/worktrees/fix-z",
                  pid_50="/repo/.claude/worktrees/fix-y")
        rows = json.loads(self.run_cli("orphans", "--json"))
        self.assertEqual([(r["pid"], r["mb"], r["where"]) for r in rows],
                         [(20, 1200, "/repo/.claude/worktrees/fix-y"), (30, 900, "?")])
        out = self.run_cli("orphans")
        self.assertIn("python3 -m pytest", out)
        self.assertIn("Nothing was killed. Ask the user kill/keep for each; kill only on their word: kill <pid> …", out)
        self.assertEqual(json.loads(self.run_cli("orphans", "--json", "--min-mb", "40"))[-1]["pid"], 40)
        self.assertIn("Orphans: 2 heavy processes with no Claude session (2.1 GB): session-sweep orphans",
                      self.run_cli("scan"))

    def test_tree_total_is_what_counts_and_there_is_one_row_per_root(self):
        self.ps((70, 1, 50, "python3 run_all.py"), *[(71 + i, 70, 250, "python3 worker.py") for i in range(8)])
        rows = json.loads(self.run_cli("orphans", "--json"))
        self.assertEqual([(r["pid"], r["mb"]) for r in rows], [(70, 2050)])
        self.assertEqual(json.loads(self.run_cli("orphans", "--json", "--min-mb", "3000")), [])

    def test_detached_tree_is_listed_but_a_live_non_claude_parent_is_not(self):
        self.ps((80, 1, 900, "pytest -x"),                               # reparented to init: its parent died
                (90, 5, 900, "pytest -x"), (5, 6, 2, "-zsh"), (6, 1, 2, "login"),   # the user's own terminal run
                (91, 5, 900, "node /repo/.claude/worktrees/fix-y/s.js"))  # a session folder still annotates
        rows = {r["pid"]: r["where"] for r in json.loads(self.run_cli("orphans", "--json"))}
        self.assertEqual(rows, {80: "?", 91: "/repo/.claude/worktrees/fix-y"})

    def test_init_sh_python_is_detached_and_listed_once(self):
        self.ps((100, 1, 2, "sh -c run"), (101, 100, 300, "python3 job.py"), (102, 101, 200, "python3 child.py"))
        rows = json.loads(self.run_cli("orphans", "--json"))
        self.assertEqual([(r["pid"], r["mb"], r["where"]) for r in rows], [(101, 500, "?")])

    def test_python_sh_python_is_one_row_at_the_outer_python(self):
        self.ps((110, 1, 100, "python3 outer.py"), (111, 110, 2, "sh -c inner"), (112, 111, 400, "python3 inner.py"))
        rows = json.loads(self.run_cli("orphans", "--json"))
        self.assertEqual([(r["pid"], r["mb"]) for r in rows], [(110, 502)])

    def test_login_zsh_python_is_the_users_own_run(self):
        self.ps((120, 1, 2, "login"), (121, 120, 2, "-zsh"), (122, 121, 900, "python3 mine.py"))
        self.assertEqual(json.loads(self.run_cli("orphans", "--json")), [])

    def test_command_line_naming_a_session_dir_counts(self):
        self.ps((60, 1, 800, "node /repo/.claude/worktrees/fix-z/server.js"))
        self.assertEqual([r["pid"] for r in json.loads(self.run_cli("orphans", "--json"))], [60])

    def test_nothing_to_report(self):
        self.assertIn("no heavy processes", self.run_cli("orphans"))
        self.assertNotIn("Orphans:", self.run_cli("scan"))


class Cli(Env):
    def test_scan_on_an_empty_config_dir(self):
        shutil.rmtree(self.cfg / "jobs")
        self.assertIn("0 to close, 0 to ask about, 0 to keep", self.run_cli("scan"))

    def test_scan_json(self):
        self.session("done0007", idle_h=30)
        rows = json.loads(self.run_cli("scan", "--json"))
        self.assertEqual([r["id"] for r in rows], ["done0007"])


if __name__ == "__main__":
    unittest.main()
