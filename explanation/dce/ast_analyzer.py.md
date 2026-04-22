# `dce/ast_analyzer.py` (Stage 2)

## Purpose

Walk the AST and extract facts needed for graph and reachability analysis.

## Output structure

`AnalysisResult` holds:

- `functions`: all discovered function/method definitions
- `imports`: import statements
- `assignments`: top-level assignments
- `entry_calls`: calls seen at module level
- `module_level_names`: names referenced at module level

## Important dataclasses

- `FunctionInfo`: qualified name, line numbers, called names, method/class metadata, decorators, recursion flag placeholder.
- `ImportInfo`: module + imported names + line number.
- `AssignmentInfo`: top-level assignment name + line number.

## Visitor behavior

The `_ASTAnalyzerVisitor` handles:

- `visit_FunctionDef` / `visit_AsyncFunctionDef`: tracks functions and nesting.
- `visit_ClassDef`: tracks class context so methods get names like `Class.method`.
- `visit_Call`: captures callee names.
- `visit_Import` / `visit_ImportFrom`: stores import metadata.
- `visit_Assign` / `visit_AnnAssign`: stores module-level assignments.
- `visit_Name`: stores loaded names for later usage checks.

## Name extraction detail

Calls are simplified to names:

- `foo()` -> `foo`
- `obj.bar()` -> `bar`

This is intentionally simple and conservative; full type inference is out of scope.

## Beginner tip

This stage collects raw facts. It does not decide live/dead itself.
