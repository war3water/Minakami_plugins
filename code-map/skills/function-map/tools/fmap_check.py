"""What a reader of a function map would have to guess: the gaps in a built page's data.

usage: python fmap_check.py <page.html> [--all] [--json]

Every gap is something the page shows without saying what it is, where it comes from or where it goes. Fill it in
the spec, or write on the page that it is not known and why; a written "not known" is an answer, a blank is a gap.
Exit code 1 while gaps remain."""
from __future__ import annotations

import json
import re
import sys

sys.dont_write_bytecode = True   # nothing written beside the tools, or beside a spec it imports
from collections import defaultdict
from pathlib import Path

ID = re.compile(r"\b([a-z])-(\d{3,})\b")
PRIVATE = re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+(?!Public\b)[^\\/\"'‹ ]+|(?<![\w.])/home/[^/\"' ]+|(?<![\w.])/Users/(?!Shared\b)[^/\"' ]+")
MASK = re.compile(r"‹[^›]+›")
# a line that cannot be named because its program is not here: the page says so, which is an answer
OUTSIDE = re.compile(r"not in (this|the) repository|outside (this|the) repository", re.I)


def load(page: Path) -> dict:
    html = page.read_text(encoding="utf-8")
    m = re.search(r'<script type="application/json" id="fmap-data">(.*?)</script>', html, re.S)
    if not m:
        raise SystemExit(f"{page}: no function-map data in this file")
    return json.loads(m.group(1).replace("<\\/", "</"))


def walk(v, key=None):
    """Every (key, leaf) of a value, and every key of every object in it."""
    if isinstance(v, dict):
        for k, x in v.items():
            yield ("key", k, x)
            yield from walk(x, k)
    elif isinstance(v, list):
        for x in v:
            yield from walk(x, key)
    else:
        yield ("leaf", key, v)


def gaps(D: dict) -> list[dict]:
    out = []
    d = D.get("dict") or {}
    fields, ids, terms, pmeans = d.get("fields", {}), d.get("ids", {}), d.get("terms", {}), d.get("params", {})
    masks = (D.get("meta") or {}).get("masks", {})
    vals = D.get("vals", {})

    def gap(kind, where, what):
        out.append({"kind": kind, "where": where, "what": what})

    # where each value is shown, so a gap in it can be found on the page
    shown = defaultdict(list)
    for sc, scene in D.get("scenes", {}).items():
        for pid, s in scene.items():
            for mi, fr in enumerate(s.get("frames", [])):
                for bid, b in fr.get("blocks", {}).items():
                    for side in ("in", "out"):
                        for port in b.get(side, []) or []:
                            if port.get("val"):
                                shown[port["val"]].append(f"{sc}/{pid}/{bid}: {port['name']}")
                    for prm in (b.get("call") or {}).get("params", []):
                        if prm.get("val"):
                            shown[prm["val"]].append(f"{sc}/{pid}/{bid}: parameter {prm['name']}")
                    ret = (b.get("call") or {}).get("ret")
                    if ret and ret.get("val"):
                        shown[ret["val"]].append(f"{sc}/{pid}/{bid}: return")
                for wid, w in fr.get("wires", {}).items():
                    if w.get("val"):
                        shown[w["val"]].append(f"{sc}/{pid}/{wid}")

    # ---- meanings: ids, placeholders, fields
    id_seen, mask_seen, key_seen = defaultdict(set), defaultdict(set), defaultdict(set)
    for vid, val in vals.items():
        place = (shown.get(vid) or [vid])[0]
        for kind, k, x in walk(val.get("v")):
            if kind == "key":
                # a field name is a word of the program; a key that is data (a path, an id, a sentence) is not
                if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", str(k)) and not ID.fullmatch(str(k)):
                    key_seen[k].add(place)
            elif isinstance(x, str):
                for m in ID.finditer(x):
                    id_seen[m.group(1)].add(m.group(0))
                for m in MASK.findall(x):
                    mask_seen[m].add(place)
    for letter, examples in sorted(id_seen.items()):
        if letter not in ids:
            gap("meaning: id", ", ".join(sorted(examples)[:3]), f"ids starting {letter}- appear in values but say nowhere what they name")
    for token, places in sorted(mask_seen.items()):
        if token not in masks:
            gap("meaning: placeholder", sorted(places)[0], f"{token} replaces something, but the page does not say what" + (" (only the general sentence for any ‹…›)" if "" in masks else ""))
    for key, places in sorted(key_seen.items(), key=lambda kv: -len(kv[1])):
        if key not in fields and key not in terms:
            gap("meaning: field", sorted(places)[0], f"the field {key!r} ({len(places)} place{'s' if len(places) != 1 else ''}) has no meaning")

    # ---- blocks and arrows
    as_param = {(pid, wid) for sc in D.get("scenes", {}).values() for pid, s in sc.items() for fr in s.get("frames", [])
                for wid, w in fr.get("wires", {}).items() if ((w.get("auto") or {}).get("in") or {}).get("param")}
    for pid, pl in D.get("pipelines", {}).items():
        for bid, b in pl.get("blocks", {}).items():
            if b.get("stub"):
                continue
            if not (b.get("what") or "").strip():
                gap("block: purpose", f"{pid}/{bid}", "no sentence says what this block is for")
            if not (b.get("runs") or "").strip():
                gap("block: when", f"{pid}/{bid}", "nothing says when or where it runs")
            # code that no arrow calls or starts is started by something the drawing must show (a timer, a request, a command)
            calls_in = [w for w in pl.get("wires", []) if w.get("to") == bid and (w.get("via") or {}).get("how") in ("memory", "process")]
            if (b.get("src") or {}).get("fn") and not calls_in and not b.get("starts"):
                gap("block: start", f"{pid}/{bid}", "no arrow calls or starts it and nothing says what does (a timer, a request, a command, a caller outside the drawing)")
        for w in pl.get("wires", []):
            where = f"{pid}/{w['id']} ({w.get('label', '')})"
            if not (w.get("what") or "").strip():
                gap("arrow: what", where, "no sentence says what travels here")
            via = w.get("via") or {}
            if not via.get("how"):
                gap("arrow: how", where, "not said how the value travels: inside one call, through a file, or to another process")
            elif via["how"] != "memory" and not (via.get("out") or via.get("in")) and not OUTSIDE.search(via.get("note") or ""):
                gap("arrow: lines", where, f"travels {via['how'] == 'file' and 'through a file' or 'between processes'}, but neither the line that sends it nor the line that takes it is named")
            if via.get("how") and via["how"] != "memory" and not via.get("carrier"):
                gap("arrow: carrier", where, "not said what carries it: which file, which stream, which command line")
            # a function named alone stands at its first line, which neither sends a value nor, outside a parameter, takes one
            for end, verb in (("out", "sends"), ("in", "takes")):
                a = via.get(end) or {}
                # a value that enters the block's own function as its arguments arrives at that first line
                entered = end == "in" and (pid, w["id"]) in as_param or (end == "in" and a.get("fn") and
                                                                          ((pl.get("blocks", {}).get(w.get("to")) or {}).get("src") or {}).get("fn") == a.get("fn"))
                if a.get("whole") and not entered:
                    gap("arrow: line", where, f"names only the function {a.get('fn')} as the line that {verb} it; name the line: at(function, a text on that line)")

    # ---- what each run shows
    for sc, scene in D.get("scenes", {}).items():
        for pid, s in scene.items():
            pl = D["pipelines"].get(pid, {})
            for mi, fr in enumerate(s.get("frames", [])):
                at = f"{sc}/{pid}" + (f" moment {mi + 1}" if len(s.get("frames", [])) > 1 else "")
                for bid, b in fr.get("blocks", {}).items():
                    if (pl.get("blocks", {}).get(bid) or {}).get("stub"):
                        continue
                    if b.get("state") == "off":
                        if not (b.get("why") or "").strip():
                            gap("run: not reached", f"{at}/{bid}", "drawn faint without saying why it was not reached")
                        continue
                    call = b.get("call") or {}
                    for prm in call.get("params", []):
                        if not (prm.get("means") or (prm["name"] in fields) or (pmeans.get(call.get("fn"), {}).get(prm["name"]))) and prm["name"] not in ("self", "cls"):
                            gap("meaning: parameter", f"{at}/{bid}", f"parameter {prm['name']} of {call.get('fn')} has no meaning")
                    if call.get("ret") and not (call.get("to") or call.get("use")):
                        gap("return: receiver", f"{at}/{bid}", f"{call.get('fn')} returns a value, but not who gets it or what it is used for")
                    for side in ("in", "out"):
                        for port in b.get(side, []) or []:
                            if port["name"] in ("returns", "arguments") or any(p["name"] == port["name"] for p in call.get("params", [])):
                                continue
                            if not (port.get("where") or port.get("at") or port.get("auto") or port.get("from")):
                                gap("value: where", f"{at}/{bid}", f"{'reads' if side == 'in' else 'leaves'} {port['name']!r} without saying where it is")
                for wid, w in fr.get("wires", {}).items():
                    if w.get("state") == "off" and not (w.get("why") or "").strip():
                        gap("run: not reached", f"{at}/{wid}", "an arrow drawn faint without saying why nothing came")

    # ---- a "not known" that does not say where it was looked for is still a guess for the reader
    def unlooked(text):
        t = (text or "").lower()
        return "not known" in t and not any(w in t for w in ("looked", "searched", "read ", "checked", "no line", "nowhere"))
    for key, info in list(fields.items()) + [(f"{fn}({p})", m) for fn, ps in pmeans.items() for p, m in ps.items()]:
        means = info.get("means") if isinstance(info, dict) else info
        if unlooked(means):
            gap("meaning: not known", key, "says not known without saying where it was looked for")

    # ---- a value the spec wrote, on a block or an arrow, with no word of the author's on what it is
    norec = {s.get("id") for s in D.get("scenarios", []) if s.get("norec")}
    said = set()
    for run, scenes in (D.get("scenes") or {}).items():
        if run in norec:
            continue
        for pid, sn in scenes.items():
            for fr in sn.get("frames", []):
                held = [(wid, "the arrow's value", w) for wid, w in (fr.get("wires") or {}).items()]
                held += [(bid, p.get("name", "?"), p) for bid, b in (fr.get("blocks") or {}).items() for side in ("in", "out") for p in b.get(side) or []]
                for where, name, x in held:
                    val = vals.get(x.get("val")) if isinstance(x, dict) else None
                    if val and val.get("p") == "made" and not (x.get("note") or "").strip() and (pid, where, name) not in said:
                        said.add((pid, where, name))
                        gap("value: not recorded", f"{pid}/{where}: {name}", "holds something that is not in the recording of its run and has no note: show the "
                            "recorded value in its own form, or say in its note what this is and how it was made")

    # ---- a path that names the person or machine the page was built on
    text = json.dumps(D, ensure_ascii=False)
    for m in sorted(set(PRIVATE.findall(text)))[:5]:
        gap("page: private path", m, "a home or temporary folder of the machine the page was built on; mask it in the "
                                     "spec, or leave the repository's folder out of meta (repoRoot \"\"): the reader sets it in the page")

    # ---- the page as a whole
    meta = D.get("meta") or {}
    cap = meta.get("capture") or {}
    if meta.get("order") == "lost":
        gap("page: field order", "the recording", "made by a recorder that sorted the fields of line-by-line values; the page says at each value that "
            "the order of its fields is not known. Record the runs again with this version's record.py to show the real order")
    if not cap.get("line") or not cap.get("how"):
        gap("page: how recorded", "meta.capture", "the page does not say how its values were obtained (recorded, from tests, or worked out from the code)")
    for s in D.get("scenarios", []):
        if not (s.get("small") or "").strip():
            gap("page: run", s.get("id", "?"), "a run without the line that says what was set up differently for it")
        way = next((w.get("root") for w in D.get("ways") or [] if w.get("id") == s.get("way")), None)
        top = (D.get("pipelines") or {}).get(way or D.get("root")) or {}
        if s.get("look") and s["look"] not in (top.get("blocks") or {}):
            gap("page: run", s.get("id", "?"), f"its `look` names {s['look']!r}, which is no block of the main drawing")
        if s.get("ok") is False and not s.get("look"):
            gap("page: run", s.get("id", "?"), "a run that ended badly without `look`, the block where that was decided: it is the first thing its reader asks")
        if s.get("norec") and not (s.get("source") or "").strip():
            gap("page: run", s.get("id", "?"), "a run without a recording whose card has no \"source\": the sentence that says what its "
                "values are (a capture and what was done to it, taken from tests, or worked out from the code)")
    for o, info in (D.get("origins") or {}).items():
        used = any(o in (val.get("marks") or {}).values() for val in vals.values())
        if used and not (info or {}).get("legend"):
            gap("page: mark", f"origin {o}", "a colour used in values without a line that says what it means")
    return out


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    D = load(Path(argv[0]))
    found = gaps(D)
    if "--json" in argv:
        print(json.dumps(found, indent=1, ensure_ascii=False))
        return 1 if found else 0
    if not found:
        print("No gaps: every id, placeholder, field, parameter, arrow, return and side effect says what it is.")
        return 0
    by = defaultdict(list)
    for g in found:
        by[g["kind"]].append(g)
    limit = None if "--all" in argv else 8
    print(f"{len(found)} gaps a reader would have to guess at:")
    for kind, items in sorted(by.items()):
        print(f"\n{kind}: {len(items)}")
        for g in items[:limit]:
            print(f"  {g['where']}: {g['what']}")
        if limit and len(items) > limit:
            print(f"  ... {len(items) - limit} more (--all lists them)")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
