#!/usr/bin/env python3
"""Tests for guide_archive.py (`guide_title.py archive`), the hook's cheaper paths (decision_refs, memoized, periodic, the
watchdog) in guide_audit.py / guide_title.py. Every test builds its own ledger in a temp CLAUDE_CONFIG_DIR."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "skills", "session-guide", "scripts")
sys.path.insert(0, SCRIPTS)
import guide_archive as arch  # noqa: E402
import guide_audit as ga  # noqa: E402
import guide_title as gt  # noqa: E402

NOW = time.mktime((2026, 11, 30, 12, 0, 0, 0, 0, -1))
TITLE = os.path.join(SCRIPTS, "guide_title.py")


def d(days):
    return time.strftime("%m-%d", time.localtime(NOW - days * 86400))


def full(days):
    return time.strftime("%Y-%m-%d 10:00", time.localtime(NOW - days * 86400))


def ledger_text():
    return "\n".join([
        "# t", "Guide: g", "", "## Sessions", "| Title [id6] | Level |", "|---|---|", "| old [aaaaaa] | DONE |", "",
        "## Decisions (FINAL unless struck)", "- 1 (Jonathan %s) FINAL: keep this forever" % d(30), "",
        "## Open items (every row has an Owner or ASK)", "| Item | Owner | Status |", "|---|---|---|",
        "| %s | old closed one | lead [bbbbbb] | DONE %s |" % (d(9), d(8)),
        "| %s | old open one | lead [bbbbbb] | ASK |" % d(9),
        "| %s | fresh closed one | lead [bbbbbb] | DONE %s |" % (d(1), d(1)),
        "| undated closed row | lead [bbbbbb] | DONE |", "| %s | ~~struck row~~ | lead [bbbbbb] | was ASK |" % d(9), "",
        "## Results for you", "| Deliverable | Link | Delivered | Asked | Answer |", "|---|---|---|---|---|",
        "| old satisfied | x | %s | %s | satisfied %s |" % (full(10), full(10), full(10)),
        "| older satisfied | x | %s | %s | satisfied %s |" % (full(20), full(20), full(20)),
        "| old unanswered | x | %s | %s | |" % (full(20), full(20)), "",
        "## Verifications", "| Thing | Where | Result | Checked | Evidence / session | Re-check |", "|---|---|---|---|---|---|",
        "| #1 | prod | verified | %s | ok | — |" % full(9), "| #2 | prod | broken | %s | no | — |" % full(9),
        "| #3 | prod | verified | %s | ok | — |" % full(5), "",
        "## Claims", "| Claim [key] | What | By | Claimed | Evidence |", "|---|---|---|---|---|",
        "| merge [aaa111] | o/r#1 | the user | %s | merged %s |" % (full(9), full(9)),
        "| merge [bbb222] | o/r#2 | the user | %s | — |" % full(9), "",
        "## Log (last ~15)", "- %s 10:00: fresh entry" % d(1), "- %s 09:00: old entry" % d(6),
        "  continuation of the old entry", "- %s 08:00: older entry" % d(7), "- undated note", ""]) + "\n"


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="guide-archive-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        patcher = mock.patch.dict(os.environ, CLAUDE_CONFIG_DIR=self.dir)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.ledger = os.path.join(self.dir, "ledger.md")
        with open(self.ledger, "w") as f:
            f.write(ledger_text())

    def run_archive(self, **kw):
        return arch.archive(self.ledger, now=NOW, **kw)

    def text(self, path=None):
        with open(path or self.ledger) as f:
            return f.read()

    def test_moves_old_log_lines_and_closed_rows_only(self):
        found = self.run_archive()
        left, moved = self.text(), self.text(found["path"])
        for gone in ("old entry", "continuation of the old", "older entry", "old closed one", "struck row", "older satisfied",
                     "| #1 |", "[aaa111]"):
            self.assertNotIn(gone, left, gone)
            self.assertIn(gone, moved, gone)
        for stays in ("fresh entry", "undated note", "old open one", "fresh closed one", "undated closed row",
                      "old satisfied", "old unanswered", "| #2 |", "| #3 |", "[bbb222]", "keep this forever", "old [aaaaaa]"):
            self.assertIn(stays, left, stays)
            self.assertNotIn(stays, moved, stays)
        self.assertEqual(found["moved"].get("## Log (last ~15)"), 3)

    def test_results_and_verifications_keep_what_other_checks_read(self):
        """--days 1 still keeps a satisfied row 14 days (the `unlanded` check) and a verified one 7 (landed, no verification)."""
        self.run_archive(days=1)
        left = self.text()
        self.assertIn("| old satisfied |", left)  # 10 days old
        self.assertNotIn("older satisfied", left)  # 20 days old
        self.assertIn("| #3 |", left)  # 5 days old
        self.assertNotIn("| #1 |", left)  # 9 days old

    def test_tables_keep_heading_header_and_separator(self):
        self.run_archive()
        left = self.text()
        for head in ("| Item | Owner | Status |\n|---|---|---|", "| Deliverable | Link | Delivered | Asked | Answer |\n|---|---|---|---|---|",
                     "| Thing | Where | Result | Checked | Evidence / session | Re-check |\n|---|---|---|---|---|---|",
                     "| Claim [key] | What | By | Claimed | Evidence |\n|---|---|---|---|---|"):
            self.assertIn(head, left)
        self.assertEqual(len(gt.session_levels(self.ledger)), 1)

    def test_archive_file_is_appended_and_the_log_says_what_moved(self):
        first = self.run_archive()
        self.assertRegex(self.text(), r"- \d\d-\d\d \d\d:\d\d: guide_title archive moved \d+ line\(s\) older than 3 days to ledger-archive-")
        with open(self.ledger, "a") as f:
            f.write("- %s 08:00: another old entry\n" % d(8))
        second = self.run_archive()
        self.assertEqual(first["path"], second["path"])
        text = self.text(first["path"])
        self.assertEqual(text.count("## Archived"), 2)
        self.assertIn("another old entry", text)

    def test_dry_run_and_nothing_to_do_write_nothing(self):
        before = self.text()
        found = self.run_archive(dry_run=True)
        self.assertTrue(found["moved"] and found["path"] is None)
        self.assertEqual(self.text(), before)
        self.assertEqual(os.listdir(self.dir), ["ledger.md"])
        self.run_archive()
        again = self.run_archive()
        self.assertEqual(again["moved"], {})

    def test_the_audit_sees_the_same_rows_before_and_after(self):
        with mock.patch.dict(os.environ, CLAUDE_CONFIG_DIR=self.dir, SESSION_GUIDE_GH="0"):
            before = sorted(r["key"] for r in ga.audit(self.ledger, full=False, now=NOW)["rows"])
            self.run_archive()
            after = sorted(r["key"] for r in ga.audit(self.ledger, full=False, now=NOW)["rows"])
        self.assertEqual(before, after)

    def test_merge_evidence_in_the_archive_still_counts(self):
        with open(self.ledger, "a") as f:
            f.write("- %s 08:00: merged #70 to main\n" % d(8))
        before = [h["key"] for h in gt.ledger_hits(self.ledger, 0, NOW)]
        self.assertIn("#70", before)
        self.run_archive()
        self.assertNotIn("merged #70", self.text())
        self.assertEqual([h["key"] for h in gt.ledger_hits(self.ledger, 0, NOW)], before)

    def test_cli(self):
        env = dict(os.environ, CLAUDE_CONFIG_DIR=self.dir, SESSION_GUIDE_GH="0")
        out = subprocess.run([sys.executable, TITLE, "archive", "--ledger", self.ledger, "--days", "3", "--dry-run"],
                             capture_output=True, text=True, env=env)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertTrue(out.stdout.startswith("Would move"), out.stdout)
        bad = subprocess.run([sys.executable, TITLE, "archive", "--ledger", self.ledger, "--days", "0"],
                             capture_output=True, text=True, env=env)
        self.assertNotEqual(bad.returncode, 0)


class DecisionRefsTest(unittest.TestCase):
    OLD = r"\bD(?:ecisions?)?\s?(?:[\d/, -]*[/, -])?%s\b"  # the per-decision scan decision_refs replaces

    def test_same_answers_as_the_scan_it_replaced(self):
        text = ("D12 and Decision 13, D14/15, Decisions 20-22 and 30, D 7, D112, D5abc, Dec 9, D9x, (D41), D6; D 8 9 and "
                "see Decision 77.\nD88")
        for n in range(0, 120):
            self.assertEqual(str(n) in ga.decision_refs(text), bool(re.search(self.OLD % n, text)), n)

    def test_big_text_is_one_pass(self):
        text = "line about D5 and nothing else\n" * 40000
        started = time.time()
        self.assertEqual(ga.decision_refs(text), {"5"})
        self.assertLess(time.time() - started, 3)


class HookSpeedTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="guide-speed-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        config = mock.patch.dict(os.environ, CLAUDE_CONFIG_DIR=self.dir)
        config.start()
        self.addCleanup(config.stop)
        self.ledger = os.path.join(self.dir, "ledger.md")
        with open(self.ledger, "w") as f:
            f.write(ledger_text())
        past = time.time() - 600
        os.utime(self.ledger, (past, past))
        for name in [k for k in os.environ if k.startswith("SESSION_GUIDE_")]:
            patcher = mock.patch.dict(os.environ)
            patcher.start()
            self.addCleanup(patcher.stop)
            del os.environ[name]
        gt.HOOK_STARTED[0] = None
        gt._MEMO.update(stamp=None, rows={})
        self.addCleanup(lambda: gt.HOOK_STARTED.__setitem__(0, None))

    def test_memoized_parses_a_stable_ledger_once_and_a_fresh_one_every_time(self):
        calls = []
        build = lambda: calls.append(1) or {"a": [1]}  # noqa: E731
        first = gt.memoized("x", self.ledger, build)
        first["a"].append(2)  # a caller's edit never reaches the cache
        self.assertEqual(gt.memoized("x", self.ledger, build), {"a": [1]})
        self.assertEqual(len(calls), 1)
        with open(self.ledger, "a") as f:
            f.write("more\n")  # now fresh: never cached
        gt.memoized("x", self.ledger, build)
        gt.memoized("x", self.ledger, build)
        self.assertEqual(len(calls), 3)

    def test_memoized_rereads_when_the_ledger_changes(self):
        calls = []
        build = lambda: calls.append(1) or len(calls)  # noqa: E731
        gt.memoized("x", self.ledger, build)
        with open(self.ledger, "a") as f:
            f.write("more\n")
        past = time.time() - 600
        os.utime(self.ledger, (past, past))
        self.assertEqual(gt.memoized("x", self.ledger, build), 2)

    def test_periodic_runs_a_check_at_most_every_few_minutes_in_the_hook(self):
        runs = []
        check = lambda: runs.append(1) or "line"  # noqa: E731
        gt.HOOK_STARTED[0] = time.time()
        self.assertEqual(gt.periodic(self.ledger, "claims", check), "line")
        self.assertIsNone(gt.periodic(self.ledger, "claims", check))
        self.assertEqual(gt.periodic(self.ledger, "finished", check), "line")  # its own clock
        self.assertEqual(len(runs), 2)
        path = gt.checks_path(self.ledger)
        stamps = json.load(open(path))
        stamps["claims"] -= 6 * 60
        json.dump(stamps, open(path, "w"))
        self.assertEqual(gt.periodic(self.ledger, "claims", check), "line")
        with mock.patch.dict(os.environ, SESSION_GUIDE_HOOK_CHECK_MINUTES="0"):
            self.assertEqual(gt.periodic(self.ledger, "claims", check), "line")
        gt.HOOK_STARTED[0] = None  # outside the hook it always runs
        self.assertEqual(gt.periodic(self.ledger, "claims", check), "line")

    def test_periodic_retries_a_check_that_ran_out_of_time(self):
        gt.HOOK_STARTED[0] = time.time()
        late = []
        with mock.patch.dict(os.environ, SESSION_GUIDE_HOOK_SECONDS="0.2"):
            self.assertIsNone(gt.periodic(self.ledger, "claims", lambda: time.sleep(1), late=late))
        self.assertEqual(late, ["claims"])
        self.assertFalse(os.path.exists(gt.checks_path(self.ledger)))

    def test_the_watchdog_ends_a_hook_before_claude_codes_timeout(self):
        timer = gt.start_watchdog()
        self.addCleanup(timer.cancel)
        self.assertEqual(timer.interval, gt.hook_seconds() + 1.5)
        self.assertLess(timer.interval, 10)
        self.assertEqual(gt.HOOK_SECONDS, 6.0)

    def test_decisions_on_a_big_ledger_are_fast(self):
        body = ["- %d (Jonathan %s) FINAL: do thing %d" % (n, d(1), n) for n in range(1, 61)]
        filler = ["line %d mentions Decision %d and more words to make the ledger big" % (n, n % 40) for n in range(30000)]
        lines = ["## Decisions"] + body + ["## Log"] + filler
        started = time.time()
        found = ga.decisions(lines, {}, NOW)
        self.assertLess(time.time() - started, 3)
        self.assertEqual(len(found), 21)  # decisions 40..60: nothing names them


if __name__ == "__main__":
    unittest.main()
