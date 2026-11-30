#!/usr/bin/env python3
"""machine-guard: keep heavy Bash commands from running a machine out of memory.

  guard hook                          PreToolUse(Bash) hook: reads the event on stdin
  guard run [--est MB] [--shape S] [--fg] -- CMD...
                                      wait until CMD fits the memory budget, run it, measure its peak
  guard health [--json]               free memory, swap, heavy jobs running, queue length
  guard learned [--json]              the shapes this machine has learned
  guard forget SHAPE                  drop one learned shape
  guard classify CMD [--ask] [--json] the shape and decision for CMD (no model call unless --ask)
  guard --version

Standard library only, Python 3.9+, macOS and Linux. State lives in <config>/machine-guard/ (<config> is
$CLAUDE_CONFIG_DIR or ~/.claude; MACHINE_GUARD_HOME overrides the whole folder): config.json (tunables), learned.json (shape -> estimate), queue/ and running/.
"""
import json
import os
import re
import sys

__version__ = "0.1.0"
ENV_PREFIX = "MACHINE_GUARD"

DEFAULTS = {
    "enabled": True,
    "mode": "rewrite",          # rewrite: wrap heavy commands in `guard run`; block: deny them while busy
    "min_free_pct": 30,         # a heavy job starts only if free memory stays at or above this after its estimate
    "red_free_pct": 15,         # below this the machine is red (read by session-guide too)
    "max_swap_pct": 90,         # no heavy start while swap is above this
    "heavy_mb": 1024,           # a shape whose estimate reaches this is heavy
    "poll_s": 5,                # queue poll interval
    "model": "haiku",           # model for classifying a new shape
    "model_timeout_s": 20,
    "reask_fallback_h": 24,     # ask the model again this long after it failed
    "measure_light": True,      # wrap a light guess once, so its real peak gets measured
    "fg_wait_s": 90,            # a foreground `guard run --fg` waits this long in the queue, then exits 75
    "alone_wait_s": 600,        # a job over the budget starts after waiting this long alone on a healthy machine
}

PLAIN_WORDS = frozenset("""
git ls cat grep egrep fgrep rg sed awk gh jq yq echo printf find fd head tail wc sort uniq cut tr tee less more
which type command whereis file stat du df ps top kill pkill pgrep lsof date sleep true false test cd pushd popd
export unset source alias pwd mkdir rmdir rm cp mv ln touch chmod chown tar zip unzip gzip gunzip curl wget ssh scp
rsync open pbcopy pbpaste osascript defaults launchctl brew pip pip3 uv uvx claude guard rtk diff patch xargs env
set read history man basename dirname realpath readlink mktemp shasum md5 base64 tput clear whoami hostname uname
sw_vers sysctl vm_stat memory_pressure security say codex orch
""".split())
# Wrappers stripped before looking at the real program; the value is how many option arguments they take.
WRAPPERS = {"rtk": 0, "time": 0, "nice": 0, "nohup": 0, "command": 0, "exec": 0, "caffeinate": 0, "env": 0,
            "timeout": 1, "gtimeout": 1, "stdbuf": 0, "xvfb-run": 0}
RUN_WRAPPERS = {"uv": "run", "poetry": "run", "pipenv": "run", "pdm": "run", "hatch": "run", "rye": "run"}
JS_PMS = frozenset(["npm", "pnpm", "yarn", "bun"])
TEST_TOOLS = frozenset(["pytest", "py.test", "tox", "nox", "jest", "vitest", "mocha", "playwright", "cypress",
                        "tsc", "webpack", "vite", "next", "nuxt", "ng", "turbo", "nx", "behave", "rspec", "rake",
                        "bundle", "rails", "phpunit", "dotnet", "swift", "xcodebuild", "bazel", "cmake", "ninja",
                        "meson", "ctest", "gradle", "gradlew", "mvn", "mvnw", "sbt", "lein", "mix", "elixir",
                        "ruby", "perl", "php", "Rscript", "julia", "deno", "ts-node", "tsx"])
DOCKER_PLAIN = frozenset(["ps", "images", "logs", "inspect", "version", "info", "stop", "rm", "rmi", "kill", "pull",
                          "push", "tag", "login", "logout", "network", "volume", "context", "top", "port", "down",
                          "restart", "start", "events", "config", "ls", "cp", "stats", "system", "image"])
CARGO_RUN = frozenset(["test", "build", "run", "bench", "check", "clippy", "doc", "nextest"])
GO_RUN = frozenset(["test", "build", "run", "vet", "generate", "install"])
CONTAINER_CLIENTS = ("docker", "podman")
HEAVY_WORDS = re.compile(r"gates|regression|record|e2e|benchmark|bench|load[-_]?test|soak|price_eval|eval", re.I)
PARALLEL = re.compile(r"^(-n|-j|-p|--numprocesses|--jobs|--workers|--maxWorkers|--max-workers|--parallel|"
                      r"--concurrency)(?:=(\S+)|(\d+%?|auto|logical)?)$")
CONTROL = frozenset(["if", "then", "else", "elif", "do", "while", "until", "!", "{", "("])
NOT_COMMANDS = frozenset(["for", "case", "select", "function"])


# ---------------------------------------------------------------- paths and config

def home_dir():
    if os.environ.get(ENV_PREFIX + "_HOME"):
        return os.environ[ENV_PREFIX + "_HOME"]
    base = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    return os.path.join(base, "machine-guard")


def path(*parts):
    return os.path.join(home_dir(), *parts)


def load_json(p, default):
    try:
        with open(p) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(p, data):
    """Atomic write: a temp file in the same folder, then rename."""
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = "%s.%d.tmp" % (p, os.getpid())
    with open(tmp, "w") as f:
        json.dump(data, f, indent=1, sort_keys=True)
    os.replace(tmp, p)


def config():
    cfg = dict(DEFAULTS)
    user = load_json(path("config.json"), {})
    if isinstance(user, dict):
        cfg.update(user)
    return cfg


class Lock:
    """An exclusive fcntl lock on a file in the state folder."""

    def __init__(self, name):
        self.name = name
        self.f = None

    def __enter__(self):
        import fcntl
        os.makedirs(home_dir(), exist_ok=True)
        self.f = open(path(self.name), "a")
        fcntl.flock(self.f, fcntl.LOCK_EX)
        return self

    def __exit__(self, *exc):
        import fcntl
        fcntl.flock(self.f, fcntl.LOCK_UN)
        self.f.close()


# ---------------------------------------------------------------- memory and processes
# Shared reference copy (session-sweep and session-guide carry the same functions); keep names and behaviour.

def read_ps():
    """{pid: dict(pid, ppid, rss_mb, age_s, command)} for every process, from one `ps` call (about 10-20 ms)."""
    import subprocess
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
    import subprocess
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


def pid_alive(pid):
    try:
        os.kill(int(pid), 0)
    except (OSError, ValueError, TypeError):
        return False
    return True


# ---------------------------------------------------------------- command shapes

def strip_heredocs(command):
    """Drop here-document bodies, so the lines of an inline script are not read as commands."""
    out, ends = [], []
    for line in command.split("\n"):
        if ends:
            if line.strip() == ends[0]:
                ends.pop(0)
            continue
        out.append(line)
        ends = re.findall(r"<<-?\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?", line.replace("<<<", "   "))
    return "\n".join(out)


def split_ops(command):
    """[(segment, op)] split on && || ; | & and newlines outside quotes; op is the separator run after the segment
    ('' for the last). Subshell parentheses and braces are dropped."""
    command = strip_heredocs(command)
    segs, cur, quote, i = [], [], None, 0
    while i < len(command):
        c = command[i]
        if quote:
            cur.append(c)
            if c == "\\" and quote == '"' and i + 1 < len(command):
                cur.append(command[i + 1])
                i += 1
            elif c == quote:
                quote = None
        elif c == "\\" and i + 1 < len(command):
            cur.append(c + command[i + 1])
            i += 1
        elif c in "'\"":
            quote = c
            cur.append(c)
        elif c == "&" and ((i and command[i - 1] in "<>") or command[i + 1:i + 2] == ">"):
            cur.append(c)  # a redirection (2>&1, &>file), not a separator
        elif c in ";|&\n":
            if "".join(cur).strip():
                segs.append(["".join(cur).strip(), ""])
                cur = []
            if segs:
                segs[-1][1] += c
        elif c in "(){}":
            cur.append(" ")
        else:
            cur.append(c)
        i += 1
    if "".join(cur).strip():
        segs.append(["".join(cur).strip(), ""])
    return [(t, op) for t, op in segs]


def split_segments(command):
    """The segments of split_ops, without their separators."""
    return [t for t, _ in split_ops(command)]


def words(segment):
    import shlex
    try:
        return shlex.split(segment, comments=True)
    except ValueError:
        return segment.split()


def strip_control(argv):
    """Drop leading shell control words (if, then, do, while, !, {, (...) so the command after them shows."""
    i = 0
    while i < len(argv) and argv[i] in CONTROL:
        i += 1
    return argv[i:]


def is_plain_word(segment):
    """True when the segment's program is a known plain one, judged by a whitespace split (no shlex import)."""
    argv = strip_wrappers(strip_control(segment.split()))
    return bool(argv) and (os.path.basename(argv[0]) in PLAIN_WORDS or argv[0] in NOT_COMMANDS)


def strip_wrappers(argv):
    """Drop leading VAR=value assignments and wrappers (rtk, timeout N, nice -n N, env, uv run ...)."""
    i = 0
    while i < len(argv):
        w = argv[i]
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", w):
            i += 1
            continue
        base = os.path.basename(w)
        if base in WRAPPERS:
            i += 1
            while i < len(argv) and argv[i].startswith("-"):
                opt = argv[i]
                i += 1
                if base in ("nice", "timeout", "gtimeout") and opt in ("-n", "-s", "-k", "--signal", "--kill-after"):
                    i += 1
            if base == "env":
                while i < len(argv) and "=" in argv[i] and not argv[i].startswith("-"):
                    i += 1
            i += WRAPPERS[base]
            continue
        if base in RUN_WRAPPERS and i + 1 < len(argv) and argv[i + 1] == RUN_WRAPPERS[base]:
            i += 2
            while i < len(argv) and argv[i].startswith("-"):
                i += 2 if argv[i] in ("--with", "--python", "-p", "--directory", "--project", "--group") else 1
            continue
        break
    return argv[i:]


def parallel_flags(args):
    """Flags that change how much memory a run takes (-n 4, -j8, --workers=2), normalized; `--` does not stop it."""
    out, i = [], 0
    while i < len(args):
        m = PARALLEL.match(args[i])
        if m:
            flag, eq, attached = m.groups()
            val = eq or attached
            if not val and i + 1 < len(args) and re.match(r"^(\d+%?|auto|logical)$", args[i + 1]):
                val = args[i + 1]
                i += 1
            if val:
                out.append("%s %s" % (flag, val))
            elif flag in ("-j", "--jobs"):
                out.append(flag)  # make -j with no value: as many jobs as it likes (pytest -p is a plugin flag)
        i += 1
    return out


def positional(args):
    return [a for a in args if not a.startswith("-")]


def python_shape(prog, args):
    i = 0
    while i < len(args):
        a = args[i]
        if a == "-m" and i + 1 < len(args):
            mod, rest = args[i + 1], args[i + 2:]
            if mod in ("pytest", "py.test"):
                return " ".join(["python -m pytest"] + parallel_flags(rest))
            if mod in ("pip", "venv", "json.tool", "http.server", "pyflakes", "py_compile", "site", "this"):
                return None
            return " ".join(["python -m " + mod] + parallel_flags(rest))
        if a.startswith("-m") and len(a) > 2:
            return python_shape(prog, ["-m", a[2:]] + args[i + 1:])
        if a == "-c":
            return "python -c"
        if a == "-":
            return "python -"
        if a in ("-W", "-X"):
            i += 2
            continue
        if a.startswith("-"):
            i += 1
            continue
        if os.path.basename(a) == "manage.py":
            return manage_shape(args[i + 1:])
        return " ".join(["python " + a] + parallel_flags(args[i + 1:]))
    return None


def manage_shape(args):
    sub = positional(args)
    return " ".join(["manage.py " + sub[0] if sub else "manage.py"] + parallel_flags(args))


def js_shape(prog, args):
    """npm/pnpm/yarn/bun: the subcommand (or script) plus every parallelism flag, also those after `--`."""
    pos = positional(args)
    if not pos:
        return prog + " install" if prog != "bun" else None
    if pos[0] in ("run", "run-script", "exec", "x", "dlx") and len(pos) > 1:
        base = "%s %s %s" % (prog, pos[0], pos[1])
    elif pos[0] in ("view", "info", "ls", "list", "outdated", "whoami", "config", "help", "version", "why",
                    "audit", "login", "logout", "publish", "pack", "link", "unlink", "cache", "bin", "root"):
        return None
    else:
        base = "%s %s" % (prog, pos[0])
    return " ".join([base] + parallel_flags(args))


def segment_shape(argv):
    """The normalized shape of one simple command, or None when it is plain (never classified)."""
    argv = strip_wrappers(strip_control(argv))
    if not argv or argv[0] in NOT_COMMANDS:
        return None
    first, args = argv[0], argv[1:]
    prog = os.path.basename(first)
    if re.match(r"^python(\d+(\.\d+)?)?$", prog) or prog in ("pypy", "pypy3"):
        return python_shape(prog, args)
    if prog in ("bash", "sh", "zsh", "dash"):
        if "-c" in args:
            idx = args.index("-c")
            if idx + 1 < len(args):
                inner = command_shape(args[idx + 1])[0]
                return inner[0] if inner else None
            return None
        scripts = positional(args)
        if not scripts:
            return None
        return " ".join([scripts[0]] + parallel_flags(args[args.index(scripts[0]) + 1:]))
    if prog in PLAIN_WORDS:
        return None
    if prog == "manage.py":
        return manage_shape(args)
    if prog in ("pytest", "py.test"):
        return " ".join(["pytest"] + parallel_flags(args))
    if prog in JS_PMS:
        return js_shape(prog, args)
    if prog in ("npx", "bunx", "pnpx"):
        pos = positional(args)
        return " ".join(["%s %s" % (prog, pos[0])] + parallel_flags(args)) if pos else None
    if prog == "node":
        if "-e" in args or "--eval" in args:
            return "node -e"
        pos = positional(args)
        return " ".join(["node " + pos[0]] + parallel_flags(args)) if pos else None
    if prog in ("make", "gmake"):
        targets = [a for a in positional(args) if "=" not in a]
        return " ".join([prog] + targets[:3] + parallel_flags(args))
    if prog in ("docker", "podman", "docker-compose"):
        pos = positional(args)
        if prog == "docker-compose":
            pos = ["compose"] + pos
        if not pos:
            return None
        if pos[0] == "compose":
            sub = pos[1] if len(pos) > 1 else ""
            return "%s compose %s" % ("docker" if prog == "docker-compose" else prog, sub) if sub in (
                "up", "run", "build", "exec", "create") else None
        if pos[0] in DOCKER_PLAIN:
            return None
        return "%s %s" % (prog, pos[0])
    if prog == "cargo":
        pos = positional(args)
        return " ".join(["cargo", pos[0]] + parallel_flags(args)) if pos and pos[0] in CARGO_RUN else None
    if prog == "go":
        pos = positional(args)
        return " ".join(["go", pos[0]] + parallel_flags(args)) if pos and pos[0] in GO_RUN else None
    if prog == "java":
        if "-jar" in args:
            idx = args.index("-jar")
            return "java -jar " + os.path.basename(args[idx + 1]) if idx + 1 < len(args) else None
        pos = positional(args)
        return "java " + pos[0] if pos else None
    if prog in TEST_TOOLS:
        pos = positional(args)
        return " ".join([prog] + pos[:1] + parallel_flags(args))
    if first.endswith((".sh", ".py", ".bash", ".zsh")) or first.startswith(("./", "../")) or (
            "/" in first and not first.startswith("/usr/bin") and not first.startswith("/bin")):
        return " ".join([first] + parallel_flags(args))
    return None


def seg_shape(segment):
    """The shape of one segment. shlex is imported only for a segment with quotes or backslashes."""
    if is_plain_word(segment):
        return None
    if re.search(r"['\"\\]", segment):
        return segment_shape(words(segment))
    return segment_shape(re.sub(r"(^|\s)#.*", "", segment).split())  # a word starting with # starts a comment


def command_steps(command):
    """(groups, parts). groups is [[shape, ...], ...]: the runner shapes that run at the same time, one list per
    step. Segments joined by | run together; pipelines joined by &&, ||, ; or a newline run in turn. A list sent to
    the background with a single & keeps running, so its shapes join every later step (and a last step of their
    own when the command ends with it). Repeats are kept: `a | a` is two runs. parts is one text per pipeline that
    has a runner ("a | b", "c &" when backgrounded), for the compound shape key."""
    groups, parts, bg, lst, pipe, pending = [], [], [], [], [], False
    for seg, op in split_ops(command):
        s = seg_shape(seg)
        if s:
            pipe.append(s)
        o = op.replace("\n", "") or ("" if not op else ";")
        if o in ("|", "|&"):
            continue
        if o == "&":
            bg.extend(lst + pipe)
            if pipe:
                parts.append(" | ".join(pipe) + " &")
            elif lst:
                parts[-1] += " &"  # the list's last pipeline is plain: the mark goes on its last runner
            lst, pipe, pending = [], [], bool(bg)
            continue
        if pipe:
            groups.append(bg + pipe)
            parts.append(" | ".join(pipe))
            pending = False
        lst = lst + pipe if o in ("&&", "||") else []
        pipe = []
    if pending:
        groups.append(list(bg))
    return groups, parts


def command_groups(command):
    """The groups of command_steps: the runner shapes that run at the same time, one list per step."""
    return command_steps(command)[0]


def command_key(command):
    """The learned-list key for a whole command: its one runner shape, or for more than one runner run the
    compound "a | b ; c &" (steps joined by " ; "), so a compound's peak is not recorded on one of its shapes."""
    groups, parts = command_steps(command)
    runs = sum(len(p.split(" | ")) for p in parts)
    if runs > 1:
        return " ; ".join(parts)
    return groups[0][0] if groups else None


def command_shape(command):
    """(shapes, plain): every distinct runner shape, in order. plain is True when there is none."""
    shapes = []
    for group in command_groups(command):
        shapes.extend(s for s in group if s not in shapes)
    return shapes, not shapes


# ---------------------------------------------------------------- learned shapes and the model

def learned():
    data = load_json(path("learned.json"), {})
    return data if isinstance(data, dict) else {}


def update_learned(shape, **fields):
    with Lock("learned.lock"):
        data = learned()
        entry = data.get(shape, {})
        entry.update(fields)
        data[shape] = entry
        write_json(path("learned.json"), data)
    return entry


def fallback_guess(shape):
    """(heavy, est_mb) when the model can't be asked."""
    m = re.search(r"(?:-n|--numprocesses) (\d+|auto|logical)", shape)
    if re.search(r"\bpytest\b", shape) and m:
        n = int(m.group(1)) if m.group(1).isdigit() else (os.cpu_count() or 4)
        return n * 700 >= 1024, n * 700
    if re.match(r"^(docker|podman) compose (up|run|build)", shape) or HEAVY_WORDS.search(shape):
        return True, 2048
    return False, 300


MODEL_PROMPT = """You estimate the peak memory of a shell command on a developer machine with %d GB of RAM.
Command shape: %s
Full command: %s
Count the whole process tree (workers, browsers, containers it starts). Reply with JSON only, no prose:
{"heavy": true or false, "gb": <peak resident GB as a number>}"""


def ask_model(shape, command, cfg, total_mb):
    """(heavy, est_mb) from a small model through `claude -p`, or None on any failure."""
    import subprocess
    exe = os.environ.get(ENV_PREFIX + "_CLAUDE") or "claude"
    prompt = MODEL_PROMPT % (round((total_mb or 16384) / 1024.0), shape, command[:300])
    args = [exe, "-p", "--model", str(cfg["model"]), "--tools", "", "--strict-mcp-config", "--no-session-persistence",
            "--disable-slash-commands", "--max-budget-usd", "0.05", "--output-format", "json", "--setting-sources", ""]
    env = dict(os.environ, MACHINE_GUARD_CHILD="1")
    try:
        r = subprocess.run(args, input=prompt, capture_output=True, text=True, timeout=float(cfg["model_timeout_s"]),
                           cwd=os.path.expanduser("~"), env=env)
        text = r.stdout
        try:
            text = json.loads(text).get("result", text)
        except (ValueError, AttributeError):
            pass
        m = re.search(r"\{[^{}]*\}", str(text))
        reply = json.loads(m.group(0)) if m else None
        est_gb = float(reply["gb"])
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError):
        return None
    est_mb = max(1, int(est_gb * 1024))
    return est_mb >= int(cfg["heavy_mb"]), est_mb  # the number wins over the model's own heavy flag


def estimate(shape, command, cfg, total_mb=None, ask=True):
    """The learned entry for a shape, asking the model once (and again after a fallback goes stale)."""
    import time
    entry = learned().get(shape)
    stale = entry and entry.get("source") == "fallback" and time.time() - entry.get("at", 0) > \
        3600 * float(cfg["reask_fallback_h"])
    if entry and not stale:
        return entry
    if not ask:
        heavy, est = fallback_guess(shape)
        return dict(heavy=heavy, est_mb=est, source="fallback", peaks=[], at=time.time())
    got = ask_model(shape, command, cfg, total_mb)
    source = "model" if got else "fallback"
    heavy, est = got or fallback_guess(shape)
    return update_learned(shape, heavy=heavy, est_mb=est, source=source, peaks=[], at=time.time())


def record_peak(shape, peak_mb, cfg, est_mb=0):
    """Record a measured peak. est_mb is the estimate the run was admitted with: the floor for a container shape."""
    import time
    with Lock("learned.lock"):
        data = learned()
        entry = data.get(shape, {})
        peaks = (entry.get("peaks") or [])[-4:] + [round(peak_mb)]
        est = max(peaks)
        if any(p.split()[:1] and p.split()[0] in CONTAINER_CLIENTS for p in re.split(r" [;|] ", shape)):
            # the client's tree is not the container's memory
            est = max(est, int(entry.get("est_mb") or 0), int(est_mb or 0))
        entry.update(peaks=peaks, est_mb=est, heavy=est >= int(cfg["heavy_mb"]), source="measured", at=time.time())
        data[shape] = entry
        write_json(path("learned.json"), data)
    return entry


# ---------------------------------------------------------------- budget, queue and registry

def running_jobs(procs=None):
    """Live entries of running/: dict(pid, child, shape, est_mb, started, cmd, rss_mb). Dead ones are removed."""
    d = path("running")
    out = []
    try:
        names = sorted(os.listdir(d))
    except OSError:
        return out
    for name in names:
        p = os.path.join(d, name)
        job = load_json(p, None)
        if not isinstance(job, dict) or not pid_alive(job.get("pid")):
            try:
                os.remove(p)
            except OSError:
                pass
            continue
        if procs is not None:
            job["rss_mb"] = tree_mb(procs, job["pid"])  # the guard process and its whole child tree
        out.append(job)
    return out


def queued(drop_dead=True):
    d = path("queue")
    out = []
    try:
        names = sorted(n for n in os.listdir(d) if n.endswith(".json"))
    except OSError:
        return out
    for name in names:
        p = os.path.join(d, name)
        t = load_json(p, None)
        if not isinstance(t, dict) or not pid_alive(t.get("pid")):
            if drop_dead:
                try:
                    os.remove(p)
                except OSError:
                    pass
            continue
        t["ticket"] = name[:-5]
        out.append(t)
    return out


def heavy_jobs(jobs, cfg):
    return [j for j in jobs if j.get("est_mb", 0) >= int(cfg["heavy_mb"])]


def healthy(mem, cfg):
    """True when free memory is at or above min_free_pct and swap below max_swap_pct right now (unreadable: True)."""
    free, swap = mem.get("free_pct"), mem.get("swap_pct")
    return (free is None or free >= float(cfg["min_free_pct"])) and (
        swap is None or swap < float(cfg["max_swap_pct"]))


def fits(est_mb, cfg, mem=None, jobs=None):
    """(ok, why). It fits when free memory stays >= min_free_pct after its estimate plus what running heavy jobs
    have not taken yet, and swap is below max_swap_pct. A job bigger than the budget does not fit; admit() starts
    it after alone_wait_s with nothing heavy running on a healthy machine. Unreadable memory is ok; with the total
    unreadable only the free percentage itself is checked."""
    mem = memory_state() if mem is None else mem
    jobs = running_jobs(read_ps()) if jobs is None else jobs
    heavy = heavy_jobs(jobs, cfg)
    free, swap, total = mem.get("free_pct"), mem.get("swap_pct"), mem.get("total_mb")
    if free is None:
        return True, "memory unreadable"
    if swap is not None and swap >= float(cfg["max_swap_pct"]):
        return False, "swap %.0f%% >= %s%%" % (swap, cfg["max_swap_pct"])
    if not total:
        if heavy or free >= float(cfg["min_free_pct"]):
            return True, "total memory unreadable, free %.0f%%" % free
        return False, "free %.0f%% < %s%%" % (free, cfg["min_free_pct"])
    reserve = sum(max(0.0, j.get("est_mb", 0) - j.get("rss_mb", 0)) for j in heavy)
    after = free - 100.0 * (est_mb + reserve) / total
    if after < float(cfg["min_free_pct"]):
        return False, "free %.0f%% would drop to %.0f%% (< %s%%)" % (free, after, cfg["min_free_pct"])
    return True, "free %.0f%% -> %.0f%%" % (free, after)


def describe_job(job):
    import time
    since = time.strftime("%H:%M", time.localtime(job.get("started", time.time())))
    return "%s pid %s since %s" % (job.get("shape") or job.get("cmd", "?")[:60], job.get("pid"), since)


def busy_line(est_mb, mem, jobs, why):
    head = describe_job(jobs[0]) if jobs else "the queue"
    free = mem.get("free_pct")
    return "machine-guard: queued behind %s (est %s, free %s; %s)" % (
        head, gb(est_mb), "%.0f%%" % free if free is not None else "?", why)


# ---------------------------------------------------------------- hook

def decide(command, cfg, ask=True):
    """dict(shapes, shape, key, est_mb, heavy, wrap, source) for a command. shape is the costliest runner segment;
    key is what `guard run --shape` records the peak on (command_key). est_mb adds up segments that run at the same
    time (a pipe, a single &) and takes the max over steps that run in turn, unless the key itself was measured."""
    groups = command_groups(command)
    shapes, _ = command_shape(command)
    if not shapes:
        return dict(shapes=[], shape=None, key=None, est_mb=0, heavy=False, wrap=False, source=None)
    key = command_key(command)
    known = learned()
    measured = known.get(key) if key not in shapes and (known.get(key) or {}).get("source") == "measured" else None
    if measured:
        est_mb = int(measured.get("est_mb", 0))
        heavy = est_mb >= int(cfg["heavy_mb"])
        return dict(shapes=shapes, shape=max(shapes, key=lambda s: (known.get(s) or {}).get("est_mb", 0)), key=key,
                    est_mb=est_mb, heavy=heavy, wrap=heavy, source="measured")
    total = None
    if ask and any(s not in known for s in shapes):
        total = memory_state().get("total_mb")
    entries = {s: estimate(s, command, cfg, total, ask=ask) for s in shapes}
    shape = max(shapes, key=lambda s: entries[s].get("est_mb", 0))  # the first of equals
    entry = entries[shape] if key == shape else (known.get(key) or {})
    est_mb = int(max(sum(entries[s].get("est_mb", 0) for s in g) for g in groups))
    heavy = est_mb >= int(cfg["heavy_mb"]) or any(e.get("heavy") for e in entries.values())
    wrap = heavy or (bool(cfg.get("measure_light")) and entry.get("source") != "measured")
    return dict(shapes=shapes, shape=shape, key=key, est_mb=est_mb, heavy=heavy, wrap=wrap,
                source=entries[shape].get("source"))


def guard_exe():
    """`guard` when the plugin's bin/ is on PATH, else the shim's full path."""
    import shutil
    if shutil.which("guard"):
        return "guard"
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin", "guard")


LEADING_CD = re.compile(r"""\A(\s*(?:cd\s+(?:"[^"]*"|'[^']*'|[^\s;&|<>()`\\"']+)\s*&&\s*)+)(\S.*)\Z""", re.S)


def wrapped(command, est_mb, shape, fg=False, wait=None):
    """The `guard run` command line. Leading `cd DIR &&` segments stay outside, so the cwd change survives."""
    import shlex
    head = ""
    m = LEADING_CD.match(command)
    # With `;`, `||`, a single `&` or a newline after it, the shell groups `cd DIR && a` apart from what follows,
    # so the command is wrapped whole (a redirection such as 2>&1 is not a separator).
    if m and not re.search(r";|\n|\|\||(?<![&<>])&(?![&>])", m.group(2)):
        head, command = m.group(1), m.group(2)
    opts = (" --fg" if fg else "") + (" --wait %d" % wait if wait is not None else "")
    return "%s%s run --est %d --shape %s%s -- %s" % (head, shlex.quote(guard_exe()), est_mb, shlex.quote(shape),
                                                     opts, shlex.quote(command))


def hook(stdin=None, stdout=None):
    stdin, stdout = stdin or sys.stdin, stdout or sys.stdout
    if os.environ.get("MACHINE_GUARD_CHILD") == "1":
        return 0
    try:
        event = json.load(stdin)
    except ValueError:
        return 0
    if event.get("tool_name") != "Bash":
        return 0
    tool_input = event.get("tool_input") or {}
    command = tool_input.get("command") or ""
    if not command.strip() or re.match(r"^\s*(\S*/)?guard\s+run\b", command):
        return 0
    if command_shape(command)[1]:  # plain: the fast path
        return 0
    cfg = config()
    if not cfg.get("enabled", True):
        return 0
    d = decide(command, cfg)
    if not d["wrap"]:
        return 0
    out = {}
    if d["heavy"]:
        mem = memory_state()
        jobs = running_jobs(read_ps())
        ok, why = fits(d["est_mb"], cfg, mem, jobs)
        waiting = queued()
        if ok and waiting:
            ok, why = False, "%d waiting ahead" % len(waiting)
        if not ok:
            line = busy_line(d["est_mb"], mem, jobs, why)
            if cfg.get("mode") == "block":
                head = describe_job(jobs[0]) if jobs else "the queue"
                reason = "busy: %s; run `guard run -- <cmd>` in the background (%s)" % (head, why)
                json.dump({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                  "permissionDecisionReason": reason}}, stdout)
                return 0
            out["systemMessage"] = line + "; moved to the background"
            tool_input = dict(tool_input, run_in_background=True)
    if cfg.get("mode") == "block":
        return 0  # block mode never rewrites: it only denies while busy
    fg = not tool_input.get("run_in_background")  # a foreground run may not wait forever: see admit()
    wait = None
    if fg:  # leave the Bash tool 30 s of its own timeout (ms, default 2 min) for the run's start
        try:
            timeout_s = float(tool_input.get("timeout") or 120000) / 1000.0
        except (TypeError, ValueError):
            timeout_s = 120.0
        wait = int(min(float(cfg["fg_wait_s"]), max(0.0, timeout_s - 30)))
    updated = dict(tool_input, command=wrapped(command, d["est_mb"], d["key"], fg, wait))
    out["hookSpecificOutput"] = {"hookEventName": "PreToolUse", "updatedInput": updated}
    json.dump(out, stdout)
    return 0


# ---------------------------------------------------------------- guard run

def admit(est_mb, shape, cfg, say, fg=False, wait=None):
    """Wait in the FIFO queue until this job is at the head and fits. Light jobs never wait. A head job that does
    not fit starts anyway once it has waited alone_wait_s with nothing heavy running on a healthy machine, so a job
    bigger than the budget never waits forever. Returns (True, '') once admitted, or (False, <job it waited
    behind>) when a foreground run (fg) has waited `wait` seconds (fg_wait_s when None)."""
    import time
    if est_mb < int(cfg["heavy_mb"]):
        return True, ""
    wait = float(cfg["fg_wait_s"]) if wait is None else float(wait)
    ticket = "%020d-%d" % (time.time_ns(), os.getpid())
    tpath = path("queue", ticket + ".json")
    start = time.time()
    with Lock("queue.lock"):
        write_json(tpath, dict(pid=os.getpid(), shape=shape, est_mb=est_mb, at=start))
    told, alone_since = False, None
    try:
        while True:
            with Lock("queue.lock"):
                q = queued()
                head = q and q[0]["ticket"] == ticket
                if head:
                    mem, jobs = memory_state(), running_jobs(read_ps())
                    ok, why = fits(est_mb, cfg, mem, jobs)
                    if ok or heavy_jobs(jobs, cfg) or not healthy(mem, cfg):
                        alone_since = None
                    else:
                        alone_since = alone_since or time.time()
                        if time.time() - alone_since >= float(cfg["alone_wait_s"]):
                            ok, why = True, "alone on a healthy machine for %g s; %s" % (
                                float(cfg["alone_wait_s"]), why)
                    if ok:
                        write_json(path("running", "%d.json" % os.getpid()), dict(
                            pid=os.getpid(), child=None, shape=shape, est_mb=est_mb, started=time.time(), cmd=""))
                        if told:
                            say("machine-guard: starting %s (%s)" % (shape, why))
                        return True, ""
                else:
                    ahead = [t["ticket"] for t in q].index(ticket) if ticket in [t["ticket"] for t in q] else len(q)
                    mem, jobs, why = memory_state(), running_jobs(), "%d ahead in the queue" % ahead
            if not told:
                say(busy_line(est_mb, mem, jobs, why))
                told = True
            left = wait - (time.time() - start)
            if fg and left <= 0:
                return False, describe_job(jobs[0]) if jobs else "the queue"
            time.sleep(min(float(cfg["poll_s"]), left) if fg else float(cfg["poll_s"]))
    finally:
        try:
            os.remove(tpath)
        except OSError:
            pass


def run(argv, say=None):
    """guard run [--est MB] [--shape S] [--fg [--wait S]] -- CMD...: returns the child's exit code (75: --fg gave
    up queueing after --wait seconds, fg_wait_s by default)."""
    import signal
    import subprocess
    import threading
    import time
    say = say or (lambda line: print(line, file=sys.stderr, flush=True))
    est, shape, fg, wait = None, None, False, None
    if "--" in argv:
        opts, cmd = argv[:argv.index("--")], argv[argv.index("--") + 1:]
    else:
        opts, cmd = [], argv
    i = 0
    while i < len(opts):
        if opts[i] == "--est" and i + 1 < len(opts):
            est = int(float(opts[i + 1]))
            i += 2
        elif opts[i] == "--shape" and i + 1 < len(opts):
            shape = opts[i + 1]
            i += 2
        elif opts[i] == "--fg":
            fg = True
            i += 1
        elif opts[i] == "--wait" and i + 1 < len(opts):
            try:
                wait = max(0.0, float(opts[i + 1]))
            except ValueError:
                say("guard run: --wait takes seconds, not %s" % opts[i + 1])
                return 2
            i += 2
        else:
            say("guard run: unknown option %s" % opts[i])
            return 2
    if not cmd:
        say("usage: guard run [--est MB] [--shape S] [--fg [--wait S]] -- CMD...")
        return 2
    text = cmd[0] if len(cmd) == 1 else " ".join(cmd)
    cfg = config()
    wait = float(cfg["fg_wait_s"]) if wait is None else wait
    if shape is None:
        shape = command_key(text) or (os.path.basename(cmd[0].split()[0]) if cmd[0].split() else "?")
    if est is None:
        est = int(decide(text, cfg, ask=False)["est_mb"])  # no runner in it (`guard run -- true`): 0, light
    admitted, behind = admit(est, shape, cfg, say, fg, wait)
    if not admitted:
        say("machine-guard: still queued after %g s behind %s; rerun this command with run_in_background: true" % (
            wait, behind))
        return 75
    reg = path("running", "%d.json" % os.getpid())
    shell = os.environ.get("SHELL") or "/bin/sh"
    if not os.path.basename(shell) in ("bash", "zsh", "sh", "dash", "ksh"):
        shell = "/bin/sh"
    args = [shell, "-c", cmd[0]] if len(cmd) == 1 else cmd
    try:
        child = subprocess.Popen(args)  # same process group: it ends with the session
    except OSError as e:
        say("guard run: %s" % e)
        try:
            os.remove(reg)
        except OSError:
            pass
        return 127
    write_json(reg, dict(pid=os.getpid(), child=child.pid, shape=shape, est_mb=est, started=time.time(),
                         cmd=text[:200]))

    def forward(sig, _frame):
        try:
            child.send_signal(sig)
        except OSError:
            pass
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, forward)
    peak = [0.0]
    done = threading.Event()

    def sample():
        while not done.is_set():
            procs = read_ps()
            peak[0] = max(peak[0], tree_mb(procs, child.pid))
            done.wait(1.0)
    t = threading.Thread(target=sample, daemon=True)
    t.start()
    while True:
        try:
            code = child.wait()
            break
        except InterruptedError:
            continue
    done.set()
    t.join(5)
    try:
        import resource
        rss = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        peak[0] = max(peak[0], rss / 1048576.0 if sys.platform == "darwin" else rss / 1024.0)
    except (ImportError, OSError):
        pass
    try:
        os.remove(reg)
    except OSError:
        pass
    if peak[0] > 0:
        record_peak(shape, peak[0], cfg, est)
        say("machine-guard: peak %s (was est %s)" % (gb(peak[0]), gb(est)))
    return code if code >= 0 else 128 - code


# ---------------------------------------------------------------- reports

def health(as_json=False):
    import time
    cfg = config()
    mem = memory_state()
    jobs = running_jobs(read_ps())
    q = queued()
    lv = level(mem, cfg["min_free_pct"], cfg["red_free_pct"], cfg["max_swap_pct"])
    data = dict(level=lv, memory=mem, running=jobs, queue=q)
    if as_json:
        print(json.dumps(data, indent=1, sort_keys=True))
        return 0
    free, swap = mem.get("free_pct"), mem.get("swap_pct")
    print("%s · free %s · swap %s · heavy jobs %d · queue %d" % (
        lv, "%.0f%%" % free if free is not None else "?", "%.0f%%" % swap if swap is not None else "?",
        len(jobs), len(q)))
    for j in jobs:
        print("  running %s, %s now, est %s, %dm" % (describe_job(j), gb(j.get("rss_mb", 0)), gb(j.get("est_mb", 0)),
                                                    (time.time() - j.get("started", time.time())) / 60))
    for t in q:
        print("  waiting %s pid %s, est %s" % (t.get("shape"), t.get("pid"), gb(t.get("est_mb", 0))))
    return 0


def show_learned(as_json=False):
    data = learned()
    if as_json:
        print(json.dumps(data, indent=1, sort_keys=True))
        return 0
    for shape in sorted(data):
        e = data[shape]
        print("%-6s %8s  %-8s %s" % ("heavy" if e.get("heavy") else "light", gb(e.get("est_mb", 0)),
                                     e.get("source", "?"), shape))
    if not data:
        print("nothing learned yet")
    return 0


def forget(shape):
    with Lock("learned.lock"):
        data = learned()
        if shape not in data:
            print("not learned: %s" % shape)
            return 1
        del data[shape]
        write_json(path("learned.json"), data)
    print("forgot: %s" % shape)
    return 0


def classify(argv):
    ask = "--ask" in argv
    as_json = "--json" in argv
    rest = [a for a in argv if a not in ("--ask", "--json")]
    if not rest:
        print("usage: guard classify CMD [--ask] [--json]", file=sys.stderr)
        return 2
    d = decide(" ".join(rest), config(), ask=ask)
    if as_json:
        print(json.dumps(d, sort_keys=True))
    elif not d["shapes"]:
        print("plain: no runner, the hook does nothing")
    else:
        print("%s %s (%s, %s)%s" % ("heavy" if d["heavy"] else "light", d["shape"], gb(d["est_mb"]), d["source"],
                                    ", wrapped in guard run" if d["wrap"] else ""))
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    cmd, rest = (argv[0], argv[1:]) if argv else ("", [])
    if cmd in ("--version", "version"):
        print("machine-guard " + __version__)
        return 0
    if cmd == "hook":
        return hook()
    if cmd == "run":
        return run(rest)
    if cmd == "health":
        return health("--json" in rest)
    if cmd == "learned":
        return show_learned("--json" in rest)
    if cmd == "forget" and rest:
        return forget(" ".join(rest))
    if cmd == "classify":
        return classify(rest)
    print(__doc__.strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
