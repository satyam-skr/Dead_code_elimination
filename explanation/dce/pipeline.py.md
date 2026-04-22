# `dce/pipeline.py` (Orchestrator)

## Purpose

Connect all stages in the right order and expose one simple function: `run_dce(...)`.

## Main data class

`DCEResult` stores everything from all stages:

- parse result
- analysis facts
- call graph
- reachability result
- optimization result (optional)
- final report string

It also has convenience properties like `dead_functions`, `live_functions`, and `cleaned_source`.

## Stage order inside `run_dce`

1. Parse source/file.
2. Analyze AST.
3. Build call graph.
4. Run reachability.
5. Run optimizer (optional).
6. Generate report.

## Why this file is important

It guarantees stage ordering and clean data handoff, so CLI/tests can call one API instead of manually wiring all modules.

## Beginner tip

If you want to understand complete tool flow quickly, start here.
