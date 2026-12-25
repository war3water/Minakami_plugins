# Formulas

For a page that explains a result the code computes. The section that answers the reader gives the result in numbers they can use; the formula stands with the code, in the page's closing section, unless the relation itself is what readers of this project ask about.

A formula the reader has to follow gets its own lines, typeset. A table cell or a sentence keeps only a short relation that reads at a glance (total = net · 1.2); anything with a root, a fraction of products or a chain of factors moves out under the table, and the cell names it and links to it.

- **One `math` block per idea**, in the order the code computes it: a fenced block with the info string `math` and TeX inside. A chain of lines is `\begin{align} … \end{align}` with `&=`, each line ending in its number, `\tag{1}`, `\tag{2}`. GitHub, GitLab, VS Code's built-in preview and the viewer typeset it; any other viewer shows its TeX source, which still reads. Not `$$`, which Markdown mangles where math is not supported.
- **Before it, what it computes and where it comes from**: one sentence on what the block works out, the function it lives in, linked, and the source the code or its documents name for it (a standard and its clause, a paper, a section of the design document), linked. Where they name none, say that the code names no source.
- **Under a block of several lines, how they follow**: a numbered line for each line of the block, under the number the line carries, saying what it is (the monthly rate; the payment). A number under a block points at a `\tag` in it, never at nothing. Where the source gives the reason for a shape the reader would stop at (a root, an exponent, a cap), give it in a few words. The reader sees how one line leads to the next, not a list of equations.
- **After it, a table of its symbols**, `Symbol | What it is | In the example`: each symbol in words with its unit, and its value from the captured run, so the reader can redo the arithmetic. Symbols in prose and tables are plain text (`d_max`, `t_n`). Group symbols that need no explanation on one row; a symbol defined earlier on the page is not defined again.
- **Then the result**, one line with the values the formula gave, and which of them decides the verdict.
- **Only what the code does.** Copy each formula from the function, not from the standard or the design document, and check it against the captured values: a formula that does not reproduce the run's number is wrong. State the constants, floors and branches the code applies in one line under it ("the last payment takes the rounding"). Formulas the reader does not need to follow the result stay in the design document, linked.
- Use the TeX that KaTeX and MathJax both support: `\frac`, `\sqrt`, `\cdot`, subscripts and superscripts, Greek letters, `\min`, `\text{…}`, `\qquad`, `align` with `\tag`. `wiki_browser.py check-viewer` fails on a formula that does not typeset.

````text
**The monthly payment**, in [`payment`](../../src/loans/plan.py), the annuity formula of [Brealey, Myers and Allen, §2.3](sources.md#brealey-myers-allen):

```math
\begin{align}
r &= \frac{R}{12} \tag{1} \\
A &= P \cdot \frac{r}{1 - (1 + r)^{-n}} \tag{2}
\end{align}
```

1. The yearly rate is spread evenly over the months.
2. The payment that brings the balance to zero after the last month: the fraction is the share of the loan paid back each month, interest included.

| Symbol | What it is | In the example |
|---|---|---|
| P, R, n | the loan, the yearly rate, the number of months | 12,000 €, 6 %, **36** |
| r, A | the monthly rate, the payment | 0.5 %, 365.06 € |
````
