#!/usr/bin/env python3
"""Tests for guide_machine.py and what guide_title.py builds on it: closed sessions that a process still holds, the
stop lines, the title's held GB, the launch check and the guide's health line. Memory and processes are stubbed through
SESSION_GUIDE_MEMORY and SESSION_GUIDE_PS_FILE, so nothing reads the real machine or touches ~/.claude."""
import json
import os
import sys
import time
import unittest
from unittest import mock

from test_guide_title import GuideTitleBase, GUIDE, WORKER, LEDGER

import guide_machine as gm  # noqa: E402  (test_guide_title put the scripts folder on sys.path)

ME, PARENT = os.getpid(), os.getppid()  # two live pids the process files can name
OTHER = "5e5e5e5e-1111-4222-8333-444455556666"
NEXT = "e2e2e2e2-1111-4222-8333-444455556666"
GREEN = json.dumps(dict(free_pct=60, swap_pct=10, total_mb=18432))
YELLOW = json.dumps(dict(free_pct=22, swap_pct=75, total_mb=18432))
RED = json.dumps(dict(free_pct=10, swap_pct=95, total_mb=18432))


class MachineBase(GuideTitleBase):
    def setUp(self):
        super().setUp()
        self.ps_path = os.path.join(self.cfg, "ps.txt")

    def ps(self, *rows):
        """rows: (pid, ppid, rss MB, command); written as ps -axo pid=,ppid=,rss=,etime=,command= would."""
        with open(self.ps_path, "w") as f:
            for pid, ppid, mb, command in rows:
                f.write("%d %d %d 14:00 %s\n" % (pid, ppid, mb * 1024, command))

    def env(self, memory=GREEN, **more):
        return dict(dict(SESSION_GUIDE_MEMORY=memory, SESSION_GUIDE_PS_FILE=self.ps_path,
                         SESSION_GUIDE_MACHINE_CACHE_SECONDS="0"), **more)

    def process(self, sid, pid, name=None):
        """A live process file for sid (a pid that exists), and a job whose name is `name` when given."""
        os.makedirs(os.path.join(self.cfg, "sessions"), exist_ok=True)
        with open(os.path.join(self.cfg, "sessions", "%d.json" % pid), "w") as f:
            json.dump({"pid": pid, "sessionId": sid}, f)
        if name is not None:
            os.makedirs(os.path.join(self.cfg, "jobs", sid[:8]), exist_ok=True)
            with open(os.path.join(self.cfg, "jobs", sid[:8], "state.json"), "w") as f:
                json.dump({"state": "done", "name": name, "sessionId": sid}, f)

    def marker(self, sid, content):
        path = os.path.join(self.cfg, "session-guide", "guides", sid)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(content + "\n")

    def live(self):
        return {sid: pid for sid, pid in ((WORKER, ME), (OTHER, PARENT))}

    def held(self):
        with mock.patch.dict(os.environ, self.env()):
            return gm.held(self.cfg, self.live())


class HeldTest(MachineBase):
    def test_closed_sessions_a_process_holds_largest_first_with_their_trees(self):
        self.ps((ME, 1, 800, "claude"), (PARENT, 1, 100, "claude"), (9001, PARENT, 1500, "node helper"))
        self.marker(WORKER, "done")
        self.marker(OTHER, "retired")
        self.assertEqual([(s, p, round(m)) for s, p, m in self.held()], [(OTHER, PARENT, 1600), (WORKER, ME, 800)])

    def test_the_job_name_closes_a_session_too(self):
        self.ps((ME, 1, 800, "claude"), (PARENT, 1, 100, "claude"))
        self.process(WORKER, ME, "✅ billing lead")
        self.process(OTHER, PARENT, "old guide (retired)")
        self.assertEqual({s for s, _, _ in self.held()}, {WORKER, OTHER})

    def test_a_running_session_is_not_held(self):
        self.ps((ME, 1, 800, "claude"), (PARENT, 1, 100, "claude"))
        self.marker(WORKER, "guided")
        self.process(OTHER, PARENT, "\U0001f7e7\U0001f7e7 (g) lead")
        self.assertEqual(self.held(), [])

    def test_summary_and_stop_line(self):
        items = [(OTHER, PARENT, 3072.0), (WORKER, ME, 1024.0)]
        self.assertEqual(gm.summary(items), "Held: 2 closed sessions, 4.0 GB")
        self.assertEqual(gm.summary(items[:1]), "Held: 1 closed session, 3.0 GB")
        self.assertEqual(gm.summary([]), "")
        self.assertEqual(gm.stop_line(items), "claude stop 5e5e5e5e && claude stop fa11ed00")

    def test_thresholds_come_from_machine_guard_when_it_has_a_config(self):
        self.assertEqual(gm.thresholds(self.cfg), dict(warn_free=30, red_free=15, red_swap=90))
        os.makedirs(os.path.join(self.cfg, "machine-guard"))
        with open(os.path.join(self.cfg, "machine-guard", "config.json"), "w") as f:
            json.dump(dict(min_free_pct=40, max_swap_pct=80), f)
        self.assertEqual(gm.thresholds(self.cfg), dict(warn_free=40, red_free=15, red_swap=80))


class MemoryStateTest(unittest.TestCase):
    MEMINFO = "MemTotal:       16000000 kB\nbogus line\nMemAvailable:    4000000 kB\nSwapTotal:       2000000 kB\n" \
              "SwapFree:        1500000 kB\nHugePages_Total: n/a\n"

    def test_meminfo_skips_malformed_rows(self):
        out = gm.parse_meminfo(self.MEMINFO)
        self.assertAlmostEqual(out["free_pct"], 25.0)
        self.assertAlmostEqual(out["swap_pct"], 25.0)

    def test_meminfo_file_override(self):
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".meminfo", delete=False) as f:
            f.write(self.MEMINFO)
        self.addCleanup(os.remove, f.name)
        with mock.patch.dict(os.environ, {"SESSION_GUIDE_MEMINFO": f.name}):
            os.environ.pop("SESSION_GUIDE_MEMORY", None)
            self.assertAlmostEqual(gm.memory_state()["free_pct"], 25.0)


class StopLineTest(MachineBase):
    def test_done_prints_the_stop_line_only_for_a_live_process(self):
        self.ps((ME, 1, 800, "claude"))
        self.process(WORKER, ME)
        out = self.run_ok("done", WORKER, **self.env())
        self.assertIn("Stop it now (one Bash call of its own): claude stop fa11ed00", out)
        os.remove(os.path.join(self.cfg, "sessions", "%d.json" % ME))
        self.assertNotIn("claude stop", self.run_ok("done", WORKER, **self.env()))

    def test_done_closable_prints_one_combined_line_for_every_closed_one_still_held(self):
        billing = "3fa9c100-0000-4000-8000-000000000000"
        self.ps((ME, 1, 800, "claude"), (PARENT, 1, 100, "claude"))
        self.run_ok("guided", billing)
        self.marker(WORKER, "done")  # closed earlier, still running
        self.process(WORKER, ME)
        self.process(billing, PARENT)
        with open(self.ledger, "w") as f:
            f.write(LEDGER.replace("[3fa9c1] | MANAGED", "[3fa9c1] | DONE"))
        self.run_script("mark", self.ledger, "--session", GUIDE)
        out = self.run_ok("done", "--closable", CLAUDE_CODE_SESSION_ID=GUIDE, **self.env())
        self.assertEqual(out.count("claude stop"), 2)  # one line, not one per session
        self.assertIn("Stop them now (one Bash call of its own): claude stop fa11ed00 && claude stop 3fa9c100", out)

    def test_sweep_says_stop_with_the_size_and_prints_the_summary(self):
        self.run_script("mark", self.ledger, "--session", GUIDE)
        self.ps((ME, 1, 820, "claude"))
        self.marker(WORKER, "done")
        self.process(WORKER, ME)
        out = self.run_ok("sweep", CLAUDE_CODE_SESSION_ID=GUIDE, **self.env())
        self.assertIn("Held: [fa11ed00] is closed but a process still holds it (820 MB): stop it with "
                      "claude stop fa11ed00", out)
        self.assertIn("Held: 1 closed session, 0.8 GB", out)
        self.assertNotIn("CLOSE message", out)

    def test_settle_and_reconcile_print_the_summary_and_the_combined_line(self):
        self.run_script("mark", self.ledger, "--session", GUIDE)
        self.ps((ME, 1, 800, "claude"), (PARENT, 1, 900, "claude"))
        for sid, pid in ((WORKER, ME), (OTHER, PARENT)):
            self.marker(sid, "done")
            self.process(sid, pid)
        for command in ("settle", "reconcile"):
            out = self.run_ok(command, "--ledger" if command == "reconcile" else self.ledger,
                              *([self.ledger] if command == "reconcile" else []), CLAUDE_CODE_SESSION_ID=GUIDE,
                              **self.env())
            self.assertIn("Held: 2 closed sessions, 1.7 GB", out)
            self.assertIn("claude stop 5e5e5e5e && claude stop fa11ed00", out)

    def test_nothing_held_prints_nothing(self):
        self.ps((ME, 1, 800, "claude"))
        self.run_script("mark", self.ledger, "--session", GUIDE)
        self.assertNotIn("Held", self.run_ok("sweep", CLAUDE_CODE_SESSION_ID=GUIDE, **self.env()))


class HeldTitleTest(MachineBase):
    def title(self, **more):
        r = self.hook(**self.env(**more))
        return json.loads(r.stdout)["hookSpecificOutput"]["sessionTitle"]

    def held_worker(self, mb):
        self.run_script("mark", self.ledger, "--session", GUIDE)
        self.ps((ME, 1, mb, "claude"))
        self.marker(WORKER, "done")
        self.process(WORKER, ME)

    def test_the_title_shows_what_closed_sessions_hold_over_one_gb(self):
        self.held_worker(4200)
        self.assertTrue(self.title().endswith("0 new · \U0001f9e0 4.1 GB held) \U0001f7e5\U0001f7e5"), self.title())

    def test_the_title_is_unchanged_under_one_gb(self):
        self.held_worker(800)
        self.assertNotIn("held", self.title())
        self.assertIn("0 new) ", self.title())

    def test_the_limit_and_the_placeholders_are_the_users(self):
        self.held_worker(800)
        self.assertIn("\U0001f9e0 0.8 GB held", self.title(SESSION_GUIDE_HELD_GB="0.5"))
        self.assertEqual(self.title(SESSION_GUIDE_TITLE="guide {managed} {held_gb}"), "guide 2 0.8")
        self.assertEqual(self.title(SESSION_GUIDE_TITLE="guide {managed}"), "guide 2")  # formats without it still work


FAKE = "print('backgrounded · %s')\n" % NEXT[:8]


class LaunchCheckTest(MachineBase):
    def launch(self, memory, *flags):
        fake = os.path.join(self.cfg, "fake_claude.py")
        with open(fake, "w") as f:
            f.write(FAKE)
        os.makedirs(os.path.join(self.cfg, "jobs", NEXT[:8]), exist_ok=True)
        with open(os.path.join(self.cfg, "jobs", NEXT[:8], "state.json"), "w") as f:
            json.dump(dict(sessionId=NEXT, name="next"), f)
        self.ps((ME, 1, 800, "claude"))
        self.marker(WORKER, "done")
        self.process(WORKER, ME)
        return self.run_script("launch", *(flags + ("--", "brief")), SESSION_GUIDE_CLAUDE="%s %s" % (sys.executable, fake),
                               **self.env(memory))

    def started(self):
        return os.path.exists(os.path.join(self.cfg, "session-guide", "guides", NEXT))

    def test_green_launches_quietly(self):
        r = self.launch(GREEN)
        self.assertEqual((r.returncode, self.started()), (0, True))
        self.assertNotIn("claude stop", r.stdout)

    def test_low_memory_refuses_and_names_what_to_stop(self):
        for memory in (RED, json.dumps(dict(free_pct=50, swap_pct=95))):
            r = self.launch(memory)
            self.assertEqual((r.returncode, self.started()), (1, False), r.stdout)
            self.assertIn("Not launching", r.stdout)
            self.assertIn("claude stop fa11ed00", r.stdout)
            self.assertIn("--force", r.stdout)

    def test_force_starts_anyway(self):
        r = self.launch(RED, "--force")
        self.assertEqual((r.returncode, self.started()), (0, True), r.stdout)
        self.assertIn("claude stop fa11ed00", r.stdout)

    def test_a_quarter_free_warns_and_goes_on(self):
        r = self.launch(json.dumps(dict(free_pct=25, swap_pct=40)))
        self.assertEqual((r.returncode, self.started()), (0, True))
        self.assertIn("Warning: 25% of memory is free", r.stdout)
        self.assertIn("claude stop fa11ed00", r.stdout)

    def test_memory_that_cannot_be_read_is_no_check(self):
        r = self.launch("{}")
        self.assertEqual((r.returncode, self.started()), (0, True))
        self.assertNotIn("Warning", r.stdout)

    def test_machine_guard_thresholds_apply(self):
        os.makedirs(os.path.join(self.cfg, "machine-guard"))
        with open(os.path.join(self.cfg, "machine-guard", "config.json"), "w") as f:
            json.dump(dict(red_free_pct=30), f)
        self.assertEqual(self.launch(json.dumps(dict(free_pct=25, swap_pct=40))).returncode, 1)


class HealthLineTest(MachineBase):
    def setUp(self):
        super().setUp()
        self.run_script("mark", self.ledger, "--session", GUIDE)
        self.ps((ME, 1, 800, "claude"), (PARENT, 1, 100, "claude"))
        self.marker(WORKER, "done")
        self.process(WORKER, ME)
        self.process(OTHER, PARENT)

    def context(self, memory, **more):
        r = self.hook(**self.env(memory, **more))
        return json.loads(r.stdout)["hookSpecificOutput"].get("additionalContext", "")

    def test_no_line_when_green_and_none_for_a_worker(self):
        self.assertNotIn("machine:", self.context(GREEN))
        r = self.hook(WORKER, **self.env(RED))
        self.assertNotIn("machine:", r.stdout)

    def test_yellow_line(self):
        line = [l for l in self.context(YELLOW).split("\n") if l.startswith("machine:")][0]
        self.assertEqual(line, "machine: \U0001f7e1 22% free · swap 75% · 2 live sessions · 0.8 GB held")
        self.assertNotIn("PushNotification", self.context(YELLOW))

    def test_heavy_jobs_without_claude_ancestry_are_named(self):
        self.ps((ME, 1, 800, "claude"), (PARENT, 1, 100, "claude"), (7001, 1, 2400, "python3 -m pytest -n 4"),
                (7002, 7001, 300, "python3 worker.py"), (7003, 1, 600, "node small.js"),
                (7004, ME, 3000, "python3 inside_claude.py"))
        line = [l for l in self.context(YELLOW).split("\n") if l.startswith("machine:")][0]
        self.assertTrue(line.endswith("heavy: pytest (pid 7001, 2.6 GB, 14m)"), line)

    def test_machine_guard_running_files_are_used_when_present(self):
        os.makedirs(os.path.join(self.cfg, "machine-guard", "running"))
        for name, pid in (("a", ME), ("b", 2 ** 22 + 99)):  # a live pid and a dead one
            with open(os.path.join(self.cfg, "machine-guard", "running", name + ".json"), "w") as f:
                json.dump(dict(pid=pid, shape="record", started=time.time() - 3 * 3600, est_mb=2048), f)
        self.ps((ME, 1, 800, "claude"), (PARENT, 1, 100, "claude"))
        line = [l for l in self.context(YELLOW).split("\n") if l.startswith("machine:")][0]
        self.assertTrue(line.endswith("heavy: record (pid %d, 0.8 GB, 3h00m)" % ME), line)

    def test_red_line_orders_one_notification_per_thirty_minutes(self):
        first = self.context(RED)
        self.assertIn("machine: \U0001f534 10% free · swap 95% ·", first)
        self.assertIn('RED: send one PushNotification now: "machine: \U0001f534', first)
        self.assertIn("— stop: claude stop fa11ed00", first)
        again = self.context(RED)
        self.assertIn("machine: \U0001f534", again)  # the line stays
        self.assertNotIn("PushNotification", again)  # the order does not
        cache = os.path.join(self.cfg, "session-guide", "machine.json")
        with open(cache) as f:
            data = json.load(f)
        data["red_at"] = time.time() - 31 * 60
        with open(cache, "w") as f:
            json.dump(data, f)
        self.assertIn("PushNotification", self.context(RED))

    def test_the_hook_reads_the_cache_within_a_minute(self):
        os.remove(os.path.join(self.cfg, "session-guide", "machine.json"))  # `mark` in setUp cached a green one
        self.context(YELLOW, SESSION_GUIDE_MACHINE_CACHE_SECONDS="60")
        self.assertIn("machine:", self.context(GREEN, SESSION_GUIDE_MACHINE_CACHE_SECONDS="60"))  # still the cached yellow
        self.assertNotIn("machine:", self.context(GREEN))  # a zero-second cache reads fresh


if __name__ == "__main__":
    unittest.main()
