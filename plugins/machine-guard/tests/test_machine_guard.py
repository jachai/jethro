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
            "MACHINE_GUARD_MEMINFO", "MACHINE_GUARD_CHILD", "FAKE_COUNT", "FAKE_REPLY"]


class Base(unittest.TestCase):
    def setUp(self):
        self.saved = {k: os.environ.get(k) for k in ENV_KEYS}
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
        for k in ("MACHINE_GUARD_CHILD", "MACHINE_GUARD_MEMINFO", "FAKE_REPLY"):
            os.environ.pop(k, None)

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
        ("docker compose up -d web", "docker compose up"),
        ("FOO=1 timeout 60 node server.js", "node server.js"),
        ("go test ./... -p 4", "go test -p 4"),
        ("cargo test --release", "cargo test"),
        ("python3 - <<'EOF'\nimport os\nfoo/bar.py\nEOF", "python -"),
        ("python3 scripts/price_eval.py --all", "python scripts/price_eval.py"),
    ]

    def test_table(self):
        for command, shape in self.TABLE:
            shapes, plain = mg.command_shape(command)
            self.assertEqual(shapes[0] if shapes else None, shape, command)
            self.assertEqual(plain, shape is None, command)

    def test_redirection_is_not_a_separator(self):
        self.assertEqual(mg.split_segments("pytest 2>&1 | tail"), ["pytest 2>&1", "tail"])


class Hook(Base):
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
        self.assertRegex(updated["command"], r"guard'? run --est 2560 --shape 'pytest -n 4' -- 'pytest -n 4 tests'$")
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
        self.assertTrue(out["hookSpecificOutput"]["updatedInput"]["run_in_background"])
        self.assertIn("queued behind pytest -n 8 pid %d" % os.getpid(), out["systemMessage"])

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

    def test_nothing_heavy_running_always_fits(self):
        self.assertTrue(mg.fits(99999, mg.config(), dict(self.MEM, swap_pct=99), [])[0])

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


class Run(Base):
    def guard(self, *args, **kw):
        return subprocess.Popen([sys.executable, SCRIPT, "run"] + list(args), stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, **kw)

    def test_runs_measures_and_keeps_the_exit_code(self):
        mg.update_learned("python -c", heavy=True, est_mb=9000, source="model", peaks=[], at=time.time())
        p = self.guard("--est", "9000", "--shape", "python -c", "--",
                       "%s -c 'import sys; x = bytearray(30 * 1024 * 1024); sys.exit(3)'" % sys.executable)
        _, err = p.communicate(timeout=60)
        p.stdout.close()
        p.stderr.close()
        self.assertEqual(p.returncode, 3, err)
        self.assertIn("machine-guard: peak", err)
        entry = mg.learned()["python -c"]
        self.assertEqual(entry["source"], "measured")
        self.assertGreater(entry["est_mb"], 20)
        self.assertLess(entry["est_mb"], 9000)
        self.assertFalse(entry["heavy"])
        self.assertEqual(mg.running_jobs(), [])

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
