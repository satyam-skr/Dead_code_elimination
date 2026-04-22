# `dce/reporter.py` (Stage 5b)

## Purpose

Build a readable report that explains what the analysis found.

## Report sections

- Summary counts (total/live/dead)
- Entry points
- Dead functions with line and reason
- Live functions
- Text call graph
- Unused imports
- Optimization stats (if enabled)

## Color support

ANSI colors are optional. `--no-color` in CLI disables them.

## Helper functions

- `_dead_reason(...)`: gives one-line reason for dead status.
- `save_report(...)`: strips ANSI before writing to text file.
- `save_cleaned_source(...)`: writes cleaned Python file.

## Beginner tip

The reporter does not run analysis. It formats outputs from earlier stages into something humans can trust and review.
