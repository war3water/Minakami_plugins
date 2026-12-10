# How to make a function map

The page is for a reader who does not know the project. Each section below says what that reader needs, why, and a test you can apply to your own page. The tests matter more than the wording: where a project needs something no section names, the reader's need decides.

## What to draw

**The top drawing tells the story the owner would tell.** Each block is a step they would name when explaining the flow to someone; each arrow is what one step hands to the next. Group the blocks by what this project's story turns on, so it shows at a glance: who acts, which process runs what, or which layer holds what. Number the blocks in the order they ran. Test: hide the block titles and read only the arrow labels and the groups; the flow should still be recognisable.

**A block gets a drawing of its own when a developer needs its inside to find a fault**: it holds several steps that can each go wrong, or values change shape inside it. Depth for its own sake makes the page harder to hold in mind. Test: would someone debugging this block open it, and would they find there something the block's panel does not already say?

**Record the configuration this user's project actually runs.** A program's built-in defaults, what its setup writes for a new project, and the user's own configuration can differ; read all three before you choose. When they differ, tell the user which you propose and why. When more than one matters to them, record each and give the page a switch between them, each with its own drawing: two ways of working are two stories, not one story with exceptions. The page says which configuration every run used.

**Choose runs that explain branches.** Each run differs from another in one thing that changes the path: a setting, an input, a failure, a second event later in time. Name each by what it shows, not by its number. The page compares any block or arrow across runs, so a well-chosen pair answers "why did this one go another way" by itself.

## Real values

**When the code models something outside itself** (a scientific principle, a physical system, a market, a business rule), the page says what the model is of, where each number it starts from comes from (a source the reader can open, or "chosen for illustration"), and where the model differs from the real thing. A reader learns the subject from the page as much as the code, so a simplification it does not name teaches something false.

Recorded values are the point of the page: they show what the code really does, including what nobody designed. Prefer them to values worked out by reading.

- **Run the real code, with stand-ins only at the edges.** The flow's own code runs as it is. Where it would call a model, a paid service, the network, or act outside the copy, a small stand-in takes its place and does what a real one would at that point. Say on the page what the stand-in decided that a real one would have decided, so nobody mistakes a script's choice for the program's.
- **Run it in a throwaway copy outside the repository**: the committed code (or the working tree, if that is what the user wants mapped), with a small project or input made for the purpose. Keep the copy's settings as close to real use as the purpose allows; each change you make (shorter timers, a switch turned on) is listed on the page.
- **Record with `tools/record.py`** in every process the flow runs in, child processes included (an environment variable carries it into them; `references/spec.md` gives the variables). Record the functions your blocks stand for, and those whose lines your steps point to; the recorder keeps their arguments, return values, the line that called them, and line by line the local variables each line set.
- **Mask before you keep anything.** A recording holds machine paths, the user's home and name, environment variables and possibly secrets. Replace each with a labelled placeholder (`‹project›`, `‹home›`, ...) and give each placeholder its sentence on the page. Then search every file you keep for the user's name, home folder and environment values; nothing may remain.
- **Clean up**: the copy, its processes, temporary folders the code made outside the copy. Check, do not assume.
- **A run that fails to start is an ordinary obstacle.** Read the error and give the copy what it needs (a configuration file, an empty database, a stand-in, a missing setting), then run again. Fall back to the next point only for the parts that still cannot run, and say on the page which parts and why.
- **Without running** (the user declined, `--no-run`, or a part still cannot run after that): take values from the project's tests and fixtures where they exist, else work them out from the code. The page says on its face which values are recorded, taken from tests, or worked out.

## What each block says

A block's panel answers the reader's questions about one step. Every part below is something a reader otherwise has to guess.

- **What it is for**, in one sentence in the reader's words; **when and where it runs** (which process); the code it is, with a link to the line.
- **What starts it**, on the block itself, not only in its panel: the caller, a request, a timer, a command, another program. Block numbers give the order the steps ran in, and readers take them as "each starts the next"; where a step only leaves something behind and a later one is started by something else (a timer that finds rows an earlier step stored), the drawing has to say so.
- **The signature exactly as written in the code**, and for each parameter the value passed in this run and what it means. A value shown with a different shape than the signature is a fault.
- **What it reads besides its parameters** (files, settings, streams, environment): where each is, the line that reads it, and what the function does with it.
- **What it returns, who gets it, and what becomes of it**: the line that called it and what that line does with the value (keeps it, tests it, hands it straight on, drops it). Follow the value while it is handed straight on. When the return value is only counted or printed, say so: readers assume a return value feeds the next step, and often it does not.
- **What it leaves behind**: each file written, line printed, process started, record changed; where it lands, the line that does it, and who reads it later.
- **What it hands on**, arrow by arrow, and whether that is the return value. Readers ask this first, and the answer is often not the return value.
- **Steps**: sentences written from reading the code, each anchored to the line it starts at. The recording decides which ran; a step opens the code with each line's values beside it.

## What each arrow says

The label is the value that travels. The arrow also says how: handed on inside one call, written to a file and read back later, or passed to or from another process. It names what carries it (the file, the stream, the command line), the line that sends it and the line that takes it, and whether it is the sender's return value. The line style shows how at a glance, and the legend says so. Test: for any arrow, could a reader set a breakpoint on both ends from the page alone?

## Values in the form their receiver reads them

For every value, ask who receives it and how they read it, and show it in that form as well as in the form the code holds it.

- A text that a program, a model or a person reads (a prompt, a message, a generated file) is shown as it reads, top to bottom. The builder marks which parts are the program's fixed words (and the constant or line that holds them), which came from an input such as a report or a setting, and which were filled in while it ran.
- A request to a model or a service: also show what the receiver gets, in the order it reads it, where that is knowable (for a model, the rendered request; for an API, the body as sent). Where the receiver's own layout is not public, say so, and link the provider's page that says what is known.
- A command is shown as typed; a file as it lies on disk; a record as stored.

Test: could the reader tell, without the code, which words of this text the program always says, and which came from this run?

## Meanings and marks

- **Every id family, field, parameter, project word and placeholder has its meaning on the page**, written from the code or the project's documents. Note for yourself the file and line you took it from; where the meaning is not known, the page says "not known" and why. `fmap_check.py` lists what has none.
- **Every colour, line style and mark is explained where it is used.** The viewer does this for its own marks in each panel and window. When your spec adds kinds of origin or other marks, give each the sentence the legend shows.
- **How to read the page stays reachable** from every view.

## Looking at it

`fmap_look.py` measures every drawing in a real browser and takes pictures of the top drawings and of panels picked at random. Read the pictures. The tool finds arrows through blocks and labels on blocks; you find what a person would stumble on: a crowded corner, a label that says nothing, a panel that opens on a wall of text, a drawing whose order does not match the story.
