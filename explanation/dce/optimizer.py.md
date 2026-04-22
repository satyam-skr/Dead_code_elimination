# `dce/optimizer.py` (Stage 5a)

## Purpose

Remove dead function definitions from AST, then unparse into cleaned Python code.

## Key class

`_DeadCodeRemover(ast.NodeTransformer)`

- Returns node unchanged to keep it.
- Returns `None` to delete that function node.

## Removal decision rules

A function is removed only if it is in the dead set and does not hit safety guards.

Safety guards include:

- Never remove dunder methods (`__init__`, etc.).
- Keep methods if their class has any live methods (conservative class safety).
- Keep functions with conservative decorators:
  - `@property`
  - `@staticmethod`
  - `@classmethod`
  - `@abstractmethod`
  - `@override`

## `optimize(...)` workflow

1. Compute set of live classes.
2. Deep-copy original AST.
3. Run transformer.
4. `ast.fix_missing_locations`.
5. `ast.unparse` back to source.
6. Add generated header comment.
7. Re-parse output for syntax validation.
8. Return `OptimizationResult` with line stats and removed functions.

## Beginner tip

This is where analysis becomes code transformation.
