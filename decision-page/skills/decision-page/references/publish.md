# Publishing on an Artifact or as a static file

The local page (`page.py serve <q>`) is the default. Use this file when the user asks for a claude.ai Artifact, when their browser is on another computer than this session, or when the local server cannot run.

## A claude.ai Artifact

Use it when the user asks for one or cannot open the local page, and the Artifact tools are available (Claude Code signed in to claude.ai). It opens on any device, and its comment box has Send to Claude, which brings this session into the thread.

Artifact tools differ between sessions, in their names and in how they split the work. The steps below say what has to happen; your tools' descriptions say how.

1. Read what your Artifact tools say about publishing a page and about its capabilities. The page is already designed: skip guidance on design.
2. Run `page.py build <q> --mode artifact`, with `--document` when your publishing tool asks for a complete HTML document. Fix every error it prints and act on each warning.
3. Publish `page.html` as the Artifact's page, with every picture (images, drawings and demos) as a supporting file under the path the build prints, and give it the capabilities `{db:{}, user:{}, comments:{}}`, with the publish or in the step your tools have for it. Without them the page cannot save answers. The build also lists the archive's round files (`archive/...json`) once earlier rounds exist; publish those too.
4. After the first publish, list the `answers` collection once to confirm the page's store answers. It is empty until the user picks something.

The published page is the `page.html` you built in the task folder; the answers are in the `answers` collection, and earlier rounds in `archive/` (see `page.py history`).

Answers go to the `answers` collection, one document per question id: `choice` (an option id, `"other"`, or `null` after Clear), `other`, `note`, `at` and `by`.

Comments sent with Send to Claude reach this session as notifications; answer each in its thread.

To read back, in one turn: save this round's answers to a file, and read the comment threads. On the first round, list the `answers` collection. After a `page.py mark`, query it for answers with `at` at or after the time `build` prints (`marked_at` in questions.json), so earlier rounds' answers stay out. Have the tool write the file when it can, rather than copying answers out by hand. `page.py read <q> --answers <file>` reads it as saved, or a folder with one file per answer, and stops with an error when it finds no answers it can read; `page.py mark` takes the same `--answers`.

To republish, update the existing Artifact rather than creating a new one, so the stored answers and comments stay with it. Pass only the files that are new or changed; files left out stay published.

## A static file

Use it when the server cannot start or does not outlive your command (some sandboxes forbid opening a port or end background processes), or when the user's browser is on another computer and there are no Artifact tools.

- Build with `page.py build <q> --mode static` and give the user the path of `page.html`. For a user on another computer, add `--inline-images`, which puts everything into that one file, and get the file to them in whatever way this session has; when it has none, say where the file is and that they need to copy it over.
- The page carries its drawings and demos inside it; keep its images next to it. It keeps answers in the browser and has no comments. It offers Download answers.json (ask the user to save it next to `page.html`) and Copy answers (to paste into the chat).
- Read back with `page.py read <q> --answers <the downloaded file>`, or read what the user pasted.
- To republish, rebuild.
