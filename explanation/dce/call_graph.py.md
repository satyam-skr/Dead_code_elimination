# `dce/call_graph.py` (Stage 3)

## Purpose

Convert analyzer facts into a directed call graph.

## Core data structure

`CallGraph` uses adjacency lists:

- `edges[caller] = {local_callee1, local_callee2, ...}`
- `external_calls[caller] = {print, len, json.loads, ...}`

Also stores:

- `entry_points`
- `functions` metadata
- `recursive_fns`

## How graph building works

1. Collect local function names.
2. Build a helper index from simple name to qualified names.
3. For each function call:
   - if resolved to local function(s): add local edge(s)
   - otherwise: mark as external call
4. Compute entry points:
   - module-level calls
   - conventional names (`main`, `run`, etc.)
5. Detect cycles (recursion and mutual recursion) using DFS coloring.

## Why recursion detection matters

Recursive functions can look unusual in simple analysis. Cycle detection explicitly marks them so reports and optimization logic can treat them correctly.

## Beginner tip

This stage creates the graph that reachability traverses in the next step.
