# Export: editors, captions and paper

`scripts/export.py` turns the board into files an editor or a client can open: the storyboard as a timeline of
still frames timed to the track, captions, and a printable shot sheet. Run it whenever the boards are locked
enough for someone to start cutting, or a client wants something on paper.

```bash
python scripts/export.py .film-studio/<slug>/board.json            # everything into <board>/export/
python scripts/export.py board.json --fcpxml cut.fcpxml --srt cut.srt
python scripts/export.py board.json --pdf export/sheet.pdf --inline
```

With no output flag it behaves like `--all`: `<name>.otio`, `.fcpxml`, `.edl`, `.srt`, `.vtt`, `<name>_sheet.html` and
`<name>_sheet.pdf` in `--out` (default `<board>/export/`), `<name>` = the board folder's name (`--name` changes
it). Other flags: `--srt-source auto|text|vo|both`, `--caption-chars N`, `--relative`, `--otio-v1`, `--drop-frame`, `--inline`,
`--paper a4|letter`, `--per-page 6|8`, `--browser PATH`. Exit 0 written, 1 a requested output failed (e.g.
`--pdf` with no browser), 2 bad board (no `brief.format.fps`, shots without times).

## Which file for whom

| File | For | How to open |
|---|---|---|
| `.fcpxml` (1.9) | DaVinci Resolve, Final Cut Pro | Resolve: File > Import > Timeline. FCP 10.5+: File > Import > XML |
| `.otio` | Resolve 18.5+, other OTIO tools | Resolve: File > Import > Timeline. Others: `otioconvert` to their format |
| `.edl` (CMX3600) | Premiere Pro, Avid, Resolve, anything | Premiere: File > Import. Resolve: import the frames and track into the media pool first, then File > Import > Timeline |
| `.vtt` | captions for web players and social uploads (YouTube, LinkedIn, most players) | upload it as the video's captions or subtitles |
| `.srt` | captions in any editor, CapCut, players | Premiere: File > Import; Resolve: drag into the media pool, then onto a subtitle track; CapCut desktop: its caption import |
| `_sheet.pdf` | clients, the shoot, the wall | any PDF reader; print A4 or Letter landscape |
| `_sheet.html` | the same, on screen | open in a browser; prints the same pages |

Premiere Pro does not read FCPXML (it reads the older FCP7 XML): give a Premiere editor the EDL plus the SRT,
or convert the FCPXML with a tool such as XtoCC. Newer Premiere versions may import OTIO; check the version in
hand rather than promising it. CapCut has no timeline import: give it the SRT for captions and the frames or the
animatic in `cuts/` as footage.

None of these were opened in Resolve, Premiere or FCP when the script was written: the files are checked for
structure (OTIO schema, FCPXML 1.9 elements and frame grid, EDL columns and timecode continuity, SRT format).
When an import fails, try the next format in the table and tell the user which one worked.

## What maps

- Shot: a still clip of its `frame`, named `<id> <picture>`, lasting exactly its span on the frame grid
  (`round(t * fps)` for start and end, so clips are contiguous). Shot fields go into OTIO clip metadata
  (`film_studio`); the EDL carries the id and picture as `* COMMENT:`.
- Shot without a frame: a gap (OTIO Gap, FCPXML `gap`, EDL `BL`) with a yellow marker (FCPXML: a to-do
  marker) holding its id and picture. Time not covered by any shot is a plain gap.
- `timing.audio`: one clip under the whole film (OTIO audio track, FCPXML connected clip on lane -1, EDL event on
  track `A` after the video events).
- Sections: blue markers (OTIO with their length; FCPXML chapter markers; EDL `* LOC:`). Hits: red markers named
  `Hit: <label> (<strength>)`.
- SRT: `auto` uses `timing.vo` when it has lines, else each shot's on-screen `text` (lines joined, over the
  shot's span); `both` merges the two. Long lines are split into captions people can read: at most two lines
  of about 42 characters (16 for Chinese and Japanese), at clause breaks, with the time shared by length
  (`--caption-chars` changes the limit). Check Chinese and Japanese breaks by eye: without punctuation, a
  break can fall inside a word. The VTT holds the same captions.
- Sheet: per shot the frame, id, scene, seconds, timecode, bar.beat (with a tempo), picture, on-screen text, VO,
  motion, hit, transition, status, version, and the count of notes from `feedback.json` (open ones too). Labels
  follow `board.json` `lang` (en or zh). Six cards per page (eight with `--per-page 8`); a card never splits.

Not exported: motion, transitions (every edit is a cut), on-screen text as titles (it lives in the SRT and the
sheet), demos, cuts, decisions and the notes themselves.

## Media paths and relinking

- FCPXML and OTIO point at the frame and track files with absolute `file:///` URLs, resolved when the export ran.
  If the board folder moves or goes to another machine, re-run the export there, or relink in the editor.
  `--relative` writes OTIO paths relative to the `.otio` file (`../board/S01a.png`); not every importer
  resolves them, so keep absolute for Resolve.
- The EDL has no paths: every still is reel `AX` with `* FROM CLIP NAME: <file name>`, so the editor relinks by
  file name; gaps are `BL`.
- The sheet references frames relative to itself (`../board/...`), so keep it inside the board folder, or pass
  `--inline` to embed the frames and send the one file.
- SVG frames do not import into editors: render them to PNG first (the script warns).

## Frame rate and timecode

Timecode starts at `00:00:00:00` = film time 0, so markers line up with the board's seconds. 23.976, 29.97 and
59.94 are written as exact 1001 rates (FCPXML `1001/30000s`); timecode is non-drop unless `--drop-frame`.

## PDF

The sheet is printed by a headless browser: what `_media.find_browser()` offers (Playwright or an Edge/Chrome
executable), else Playwright here (Edge, then its Chromium), else Edge or Chrome from PATH or the usual install
folders with `--print-to-pdf`. With none, the HTML is still written: open it and print to PDF (landscape,
background graphics on). Look at page 1 of the PDF before sending it.
