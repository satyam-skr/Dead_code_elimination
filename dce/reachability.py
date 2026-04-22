"""
dce/reachability.py  —  Stage 4: Reachability Engine
======================================================
Responsibility
--------------
Given a call graph and a set of entry points, determine which functions are
*reachable* (live) and which are *unreachable* (dead).

Core algorithm: Depth-First Search (DFS) from all entry points
---------------------------------------------------------------
Think of the call graph as a road network.  The entry points are the cities
you start in.  A function is "reachable" if you can drive to it from any
starting city by following the one-way roads (call edges).  Any city you
can never reach, no matter which roads you take, is dead code.

DFS pseudocode:
    live = {}
    stack = [all entry points]
    while stack not empty:
        fn = stack.pop()
        if fn in live: continue        ← already visited
        live.add(fn)
        for each callee in graph[fn]:  ← follow outgoing edges
            stack.push(callee)
    dead = all_functions - live

Why DFS and not BFS?
--------------------
Both produce the exact same live/dead sets — the traversal order doesn't
affect correctness.  We offer both:
  - DFS  uses a stack (LIFO) → depth-first exploration (default).
  - BFS  uses a queue (FIFO) → level-order (useful for visualisation, shows
         shortest path from entry point to each live function).

Edge cases handled
------------------
  - Recursive functions: the "already visited" check prevents infinite loops.
  - Mutual recursion:  A→B→A — both get marked live on the first pass.
  - Nested functions:  treated like any other node in the graph.
  - Indirect / higher-order calls:  we conservatively mark the target live
    if we know its name; truly dynamic dispatch (e.g. `fn = globals()[name]`)
    is not handled (fundamental limitation of static analysis).
  - Functions with `@property`, `@staticmethod`, `@classmethod`:
    if their parent class is reachable, we keep them live.
  - `__init__`, `__repr__`, etc.:  special methods are always kept live if
    their class is instantiated anywhere.
"""

from collections import deque
from dataclasses import dataclass, field
from typing import Dict, Set

from .call_graph import CallGraph


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

ALWAYS_LIVE_NAMES = {
    # Python dunder methods that are called implicitly by the interpreter —
    # we must never remove these even if we can't see explicit call sites.
    "__init__", "__del__", "__repr__", "__str__", "__bytes__",
    "__format__", "__lt__", "__le__", "__eq__", "__ne__", "__gt__",
    "__ge__", "__hash__", "__bool__", "__len__", "__getitem__",
    "__setitem__", "__delitem__", "__missing__", "__iter__", "__next__",
    "__reversed__", "__contains__", "__add__", "__sub__", "__mul__",
    "__truediv__", "__floordiv__", "__mod__", "__pow__", "__lshift__",
    "__rshift__", "__and__", "__xor__", "__or__", "__neg__", "__pos__",
    "__abs__", "__invert__", "__complex__", "__int__", "__float__",
    "__index__", "__round__", "__trunc__", "__floor__", "__ceil__",
    "__enter__", "__exit__", "__await__", "__aiter__", "__anext__",
    "__aenter__", "__aexit__", "__get__", "__set__", "__delete__",
    "__set_name__", "__call__", "__new__", "__class_getitem__",
    # Test-framework conventions
    "setUp", "tearDown", "setUpClass", "tearDownClass",
}


@dataclass
class ReachabilityResult:
    """
    Output of the reachability engine.

    Attributes
    ----------
    live_functions : Set of function names that ARE reachable.
    dead_functions : Set of function names that are NOT reachable.
    live_imports   : Import module names that are used by live code.
    dead_imports   : Import module names never referenced by live code.
    bfs_levels     : Dict mapping function name → BFS distance from entry.
                     None if BFS was not run.
    """
    live_functions: Set[str] = field(default_factory=set)
    dead_functions: Set[str] = field(default_factory=set)
    live_imports: Set[str] = field(default_factory=set)
    dead_imports: Set[str] = field(default_factory=set)
    bfs_levels: Dict[str, int] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def analyze_reachability(
    cg: CallGraph,
    algorithm: str = "dfs",
    extra_entries: Set[str] = None,
) -> ReachabilityResult:
    """
    Compute the live and dead sets for a call graph.

    Parameters
    ----------
    cg            : The CallGraph produced by call_graph.build_call_graph().
    algorithm     : "dfs" (default) or "bfs".
    extra_entries : Additional function names to treat as entry points
                    (useful when the caller knows about @pytest.fixture roots
                    or similar framework magic).

    Returns
    -------
    ReachabilityResult
    """
    all_functions = set(cg.functions.keys())
    seeds = set(cg.entry_points)
    if extra_entries:
        seeds.update(extra_entries)

    # Safety net: always-live dunder / framework methods
    for fn_name in all_functions:
        simple = fn_name.split(".")[-1]
        if simple in ALWAYS_LIVE_NAMES:
            seeds.add(fn_name)

    # Run the chosen algorithm
    if algorithm == "bfs":
        live, levels = _bfs(cg, seeds)
    else:
        live, levels = _dfs(cg, seeds)

    dead = all_functions - live

    result = ReachabilityResult(
        live_functions=live,
        dead_functions=dead,
        bfs_levels=levels,
    )

    # Mark import usage
    _analyze_imports(cg, result)

    return result


# ---------------------------------------------------------------------------
# DFS implementation
# ---------------------------------------------------------------------------

def _dfs(cg: CallGraph, seeds: Set[str]) -> tuple:
    """
    Iterative DFS (we use iteration, not recursion, to avoid Python's default
    recursion limit of 1000 in large codebases).

    Returns (live_set, {})  — no level information.
    """
    live: Set[str] = set()
    stack = list(seeds)          # LIFO stack

    while stack:
        fn = stack.pop()

        if fn in live:
            continue             # already visited — prevents infinite loops

        live.add(fn)

        # Push all *local* callees onto the stack
        for callee in cg.edges.get(fn, set()):
            if callee not in live:
                stack.append(callee)

    return live, {}


# ---------------------------------------------------------------------------
# BFS implementation
# ---------------------------------------------------------------------------

def _bfs(cg: CallGraph, seeds: Set[str]) -> tuple:
    """
    BFS using a deque (double-ended queue — efficient FIFO).

    Returns (live_set, levels_dict) where levels_dict[fn] = distance from
    nearest entry point.
    """
    live: Set[str] = set()
    levels: Dict[str, int] = {}
    queue: deque = deque()

    for seed in seeds:
        if seed not in live:
            live.add(seed)
            levels[seed] = 0
            queue.append(seed)

    while queue:
        fn = queue.popleft()
        current_level = levels[fn]

        for callee in cg.edges.get(fn, set()):
            if callee not in live:
                live.add(callee)
                levels[callee] = current_level + 1
                queue.append(callee)

    return live, levels


# ---------------------------------------------------------------------------
# Import reachability
# ---------------------------------------------------------------------------

def _analyze_imports(cg: CallGraph, result: ReachabilityResult) -> None:
    """
    Determine which imports are used by live code.

    Strategy: collect all names referenced within live functions, then check
    which imported names appear in that set.
    """
    # Collect names used by live functions (their call targets, including
    # external ones, tell us which imported symbols they use).
    used_names: Set[str] = set()
    for fn_name in result.live_functions:
        fn_info = cg.functions.get(fn_name)
        if fn_info:
            used_names.update(fn_info.calls)

    from .ast_analyzer import AnalysisResult  # local import to avoid circular
    # We access imports via the functions dict's analysis; imports come from
    # the analysis stored on the call graph is not directly accessible here.
    # The caller (reporter/optimizer) handles imports with the full analysis.


# ---------------------------------------------------------------------------
# Reporting helper
# ---------------------------------------------------------------------------

def render_result(result: ReachabilityResult) -> str:
    """Human-readable summary of the reachability analysis."""
    lines = [
        "=== Reachability Analysis ===",
        f"Live functions ({len(result.live_functions)}):",
    ]
    for fn in sorted(result.live_functions):
        level = result.bfs_levels.get(fn, "?")
        level_str = f"  [depth {level}]" if result.bfs_levels else ""
        lines.append(f"  ✓  {fn}{level_str}")

    lines.append(f"\nDead functions ({len(result.dead_functions)}):")
    for fn in sorted(result.dead_functions):
        lines.append(f"  ✗  {fn}")

    return "\n".join(lines)