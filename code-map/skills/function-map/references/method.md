# How to make a function map

The page is for a reader who does not know the project. Each section below says what that reader needs, why, and a test you can apply to your own page. The tests matter more than the wording: where a project needs something no section names, the reader's need decides.

The tools hold what can be held by a tool: the viewer words every panel from the recording, the build checks your lines against what ran, `fmap_check.py` lists what is unexplained, and `fmap_look.py` tests every view in a browser. This file is about what only you can decide: what to draw, which runs to record, and the sentences you write.

## The thing itself comes first

The reader came for the real thing: the message that was sent, the text that was read, the record that was stored. Explanation serves it and never stands in its place. The viewer opens every panel on the value, whole, and shows the meaning of each field beside it on request. What you add is the form the value travelled in where that differs from the form the code holds (the line on the wire, the HTTP request with its headers, the command as typed, the file as it lies on disk; `sent` in `references/spec.md`), and the choice of what the page opens on.

When the subject is itself a message or a document (a request to a model, a protocol exchange, a generated file), its parts deserve blocks of their own, so the drawing shows the thing and not only the code around it.

Test: cover every sentence of explanation on a panel. Can the reader still read the real message, and copy it out exactly?

## What to draw

**The top drawing tells the story the owner would tell.** Each block is a step they would name when explaining the flow to someone; each arrow is what one step hands to the next. Group the blocks by what this project's story turns on, so it shows at a glance: who acts, which process runs what, or which layer holds what. Number the blocks in the order they run in a run that reaches them all; a run that skips one keeps the numbers. Test: hide the block titles and read only the arrow labels and the groups; the flow should still be recognisable.

**The first screen tells one run.** The page opens on the whole drawing, and beside it on the chosen run told step by step: its result, the first real value, then each numbered block's title with its `fact`, in order. Many readers go no further, and those who do choose from that list. So a `fact` says what came of the step in this run, with the number that matters ("3 of 45 rows refused for a wrong date"), and leaves how it was done to the block's panel. Test: read the titles and facts of one run aloud, in order; someone who has never seen the code should be able to retell the run.

**The drawing is read at the size it opens in.** The page makes it as large as the window allows, so what keeps it small is what you put side by side: many columns, and long titles, facts and arrow labels. `fmap_look.py` says how large the text of each drawing comes out. Where a reader would have to zoom, say it in fewer words, or give a group of steps one block with a drawing inside.

**A block gets a drawing of its own when a developer needs its inside to find a fault**: it holds several steps that can each go wrong, or values change shape inside it. Depth for its own sake makes the page harder to hold in mind. Test: would someone debugging this block open it, and would they find there something the block's panel does not already say?

**Record the configuration this user's project actually runs.** A program's built-in defaults, what its setup writes for a new project, and the user's own configuration can differ; read all three before you choose. When they differ, tell the user which you propose and why. When more than one matters to them, record each and give the page a switch between them, each with its own drawing: two ways of working are two stories, not one story with exceptions. The page says which configuration every run used.

**Follow the cause, also where it lies outside the code.** When what happens next is decided by something the code only calls (a model, a person, another service), the page shows what that party was given and what it gave back, whole: that exchange is the cause of everything after it. Say which of these were real in the run and which a stand-in played. A stand-in shows the path through the code, not the choice: when the user's question is about the choice, propose one real run, or a capture from a program that already works with the real party, and put it beside the code's own runs.

**Choose runs that explain branches.** Each run differs from another in one thing that changes the path: a setting, an input, a failure, a second event later in time. One of them is the run that hurts: everything the flow tries fails, and its caller is left with the error. People open a map like this most often when something broke, and the way a flow gives up (what it tried, how long it took, what the caller is told) is what they can least work out from the runs that went well. Name each run by what it shows, not by its number, and make its `outcome` the line a reader would retell ("42 of 45 rows imported; 3 refused for a wrong date"): it is the run's headline on its button and in its story. Where one step decided how the run came out, name that block in the card's `look`, and the page marks it. Name the steps of a run by what happens in them, the same way in every run: the page compares a block with the step of the same name in each other run, so a well-chosen pair answers "why did this one go another way" by itself. Steps that repeat inside something larger carry both names, "file 2, block 3": the page keeps the blocks of one file together.

**Record the code the runs ran.** The page puts each recorded line beside the code, so both must be the same code: give `collect` the code folder with `--code`, and when the code has moved on since, build from the commit with `--code-at` (`references/spec.md`).

## Real values

**When the code models something outside itself** (a scientific principle, a physical system, a market, a business rule), the page says what the model is of, where each number it starts from comes from (a source the reader can open, or "chosen for illustration"), and where the model differs from the real thing. A reader learns the subject from the page as much as the code, so a simplification it does not name teaches something false.

Recorded values are the point of the page: they show what the code really does, including what nobody designed. Prefer them to values worked out by reading.

- **Run the real code, with stand-ins only at the edges.** The flow's own code runs as it is. Where it would call a model, a paid service, the network, or act outside the copy, a small stand-in takes its place and does what a real one would at that point. Say in the line under the title that there was one, and on the page what it decided that a real one would have decided, so nobody mistakes a script's choice for the program's.
- **Run it in a throwaway copy outside the repository**: the committed code (or the working tree, if that is what the user wants mapped), with a small project or input made for the purpose. Keep the copy's settings as close to real use as the purpose allows; each change you make (shorter timers, a switch turned on) is listed on the page.
- **Record with `tools/record.py`** in every process the flow runs in, child processes included (an environment variable carries it into them; `references/spec.md` gives the variables). Record the functions your blocks stand for, and those whose lines your steps point to; the recorder keeps their arguments, return values, the line that called them, and line by line the local variables each line set.
- **Show the recorded value in its own form.** A reader takes every value on the page for what the program held. So when the page is built, each value you place is compared with the recording of its run, field order included: one the recorder took is called "as it was in this run", and anything else is labelled at the value by the page itself as put together for this page (recorded values under names or in an order you chose), kept by other means, or written for this page. Place the recorded value itself wherever one exists. Put values together only where the reader needs the combination, and give a value you wrote a note that says what it is and how it was made.
- **Mask before you keep anything.** A recording holds machine paths, the user's home and name, environment variables and possibly secrets. Replace each with a labelled placeholder (`‹project›`, `‹home›`, ...) and give each placeholder its sentence on the page. Then search every file you keep for the user's name, home folder and environment values; nothing may remain.
- **Clean up**: the copy, its processes, temporary folders the code made outside the copy. Check, do not assume.
- **A run that fails to start is an ordinary obstacle.** Read the error and give the copy what it needs (a configuration file, an empty database, a stand-in, a missing setting), then run again. Fall back to the next point only for the parts that still cannot run, and say on the page which parts and why.
- **Without running** (the user declined, `--no-run`, or a part still cannot run after that): take values from the project's tests and fixtures where they exist, else work them out from the code. The page says on its face which values are recorded, taken from tests, or worked out.

## What each block says

A block's panel answers the reader's questions about one step. The viewer fills most of it from the recording once the block is tied to its recorded call; the parts below are what a reader otherwise has to guess, so check that each is there.

- **What it is for**, in one sentence in the reader's words; **when and where it runs** (which process); the code it is, with a link to the line.
- **What starts it**, on the block itself, not only in its panel: the caller, a request, a timer, a command, another program. Readers take block numbers as "each starts the next"; where a step only leaves something behind and a later one is started by something else (a timer that finds rows an earlier step stored), the drawing has to say so.
- **The signature exactly as written in the code**, and for each parameter the value passed in this run and what it means.
- **What it reads besides its parameters** (files, settings, streams, environment): where each is, the line that reads it, and what the function does with it.
- **What it returns, who gets it, and what becomes of it.** When the return value is only counted or printed, say so: readers assume a return value feeds the next step, and often it does not.
- **What it leaves behind**: each file written, line printed, process started, record changed; where it lands, the line that does it, and who reads it later.
- **What it hands on**, arrow by arrow. Readers ask this first, and the answer is often not the return value.
- **Steps**: sentences written from reading the code, each anchored to the line it starts at. The recording decides which ran; a step opens the code with each line's values beside it.

## What each arrow says

The label is the value that travels, and one label names one thing: a value and a part inside it (a model's whole answer and the tool call in it) get different names, or a reader takes one for the other. The arrow ends at the block that holds the value. It carries the value at the step that reads it: something made at one step and read at a later one (a tool's result going back to a model, a file written now and read next round) travels at the later step (`arrives_next` in `references/spec.md`), because a reader who sees a value arrive before it exists stops trusting the rest.

The arrow also says how the value travels: handed on inside one call, written to a file and read back later, or passed to or from another process. It names what carries it (the file, the stream, the command line), the line that sends it and the line that takes it. Name the line, not only its function: the build checks each named line against what ran at that step, and `fmap_check.py` lists the arrows that name no line. Test: for any arrow, could a reader set a breakpoint on both ends from the page alone?

## Values in the form their receiver reads them

For every value, ask who receives it and how they read it, and show it in that form as well as in the form the code holds it.

- A text that a program, a model or a person reads (a prompt, a message, a generated file) is shown as it reads, top to bottom. The builder marks which parts are the program's fixed words (and the constant or line that holds them), which came from an input such as a report or a setting, and which were filled in while it ran.
- A request to a model or a service: also show what the receiver gets, in the order it reads it, where that is knowable (for a model, the rendered request; for an API, the body as sent). Where the receiver's own layout is not public, say so, and link the provider's page that says what is known.
- A command is shown as typed; a file as it lies on disk; a record as stored.

Test: could the reader tell, without the code, which words of this text the program always says, and which came from this run?

## Meanings and marks

- **Every id family, field, parameter, project word and placeholder has its meaning on the page**, written from the code or the project's documents. Note for yourself the file and line you took it from; where the meaning is not known, the page says "not known" and why. `fmap_check.py` lists what has none.
- **Every colour, line style and mark is explained where it is used.** The viewer does this for its own marks. When your spec adds kinds of origin or other marks, give each the sentence the legend shows.

## The sentences you write

The titles, purposes, facts, reasons and reading notes are yours, and a reader relies on each as much as on a value. Three things go wrong in them:

- **Reach.** A sentence about the whole page, a drawing or a block holds for every run on the page, or names the runs where it does not. A way of travel is the one these runs took; where real use differs (a test client standing in for a phone), say both. "Exact", "the same", "every" and "never" hold literally, or say how far. Test: read the sentence against the run that differs most.
- **Evidence.** Where a value came from, which line handled it and what became of it are said as far as the code and the recording show. Where they fit two answers, say the smaller thing, or both.
- **Repetition.** A sentence that repeats what its panel already shows (a reason that lists every step, a fact that quotes a value) makes the reader look for a difference that is not there. Say what the panel cannot: why, and what it means for the reader.

When a reader or the user points at one view (a line they could not follow, a value they could not find), the need behind it holds for every view. Find what in the spec breaks it and fix it there, for every block of that kind; where the cause is in the tools, tell the user.

## Looking at it

`fmap_look.py` chooses every block and every arrow in turn in a real browser, reports what breaks (an arrow through a block, a label that covers an arrow, a chosen block that is not marked, a panel that says a thing twice, a value wider than its box), and takes pictures: the page as it opens, each top drawing, the same with one block chosen, and panels picked at random, each whole. Read the pictures. The tool can tell that a panel opens on a value, not whether it is the value the reader came for; and you find what no tool measures: a crowded corner, a label that says nothing, a panel that opens on a wall of text, a drawing whose order does not match the story.
