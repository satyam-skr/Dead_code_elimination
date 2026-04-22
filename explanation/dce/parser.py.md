# `dce/parser.py` (Stage 1)

## Purpose

Convert raw Python source code into an Abstract Syntax Tree (AST).

## Key idea

A compiler should not keep re-reading raw text. It should parse once and pass structured data to later stages.

## Important pieces

- `ParseResult` dataclass:
  - `tree`: parsed `ast.Module`
  - `source_code`: original text
  - `filename`: file path / label
- `parse_file(path)`: reads file and forwards to `parse_source`.
- `parse_source(source, filename)`: calls `ast.parse` and `ast.fix_missing_locations`.
- `dump_ast(result)`: debug helper that pretty-prints AST structure.

## Why `ast.fix_missing_locations` matters

Later stages may rely on line numbers (`lineno`, `end_lineno`). This call makes location metadata consistent.

## Beginner tip

If this stage fails with `SyntaxError`, the rest of the pipeline cannot run. Parsing is the foundation.
