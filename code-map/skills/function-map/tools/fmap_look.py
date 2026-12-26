"""Look at a built function map the way a reader does, in a real browser.

usage: python fmap_look.py <page.html> --out <folder> [--pick N] [--seed S] [--browser <path>]

1. Every drawing of every run is laid out in the browser and measured: an arrow that runs through a block, an arrow
   end that does not touch a block, a label that lies on a block, covers a part of an arrow or stands far from its own,
   two arrows that cross without a bridge or lie on one line are faults. Then every block and every arrow of each drawing is chosen in turn, as a reader would: the chosen
   one must be marked as no other is, what leads to it and from it must come forward, the rest must step back, and an
   arrow's panel must open on the value that travelled. (The page does all this itself when opened with ?fmapcheck.)
   It also says how large the text of each kind of drawing comes out in a laptop's window (1440 by 900).
2. Pictures for a reader: the page as it opens, each run's top drawing, the same with one block chosen, and the panel of N blocks or
   arrows picked at random from every drawing (seeded, so a second look picks the same ones). A panel is taken whole,
   one screenful per picture (panel-NN-part1.png, part2, ...), at a size that needs no shrinking to be read; a value
   longer than most of a screen stays in its box, as on the page, with a note saying how many lines the picture leaves
   out. `look.json` in the folder lists each picture with the link that opens the same view.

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
        dom = run(browser, profile, ["--virtual-time-budget=60000", "--window-size=1440,900", "--dump-dom", url + "?fmapcheck"]).stdout
        m = re.search(r'<pre id="fmapcheck"[^>]*>(.*?)</pre>', dom, re.S)
        if not m:
            print("layout: the page did not report its own check (an older viewer, or the browser stopped early)")
            faults += 1
        else:
            rows = json.loads(m.group(1).replace("&quot;", '"').replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&"))
            lay = [r for r in rows if "states" not in r]
            chosen = [r for r in rows if "states" in r]
            bad = [r for r in lay if any(r.get(k) for k in ("through", "loose", "labels", "unbridged", "overlaps", "hidden", "far"))]
            print(f"layout: {len(lay)} drawings measured, {sum(r.get('crossings', 0) for r in lay)} crossings of two arrows; {len(bad)} with faults")
            for r in bad:
                print(f"  {r['at']}: " + "; ".join(r.get("which") or [f"{r['through']} arrows through a block, {r['loose']} loose ends, {r['labels']} labels on a block"]))
            worse = [r for r in chosen if r["states"]]
            if not chosen:
                print("choosing: the page did not check itself with blocks and arrows chosen (an older viewer)")
                faults += 1
            else:
                print(f"choosing: {sum(r['chosen'] for r in chosen)} blocks and arrows chosen in turn in {len(chosen)} drawings; {len(worse)} with faults")
            for r in worse:
                print(f"  {r['at']}: " + "; ".join(r["which"][:6]) + (f"; and {len(r['which']) - 6} more" if len(r["which"]) > 6 else ""))
            faults += len(bad) + len(worse)
            size = {}
            for r in lay:
                if r.get("px"):
                    size.setdefault(r["at"].split(" moment")[0].split("/", 1)[1], []).append(r["px"])
            small = sorted((min(v), k) for k, v in size.items())
            if small:
                print("text: block titles come out at " + ", ".join(f"{px:g} px in {k!r}" for px, k in small[:6]) + (f", larger in {len(small) - 6} more" if len(small) > 6 else "")
                      + " (the page's other text is 14); below about 10 a reader has to zoom: fewer words in blocks, fewer columns, or steps folded into a block with a drawing inside")
            (out / "layout.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
        # ---- 2. pictures for a reader
        shots = [{"file": "opening.png", "shows": "the page as it opens: is it plain what the page is about, what this run did and what each run came to?", "link": ""}]
        run(browser, profile, ["--virtual-time-budget=8000", "--window-size=1440,900", f"--screenshot={out / 'opening.png'}", url])
        for s in D["scenarios"]:
            root = next((w["root"] for w in D.get("ways", []) if w["id"] == s.get("way")), D["root"])
            name = f"drawing-{s['id']}.png"
            run(browser, profile, ["--virtual-time-budget=8000", "--window-size=1680,960", f"--screenshot={out / name}", f"{url}#{s['id']}|{root}||1"])
            shots.append({"file": name, "shows": f"the top drawing of the run {s['label']!r}", "link": f"#{s['id']}|{root}||1"})
            pl, frames = D["pipelines"][root], D["scenes"][s["id"]][root]["frames"]
            mi = max(range(len(frames)), key=lambda i: sum(1 for b in frames[i]["blocks"].values() if b.get("state") == "on"))
            busy = max((b for b in pl["blocks"] if frames[mi]["blocks"].get(b, {}).get("state") == "on"),
                       key=lambda b: sum(1 for w in pl["wires"] if b in (w["from"], w["to"])), default=None)
            if busy:
                name, link = f"chosen-{s['id']}.png", f"#{s['id']}|{root}|{busy}|{mi + 1}|closed"
                run(browser, profile, ["--virtual-time-budget=8000", "--window-size=1680,960", f"--screenshot={out / name}", url + link])
                shots.append({"file": name, "shows": f"the same drawing with the block {pl['blocks'][busy]['title']!r} chosen: is it plain which block is chosen, what leads to it and what it leads to?", "link": link})
        items = []
        for s in D["scenarios"]:
            for pid, scene in D["scenes"][s["id"]].items():
                pl = D["pipelines"][pid]
                for mi in range(len(scene["frames"])):
                    items += [(s, pid, mi, bid, "block", b["title"]) for bid, b in pl["blocks"].items() if not b.get("stub")]
                    items += [(s, pid, mi, w["id"], "arrow", w["label"]) for w in pl["wires"]]
        rnd = random.Random(seed)
        def at_work(it):
            s, pid, mi, iid, kind, _ = it
            fr = D["scenes"][s["id"]][pid]["frames"][mi]
            return (fr["blocks" if kind == "block" else "wires"].get(iid) or {}).get("state") not in (None, "off")
        # most panels where the block or arrow is at work at that step; one in five where it is idle, since a reader
        # meets those too
        busy, idle = [it for it in items if at_work(it)], [it for it in items if not at_work(it)]
        n_idle = min(len(idle), max(1, pick // 5)) if idle else 0
        chosen = rnd.sample(busy, min(pick - n_idle, len(busy))) + rnd.sample(idle, min(n_idle, len(idle)))
        for n, (s, pid, mi, iid, kind, title) in enumerate(chosen, 1):
            # a panel is taken whole, one screenful at a time, at a size a reader (or a model) can read without shrinking
            link, seen = f"#{s['id']}|{pid}|{iid}|{mi + 1}|wide", set()
            # the page says how many screenfuls the panel takes; the last one ends at the panel's end
            dom = run(browser, profile, ["--virtual-time-budget=8000", "--window-size=1500,1100", "--dump-dom", f"{url}?whole{link}"]).stdout
            m = re.search(r'data-parts="(\d+)"', dom or "")
            for part in range(min(30, int(m.group(1))) if m else 30):
                name = f"panel-{n:02d}-part{part + 1}.png"
                run(browser, profile, ["--virtual-time-budget=8000", "--window-size=1500,1100", f"--screenshot={out / name}", f"{url}?whole&part={part}{link}"])
                got = (out / name).read_bytes() if (out / name).exists() else b""
                if not got or got in seen:
                    (out / name).unlink(missing_ok=True)
                    break
                seen.add(got)
                shots.append({"file": name, "shows": f"the {kind} {title!r} in the drawing {D['pipelines'][pid]['title']!r}, run {s['label']!r}"
                                                     + (f", the panel scrolled: part {part + 1}" if part else ""), "link": link})
        (out / "look.json").write_text(json.dumps({"page": page.name, "pictures": shots}, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"pictures: {len(shots)} in {out} (listed in look.json)")
    finally:
        shutil.rmtree(profile, ignore_errors=True)
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
