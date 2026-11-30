"""Tests for machine_guard.py. Every test uses its own config dir, a fake `claude`, and stubbed memory and ps, so
nothing reads the real machine's state or calls a real model."""
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.path.dirname(HERE), "scripts", "machine_guard.py")
sys.path.insert(0, os.path.dirname(SCRIPT))
import machine_guard as mg  # noqa: E402

FAKE_CLAUDE = """#!%s
import os, sys
sys.stdin.read()
with open(os.environ["FAKE_COUNT"], "a") as f:
    f.write("x")
reply = os.environ.get("FAKE_REPLY", '{"heavy": true, "gb": 2.5}')
if reply == "fail":
    sys.exit(1)
import json
print(json.dumps({"type": "result", "result": reply}))
""" % sys.executable

ENV_KEYS = ["CLAUDE_CONFIG_DIR", "MACHINE_GUARD_CLAUDE", "MACHINE_GUARD_MEMORY", "MACHINE_GUARD_PS_FILE",
            "MACHINE_GUARD_MEMINFO", "MACHINE_GUARD_CHILD", "MACHINE_GUARD_HOME", "FAKE_COUNT", "FAKE_REPLY"]


class Base(unittest.TestCase):
    def setUp(self):
        keys = ENV_KEYS + [k for k in os.environ if k.startswith("MACHINE_GUARD") and k not in ENV_KEYS]
        self.saved = {k: os.environ.get(k) for k in keys}
        for k in keys:
            if k.startswith("MACHINE_GUARD"):
                os.environ.pop(k, None)  # nothing from the real environment (MACHINE_GUARD_HOME...) reaches a test
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        fake = os.path.join(self.dir, "claude")
        with open(fake, "w") as f:
            f.write(FAKE_CLAUDE)
        os.chmod(fake, 0o755)
        ps = os.path.join(self.dir, "ps.txt")
        open(ps, "w").close()
        self.count = os.path.join(self.dir, "count")
        os.environ.update(CLAUDE_CONFIG_DIR=os.path.join(self.dir, "cfg"), MACHINE_GUARD_CLAUDE=fake,
                          MACHINE_GUARD_PS_FILE=ps, FAKE_COUNT=self.count,
                          MACHINE_GUARD_MEMORY=json.dumps(dict(free_pct=60, swap_pct=10, total_mb=18432)))
        os.environ.pop("FAKE_REPLY", None)

    def tearDown(self):
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def calls(self):
        try:
            with open(self.count) as f:
                return len(f.read())
        except OSError:
            return 0

    def config(self, **kw):
        os.makedirs(mg.home_dir(), exist_ok=True)
        with open(mg.path("config.json"), "w") as f:
            json.dump(kw, f)

    def hook(self, command, **tool_input):
        event = dict(tool_name="Bash", tool_input=dict(tool_input, command=command))
        out = io.StringIO()
        mg.hook(io.StringIO(json.dumps(event)), out)
        return json.loads(out.getvalue()) if out.getvalue() else None

    def register_running(self, est_mb, shape="pytest -n 8"):
        mg.write_json(mg.path("running", "%d.json" % os.getpid()),
                      dict(pid=os.getpid(), child=None, shape=shape, est_mb=est_mb, started=time.time(), cmd=shape))


class Shapes(Base):
    TABLE = [
        ("git status", None),
        ("ls -la | grep x; echo hi", None),
        ("python3 --version", None),
        ("docker ps", None),
        ("claude -p hi", None),
        ("pytest -n 4 tests/ 2>&1 | tail -5", "pytest -n 4"),
        ("cd x && rtk pytest -q tests/test_a.py", "pytest"),
        ("uv run --with x pytest -n auto", "pytest -n auto"),
        ("python3.11 -m pytest -x -n=2", "python -m pytest -n 2"),
        ("venv/bin/python manage.py test app.tests --keepdb", "manage.py test"),
        ("./scripts/gates.sh --fast", "./scripts/gates.sh"),
        ("bash -c 'make -j8 build'", "make build -j 8"),
        ("npm run build -- --prod", "npm run build"),
        ("npm test", "npm test"),
        ("npm test -- --workers=16", "npm test --workers 16"),
        ("if true; then pytest -n 8; fi", "pytest -n 8"),
        ("for x in a b; do pytest -n 8; done", "pytest -n 8"),
        ("while true; do make -j4; done", "make -j 4"),
        ("{ pytest; }", "pytest"),
        ("( pytest -n 2 )", "pytest -n 2"),
        ("time pytest -n 8", "pytest -n 8"),
        ("! pytest", "pytest"),
        ("for x in pytest make; do echo $x; done", None),
        ("npx jest --maxWorkers=4", "npx jest --maxWorkers 4"),
        ("python3 manage.py test --parallel 4", "manage.py test --parallel 4"),
        ("docker compose up -d web", "docker compose up"),
        ("FOO=1 timeout 60 node server.js", "node server.js"),
        ("go test ./... -p 4", "go test -p 4"),
        ("cargo test --release", "cargo test"),
        ("python3 - <<'EOF'\nimport os\nfoo/bar.py\nEOF", "python -"),
        ("python3 scripts/price_eval.py --all", "python scripts/price_eval.py"),
        ("python3 train.py --workers=4 data/", "python train.py --workers 4"),
        ("python3 -m unittest -j 2", "python -m unittest -j 2"),
        ("node build.js -j 3", "node build.js -j 3"),
        ("make -j", "make -j"),
        ("make -j build", "make build -j"),
        ("pytest -p xdist", "pytest"),
        ("./train.sh -j16", "./train.sh -j 16"),
        ("bash train.sh -j 1 data", "train.sh -j 1"),
        ("bash -x train.sh", "train.sh"),
    ]

    def test_table(self):
        for command, shape in self.TABLE:
            shapes, plain = mg.command_shape(command)
            self.assertEqual(shapes[0] if shapes else None, shape, command)
            self.assertEqual(plain, shape is None, command)

    def test_js_worker_counts_change_the_shape(self):
        one = mg.command_shape("npm test -- --workers=1")[0]
        sixteen = mg.command_shape("npm test -- --workers=16")[0]
        self.assertNotEqual(one, sixteen)
        self.assertEqual(mg.command_shape("pnpm test --maxWorkers 4 -- -j2")[0], ["pnpm test --maxWorkers 4 -j 2"])
        self.assertEqual(mg.command_shape("make -j8 --jobs=2")[0], ["make -j 8 --jobs 2"])
        self.assertEqual(mg.command_shape("yarn test --concurrency=3")[0], ["yarn test --concurrency 3"])

    def test_groups_run_together_or_in_turn(self):
        self.assertEqual(mg.command_groups("pytest -n 2 | pytest -n 2"), [["pytest -n 2", "pytest -n 2"]])
        self.assertEqual(mg.command_groups("pytest -n 2 && make; ls\nmake && pytest"),
                         [["pytest -n 2"], ["make"], ["make"], ["pytest"]])
        self.assertEqual(mg.command_groups("pytest 2>&1 | tail"), [["pytest"]])
        self.assertEqual(mg.command_shape("pytest | pytest"), (["pytest"], False))

    def test_a_background_list_keeps_running_into_later_steps(self):
        self.assertEqual(mg.command_groups("pytest -n 8 &"), [["pytest -n 8"]])
        self.assertEqual(mg.command_groups("pytest & true; pytest"), [["pytest", "pytest"]])
        self.assertEqual(mg.command_groups("pytest -n 2 & make; ls\nmake && pytest"),
                         [["pytest -n 2", "make"], ["pytest -n 2", "make"], ["pytest -n 2", "pytest"]])
        self.assertEqual(mg.command_groups("pytest & make &"), [["pytest", "make"]])
        self.assertEqual(mg.command_groups("pytest && make & pytest"), [["pytest"], ["pytest", "make", "pytest"]])

    def test_compound_key(self):
        self.assertEqual(mg.command_key("cd x && pytest -n 2 2>&1 | tail"), "pytest -n 2")
        self.assertEqual(mg.command_key("pytest -n 2 | make"), "pytest -n 2 | make")
        self.assertEqual(mg.command_key("pytest -n 2 && make; ls"), "pytest -n 2 ; make")
        self.assertEqual(mg.command_key("pytest & pytest"), "pytest & ; pytest")
        self.assertEqual(mg.command_key("pytest && true & pytest"), "pytest & ; pytest")
        self.assertEqual(mg.command_key("pytest && true; pytest"), "pytest ; pytest")
        self.assertIsNone(mg.command_key("git status"))

    def test_redirection_is_not_a_separator(self):
        self.assertEqual(mg.split_segments("pytest 2>&1 | tail"), ["pytest 2>&1", "tail"])


class Hook(Base):
    def test_plain_command_does_not_import_shlex(self):
        for command in ("git status | wc", "docker ps", "docker compose logs -f web", "docker ps # list them"):
            code = ("import io, json, sys\nsys.path.insert(0, %r)\nbefore = 'shlex' in sys.modules\n"
                    "import machine_guard as mg\nev = dict(tool_name='Bash', tool_input=dict(command=%r))\n"
                    "out = io.StringIO()\nmg.hook(io.StringIO(json.dumps(ev)), out)\n"
                    "print(before, 'shlex' in sys.modules, repr(out.getvalue()))" % (os.path.dirname(SCRIPT), command))
            r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
            self.assertEqual(r.stdout.strip(), "False False ''", command + r.stderr)

    def test_plain_commands_are_silent_and_fast(self):
        start = time.time()
        for _ in range(200):
            self.assertIsNone(self.hook("git status && ls -la | grep foo"))
        self.assertLess(time.time() - start, 1.0)
        self.assertEqual(self.calls(), 0)

    def test_other_tools_and_child_env_are_silent(self):
        out = io.StringIO()
        mg.hook(io.StringIO(json.dumps(dict(tool_name="Read", tool_input={}))), out)
        self.assertEqual(out.getvalue(), "")
        os.environ["MACHINE_GUARD_CHILD"] = "1"
        self.assertIsNone(self.hook("pytest -n 4"))
        self.assertEqual(self.calls(), 0)

    def test_already_wrapped_is_silent(self):
        self.assertIsNone(self.hook("guard run --est 9 --shape x -- 'pytest -n 4'"))

    def test_heavy_shape_asks_the_model_once_and_rewrites(self):
        out = self.hook("pytest -n 4 tests", description="run tests", timeout=600000)
        self.assertEqual(self.calls(), 1)
        spec = out["hookSpecificOutput"]
        self.assertEqual(spec["hookEventName"], "PreToolUse")
        self.assertNotIn("permissionDecision", spec)
        updated = spec["updatedInput"]
        self.assertEqual(updated["description"], "run tests")
        self.assertEqual(updated["timeout"], 600000)
        self.assertNotIn("run_in_background", updated)
        self.assertRegex(updated["command"],
                         r"guard'? run --est 2560 --shape 'pytest -n 4' --fg --wait 90 -- 'pytest -n 4 tests'$")
        self.hook("pytest -n 4 other")
        self.assertEqual(self.calls(), 1)  # cached by shape
        self.assertEqual(mg.learned()["pytest -n 4"]["source"], "model")

    def test_gb_wins_over_the_heavy_flag(self):
        os.environ["FAKE_REPLY"] = '{"heavy": false, "gb": 1.5}'
        self.assertTrue(mg.decide("pytest -n 4", mg.config())["heavy"])

    def test_model_failure_falls_back(self):
        os.environ["FAKE_REPLY"] = "fail"
        d = mg.decide("pytest -n 4", mg.config())
        self.assertEqual((d["heavy"], d["est_mb"], d["source"]), (True, 2800, "fallback"))
        d = mg.decide("python3 tool.py", mg.config())
        self.assertEqual((d["heavy"], d["est_mb"]), (False, 300))

    def test_light_guess_is_wrapped_until_measured(self):
        os.environ["FAKE_REPLY"] = '{"heavy": false, "gb": 0.2}'
        self.assertIn("updatedInput", self.hook("python3 tool.py")["hookSpecificOutput"])
        mg.record_peak("python tool.py", 50, mg.config())
        self.assertIsNone(self.hook("python3 tool.py"))
        self.config(measure_light=False)
        self.assertIsNone(self.hook("python3 other.py"))

    def test_does_not_fit_goes_to_the_background(self):
        self.register_running(8000)
        out = self.hook("pytest -n 4 tests")
        updated = out["hookSpecificOutput"]["updatedInput"]
        self.assertTrue(updated["run_in_background"])
        self.assertNotIn("--fg", updated["command"])
        self.assertIn("queued behind pytest -n 8 pid %d" % os.getpid(), out["systemMessage"])

    def test_foreground_run_carries_fg_and_a_wait_inside_the_tool_timeout(self):
        def cmd(**kw):
            return self.hook("pytest -n 4 tests", **kw)["hookSpecificOutput"]["updatedInput"]["command"]
        self.assertIn(" --fg --wait 90 -- ", cmd())                # default tool timeout 120 s, minus 30
        self.assertIn(" --fg --wait 30 -- ", cmd(timeout=60000))
        self.assertIn(" --fg --wait 0 -- ", cmd(timeout=10000))
        self.assertIn(" --fg --wait 90 -- ", cmd(timeout=600000))   # fg_wait_s caps it
        self.assertNotIn("--fg", cmd(run_in_background=True))
        self.assertNotIn("--wait", cmd(run_in_background=True))

    def test_a_compound_command_is_recorded_and_judged_on_its_own_key(self):
        cfg = mg.config()
        for shape in ("pytest -n 2", "make"):
            mg.update_learned(shape, heavy=True, est_mb=1500, source="measured", peaks=[], at=time.time())
        out = self.hook("pytest -n 2 && make")["hookSpecificOutput"]["updatedInput"]["command"]
        self.assertIn("--shape 'pytest -n 2 ; make'", out)
        mg.record_peak("pytest -n 2 ; make", 400, cfg)
        d = mg.decide("pytest -n 2 && make", cfg)
        self.assertEqual((d["est_mb"], d["heavy"], d["wrap"], d["key"]), (400, False, False, "pytest -n 2 ; make"))
        self.assertEqual(mg.learned()["make"]["est_mb"], 1500)  # the members keep their own estimates

    def test_leading_cd_stays_outside_the_wrapper(self):
        cmd = self.hook("cd api && cd 'my dir' && pytest -n 4")["hookSpecificOutput"]["updatedInput"]["command"]
        self.assertRegex(cmd, r"^cd api && cd 'my dir' && \S*guard'? run --est 2560 .* -- 'pytest -n 4'$")
        cmd = self.hook("pytest -n 4 && cd api")["hookSpecificOutput"]["updatedInput"]["command"]
        self.assertRegex(cmd, r"^\S*guard'? run .* -- 'pytest -n 4 && cd api'$")
        cmd = self.hook("cd api; pytest -n 4")["hookSpecificOutput"]["updatedInput"]["command"]
        self.assertNotRegex(cmd, r"^cd api")
        for later in ("; echo ok", " || echo failed", " & make", "\necho ok"):
            cmd = self.hook("cd api && pytest -n 4" + later)["hookSpecificOutput"]["updatedInput"]["command"]
            self.assertNotRegex(cmd, r"^cd api", later)
        cmd = self.hook("cd api && pytest -n 4 2>&1 | tail")["hookSpecificOutput"]["updatedInput"]["command"]
        self.assertRegex(cmd, r"^cd api && \S*guard'? run .* -- 'pytest -n 4 2>&1 \| tail'$")

    def test_concurrent_segments_add_up(self):
        cfg = mg.config()
        for shape in ("pytest -n 2", "make"):
            mg.update_learned(shape, heavy=True, est_mb=1500, source="measured", peaks=[], at=time.time())
        self.assertEqual(mg.decide("pytest -n 2 | make", cfg)["est_mb"], 3000)
        self.assertEqual(mg.decide("pytest -n 2 & make", cfg)["est_mb"], 3000)
        self.assertEqual(mg.decide("pytest -n 2 | pytest -n 2", cfg)["est_mb"], 3000)
        d = mg.decide("pytest -n 2 && make; pytest -n 2", cfg)
        self.assertEqual((d["est_mb"], d["shape"]), (1500, "pytest -n 2"))
        self.assertEqual(mg.decide("pytest -n 2 & true; make", cfg)["est_mb"], 3000)  # still running in the back

    def test_block_mode_denies_while_busy(self):
        self.config(mode="block")
        self.assertIsNone(self.hook("pytest -n 4 tests"))  # fits: nothing heavy running
        self.register_running(8000)
        spec = self.hook("pytest -n 4 tests")["hookSpecificOutput"]
        self.assertEqual(spec["permissionDecision"], "deny")
        self.assertIn("busy: pytest -n 8 pid", spec["permissionDecisionReason"])

    def test_disabled(self):
        self.config(enabled=False)
        self.assertIsNone(self.hook("pytest -n 4"))


class Budget(Base):
    MEM = dict(free_pct=50, swap_pct=10, total_mb=10000)

    def test_the_estimate_counts_with_nothing_heavy_running(self):
        cfg = mg.config()
        self.assertTrue(mg.fits(2000, cfg, self.MEM, [])[0])        # 50 - 20 = 30
        ok, why = mg.fits(3000, cfg, self.MEM, [])                  # 50 - 30 = 20
        self.assertFalse(ok)
        self.assertIn("would drop to 20%", why)
        self.assertFalse(mg.fits(99999, cfg, self.MEM, [])[0])
        ok, why = mg.fits(10, cfg, dict(self.MEM, free_pct=20), [])
        self.assertFalse(ok)
        self.assertIn("free 20%", why)
        self.assertFalse(mg.fits(10, cfg, dict(self.MEM, swap_pct=99), [])[0])
        self.assertTrue(mg.fits(99999, cfg, dict(self.MEM, free_pct=None), [])[0])  # unreadable: ok
        self.assertTrue(mg.fits(99999, cfg, dict(self.MEM, total_mb=None), [])[0])  # free 50% itself is ok
        self.assertFalse(mg.fits(10, cfg, dict(self.MEM, total_mb=None, free_pct=20), [])[0])

    def test_sums_what_running_jobs_still_need(self):
        cfg = mg.config()
        job = dict(pid=1, est_mb=2000, rss_mb=500)
        self.assertTrue(mg.fits(400, cfg, self.MEM, [job])[0])       # 50 - (400 + 1500) / 100 = 31
        self.assertFalse(mg.fits(600, cfg, self.MEM, [job])[0])      # 50 - 21 = 29
        self.assertFalse(mg.fits(10, cfg, dict(self.MEM, swap_pct=95), [job])[0])

    def test_meminfo(self):
        p = os.path.join(self.dir, "meminfo")
        with open(p, "w") as f:
            f.write("MemTotal: 16384000 kB\nMemFree: 1000 kB\nMemAvailable: 4096000 kB\n"
                    "SwapTotal: 2048000 kB\nSwapFree: 512000 kB\n")
        os.environ.pop("MACHINE_GUARD_MEMORY")
        os.environ["MACHINE_GUARD_MEMINFO"] = p
        mem = mg.memory_state()
        self.assertAlmostEqual(mem["free_pct"], 25.0)
        self.assertAlmostEqual(mem["swap_pct"], 75.0)
        self.assertEqual(mg.level(mem), "yellow")

    def test_dead_tickets_are_dropped(self):
        mg.write_json(mg.path("queue", "00000000000000000001-999999.json"), dict(pid=999999, shape="x", est_mb=5))
        self.assertEqual(mg.queued(), [])
        self.assertEqual(os.listdir(mg.path("queue")), [])


class Peaks(Base):
    def test_tree_peak_is_the_sum_of_the_process_tree(self):
        with open(os.environ["MACHINE_GUARD_PS_FILE"], "w") as f:
            f.write("100 1 102400 05:00 pytest -n 3\n" + "".join(
                "%d 100 %d 04:59 python -c worker\n" % (pid, 204800) for pid in (101, 102, 103)) +
                "200 1 999999 05:00 unrelated\n")
        peak = mg.tree_mb(mg.read_ps(), 100)
        self.assertAlmostEqual(peak, 100 + 3 * 200)
        entry = mg.record_peak("pytest -n 3", peak, mg.config())
        self.assertEqual((entry["source"], entry["est_mb"], entry["peaks"]), ("measured", 700, [700]))

    def test_container_peak_never_lowers_the_estimate(self):
        cfg = mg.config()
        mg.update_learned("docker compose up", heavy=True, est_mb=2048, source="model", peaks=[], at=time.time())
        entry = mg.record_peak("docker compose up", 40, cfg)
        self.assertEqual((entry["est_mb"], entry["peaks"], entry["source"]), (2048, [40], "measured"))
        self.assertEqual(mg.record_peak("docker compose up", 3000, cfg)["est_mb"], 3000)
        mg.update_learned("pytest", heavy=True, est_mb=2048, source="model", peaks=[], at=time.time())
        self.assertEqual(mg.record_peak("pytest", 40, cfg)["est_mb"], 40)  # other shapes still follow the measure
        entry = mg.record_peak("docker compose up ; pytest", 100, cfg, 4000)  # a new compound: admission floor
        self.assertEqual((entry["est_mb"], entry["heavy"]), (4000, True))


class Run(Base):
    def guard(self, *args, **kw):
        return subprocess.Popen([sys.executable, SCRIPT, "run"] + list(args), stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, **kw)

    def test_runs_measures_and_keeps_the_exit_code(self):
        mg.update_learned("python -c", heavy=True, est_mb=5000, source="model", peaks=[], at=time.time())
        p = self.guard("--est", "5000", "--shape", "python -c", "--",
                       "%s -c 'import sys; x = bytearray(30 * 1024 * 1024); sys.exit(3)'" % sys.executable)
        _, err = p.communicate(timeout=60)
        p.stdout.close()
        p.stderr.close()
        self.assertEqual(p.returncode, 3, err)
        self.assertIn("machine-guard: peak", err)
        entry = mg.learned()["python -c"]
        self.assertEqual(entry["source"], "measured")
        self.assertGreater(entry["est_mb"], 20)
        self.assertLess(entry["est_mb"], 5000)
        self.assertFalse(entry["heavy"])
        self.assertEqual(mg.running_jobs(), [])

    def test_foreground_gives_up_after_fg_wait(self):
        self.config(poll_s=0.2, fg_wait_s=60)
        self.register_running(8000)
        p = self.guard("--est", "5000", "--shape", "second", "--fg", "--wait", "1", "--", "true")
        _, err = p.communicate(timeout=30)
        p.stdout.close()
        p.stderr.close()
        self.assertEqual(p.returncode, 75, err)
        self.assertIn("machine-guard: still queued after 1 s behind pytest -n 8 pid %d" % os.getpid(), err)
        self.assertIn("rerun this command with run_in_background: true", err)
        self.assertEqual(os.listdir(mg.path("queue")), [])

    def test_a_job_over_the_budget_starts_after_waiting_alone_on_a_healthy_machine(self):
        self.config(poll_s=0.2, alone_wait_s=1)
        start = time.time()
        p = self.guard("--est", "99999", "--shape", "huge", "--", "true")
        _, err = p.communicate(timeout=30)
        p.stdout.close()
        p.stderr.close()
        self.assertEqual(p.returncode, 0, err)
        self.assertGreaterEqual(time.time() - start, 1.0)
        self.assertIn("queued behind the queue", err)
        self.assertIn("starting huge (alone on a healthy machine for 1 s", err)

    def test_only_the_head_of_the_queue_starts(self):
        self.config(poll_s=0.2)
        mg.write_json(mg.path("queue", "00000000000000000001-%d.json" % os.getpid()),
                      dict(pid=os.getpid(), shape="first", est_mb=5000, at=time.time()))
        p = self.guard("--est", "5000", "--shape", "second", "--", "true")
        time.sleep(1.5)
        self.assertIsNone(p.poll())
        os.remove(mg.path("queue", "00000000000000000001-%d.json" % os.getpid()))
        _, err = p.communicate(timeout=30)
        p.stdout.close()
        p.stderr.close()
        self.assertEqual(p.returncode, 0, err)
        self.assertIn("queued behind the queue", err)
        self.assertIn("starting second", err)
        self.assertEqual(os.listdir(mg.path("queue")), [])


class Cli(Base):
    def test_version_learned_forget_classify(self):
        out = subprocess.run([sys.executable, SCRIPT, "--version"], capture_output=True, text=True).stdout
        self.assertEqual(out.strip(), "machine-guard " + mg.__version__)
        mg.update_learned("pytest", heavy=False, est_mb=300, source="model", peaks=[], at=time.time())
        self.assertEqual(mg.forget("pytest"), 0)
        self.assertEqual(mg.forget("pytest"), 1)
        d = json.loads(subprocess.run([sys.executable, SCRIPT, "classify", "pytest -n 4", "--json"],
                                      capture_output=True, text=True).stdout)
        self.assertEqual((d["shape"], d["source"]), ("pytest -n 4", "fallback"))
        self.assertEqual(self.calls(), 0)


if __name__ == "__main__":
    unittest.main()
