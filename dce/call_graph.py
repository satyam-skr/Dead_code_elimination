"""
dce/call_graph.py  —  Stage 3: Call Graph Builder
===================================================
Responsibility
--------------
Convert the raw facts from the AST analyzer into a *directed call graph*:
a data structure where each node is a function and each directed edge means
"function A calls function B".

What is a Call Graph?
---------------------
A call graph is a directed graph G = (V, E) where:
  - V = set of all function names known to us
  - E = { (caller, callee) | caller invokes callee }

Example:
    def main():
        process()
        log("done")

    def process():
        validate()

    def validate(): ...
    def unused(): ...

    main()   ← module-level entry call

Call graph edges:
    main → process
    main → log        (unresolved — not a local function; treated as external)
    process → validate

Reachable from entry point `main`:  {main, process, validate}
Dead:                                {unused}

Data structure choice: adjacency list
--------------------------------------
We use a dict[str, set[str]]:  { caller_name: {callee_name, ...} }
This is O(1) lookup for any caller's outgoing edges, which is what DFS needs.

We also detect self-recursion and mutual recursion during graph construction.
"""

from dataclasses import dataclass, field
from typing import Dict, Optional, Set

from .ast_analyzer import AnalysisResult, FunctionInfo


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class CallGraph:
    """
    The complete call graph for a Python module.

    Attributes
    ----------
    edges         : Adjacency list.  edges[A] = {B, C} means A calls B and C.
                    Only includes edges where BOTH caller and callee are known
                    local functions.
    external_calls: Edges to names that aren't defined locally (library calls,
                    builtins, etc.).  Stored for reporting, not for reachability.
    entry_points  : Functions that are "roots" of reachability — either called
                    at module level or named `main` / `__main__`.
    functions     : The full FunctionInfo dict from the analyzer (reference).
    recursive_fns : Set of function names that call themselves (directly or
                    indirectly via a cycle).
    """
    edges: Dict[str, Set[str]] = field(default_factory=dict)
    external_calls: Dict[str, Set[str]] = field(default_factory=dict)
    entry_points: Set[str] = field(default_factory=set)
    functions: Dict[str, FunctionInfo] = field(default_factory=dict)
    recursive_fns: Set[str] = field(default_factory=set)


# ---------------------------------------------------------------------------
# Builder
# ---------------------------------------------------------------------------

def build_call_graph(analysis: AnalysisResult) -> CallGraph:
    """
    Construct a CallGraph from an AnalysisResult.

    Algorithm
    ---------
    1. Collect all locally-defined function names into a set `local_names`.
    2. For each function F and each name N in F.calls:
         - If N in local_names → add edge F → N (local call).
         - Else              → record as external call.
    3. Determine entry points:
         - Any name in analysis.entry_calls that resolves to a local function.
         - Functions named "main" or "__init_subclass__" etc. are also roots.
         - If the module defines a `if __name__ == "__main__":` block, the
           calls inside it are entry points (handled via entry_calls).
    4. Detect recursion via a cycle-detection DFS.

    Parameters
    ----------
    analysis : AnalysisResult from ast_analyzer.analyze()

    Returns
    -------
    CallGraph ready for the reachability engine.
    """
    cg = CallGraph(functions=analysis.functions)

    # Step 0: Build a lookup of all locally-defined function SIMPLE names
    # (unqualified, e.g. "validate" even if stored as "MyClass.validate").
    local_fns = set(analysis.functions.keys())

    # Also build a reverse index: simple name → qualified name(s).
    # If "validate" appears as a call, it might match "MyClass.validate".
    simple_to_qualified: Dict[str, Set[str]] = {}
    for qname in local_fns:
        simple = qname.split(".")[-1]
        simple_to_qualified.setdefault(simple, set()).add(qname)

    # Step 1: Initialise empty edge sets for every known function.
    for fn_name in local_fns:
        cg.edges[fn_name] = set()
        cg.external_calls[fn_name] = set()

    # Step 2: Fill edges by iterating over each function's call set.
    for fn_name, fn_info in analysis.functions.items():
        for callee_name in fn_info.calls:
            resolved = _resolve(callee_name, local_fns, simple_to_qualified)
            if resolved:
                for r in resolved:
                    cg.edges[fn_name].add(r)
            else:
                cg.external_calls[fn_name].add(callee_name)

    # Step 3: Determine entry points.
    #
    # Rule A: module-level calls that name a local function.
    for call_name in analysis.entry_calls:
        resolved = _resolve(call_name, local_fns, simple_to_qualified)
        if resolved:
            cg.entry_points.update(resolved)

    # Rule B: conventional entry-point names are always considered live.
    CONVENTIONAL_ENTRIES = {"main", "__main__", "run", "setup", "teardown"}
    for name in CONVENTIONAL_ENTRIES:
        if name in local_fns:
            cg.entry_points.add(name)
        # Also check qualified names like "MyClass.main"
        for qname in local_fns:
            if qname.split(".")[-1] == name:
                cg.entry_points.add(qname)

    # Rule C: If __name__ == "__main__" is the entry, the calls inside it
    # are already captured in analysis.entry_calls by the analyzer.

    # Step 4: Detect recursive functions.
    _detect_recursion(cg)

    return cg


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _resolve(
    name: str,
    local_fns: Set[str],
    simple_to_qualified: Dict[str, Set[str]],
) -> Set[str]:
    """
    Try to match a bare call name to one or more qualified local function names.

    Resolution order
    ----------------
    1. Exact match in local_fns (covers already-qualified names).
    2. Simple-name lookup in simple_to_qualified.

    Returns empty set if the name cannot be resolved to any local function.
    """
    # Exact match first (e.g. call name is already "MyClass.my_method")
    if name in local_fns:
        return {name}
    # Simple-name match (e.g. "validate" → "MyClass.validate")
    if name in simple_to_qualified:
        return simple_to_qualified[name]
    return set()


def _detect_recursion(cg: CallGraph) -> None:
    """
    Find all functions involved in a call cycle (direct or indirect recursion).

    Algorithm: DFS with a "grey" (in-progress) set.
      - White  = not visited
      - Grey   = on the current DFS path (if we see a grey node, it's a cycle)
      - Black  = fully explored

    Any node that reaches itself via the grey path is recursive.
    We mark ALL functions in such a cycle as recursive (mutual recursion).
    """
    WHITE, GREY, BLACK = 0, 1, 2
    color: Dict[str, int] = {fn: WHITE for fn in cg.edges}
    path: list = []  # current DFS path

    def dfs(node: str) -> bool:
        """Returns True if a cycle was detected from this node."""
        color[node] = GREY
        path.append(node)
        found_cycle = False
        for neighbor in cg.edges.get(node, set()):
            if color.get(neighbor) == GREY:
                # Found a back-edge → cycle
                # Mark everything in the cycle path as recursive
                idx = path.index(neighbor)
                for fn in path[idx:]:
                    cg.recursive_fns.add(fn)
                    if fn in cg.functions:
                        cg.functions[fn].is_recursive = True
                found_cycle = True
            elif color.get(neighbor) == WHITE:
                if dfs(neighbor):
                    found_cycle = True
        path.pop()
        color[node] = BLACK
        return found_cycle

    for fn in list(cg.edges.keys()):
        if color[fn] == WHITE:
            dfs(fn)


# ---------------------------------------------------------------------------
# Debug / display
# ---------------------------------------------------------------------------

def render_graph(cg: CallGraph) -> str:
    """
    Return a simple text rendering of the call graph.

    Example output
    --------------
    Call Graph:
      main → process, log_result
      process → validate
      validate → (no local calls)
      unused → (no local calls)
    Entry points: {main}
    Recursive   : set()
    """
    lines = ["Call Graph:"]
    for fn_name in sorted(cg.edges.keys()):
        targets = sorted(cg.edges[fn_name])
        ext = sorted(cg.external_calls.get(fn_name, set()))
        call_str = ", ".join(targets) if targets else ""
        ext_str  = ", ".join(f"[ext]{e}" for e in ext) if ext else ""
        all_calls = ", ".join(filter(None, [call_str, ext_str])) or "(no calls)"
        lines.append(f"  {fn_name} → {all_calls}")
    lines.append(f"Entry points : {sorted(cg.entry_points)}")
    lines.append(f"Recursive    : {sorted(cg.recursive_fns)}")
    return "\n".join(lines)