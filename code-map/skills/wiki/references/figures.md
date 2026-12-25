# Figures

For a page whose picture is of the thing itself (`pages.md` §Pictures, tables and charts).

Some things are neither steps nor boxes: where the symbols of a formula sit on the part, the areas of a page a parser reads, how a screen is laid out. Show the project's own picture first: a figure in its documents, a plot or drawing the program itself writes, a screenshot of it running. Link it where it lives.

When there is none, draw a figure: an SVG file in `figures/` beside `diagrams/`, shown as a diagram's image is, `![The areas of a label](../figures/label-areas.svg)`.

- **It shows the thing, not the code**, so it stays true when the code is refactored. Every label is a name the page uses: a symbol of the formula beside it, a field, an area, each placed as the code or its documents define it. What you know of the subject but this project does not say is not drawn (rule 1: every claim is traceable).
- **A few plain shapes**, with "not to scale" under it when it is not. The file starts `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 <width> <height>">`, no wider than a Markdown column, and holds only shapes and text.
- **Shapes carry a class and never a colour**; `render` writes the look into the file, so every figure is drawn like the diagrams:

  | Class | For |
  |---|---|
  | `part`, `part2`, `part3` | the things shown, one class for each kind |
  | `key` | the one thing to notice: on a shape, a line or a text |
  | `line`, `arrow`, `dim` | an outline; a pointer; a dimension line, tipped at both ends |
  | `axis`, `ghost` | a centre line; what is hidden, left out or ignored |
  | `sym`, `quiet`, `title` | on text: a formula's symbol; a remark; a heading |

- `render` fails on a figure that is not well-formed, and the lint warns about one no page shows. Look at its PNG as you would a diagram's.
