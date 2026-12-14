#!/usr/bin/env python3
"""Check references/principles.md against the live vendor pages.

For every entry it fetches the Source page and looks for each quoted block on it, and it compares each
page's headings with the outline recorded at the last refresh (references/outlines.json). It reports and
changes nothing, unless --save-outlines is given.

    python check_principles.py [--cache DIR] [--save-outlines]

--cache DIR      keep the fetched pages in DIR as markdown, and reuse a copy already there
--save-outlines  record the current headings as the new outline (after a refresh is approved)

Exit code: 0 nothing changed, 1 a quote is missing or an outline changed, 2 a page could not be fetched.
Standard library only.
"""
import argparse
import html
import json
import re
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRINCIPLES = HERE.parent / "references" / "principles.md"
OUTLINES = HERE.parent / "references" / "outlines.json"
USER_AGENT = "Mozilla/5.0 (compatible; docs-reader)"

QUOTE_CHARS = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', " ": " "})


def normalize(text):
    """Make a quote and a page comparable: same quote marks, no markdown marks or links, single spaces."""
    text = html.unescape(text).translate(QUOTE_CHARS)
    text = re.sub(r"(?<!\\)\[([^\]]*)\]\((?:[^()]|\([^)]*\))*\)", r"\1", text)
    text = re.sub(r"[\\*`_]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def parse_principles(text):
    """Return [(entry id, source label, url, [quotes])], one item per Source line that has quotes."""
    items, entry, current, quote = [], None, None, []

    def close_quote():
        if quote and current is not None:
            current[3].append(" ".join(quote))
        quote.clear()

    for line in text.splitlines():
        if line.startswith(">"):
            quote.append(line[1:].strip())
            continue
        close_quote()
        if line.startswith("### "):
            entry, current = line[4:].split("·")[0].strip(), None
        elif line.startswith("## "):
            entry, current = None, None
        source = re.match(r"- Source: \[(.+?)\]\((https?://[^)\s]+)\)", line)
        if source and entry:
            current = (entry, source.group(1), source.group(2), [])
            items.append(current)
    close_quote()
    return [item for item in items if item[3]]


def fetch(url, cache):
    """Return the page as markdown text. Vendors serve a markdown copy at <url>.md; fall back to HTML."""
    name = re.sub(r"[^A-Za-z0-9]+", "-", url.split("://", 1)[1]).strip("-") + ".md"
    if cache and (cache / name).exists():
        return (cache / name).read_text(encoding="utf-8")
    last_error = None
    for candidate in (url + ".md", url):
        request = urllib.request.Request(candidate, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                text = response.read().decode("utf-8", errors="replace")
        except OSError as error:
            last_error = error
            continue
        if text.lstrip()[:15].lower().startswith(("<!doctype", "<html")):
            if candidate.endswith(".md"):
                continue
            text = re.sub(r"(?s)<(script|style)\b.*?</\1>", " ", text)
            text = re.sub(r"<[^>]+>", " ", text)
        if cache:
            cache.mkdir(parents=True, exist_ok=True)
            (cache / name).write_text(text, encoding="utf-8")
        return text
    raise OSError(f"could not fetch {url}: {last_error}")


def outline(page):
    """Headings of a markdown page, skipping fenced code blocks (sample prompts contain '#' lines)."""
    headings, fenced = [], False
    for line in page.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
        elif not fenced and re.match(r"#{1,4} \S", line):
            headings.append(normalize(line))
    return headings


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--cache", type=Path, help="folder to keep fetched pages in, and reuse them from")
    parser.add_argument("--save-outlines", action="store_true", help="record current headings as the outline")
    args = parser.parse_args()

    text = PRINCIPLES.read_text(encoding="utf-8")
    checked = re.search(r"^Last checked: (\S+)", text, re.M)
    print(f"principles last checked: {checked.group(1) if checked else 'no date found'}")
    items = parse_principles(text)
    recorded = json.loads(OUTLINES.read_text(encoding="utf-8")) if OUTLINES.exists() else {}

    pages, failed = {}, []
    for url in dict.fromkeys(item[2] for item in items):
        try:
            pages[url] = fetch(url, args.cache)
        except OSError as error:
            failed.append(url)
            print(f"FETCH FAILED  {error}")

    missing = 0
    for entry, label, url, quotes in items:
        if url not in pages:
            continue
        page = normalize(pages[url])
        for quote in quotes:
            found = normalize(quote) in page
            missing += not found
            print(f"{'ok     ' if found else 'MISSING'}  {entry}  {label}  \"{quote[:70]}...\"")

    changed = 0
    current = {url: outline(page) for url, page in pages.items()}
    for url, headings in current.items():
        before = recorded.get(url)
        if before is None:
            print(f"NO OUTLINE RECORDED  {url}")
            changed += 1
            continue
        added = [h for h in headings if h not in before]
        removed = [h for h in before if h not in headings]
        if added or removed:
            changed += 1
            print(f"OUTLINE CHANGED  {url}")
            for heading in added:
                print(f"    new heading:  {heading}")
            for heading in removed:
                print(f"    gone heading: {heading}")

    if args.save_outlines:
        recorded.update(current)
        OUTLINES.write_text(json.dumps(recorded, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"outlines saved for {len(current)} pages")
        changed = 0

    total = sum(len(item[3]) for item in items)
    print(f"{total} quotes on {len(pages)} pages: {missing} missing, {changed} outlines changed, "
          f"{len(failed)} pages not fetched")
    if args.cache:
        print(f"pages kept in {args.cache}")
    return 2 if failed else 1 if (missing or changed) else 0


if __name__ == "__main__":
    sys.exit(main())
