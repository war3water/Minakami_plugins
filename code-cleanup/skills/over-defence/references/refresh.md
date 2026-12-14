# Refreshing the principles

Run this only when the user asks to refresh or re-check the principles. A normal run does no fetching. The
vendors revise these pages and add a page for each new model, so advice here can go stale or gain a
counterpart for a newer model.

A refresh ends in a report and a proposed edit. Nothing in the skill changes until the user says yes.

## 1. Check what is recorded

```bash
python scripts/check_principles.py --cache <a temporary folder outside the repository>
```

It fetches every `Source` page in `principles.md`, looks for each quote, and compares each page's headings
with `outlines.json`. Its output names every quote that is no longer on its page and every heading that is new
or gone. The fetched pages stay in the cache folder as markdown, so you can read sections from there instead
of fetching again. If the script can't reach a page, fetch it with your own web tool and say so in the report.

## 2. Read what changed

- **A missing quote:** read the whole section it came from (or the section that replaced it). The vendor may
  have reworded the advice, widened or narrowed the models it names, moved it, or withdrawn it.
- **A new heading:** read the section when its title could bear on defensive code, tests, verification,
  cautions, or instructions carried over from earlier models.
- **New model pages:** the model table at the top of the Claude prompting best-practices page lists every
  model's page. For a model with no entry in `principles.md`, read its page's outline and the sections on
  verification, scope, tests, and cautions. Do the same for a newer Codex or GPT prompting guide when the
  current one is marked archived or names an older model.

Read sections whole. A search hit shows that a word appears, not what the page advises, and a page can give
advice in words a search doesn't match.

## 3. Report

For each change: the entry, the old quote, the new text with its link, the model it names, and what it would
change in `SKILL.md` or the table in `principles.md`. Separate three cases: the advice was reworded with the
same meaning, the advice changed, and a page now says nothing where it used to say something. When a page is
silent about a model, write that it is silent; don't carry another model's advice over to it.

End with the proposed edit as a diff, and ask whether to apply it.

## 4. Apply, after a yes

Edit the plugin's source checkout, not an installed copy: an installed plugin is replaced at its next update.
When only an installed copy exists, give the user the report and the diff to pass on to the plugin's
maintainer.

- Update the entries and the table in `principles.md`, and its `Last checked` date.
- Update `SKILL.md` only where the advice it rests on changed.
- Run `python scripts/check_principles.py --save-outlines`, then run it once more without the flag; it should
  report nothing missing and nothing changed.
