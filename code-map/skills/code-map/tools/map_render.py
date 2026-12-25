#!/usr/bin/env python3
"""Write a code map from its data, and check it.

  python map_render.py <data.json> <map.html>

Run it from the repository root. It fills templates/viewer.html with the data (references/data-schema.md) and writes the page, then
makes the checks of map_check.py and prints what they find. Exit code: 0 with no FAIL, 1 with one, 2 when nothing could be written.
Standard library only.
"""
from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # the plugin's folder stays as it was installed
import map_check

TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "viewer.html"


def main() -> int:
    map_check.speak_utf8()
    ap = argparse.ArgumentParser(description="Write a code map from its data, and check it.")
    ap.add_argument("data", type=Path, help="the JSON file with the map's data")
    ap.add_argument("map", type=Path, help="the HTML file to write")
    a = ap.parse_args()
    try:
        data = json.loads(a.data.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            raise ValueError("it is not a JSON object")
    except (OSError, ValueError) as e:
        print(f"{a.data} was not read: {e}", file=sys.stderr)
        return 2
    if a.map.suffix.lower() not in (".html", ".htm") or a.map.exists() and "code-map-data" not in a.map.read_text(encoding="utf-8", errors="replace"):
        print(f"{a.map} is not a code map; nothing was written", file=sys.stderr)  # this command runs without a prompt
        return 2
    meta = data.get("meta")
    title = str(meta.get("repo") or "") if isinstance(meta, dict) else ""
    # `<` is written as an escape, so no text of the repository can end the script block the data sits in
    block = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    page = TEMPLATE.read_text(encoding="utf-8").replace("__CODE_MAP_TITLE__", html.escape(title)).replace("__CODE_MAP_DATA__", block)
    a.map.parent.mkdir(parents=True, exist_ok=True)
    with a.map.open("w", encoding="utf-8", newline="\n") as out:
        out.write(page)
    print(f"wrote {a.map}")
    return map_check.check(a.map)


if __name__ == "__main__":
    sys.exit(main())
