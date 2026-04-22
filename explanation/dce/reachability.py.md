# `dce/reachability.py` (Stage 4)

## Purpose

Starting from entry points, find all reachable functions (live). Everything else is dead.

## Input and output

Input: `CallGraph`

Output: `ReachabilityResult` with:

- `live_functions`
- `dead_functions`
- optional `bfs_levels`

## Algorithms supported

- DFS (default): iterative stack-based traversal.
- BFS: queue-based traversal, also records distance levels.

Both produce the same live/dead sets; only traversal order differs.

## Safety net: always-live names

`ALWAYS_LIVE_NAMES` includes many dunder methods and framework lifecycle names. These are seeded as live roots because Python/runtime can call them implicitly.

## Why iterative traversal

Using explicit stack/queue avoids recursion-depth limits on large graphs.

## Import analysis note

There is a placeholder import-usage helper. The main report still determines unused imports using analyzer data and module-level names.

## Beginner tip

Reachability is the heart of DCE: no path from an entry point means dead code.
