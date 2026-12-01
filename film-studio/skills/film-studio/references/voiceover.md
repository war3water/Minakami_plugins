# Voiceover: draft voice, then real voice

Read this when the film has a voiceover. The voice sets the timing: shots follow the lines, cuts land on
line ends or stressed words. Time the lines from a spoken voice early, so the storyboard fits it before
anyone records.

## 1. Write the script for the ear

- One line per breath: a short sentence or a clause, 3–12 words, or 6–20 Chinese characters. The board
  shows each line as a block on the timeline.
- Rough reading speeds for planning are about 2.5 words a second in English (calm: 2.2, brisk: 2.9) and
  4–5 characters a second in Chinese. A 30 s spot holds about 60–70 English words with room to breathe.
- Every figure in the script comes from `facts`, with its qualifier, as on screen.
- Script file format for `voice.py`:

  ```text
  # comments and empty lines are skipped
  Every engine starts with a question.
  What if the design could check itself?
  [pause 1.0]
  @9.0 DFS: development of the full stack.
  ```

  `[pause S]` adds silence before the next line. `@T` starts a line at film time T at the earliest, to sit
  it on a shot or after a musical intro.

## 2. Draft voice (offline, free)

```bash
python scripts/voice.py --list-voices
python scripts/voice.py vo_script.txt --out vo --start 2.0
python scripts/voice.py vo_zh.txt --out vo_zh --lang zh-CN --rate 1.1
```

It speaks each line with the machine's own voices:

- Windows SAPI: on the test machine, Microsoft Zira and David (en-US) and Huihui (zh-CN);
- macOS `say`;
- `espeak-ng`;
- `piper`, with a voice model.

It measures each spoken line with the silence trimmed and lays the lines out from `--start` with `--gap`
seconds between them (default 0.35). It writes:

- `vo/vo.wav`: the whole voiceover at film time (silence before `--start`);
- `vo/vo.json`: `{"vo": [{"from", "to", "text"}], "draft": true, ...}`. The times match the audio to
  within 20 ms;
- `vo/lines/line_NNN.wav`: each line on its own.

Put it on the board:

- a voiceover film: `timing.source: "voiceover"`, `timing.audio: "vo/vo.wav"`, `timing.vo` = the `vo`
  list, and `timing.duration` long enough for the last line plus the ending;
- music with a voiceover: the music stays `timing.audio` and the grid, and the lines go into `timing.vo` so
  the timeline shows them. For a review cut with both, mix them:

  ```bash
  ffmpeg -i assets/track.mp3 -i vo/vo.wav -filter_complex "[0:a]volume=0.6[m];[m][1:a]amix=inputs=2:duration=first:normalize=0" mix.wav
  ```

`--rate` is a speed factor (1.1 = 10% faster) on every engine. Draft voices read evenly and a little
mechanically; a human reads stressed words slower. Leave about 10% slack in each shot that carries a line,
and do not cut a shot to a draft line's exact end.

Tell the user it is a draft voice (the board shows the file name; say it in the round message). Its only
job is timing and the feel of the script. Never ship it: system voices are licensed for use on the
machine, not for broadcast. A piper voice model has its own licence (see its model card) and still needs
the user's yes before it goes into a film.

`--words` adds word times to each line when `faster-whisper` or `whisper` is installed (not required). It is
useful for cutting on a stressed word.

## 3. Real voice

- **A recording** (the user, a colleague, a voice actor): record the same script, one take, with a clear
  pause between lines. Then time it from the recording:

  ```bash
  python scripts/voice.py vo_script.txt --out vo_final --recording assets/vo_take3.wav --start 2.0
  ```

  It finds the speech parts and splits them into the script's lines where the pauses and the line lengths
  fit best. It then writes `vo_final/vo.wav` (the recording placed at `--start`) and `vo.json` with
  `"draft": false`. Check the printed line times by ear on the board. When a line was read in two parts
  with a long pause, or two lines without one, edit the script lines to match the reading and run it again.
- **A paid voice service**: it costs money per character or minute. Estimate the cost and put it on the board
  as a cost decision (`decisions[].cost`) with Approve and Decline before you generate anything; check
  the service's licence for the film's use.

When the real voice replaces the draft, compare the new `vo` with the old one. Every shot whose line
moved by more than a few frames gets its new times and a new `v`; run `board.py check`. The animatic
(`animatic.py`) and the review cuts are rebuilt on the new audio.
