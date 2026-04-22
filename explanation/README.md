# Dead Code Elimination Project Explanations (Beginner Friendly)

This folder explains every important file and folder in the project in simple language.

## How to use these notes

1. Start with `project_folders.md` to understand the overall layout.
2. Read `root/dce.py.md` to understand how a user runs the tool.
3. Read the files in `dce/` in order (they match the pipeline stages).
4. Read `examples/` to see practical sample programs.
5. Read `tests/test_dce.py.md` to learn how behavior is validated.

## Quick pipeline map

- Stage 1: parser
- Stage 2: AST analyzer
- Stage 3: call graph
- Stage 4: reachability
- Stage 5a: optimizer
- Stage 5b: reporter
- Stage 6 (optional): tracer
- Orchestration: pipeline
- CLI entry point: dce.py

## What this project does in one sentence

It finds functions that cannot be reached from real entry points and removes them safely.
