<!-- Built by scripts/build-model-files.py from prompt-audit/sources/google-entries.md. Do not edit by hand: edit the source and rebuild. -->

# Gemini 4 Carbon: model guidance

Applies only to Gemini 4 Carbon. Read it with `providers/google.md`; where an entry here disagrees with that file or with `general.md`, the entry here wins. Cite as `[ref: providers/google/gemini-4-carbon.md §<section>]`.

## Long autonomous runs

- Google's guides say to align on intent before a long run: have the model "surface clarifying questions about edge cases and success criteria upfront" and "confirm it has access to the required tools, docs, and understands the intent before starting", then let it run to completion "while pausing for your confirmation before taking irreversible steps", instead of prompting turn by turn. A long-run prompt that scripts turn-by-turn check-ins works against this; one with no confirmation rule for irreversible steps lacks the one pause the guides keep.

## Frontend and visual style

- For a specific target style, the guides say to "point Carbon at 1–2 concrete visual references, or ask it to summarize your typography, color palette, and layout rules into a lightweight DESIGN.md file first". A frontend prompt that names a style only in adjectives gives the model less to hold the components to.
