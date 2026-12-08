#!/usr/bin/env python3
"""CI helper for the jethro suite (Python 3.9+, no dependencies).

  ci.py changed BASE            JSON list of plugins whose folder changed since BASE (all when BASE is empty)
  ci.py test PLUGIN             run one plugin's checks with this interpreter
  ci.py version-check BASE      fail when a changed plugin's plugin.json version was not bumped
  ci.py release-check TAG       TAG is <plugin>--v<version>; check it against plugin.json and the script
  ci.py notes TAG               print that version's CHANGELOG section
  ci.py validate [PATH]         claude plugin validate --strict on PATH (every plugin when empty), the bin/ warning allowed
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Per-plugin checks, carried over from each plugin's old test.yml.
PLUGINS = {
    "session-titles": {
        "unittest": ["-X", "dev", "-W", "error::ResourceWarning"],
        "pyflakes": ["scripts", "tests"],
        "sh": ["install.sh", "bin/session-titles"],
        "json": ["hooks/hooks.json", "examples/settings-snippet.json"],
        "version": "scripts/session_titles.py",
    },
    "session-sweep": {
        "unittest": [],
        "pyflakes": ["skills", "scripts", "tests"],
        "sh": ["install.sh"],
        "json": [],
        "version": "skills/close-stale-sessions/scripts/session_sweep.py",
    },
    "session-guide": {
        "unittest": [],
        "pyflakes": ["skills", "scripts", "tests"],
        "sh": ["install.sh"],
        "json": ["hooks/hooks.json", "examples/settings-snippet.json"],
        "version": "skills/session-guide/scripts/peek.py",
        "install_roundtrip": "skills/session-guide/SKILL.md",
    },
    "machine-guard": {
        "unittest": ["-X", "dev", "-W", "error::ResourceWarning"],
        "pyflakes": ["scripts", "tests"],
        "sh": ["bin/guard"],
        "json": ["hooks/hooks.json"],
        "version": "scripts/machine_guard.py",
    },
    "artifact-explorer": {
        "unittest": [],
        "pyflakes": ["scripts", "tests"],
        "sh": ["bin/ae"],
        "json": ["hooks/hooks.json", "monitors/monitors.json"],
        "version": "scripts/ae.py",
    },
    "fancy-questions": {
        "node": True,  # node --test instead of unittest and pyflakes
        "sh": ["bin/qw"],
        "json": [],
        "version_cmd": ["sh", "bin/qw", "--version"],
    },
}
BUNDLE = "jethro"  # plugin.json only; no checks beyond the version bump
# `claude plugin validate` warns that claude.ai refuses a plugin with files in bin/. Four plugins here are terminal tools
# on purpose and run their bin/ script from hooks, monitors and users' permission rules (README, Install), so that one
# warning is expected; every other warning and error still fails under --strict.
BIN_WARNING = "claude.ai refuses a plugin with files in its bin/ folder"


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT)] + list(args), check=True, capture_output=True, text=True).stdout


def all_plugins():
    return sorted(p.name for p in (ROOT / "plugins").iterdir() if (p / ".claude-plugin/plugin.json").is_file())


def changed(base):
    if not base or set(base) == {"0"}:
        return all_plugins()
    names = set()
    for line in git("diff", "--name-only", base, "HEAD").splitlines():
        parts = line.split("/")
        if len(parts) > 2 and parts[0] == "plugins":
            names.add(parts[1])
    return sorted(n for n in names if (ROOT / "plugins" / n / ".claude-plugin/plugin.json").is_file())


def version_at(rev, name):
    try:
        return json.loads(git("show", "%s:plugins/%s/.claude-plugin/plugin.json" % (rev, name)))["version"]
    except subprocess.CalledProcessError:
        return None


def run(cmd, cwd, env=None):
    print("+ " + " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=str(cwd), check=True, env=env)


def test(name):
    if name == BUNDLE:
        return
    cfg, d = PLUGINS[name], ROOT / "plugins" / name
    py = sys.executable
    if cfg.get("node"):
        run(["node", "--test"], d)
        run(cfg["version_cmd"], d)
    else:
        run([py] + cfg["unittest"] + ["-m", "unittest", "discover", "-s", "tests", "-v"], d)
        if (d / "scripts/demo.py").is_file():
            run([py, "scripts/demo.py"], d)
        run(["uvx", "pyflakes"] + cfg["pyflakes"], d)
    for s in cfg["sh"]:
        run(["sh", "-n", s], d)
    for j in [".claude-plugin/plugin.json"] + cfg["json"]:
        json.loads((d / j).read_text())
    for skill in sorted((d / "skills").glob("*/SKILL.md")):
        head = skill.read_text().split("\n")
        assert head[0] == "---", skill
        front = head[1:head.index("---", 1)]
        assert "name: " + skill.parent.name in front, skill
        assert any(l.startswith("description: ") for l in front), skill
    if cfg.get("install_roundtrip"):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, CLAUDE_CONFIG_DIR=tmp)
            run(["sh", "install.sh"], d, env)
            assert (Path(tmp) / cfg["install_roundtrip"]).is_file()
            run(["sh", "install.sh", "--uninstall"], d, env)
            assert not (Path(tmp) / Path(cfg["install_roundtrip"]).parent).exists()


def version_check(base):
    bad = []
    for name in changed(base):
        old, new = version_at(base, name), version_at("HEAD", name)
        print("%s: %s -> %s" % (name, old, new))
        if old is not None and old == new:
            bad.append(name)
    if bad:
        sys.exit("bump the version in plugins/<name>/.claude-plugin/plugin.json for: " + ", ".join(bad))


def split_tag(tag):
    m = re.fullmatch(r"(.+)--v(\d+\.\d+\.\d+)", tag)
    if not m:
        sys.exit("tag must look like <plugin>--v<version>: " + tag)
    return m.group(1), m.group(2)


def release_check(tag):
    name, version = split_tag(tag)
    d = ROOT / "plugins" / name
    plugin = json.loads((d / ".claude-plugin/plugin.json").read_text())["version"]
    cfg = PLUGINS.get(name, {})
    cmd = cfg.get("version_cmd") or ([sys.executable, cfg["version"], "--version"] if cfg.get("version") else None)
    found = subprocess.run(cmd, cwd=str(d), check=True,
                           capture_output=True, text=True).stdout.split()[-1] if cmd else plugin
    print("tag=%s plugin=%s script=%s" % (version, plugin, found))
    if not version == plugin == found:
        sys.exit("tag, plugin.json and script versions differ")


def notes(tag):
    name, version = split_tag(tag)
    out, on = [], False
    for line in (ROOT / "plugins" / name / "CHANGELOG.md").read_text().splitlines():
        if line.startswith("## ["):
            on = line.startswith("## [%s]" % version)
            continue
        if on:
            out.append(line)
    text = "\n".join(out).strip()
    if not text:
        sys.exit("no CHANGELOG section for " + version)
    print(text)


def issues(report):
    """(kind, path, message) for every error and warning anywhere in a `claude plugin validate --json` report."""
    found = []
    if isinstance(report, dict):
        for key, value in report.items():
            if key in ("errors", "warnings") and isinstance(value, list):
                found += [(key, i.get("path"), i.get("message", "")) for i in value if isinstance(i, dict)]
            else:
                found += issues(value)
    elif isinstance(report, list):
        for value in report:
            found += issues(value)
    return found


def validate_one(path):
    """None when `path` passes --strict but for the bin/ warning, else why it fails."""
    subprocess.run(["claude", "plugin", "validate", path], check=False)  # the readable report, for the log
    out = subprocess.run(["claude", "plugin", "validate", path, "--strict", "--json"], capture_output=True, text=True)
    if out.returncode == 0:
        return None
    try:
        found = issues(json.loads(out.stdout))
    except ValueError:
        return "no JSON report: " + (out.stderr or out.stdout).strip()[:500]
    left = [i for i in found if not (i[0] == "warnings" and i[1] == "bin" and BIN_WARNING in i[2])]
    if left:
        return "; ".join("%s %s: %s" % i for i in left)
    return None if found else "failed with no error or warning listed"


def validate(path):
    # every folder, not all_plugins(): a folder whose plugin.json is missing must fail here, not be skipped
    paths = [path] if path else sorted("plugins/" + d.name for d in (ROOT / "plugins").iterdir() if d.is_dir())
    bad = [(p, why) for p, why in ((p, validate_one(p)) for p in paths) if why]
    for p, why in bad:
        print("FAIL %s: %s" % (p, why))
    if bad:
        sys.exit("validate failed for: " + ", ".join(p for p, _ in bad))


if __name__ == "__main__":
    cmd, arg = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "")
    if cmd == "changed":
        print(json.dumps(changed(arg)))
    elif cmd == "test":
        test(arg)
    elif cmd == "version-check":
        version_check(arg)
    elif cmd == "release-check":
        release_check(arg)
    elif cmd == "notes":
        notes(arg)
    elif cmd == "validate":
        validate(arg)
    else:
        sys.exit(__doc__)
