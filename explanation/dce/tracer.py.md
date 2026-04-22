# `dce/tracer.py` (Optional Stage 6)

## Purpose

Validate static results by actually running instrumented code and comparing runtime calls with static live/dead sets.

## How instrumentation works

`_TraceInserter(ast.NodeTransformer)` adds two things:

- module import: `import os as _dce_os`
- first statement of each function body:
  - `_dce_os.write(2, b"DCE_TRACE:<qualified_name>\\n")`

Writing to stderr keeps trace separate from normal program output.

## `run_trace(...)` steps

1. Deep-copy original AST.
2. Inject tracing nodes.
3. Unparse and write to temporary file.
4. Execute temp file with subprocess.
5. Parse stderr trace lines.
6. Compare static and dynamic sets.

## Trace categories

- `confirmed_dead`: static dead and runtime uncalled.
- `false_positives`: static dead but runtime called.
- `confirmed_live`: static live and runtime called.
- `missed_live`: static live but runtime uncalled in this run.

## Safety/limits

- Program executes for real, so side effects can happen.
- Coverage depends on provided inputs.
- Timeout protects against hung programs.

## Beginner tip

Dynamic tracing is a validator, not a replacement for static analysis.
