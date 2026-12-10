"""Look at a built function map the way a reader does, in a real browser.

usage: python fmap_look.py <page.html> --out <folder> [--pick N] [--seed S] [--browser <path>]

1. Every drawing of every run is laid out in the browser and measured: an arrow that runs through a block, an arrow
   end that does not touch a block, or a label lying on a block is a fault (the page does this itself when it is
   opened with ?fmapcheck).
2. Pictures for a reader: each run's top drawing, and the panel of N blocks or arrows picked at random from every
   drawing (seeded, so a second look picks the same ones). `look.json` in the folder lists each picture with the
   link that opens the same view.

Needs Chrome, Edge or Chromium (FMAP_BROWSER overrides). Writes only into --out and a temporary browser profile,
which it removes. Exit code 1 when the layout has faults."""
from __future__ import annotations

import json
import os
import random
import re
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True   # nothing written beside the tools, or beside a spec it imports
import tempfile
from pathlib import Path


def browser_binary() -> str | None:
    if os.environ.get("FMAP_BROWSER"):
        return os.environ["FMAP_BROWSER"]
    for name in ("google-chrome", "google-chrome-stable", "chrome", "chromium", "chromium-browser", "msedge", "microsoft-edge"):
        found = shutil.which(name)
        if found:
            return found
    candidates = []
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), os.environ.get("LOCALAPPDATA")):
        if base:
            candidates += [Path(base) / "Google/Chrome/Application/chrome.exe", Path(base) / "Microsoft/Edge/Application/msedge.exe",
                           Path(base) / "Chromium/Application/chrome.exe"]
    candidates += [Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
                   Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
                   Path("/Applications/Chromium.app/Contents/MacOS/Chromium")]
    return next((str(c) for c in candidates if c.exists()), None)


def run(browser: str, profile: str, args: list[str], timeout: int = 180) -> subprocess.CompletedProcess:
    return subprocess.run([browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                           f"--user-data-dir={profile}", *args], capture_output=True, encoding="utf-8", errors="replace",
                          timeout=timeout)


def load(page: Path) -> dict:
    m = re.search(r'<script type="application/json" id="fmap-data">(.*?)</script>', page.read_text(encoding="utf-8"), re.S)
    if not m:
        raise SystemExit(f"{page}: no function-map data in this file")
    return json.loads(m.group(1).replace("<\\/", "</"))


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help") or "--out" not in argv:
        print(__doc__)
        return 0
    page = Path(argv[0]).resolve()
    out = Path(argv[argv.index("--out") + 1]).resolve()
    pick = int(argv[argv.index("--pick") + 1]) if "--pick" in argv else 8
    seed = int(argv[argv.index("--seed") + 1]) if "--seed" in argv else 1
    browser = argv[argv.index("--browser") + 1] if "--browser" in argv else browser_binary()
    if not browser:
        raise SystemExit("no Chrome, Edge or Chromium found; set FMAP_BROWSER to one")
    out.mkdir(parents=True, exist_ok=True)
    url = page.as_uri()
    D = load(page)
    profile = tempfile.mkdtemp(prefix="fmap-look-")
    faults = 0
    try:
        # ---- 1. the layout of every drawing, measured by the page itself
        dom = run(browser, profile, ["--virtual-time-budget=60000", "--window-size=1680,960", "--dump-dom", url + "?fmapcheck"]).stdout
        m = re.search(r'<pre id="fmapcheck"[^>]*>(.*?)</pre>', dom, re.S)
        if not m:
            print("layout: the page did not report its own check (an older viewer, or the browser stopped early)")
            faults += 1
        else:
            rows = json.loads(m.group(1).replace("&quot;", '"').replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&"))
            bad = [r for r in rows if r["through"] or r["loose"] or r["labels"]]
            print(f"layout: {len(rows)} drawings measured; {len(bad)} with faults")
            for r in bad:
                print(f"  {r['at']}: " + "; ".join(r.get("which") or [f"{r['through']} arrows through a block, {r['loose']} loose ends, {r['labels']} labels on a block"]))
            faults += len(bad)
            (out / "layout.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
        # ---- 2. pictures for a reader
        shots = []
        for s in D["scenarios"]:
            root = next((w["root"] for w in D.get("ways", []) if w["id"] == s.get("way")), D["root"])
            name = f"drawing-{s['id']}.png"
            run(browser, profile, ["--virtual-time-budget=8000", "--window-size=1680,960", f"--screenshot={out / name}", f"{url}#{s['id']}|{root}||1"])
            shots.append({"file": name, "shows": f"the top drawing of the run {s['label']!r}", "link": f"#{s['id']}|{root}||1"})
        items = []
        for s in D["scenarios"]:
            for pid, scene in D["scenes"][s["id"]].items():
                pl = D["pipelines"][pid]
                for mi in range(len(scene["frames"])):
                    items += [(s, pid, mi, bid, "block", b["title"]) for bid, b in pl["blocks"].items() if not b.get("stub")]
                    items += [(s, pid, mi, w["id"], "arrow", w["label"]) for w in pl["wires"]]
        rnd = random.Random(seed)
        for n, (s, pid, mi, iid, kind, title) in enumerate(rnd.sample(items, min(pick, len(items))), 1):
            name = f"panel-{n:02d}.png"
            link = f"#{s['id']}|{pid}|{iid}|{mi + 1}|wide"
            run(browser, profile, ["--virtual-time-budget=8000", "--window-size=1280,3000", f"--screenshot={out / name}", url + link])
            shots.append({"file": name, "shows": f"the {kind} {title!r} in the drawing {D['pipelines'][pid]['title']!r}, run {s['label']!r}", "link": link})
        (out / "look.json").write_text(json.dumps({"page": str(page), "pictures": shots}, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"pictures: {len(shots)} in {out} (listed in look.json)")
    finally:
        shutil.rmtree(profile, ignore_errors=True)
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
