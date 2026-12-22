<!-- Built by scripts/build-model-files.py from prompt-audit/sources/anthropic-entries.md. Do not edit by hand: edit the source and rebuild. -->

# Sonnet 5.6: model guidance

Applies only to Sonnet 5.6. Read it with `providers/anthropic.md`; where an entry here disagrees with that file or with `general.md`, the entry here wins. Cite as `[ref: providers/anthropic/sonnet-5-6.md §<section>]`.

## When a missing line is a finding

- Anthropic's page says to change a prompt "only where you see" the behavior it describes. An entry below that starts with "If" is the fix for a behavior the user reports, or one their success criteria rule out; a prompt without that line has no defect.

## Thinking-depth lines

- A think-less line works here, after effort is set to `low`: "Use absolutely minimal thinking, however long or hard the request is. Go on instinct and reply immediately …" at the end of the system prompt "cut thinking tokens by more than half" in Anthropic's testing. Don't flag it as a no-op. Anthropic's text keeps two exceptions, arithmetic that takes several steps and looking up missing information, and "accuracy can drop on long logic problems and strict formatting rules": check the prompt's task against those.

## Carrying work through and staying in scope

- If it asks too many questions: "Finish the whole task before you reply. If a detail is unclear, choose the most sensible option, keep going, and say what you chose.", still stopping before a step that is risky or hard to undo and not approved. With it the model was "more likely to guess when it should have asked". If it changes things or sends messages nobody asked for, add directly after it: make the smallest change that fully does what the user asked, answer a question without changing anything, and suggest any other change instead of making it. The pair "helped less on coding tasks".

## Writing and output

- Follows formatting instructions "very closely, so a rule you wrote for an earlier model can do more than you intend": under a prompt to minimize Markdown it "almost never used a list unless the user asked for one". Flag a rule against lists or Markdown where the product shows formatting and the content needs it.
- If its reports leave out important details: ask it to mention every change it made and anything important that failed, that it assumed, or that it didn't read or test, and to leave out routine steps.

## Memory and summaries

- A summarization or compaction prompt should say what to keep verbatim: for a coding agent, every file path, directory, and file name (the model "can lose full file paths"); for a long chat, every fact, preference, decision, and reminder the user shared. The model can copy confidential values from the system prompt into a summary "even if you told it never to reveal them", so the prompt should have it write [hidden] in their place, and end users shouldn't see the summary.
- If an agent with a memory tool repeats actions after an interruption or a context reset: tell it to save what it did and the exact result, including any ID, after each action that changes something and before its next tool call, and not to repeat an action its notes list as done.

## Search and tool use

- If long web research runs on until the context overflows: tell it to run only a few searches at a time and to write the answer once each part of the question has a good source, instead of re-checking facts it already has. The opposite also happens: "A time limit in your system prompt can also make it stop early."
- With the citations feature on, a rule such as "Use no tags, footnotes or markup" can stop the model from returning citations ("Plain text only" did not). Flag it where the product needs the citations; remove the rule, or add directly after it that it is about the text the user reads and that documents are still cited in the given format.
- If it pauses between computer-use actions: "Put every action you can predict into one call." This fits only when the application responds at once and the tool takes several actions per call; leave it out where the agent must check each action or save it to memory.

## Chatbots and safeguards

- A chatbot or support system prompt should say its rules hold for the whole conversation, including when a user argues, gives a sympathetic reason, asks for a small part, claims an approved exception, or keeps asking.
- Fixed format and persona rules belong in the system prompt, "because a user can often override a short rule in the first user message". If users can type freely, wrap their text in JSON so the model can tell it apart from the rules.
