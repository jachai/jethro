# guide_machine: what the machine can bear, and which closed sessions still hold it.
# Its first half is the shared reference: machine memory + process tree, standard library only, Python 3.9+, macOS and Linux.
# Each plugin carries its own copy (no plugin depends on another). Keep names and behaviour identical.
# Tests stub these through env vars so they never read the real machine:
#   <PREFIX>_PS_FILE     a file with `ps -axo pid=,ppid=,rss=,etime=,command=` output to use instead of running ps
#   <PREFIX>_MEMORY      JSON {"free_pct": 44, "swap_pct": 75, "total_mb": 18432} used instead of reading the machine
# (<PREFIX> is MACHINE_GUARD, SESSION_SWEEP or SESSION_GUIDE; here SESSION_GUIDE.)
import json
import os
import re
import subprocess
import sys
import time

ENV_PREFIX = "SESSION_GUIDE"


def read_ps():
    """{pid: dict(pid, ppid, rss_mb, age_s, command)} for every process, from one `ps` call (about 10-20 ms)."""
    fake = os.environ.get(ENV_PREFIX + "_PS_FILE")
    try:
        if fake:
            with open(fake) as f:
                text = f.read()
        else:
            text = subprocess.run(["ps", "-axo", "pid=,ppid=,rss=,etime=,command="], capture_output=True, text=True,
                                  timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    procs = {}
    for line in text.splitlines():
        parts = line.split(None, 4)
        if len(parts) < 5:
            continue
        try:
            pid, ppid, rss = int(parts[0]), int(parts[1]), int(parts[2])
        except ValueError:
            continue
        procs[pid] = dict(pid=pid, ppid=ppid, rss_mb=rss / 1024.0, age_s=etime_seconds(parts[3]), command=parts[4])
    return procs


def etime_seconds(text):
    """ps etime ([[dd-]hh:]mm:ss) in seconds; 0 when unreadable."""
    m = re.fullmatch(r"(?:(\d+)-)?(?:(\d+):)?(\d+):(\d+)", text.strip())
    if not m:
        return 0
    d, h, mi, s = (int(g or 0) for g in m.groups())
    return ((d * 24 + h) * 60 + mi) * 60 + s


def children_map(procs):
    kids = {}
    for p in procs.values():
        kids.setdefault(p["ppid"], []).append(p["pid"])
    return kids


def tree_pids(procs, root, kids=None):
    """root and every descendant pid that is in procs."""
    kids = children_map(procs) if kids is None else kids
    out, todo = [], [root]
    while todo:
        pid = todo.pop()
        if pid in procs and pid not in out:
            out.append(pid)
            todo.extend(kids.get(pid, ()))
    return out


def tree_mb(procs, root, kids=None):
    """Resident MB of a process and all its descendants."""
    return sum(procs[p]["rss_mb"] for p in tree_pids(procs, root, kids))


def is_claude(command):
    """A Claude Code process: the `claude` binary (any path) or its node entry point."""
    first = command.split()[0] if command.split() else ""
    return os.path.basename(first) == "claude" or "@anthropic-ai/claude-code" in command or \
        "/claude-code/cli" in command


def has_claude_ancestor(procs, pid):
    seen = set()
    while pid in procs and pid not in seen and pid > 1:
        seen.add(pid)
        if is_claude(procs[pid]["command"]):
            return True
        pid = procs[pid]["ppid"]
    return False


def parse_meminfo(text):
    """Linux /proc/meminfo text -> memory_state fields."""
    info = {}
    for line in text.splitlines():
        k, _, v = line.partition(":")
        try:
            info[k.strip()] = int(v.split()[0]) / 1024.0  # kB -> MB
        except (ValueError, IndexError):
            continue
    out = dict(free_pct=None, swap_pct=None, total_mb=None, swap_used_mb=None, swap_total_mb=None)
    total = info.get("MemTotal")
    if total:
        out["total_mb"] = total
        out["free_pct"] = 100.0 * info.get("MemAvailable", info.get("MemFree", 0)) / total
    st, sf = info.get("SwapTotal", 0), info.get("SwapFree", 0)
    out.update(swap_total_mb=st, swap_used_mb=st - sf, swap_pct=100.0 * (st - sf) / st if st else 0.0)
    return out


def memory_state():
    """dict(free_pct, swap_pct, total_mb, swap_used_mb, swap_total_mb); None values where unreadable.

    macOS: `memory_pressure` ("System-wide memory free percentage: 44%"), `sysctl vm.swapusage`, `sysctl hw.memsize`.
    Linux: /proc/meminfo, free = MemAvailable / MemTotal, swap = (SwapTotal - SwapFree) / SwapTotal.
    swap_pct is 0 when there is no swap. Stubs: <PREFIX>_MEMORY (JSON), <PREFIX>_MEMINFO (a meminfo file)."""
    out = dict(free_pct=None, swap_pct=None, total_mb=None, swap_used_mb=None, swap_total_mb=None)
    fake = os.environ.get(ENV_PREFIX + "_MEMORY")
    if fake:
        out.update(json.loads(fake))
        return out
    meminfo = os.environ.get(ENV_PREFIX + "_MEMINFO")
    if sys.platform == "darwin" and not meminfo:
        def run(*cmd):
            try:
                return subprocess.run(list(cmd), capture_output=True, text=True, timeout=10).stdout
            except (OSError, subprocess.SubprocessError):
                return ""
        m = re.search(r"free percentage:\s*(\d+)%", run("memory_pressure"))
        if m:
            out["free_pct"] = float(m.group(1))
        m = re.search(r"total = ([\d.]+)M\s+used = ([\d.]+)M", run("sysctl", "vm.swapusage"))
        if m:
            total, used = float(m.group(1)), float(m.group(2))
            out.update(swap_total_mb=total, swap_used_mb=used, swap_pct=100.0 * used / total if total else 0.0)
        m = re.search(r"(\d+)", run("sysctl", "-n", "hw.memsize"))
        if m:
            out["total_mb"] = int(m.group(1)) / 1048576.0
        return out
    try:
        with open(meminfo or "/proc/meminfo") as f:
            return parse_meminfo(f.read())
    except OSError:
        return out


def level(mem, warn_free=30, red_free=15, red_swap=90):
    """'green', 'yellow' (free below warn_free) or 'red' (free below red_free, or swap above red_swap)."""
    free, swap = mem.get("free_pct"), mem.get("swap_pct")
    if (free is not None and free < red_free) or (swap is not None and swap > red_swap):
        return "red"
    if free is not None and free < warn_free:
        return "yellow"
    return "green"


def gb(mb):
    return "%.1f GB" % (mb / 1024.0)


# ---- what is specific to the guide -------------------------------------------------------------------------------
WARN_FREE, RED_FREE, RED_SWAP = 30, 15, 90  # percent: warn below WARN_FREE free; red below RED_FREE free or over RED_SWAP swap
CACHE_SECONDS = 60  # the hook reads a snapshot this old (SESSION_GUIDE_MACHINE_CACHE_SECONDS) so it stays fast
RED_EVERY = 1800  # a red machine asks for a notification at most this often (seconds)
HEAVY_MB = 1024  # a process tree this big, outside every Claude session, is a heavy job
# What a runner looks like: the first word of its command, or `python -m <module>`.
RUNNER = re.compile(r"^(?:python[\d.]*|pytest|py\.test|node|npm|npx|pnpm|yarn|make|cmake|docker|podman|cargo|go|java|"
                    r"gradle|mvn|ruby|bundle|rake|uv|uvx|[\w.-]+\.sh)$")


def thresholds(config):
    """dict(warn_free, red_free, red_swap): the defaults, or machine-guard's config.json values when that file exists."""
    out = dict(warn_free=WARN_FREE, red_free=RED_FREE, red_swap=RED_SWAP)
    try:
        with open(os.path.join(config, "machine-guard", "config.json")) as f:
            given = json.load(f)
        for key, name in (("min_free_pct", "warn_free"), ("red_free_pct", "red_free"), ("max_swap_pct", "red_swap")):
            if isinstance(given.get(key), (int, float)) and not isinstance(given.get(key), bool):
                out[name] = given[key]
    except (OSError, ValueError, AttributeError):
        pass
    return out


def marker_says_closed(config, sid):
    try:
        with open(os.path.join(config, "session-guide", "guides", sid)) as f:
            return f.read().strip() in ("done", "retired")
    except OSError:
        return False


def job_says_closed(config, sid):
    try:
        with open(os.path.join(config, "jobs", sid[:8], "state.json")) as f:
            state = json.load(f)
        name = state.get("name") or ""
        return state.get("sessionId", sid) == sid and (name.startswith("\u2705") or "(retired)" in name)
    except (OSError, ValueError, AttributeError):
        return False


def held(config, live, procs=None):
    """Closed sessions that a live process still holds: [(session id, pid, tree MB)], largest first.

    `live` is {session id: pid} from <config>/sessions/*.json (live pids only). A session is closed when its guide
    marker is `done` or `retired`, or its job's name starts with a check mark or says (retired)."""
    procs = read_ps() if procs is None else procs
    kids = children_map(procs)
    found = [(sid, pid, tree_mb(procs, pid, kids)) for sid, pid in live.items()
             if marker_says_closed(config, sid) or job_says_closed(config, sid)]
    return sorted(found, key=lambda item: (-item[2], item[0]))


def mb_text(mb):
    return gb(mb) if mb >= 1024 else "%d MB" % round(mb)


def summary(items):
    """`Held: 12 closed sessions, 4.1 GB`; "" when nothing is held."""
    if not items:
        return ""
    return "Held: %d closed session%s, %s" % (len(items), "" if len(items) == 1 else "s", gb(sum(i[2] for i in items)))


def stop_line(items, limit=None):
    """`claude stop a1b2c3d4 && claude stop e5f6a7b8` for the held sessions, in the order given."""
    return " && ".join("claude stop " + i[0][:8] for i in (items if limit is None else items[:limit]))


def short_age(seconds):
    seconds = int(seconds)
    return "%dh%02dm" % (seconds // 3600, seconds % 3600 // 60) if seconds >= 3600 else "%dm" % (seconds // 60)


def alive(pid):
    try:
        os.kill(int(pid), 0)
    except PermissionError:
        return True
    except (OSError, ValueError, TypeError):
        return False
    return True


def epoch_of(value):
    """Seconds since the epoch from a number or an ISO time; None when unreadable."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    try:
        import calendar
        return float(calendar.timegm(time.strptime(str(value)[:19], "%Y-%m-%dT%H:%M:%S")))
    except (ValueError, TypeError):
        return None


def label_of(command):
    """A short name for a command line: `python -m pytest ...` is pytest, `bash run.sh` is run.sh."""
    words = command.split()
    if not words:
        return "?"
    first = os.path.basename(words[0])
    if re.match(r"python[\d.]*$", first) or first in ("uv", "uvx", "bash", "sh", "zsh", "node"):  # name the script
        if "-m" in words[1:3]:
            return words[words.index("-m") + 1] if words.index("-m") + 1 < len(words) else first
        script = next((w for w in words[1:] if not w.startswith("-")), "")
        return os.path.basename(script) or first
    return first


def is_runner(words):
    """A build or test runner, or a shell running a script (never a bare login shell, whose tree is everything)."""
    if not words:
        return False
    first = os.path.basename(words[0])
    if first in ("bash", "sh", "zsh"):
        return any(w.endswith(".sh") for w in words[1:3])
    return bool(RUNNER.match(first))


def heavy_jobs(config, procs, now=None):
    """[{pid, label, mb, age_s}] for the heavy jobs now: machine-guard's running/*.json (live pids only) when that
    folder has any, else the top 3 runner processes outside every Claude session whose tree is 1 GB or more."""
    now = time.time() if now is None else now
    files = []
    try:
        import glob
        files = sorted(glob.glob(os.path.join(config, "machine-guard", "running", "*.json")))
    except OSError:
        pass
    if files:
        kids, out = children_map(procs), []
        for path in files:
            try:
                with open(path) as f:
                    info = json.load(f)
                pid = int(info["pid"])
            except (OSError, ValueError, KeyError, TypeError):
                continue
            if not alive(pid):
                continue
            began = epoch_of(info.get("started"))
            mb = tree_mb(procs, pid, kids) if pid in procs else 0
            mb = mb or float(info.get("est_mb") or 0)
            out.append(dict(pid=pid, label=str(info.get("shape") or label_of(procs.get(pid, {}).get("command", ""))),
                            mb=mb, age_s=max(0, now - began) if began else procs.get(pid, {}).get("age_s", 0)))
        return sorted(out, key=lambda j: -j["mb"])[:3]
    kids = children_map(procs)
    big = {}
    for pid, p in procs.items():
        if not is_runner(p["command"].split()) or has_claude_ancestor(procs, pid) or pid <= 1:
            continue
        mb = tree_mb(procs, pid, kids)
        if mb >= HEAVY_MB:
            big[pid] = mb
    out = [dict(pid=pid, label=label_of(procs[pid]["command"]), mb=mb, age_s=procs[pid]["age_s"])
           for pid, mb in big.items() if procs[pid]["ppid"] not in big]  # the outermost of a nested pair only
    return sorted(out, key=lambda j: -j["mb"])[:3]


def cache_path(config):
    return os.path.join(config, "session-guide", "machine.json")


def read_cache(config):
    try:
        with open(cache_path(config)) as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write_cache(config, data):
    try:
        os.makedirs(os.path.dirname(cache_path(config)), exist_ok=True)
        with open(cache_path(config) + ".tmp", "w") as f:
            json.dump(data, f)
        os.replace(cache_path(config) + ".tmp", cache_path(config))
    except OSError:
        pass


def snapshot(config, live, fresh=False, now=None):
    """{at, held: [[sid, pid, mb]], memory, live: count, heavy: [...], red_at}. The hook takes the cached one when it
    is under CACHE_SECONDS old (SESSION_GUIDE_MACHINE_CACHE_SECONDS); the CLI commands pass fresh=True."""
    now = time.time() if now is None else now
    old = read_cache(config)
    try:
        ttl = float(os.environ.get(ENV_PREFIX + "_MACHINE_CACHE_SECONDS", CACHE_SECONDS))
    except ValueError:
        ttl = CACHE_SECONDS
    if not fresh and old.get("at") and 0 <= now - old["at"] < ttl and "memory" in old:
        return old
    procs = read_ps()
    snap = dict(at=now, held=[list(i) for i in held(config, live, procs)], memory=memory_state(), live=len(live),
                heavy=heavy_jobs(config, procs, now), red_at=old.get("red_at", 0))
    write_cache(config, snap)
    return snap


def held_of(snap):
    return [tuple(i) for i in snap.get("held", [])]


def health_line(config, snap):
    """`machine: 🟡 22% free · swap 75% · 9 live sessions · 4.1 GB held · heavy: pytest (pid 123, 2.3 GB, 14m)` when
    the machine is yellow or red, else "". Returns (line, level)."""
    mem = snap.get("memory") or {}
    lvl = level(mem, **thresholds(config))
    if lvl == "green":
        return "", lvl
    items = held_of(snap)
    parts = ["machine: %s" % ("\U0001f534" if lvl == "red" else "\U0001f7e1")]
    free, swap = mem.get("free_pct"), mem.get("swap_pct")
    bits = []
    if free is not None:
        bits.append("%d%% free" % round(free))
    if swap is not None:
        bits.append("swap %d%%" % round(swap))
    bits.append("%d live sessions" % snap.get("live", 0))
    if items:
        bits.append("%s held" % gb(sum(i[2] for i in items)))
    heavy = snap.get("heavy") or []
    if heavy:
        bits.append("heavy: " + ", ".join("%s (pid %d, %s, %s)" % (j["label"], j["pid"], gb(j["mb"]), short_age(j["age_s"]))
                                          for j in heavy))
    return parts[0] + " " + " \u00b7 ".join(bits), lvl


def health_context(config, snap, now=None):
    """The guide's health line for the hook, plus the red-machine notification order (at most every 30 minutes);
    "" when the machine is green. Stamps the cache when it asks for a notification."""
    now = time.time() if now is None else now
    line, lvl = health_line(config, snap)
    if not line:
        return ""
    if lvl == "red" and now - snap.get("red_at", 0) >= RED_EVERY:
        items = held_of(snap)
        tail = " \u2014 stop: " + stop_line(items, 5) if items else ""
        stamped = read_cache(config)
        stamped["red_at"] = now
        write_cache(config, stamped)
        line += '\nRED: send one PushNotification now: "%s%s"' % (line, tail)
    return line
