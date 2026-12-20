# Sizing Satellite Constellations — book sources

Companion book to ConstellaSim. Decisions and the chapter plan live in
`../plans/2026-12-20-book-examples.md` (workspace repo).

## Layout

| Path | What it is |
|---|---|
| `00-metadata.yaml` | pandoc metadata + LaTeX header (style copied from *The Cosmic Caravel*) |
| `01-frontmatter.md`, `02-introduction.md` | front matter and introduction |
| `03-chapter1.md` … `15-chapter13.md` | one file per chapter, numbered to match the build |
| `99-afterword.md` | afterword |
| `images/` | figures actually used (committed via the `.gitignore` exception) |
| `examples/chNN/cmd.sh` | the exact command(s) behind every figure/table in that chapter |
| `carl/chNN.md` | REAL captured CARL sessions for the "Ask CARL" boxes |

## Rules (non-negotiable)

1. **No invented numbers.** Every figure/table comes from a run whose exact
   command is in `examples/chNN/cmd.sh`, with the repo commit hash recorded.
2. **No invented CARL answers.** Each `Ask CARL` answer is a real captured
   session stored in `carl/chNN.md`.
3. **A figure only enters the book after its command ran end-to-end** and the
   output was inspected.
4. Reproducibility: fixed seeds (`--seed` for maritime), fixed commands, run
   through `bin/satsim` (which clears the host PYTHONPATH).

## Build

```bash
./build.sh          # PDF via pandoc + pdflatex (needs the same toolchain as the reference book)
```

Generated PDF/EPUB are NOT committed.
