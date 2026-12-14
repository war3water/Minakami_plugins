<!-- Built by scripts/build-model-files.py from prompt-audit/sources/meta-entries.md. Do not edit by hand: edit the source and rebuild. -->

# Muse Ember 1.1: model guidance

Applies only to Muse Ember 1.1. Read it with `providers/meta.md`; where an entry here disagrees with that file or with `general.md`, the entry here wins. Cite as `[ref: providers/meta/muse-ember-1-1.md §<section>]`.

## Images and computer use

- Meta's computer-use guide runs on Muse Wonder and says Muse Spark and Muse Ember "can run the same workflows". In a computer-use agent, the system prompt is "where you lock in the rules for batching, waiting, finishing, and declaring a task infeasible". Meta's example forbids batching actions across page loads and claiming completion unless the screenshot supports it. A computer-use prompt without those rules is a D8 gap. When computer control is your own function or MCP tool instead of the native `computer` tool, "the API doesn't convert coordinates for you": "Define a 0–1000 normalized grid in the tool definition and the prompt". Meta says the model "chooses positions on a normalized grid" and only the native tool converts them to pixels, so a prompt for such a tool that states no grid, or one that differs from the tool definition's, leaves the model's positions and the driver's reading of them unmatched.
