#!/usr/bin/env python3
"""Render the fancy-questions screenshots and GIF from the bundled morning-review example.

    python3 scripts/dev/screenshots.py [OUTDIR]     (default: docs/screenshots)

Builds skills/build/examples/morning-review (an invented bookshop; nothing is read from your machine), then opens
the page in headless Google Chrome once per state. A state is the reader's saved answers plus the screen to show,
put in the page's localStorage by a small script added before the page's own. Needs Node 20+, Google Chrome and
ffmpeg (for the GIF and the phone-width crop). Writes the stills named in STILLS and walkthrough.gif.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
EXAMPLE = os.path.join(ROOT, "skills", "build", "examples", "morning-review")
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
CHARSET = '<meta charset="utf-8">'
SLUG = json.load(open(os.path.join(EXAMPLE, "page.json")))["slug"]


def ans(qid, option, picks=(), note="", minute=0):
    """A saved answer, as the page writes it (only the fields the page reads back)."""
    return {"qid": qid, "optionId": option, "picks": list(picks), "note": note, "at": f"2026-12-08T09:{minute:02d}:00Z"}


# Answer sets, from an untouched morning to everything answered.
KEPT = {"menu-icon": ans("menu-icon", "hamburger", minute=1)}
CHANGED = {**KEPT, "typo-tolerance": ans("typo-tolerance", "two", note="Our customers misspell long author names a lot; try two and watch the empty-search count.", minute=2)}
OPEN_DONE = {**CHANGED, "free-shipping": ans("free-shipping", "before", minute=5)}
REFUND_1 = {**OPEN_DONE, "refund": ans("refund", "paid", minute=6)}
ALL = {**REFUND_1,
       "notes-contents": ans("notes-contents", "these", picks=["facets", "typos", "menu", "coupon"], minute=3),
       "refund-shipping": ans("refund-shipping", "keep-free", minute=7),
       "merge-order": ans("merge-order", "search-now", minute=8),
       "publish-notes": ans("publish-notes", "discuss", note="Marketing wants to look at the email first.", minute=9)}

# (file, screen (0 = opening, 1-8 = card, 9 = summary), answers, theme, width, height)
STILLS = [
    ("opening.png", 0, {}, "light", 900, 1200),
    ("taken.png", 1, {}, "light", 900, 1240),
    ("changed.png", 2, CHANGED, "dark", 900, 1330),
    ("waiting.png", 5, CHANGED, "dark", 900, 1300),
    ("phone-parts.png", 6, REFUND_1, "dark", 390, 2480),
    ("summary.png", 9, ALL, "light", 900, 1720),
]
# GIF frames: (screen, answers, theme, seconds); all at one size.
FRAMES = [
    (0, {}, "light", 3.0),
    (1, {}, "light", 2.6),
    (1, KEPT, "light", 1.8),
    (2, KEPT, "light", 2.2),
    (2, CHANGED, "light", 2.4),
    (3, CHANGED, "light", 2.4),
    (5, CHANGED, "dark", 2.6),
    (5, OPEN_DONE, "dark", 1.8),
    (6, REFUND_1, "dark", 2.4),
    (7, ALL, "dark", 1.8),
    (9, ALL, "light", 3.6),
]
GIF_W, GIF_H = 900, 1160


def build(tmp):
    out = os.path.join(tmp, "page.html")
    subprocess.run(["node", os.path.join(ROOT, "scripts", "qw.mjs"), "build", EXAMPLE, "--out", out], check=True,
                   stdout=subprocess.DEVNULL)
    return open(out, encoding="utf-8").read()


def variant(html, tmp, name, screen, answers, theme):
    """The built page with the state put in localStorage before the page script runs."""
    pre = ("<script>try{localStorage.clear();"
           f"localStorage.setItem({json.dumps('qw-' + SLUG + '-answers-v1')},{json.dumps(json.dumps(answers))});"
           f"localStorage.setItem({json.dumps('qw-' + SLUG + '-pos-v1')},'{screen}');"
           f"}}catch(e){{}}document.documentElement.dataset.theme={json.dumps(theme)};"
           # Final frames, not mid-animation: the page's motion check reads matchMedia (count-ups, confetti), and
           # CSS animations end at once. Unlike #reduce-motion this keeps the sound button in the top bar.
           "const mm=window.matchMedia.bind(window);window.matchMedia=q=>/reduced-motion/.test(q)?{matches:true}:mm(q);"
           "</script><style>*,*::before,*::after{animation-duration:0s!important;animation-delay:0s!important;"
           "transition-duration:0s!important;transition-delay:0s!important}</style>")
    path = os.path.join(tmp, name + ".html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(html.replace(CHARSET, CHARSET + pre, 1))
    return path


MIN_W = 500  # headless Chrome lays out at least this wide, whatever --window-size says


def shoot(page, png, w, h, scale, profile):
    """Screenshot page at w x h CSS pixels. Below MIN_W the page goes in a w-wide iframe, then the PNG is cropped."""
    if w >= MIN_W:
        return chrome(page, png, w, h, scale, profile)
    frame = page[:-5] + "-frame.html"
    with open(frame, "w", encoding="utf-8") as f:
        f.write(f'<!doctype html><meta charset="utf-8"><style>html,body{{margin:0;background:#fff}}</style>'
                f'<iframe src="{os.path.basename(page)}" style="border:0;display:block;width:{w}px;height:{h}px"></iframe>')
    wide = png[:-4] + "-wide.png"
    chrome(frame, wide, MIN_W, h, scale, profile)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wide, "-vf", f"crop={w * scale}:{h * scale}:0:0", png], check=True)
    os.remove(wide)


def chrome(page, png, w, h, scale, profile):
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                    f"--user-data-dir={profile}", f"--window-size={w},{h}", f"--force-device-scale-factor={scale}",
                    "--virtual-time-budget=6000", f"--screenshot={png}", "file://" + page],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    out = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "docs", "screenshots"))
    os.makedirs(out, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="fq-shots-")
    try:
        html = build(tmp)
        profile = os.path.join(tmp, "profile")
        for name, screen, answers, theme, w, h in STILLS:
            shoot(variant(html, tmp, name, screen, answers, theme), os.path.join(out, name), w, h, 2, profile)
            print("wrote", os.path.join(out, name))
        if not shutil.which("ffmpeg"):
            print("ffmpeg not found: skipped walkthrough.gif")
            return
        lines = []
        for i, (screen, answers, theme, secs) in enumerate(FRAMES):
            png = os.path.join(tmp, f"f{i:02d}.png")
            shoot(variant(html, tmp, f"f{i:02d}", screen, answers, theme), png, GIF_W, GIF_H, 1, profile)
            lines += [f"file '{png}'", f"duration {secs}"]
        lines.append(f"file '{png}'")  # the concat demuxer drops the last duration without a repeat
        listing = os.path.join(tmp, "frames.txt")
        open(listing, "w").write("\n".join(lines) + "\n")
        gif = os.path.join(out, "walkthrough.gif")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", listing,
                        "-vf", "scale=640:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96[p];[b][p]paletteuse=dither=bayer:bayer_scale=4",
                        "-r", "10", gif], check=True)
        print("wrote", gif)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
