# Folder-by-Folder Explanation

## `dce/`

This is the main package. It contains all compiler stages and the orchestrator.

- `parser.py`: turns source code into an AST.
- `ast_analyzer.py`: collects facts (functions, calls, imports, assignments).
- `call_graph.py`: builds a function-to-function graph.
- `reachability.py`: marks functions as live or dead.
- `optimizer.py`: removes dead function definitions from the AST.
- `reporter.py`: creates readable reports.
- `tracer.py`: optional runtime validation by instrumentation.
- `pipeline.py`: runs all stages in order.
- `__init__.py`: marks `dce` as a Python package.

## `examples/`

Contains sample Python files used to demonstrate detection quality.

- `example1.py`: simple basic dead code.
- `example2.py`: recursion, classes, nested function cases.
- `example3.py`: call chains and import-use behavior.

## `tests/`

Contains unit and integration-style tests.

- `test_dce.py`: covers parser, analyzer, graph, reachability, optimizer, and edge cases.

## `root` files in the project

- `dce.py`: command-line entry point.

## Auto-generated / tool folders

- `.git/`: git version control metadata.
- `dce/__pycache__/`: Python bytecode cache (`.pyc`) generated at runtime.

You usually do not edit `.git/` and `__pycache__/` manually.
