<!-- Built by scripts/build-model-files.py from prompt-audit/sources/openai-entries.md. Do not edit by hand: edit the source and rebuild. -->

# GPT-6.3 Astra: model guidance

Applies only to GPT-6.3 Astra. Read it with `providers/openai.md`; where an entry here disagrees with that file or with `general.md`, the entry here wins. Cite as `[ref: providers/openai/gpt-6-3-astra.md §<section>]`.

## Writing style

- When the application turns internal notes into a message, OpenAI's guide says to "include the intended audience and purpose with the request" and keep internal notes out of the message. A prompt that hands over notes with neither leaves the model to guess what belongs in the message.

## Independent judgment

- OpenAI's guide says "A user's suggestion may introduce new information or overlook something important. Give the model room to reconsider its recommendation and challenge assumptions that conflict with the available evidence." A prompt that tells the model to accept every correction or defer to the user takes that room away.

## Unattended runs

- "For tasks that run without supervision, define how to verify the result and give the model room to try different approaches. Ask it to check with the user before substituting a different result. If a blocker affects only part of the task, have the model finish the rest and explain what it couldn't complete and why." An unattended prompt silent on substitutes and partial blockers leaves the model to stop at the first blocker or hand back a different result without saying so.

## Frontend design

- For code-driven animation, describe how it should move, say that technologies such as WebGL and Blender "are examples, not requirements", and when the model can inspect the rendered sequence, ask it to check the motion between frames.
