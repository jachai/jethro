"""Standing grants (guide_grants.py) and the launch prompt file and stale-merge lint (guide_title.py). Temp
CLAUDE_CONFIG_DIR, and no network."""
import json
import os
import subprocess
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_guide_streams import Case, GUIDE, LEAD, NEXT, SCRIPT  # noqa: E402
import guide_title as gt  # noqa: E402  (test_guide_streams put the scripts folder on the path)


class FakeClaude(Case):
    def launch_with(self, *args, **env):
        """Run `launch <args>` with a fake claude that records its argv in <config>/argv.json; (result, argv)."""
        fake = os.path.join(self.cfg, "fake_claude.py")
        self.put(fake, "import json, os, sys\nprint('backgrounded \\u00b7 %s')\n"
                       "json.dump(sys.argv[1:], open(os.path.join(os.environ['CLAUDE_CONFIG_DIR'], 'argv.json'), 'w'))\n"
                       % NEXT[:8])
        self.put(os.path.join(self.cfg, "jobs", NEXT[:8], "state.json"), json.dumps(dict(sessionId=NEXT, name="next")))
        r = self.run_script("launch", *args, SESSION_GUIDE_CLAUDE="%s %s" % (sys.executable, fake), **env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r, json.loads(self.get(os.path.join(self.cfg, "argv.json")))


class GrantTest(Case):
    def grants(self):
        return json.loads(self.get(os.path.join(os.path.dirname(self.ledger), "grants.json")))["grants"]

    def grant(self, *args, session=GUIDE):
        return subprocess.run([sys.executable, SCRIPT, "grant"] + list(args), capture_output=True, encoding="utf-8",
                              env=dict(os.environ, CLAUDE_CODE_SESSION_ID=session, PYTHONIOENCODING="utf-8"))

    def test_add_list_revoke(self):
        self.billing()
        r = self.grant("add", "--stream", "billing", "--decision", "D2801", "--cmd", "  python3 ~/bin/x.py  'a  b.png' ")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Decision 2801", r.stdout)
        [g] = self.grants()
        self.assertEqual((g["id"], g["stream"], g["decision"], g["cmd"]), ("g1", "billing", "2801",
                                                                            "python3 ~/bin/x.py  'a  b.png'"))
        self.assertAlmostEqual(g["expires_ts"] - g["at_ts"], 12 * 3600, delta=1)
        self.assertIn("g1  billing", self.grant("list").stdout)
        self.assertEqual(self.grant("revoke", "g1").returncode, 0)
        self.assertEqual(self.grant("list").stdout.strip(), "no live grants")
        self.assertIn("revoked", self.grant("list", "--all").stdout)

    def test_a_second_grant_of_the_same_command_replaces_the_first(self):
        self.billing()
        for _ in range(2):
            self.assertEqual(self.grant("add", "--stream", "billing", "--decision", "7", "--cmd", "make x").returncode, 0)
        first, second = self.grants()
        self.assertEqual((first["note"], bool(first["revoked"]), second["id"], second["revoked"]), ("replaced", True, "g2",
                                                                                                    None))

    def test_refusals_write_nothing(self):
        self.billing()
        bad = [("--cmd", "git push origin x"), ("--cmd", "git -C /r push origin x"), ("--cmd", "gh -R o/r pr merge 5"),
               ("--cmd", "gh pr close 5 -R o/r"), ("--cmd", "gh pr reopen 5"),
               ("--cmd", "/usr/local/bin/gh pr merge 5"), ("--cmd", "rm -rf /tmp/x"), ("--cmd", "rm -v -R /tmp/x"),
               ("--cmd", "claude stop abc"), ("--cmd", "psql -c 'select 1'"), ("--cmd", "/opt/homebrew/bin/psql -c 'select 1'"),
               ("--cmd", "/usr/bin/curl -X POST x"),
               ("--cmd", "aws s3 cp a.png s3://b/k"), ("--cmd", "git merge feat"), ("--cmd", "./run.sh"),
               ("--cmd", "aws --region x ecs run-task"),
               ("--cmd", "vi ~/.claude/settings.json"), ("--cmd", "make x && make y"), ("--cmd", "echo $(id)"),
               ("--cmd", "make x", "--hours", "25"), ("--cmd", "make x", "--hours", "0"), ("--cmd", "a\nb")]
        for extra in bad:
            r = self.grant("add", "--stream", "billing", "--decision", "7", *extra)
            self.assertNotEqual(r.returncode, 0, extra)
            self.assertIn("not granted", r.stderr, extra)
        r = self.grant("add", "--stream", "nope", "--decision", "7", "--cmd", "make x")
        self.assertIn("no stream", r.stderr)
        self.assertNotEqual(self.grant("add", "--stream", "billing", "--cmd", "make x").returncode, 0)  # no decision
        r = self.grant("add", "--stream", "billing", "--decision", "D", "--cmd", "make x")
        self.assertIn("Decision number", r.stderr)
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(self.ledger), "grants.json")))

    def test_only_the_guide_adds_but_anyone_revokes(self):
        self.billing()
        r = self.grant("add", "--stream", "billing", "--decision", "7", "--cmd", "make x", "--ledger", self.ledger,
                       session=LEAD)
        self.assertIn("only this ledger's live guide", r.stderr)
        self.assertEqual(self.grant("add", "--stream", "billing", "--decision", "7", "--cmd", "make x").returncode, 0)
        r = self.grant("revoke", "g1", "--ledger", self.ledger, session=LEAD)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_malformed_file_is_never_overwritten(self):
        self.billing()
        path = os.path.join(os.path.dirname(self.ledger), "grants.json")
        self.put(path, "{not json")
        r = self.grant("add", "--stream", "billing", "--decision", "7", "--cmd", "make x")
        self.assertIn("can't be read", r.stderr)
        self.assertEqual(self.get(path), "{not json")
        self.put(path, json.dumps({"grants": [{"id": "g1", "stream": "billing", "cmd": "make x", "expires_ts": "soon"}]}))
        r = self.grant("revoke", "g1")
        self.assertIn("can't be read", r.stderr)
        self.assertIn("can't be read", self.grant("list").stderr)

    def test_an_expired_grant_is_not_listed(self):
        self.billing()
        self.grant("add", "--stream", "billing", "--decision", "7", "--cmd", "make x", "--hours", "1")
        path = os.path.join(os.path.dirname(self.ledger), "grants.json")
        data = json.loads(self.get(path))
        data["grants"][0]["expires_ts"] = time.time() - 1
        self.put(path, json.dumps(data))
        self.assertEqual(self.grant("list").stdout.strip(), "no live grants")
        self.assertIn("expired", self.grant("list", "--all").stdout)


class PromptFileTest(FakeClaude):
    def launch(self, prompt, **env):
        return self.launch_with("--stream", "billing", "--", prompt, **env)

    def test_a_long_prompt_goes_to_a_file(self):
        self.billing()
        brief = "You are 'lead (4)', resume.\n" + "x" * 7000 + "\nsend to uds:/tmp/s.sock"
        r, argv = self.launch(brief)
        short = argv[-1]
        self.assertTrue(short.startswith("You are 'lead (4)'. Your full brief is in "), short)
        path = short.split("Your full brief is in ")[1].split(" (")[0]
        self.assertEqual(os.path.dirname(path), os.path.join(os.path.dirname(self.ledger), "prompts"))
        self.assertEqual(self.get(path), brief + "\n")
        self.assertLess(len(short), 400)
        self.assertIn("lead (4)", argv[argv.index("--name") + 1])  # named from the brief, before the swap
        self.assertIn("written to", r.stdout)

    def test_a_long_brief_starting_with_a_bullet_goes_to_a_file_too(self):
        self.billing()
        _, argv = self.launch("- step one\n" + "z" * 3000)
        self.assertTrue(argv[-1].startswith("Your full brief is in "), argv[-1])

    def test_two_launches_in_the_same_second_get_two_files(self):
        from unittest import mock
        briefs = ["You are 'lead (4)'. " + str(n) * 3000 for n in range(2)]
        with mock.patch.object(gt.time, "strftime", return_value="20261220-180500"):
            paths = [gt.prompt_to_file(["--model", "opus", b], self.ledger)[-1].split("Your full brief is in ")[1]
                     .split(" (")[0] for b in briefs]
        self.assertNotEqual(paths[0], paths[1])
        self.assertEqual([self.get(p) for p in paths], [b + "\n" for b in briefs])

    def test_a_long_option_value_with_no_brief_is_left_alone(self):
        args = ["--resume", "abc", "--append-system-prompt", "x" * 3000]
        self.assertEqual(gt.prompt_to_file(list(args), self.ledger), args)

    def test_a_short_prompt_stays_inline(self):
        self.billing()
        _, argv = self.launch("You are 'lead (4)', go")
        self.assertEqual(argv[-1], "You are 'lead (4)', go")

    def test_zero_turns_it_off(self):
        self.billing()
        _, argv = self.launch("y" * 5000, SESSION_GUIDE_PROMPT_FILE_BYTES="0")
        self.assertEqual(argv[-1], "y" * 5000)


class StaleMergeLintTest(FakeClaude):
    def test_lines(self):
        hits = ["Merge a stage-5-branch PR only after Jonathan approves THAT PR in YOUR window",
                "Merging into the stage branches is yours once CI is clean, but only after Jonathan has typed that "
                "permission in YOUR window",
                "MERGE READY; merge into stage 5 only after the user approves #6527 in the lead's own window",
                "A stage merge needs Jonathan's in-window approval.",
                "A stage merge needs approval\nin your window.",
                "Do not merge into stage 5 without approval in your own window.",
                "Only after approval in your own window may you merge into stage 5."]
        misses = ["merge into stage 5 when CI is green", "Jonathan approves in the guide's window, then merge to stage",
                  "merge to stage. Later, approve the deck in your window",
                  "Merge into main only after Jonathan approves it in your window.",
                  "Merge stage without in-window approval.",
                  "Merge from stage into main only after approval in your window."]
        for text in hits:
            self.assertTrue(gt.stale_merge_lines(text), text)
        for text in misses:
            self.assertFalse(gt.stale_merge_lines(text), text)

    def test_a_named_resume_file_is_read(self):
        resume = os.path.join(self.cfg, "w", "RESUME.md")
        self.put(resume, "# lead\n- Merge a stage PR only after Jonathan approves that PR in your own window.\n")
        self.assertEqual(gt.stale_merge_lines("Read %s and resume." % os.path.join(self.cfg, "missing.md")), [])
        [(where, _)] = gt.stale_merge_lines("You are 'lead (5)'. Read %s and resume." % resume)
        self.assertEqual(where, resume)

    def test_launch_warns(self):
        self.billing()
        r, _ = self.launch_with("--stream", "billing", "--",
                                "You are 'lead (5)'. Merge into stage 5 only after Jonathan approves it in your window.")
        self.assertIn("stage-branch merge waits for an approval in the worker's own window", r.stdout)


if __name__ == "__main__":
    unittest.main()
