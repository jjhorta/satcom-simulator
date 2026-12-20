#!/bin/sh
# Build the book PDF from the numbered Markdown sources.
# Mirrors the pipeline of the reference book (pandoc + pdflatex); adjusted to
# this directory layout (chapters 03..15, no print/ subfolder yet).
set -e
cd "$(dirname "$0")"

OUT="${1:-sizing-satellite-constellations.pdf}"
FILES="01-frontmatter.md 02-introduction.md $(ls 03-chapter*.md | sort) 99-afterword.md"

pandoc $FILES \
  --metadata-file=00-metadata.yaml \
  --pdf-engine=pdflatex \
  -o "$OUT"

echo "built $OUT"
