# `examples/example3.py`

## What this example teaches

- Multi-hop live call chains.
- Entire dead call chains.
- Import usage and potentially unused imports.

## Live chain

`main -> fetch_data -> parse_json`

and `main -> extract_fields -> format_result`

## Dead chain

`dead_root -> dead_child -> dead_leaf`

Because nobody calls `dead_root` from entry points, all functions in this chain are dead.

## Import insight

`json` is used in live code (`parse_json`).

Some imports are only used in dead functions, which helps demonstrate unused import reporting.

## Beginner tip

This is a realistic example showing why dead code elimination and import cleanup often go together.
