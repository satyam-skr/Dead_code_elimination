# `tests/test_dce.py`

## Purpose

Validate correctness of each stage and important edge cases.

## Structure

The file is grouped by stage:

- Parser tests
- AST analyzer tests
- Call graph tests
- Reachability tests
- Optimizer tests
- Edge case tests

## Useful helpers

- `dce(source, **kwargs)`: run full pipeline quickly.
- `dead(source, **kwargs)`: directly get dead set.
- `live(source, **kwargs)`: directly get live set.

These helpers make tests concise and readable.

## What behavior is validated

- Syntax handling and AST parsing.
- Function/call/import extraction.
- Edge creation and recursion detection.
- DFS and BFS reachability.
- Dunder preservation and extra entry support.
- Cleaned source validity and dead function removal.

## Extra utility

`run_all_tests()` lets tests run without pytest, useful for quick local checks.

## Beginner tip

If you are unsure how a module should behave, test cases in this file are your best executable specification.
