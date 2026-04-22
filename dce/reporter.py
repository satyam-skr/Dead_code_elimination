"""
dce/reporter.py  —  Stage 5b: Report Generator
================================================
Responsibility
--------------
Format and output a human-readable Dead Code Elimination report combining
information from all previous pipeline stages.

The report covers:
  - Summary statistics (total functions, live, dead, % reduction)
  - List of dead functions with file location and reason
  - List of live functions (for verification)
  - Call graph visualization (text)
  - Unused imports
  - Optimization statistics (lines removed)
"""

import textwrap
from dataclasses import dataclass, field
from typing import List, Optional

from .ast_analyzer import AnalysisResult
from .call_graph import CallGraph
from .reachability import ReachabilityResult
from .optimizer import OptimizationResult


# ---------------------------------------------------------------------------
# ANSI colors — used when outputting to a terminal
# ---------------------------------------------------------------------------

class _Colors:
    RED    = "\033[91m"
    GREEN  = "\033[92m"
    YELLOW = "\033[93m"
    BLUE   = "\033[94m"
    BOLD   = "\033[1m"
    RESET  = "\033[0m"

def _c(text: str, color: str, use_color: bool = True) -> str:
    if not use_color:
        return text
    return f"{color}{text}{_Colors.RESET}"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_report(
    filename: str,
    analysis: AnalysisResult,
    cg: CallGraph,
    reach: ReachabilityResult,
    opt: Optional[OptimizationResult] = None,
    color: bool = True,
) -> str:
    """
    Build and return the full DCE report as a string.

    Parameters
    ----------
    filename : The source file that was analyzed.
    analysis : AnalysisResult from the AST analyzer.
    cg       : CallGraph.
    reach    : ReachabilityResult.
    opt      : OptimizationResult (optional — if optimization was run).
    color    : Whether to include ANSI color codes.

    Returns
    -------
    A multi-line string report ready to print or write to a file.
    """
    lines: List[str] = []
    W = 62  # report width

    def hr(char="═"):
        lines.append(char * W)

    def section(title: str):
        lines.append("")
        hr()
        lines.append(f"  {_c(title, _Colors.BOLD, color)}")
        hr("─")

    # ----------------------------------------------------------------
    # Header
    # ----------------------------------------------------------------
    hr()
    lines.append(
        f"  {_c('Dead Code Elimination Report', _Colors.BOLD, color)}"
    )
    lines.append(f"  File: {filename}")
    hr()

    # ----------------------------------------------------------------
    # Summary
    # ----------------------------------------------------------------
    section("SUMMARY")
    total   = len(analysis.functions)
    live    = len(reach.live_functions)
    dead    = len(reach.dead_functions)
    pct     = 100.0 * dead / total if total else 0.0

    lines.append(f"  Total functions  : {total}")
    lines.append(
        f"  Live functions   : {_c(str(live), _Colors.GREEN, color)}"
    )
    lines.append(
        f"  Dead functions   : {_c(str(dead), _Colors.RED,   color)}"
    )
    lines.append(f"  Dead percentage  : {pct:.1f}%")

    if opt:
        lines.append(f"  Original lines   : {opt.original_lines}")
        lines.append(f"  Cleaned lines    : {opt.cleaned_lines}")
        lines.append(
            f"  Lines saved      : {_c(str(opt.lines_saved), _Colors.GREEN, color)}"
            f"  ({opt.reduction_pct:.1f}% reduction)"
        )

    # ----------------------------------------------------------------
    # Entry points
    # ----------------------------------------------------------------
    section("ENTRY POINTS (roots of reachability)")
    if cg.entry_points:
        for ep in sorted(cg.entry_points):
            lines.append(f"  ➤  {ep}")
    else:
        lines.append("  (none detected — no module-level calls or 'main')")

    # ----------------------------------------------------------------
    # Dead functions
    # ----------------------------------------------------------------
    section("DEAD FUNCTIONS (safe to remove)")
    if reach.dead_functions:
        for fn_name in sorted(reach.dead_functions):
            fn_info = analysis.functions.get(fn_name)
            loc = f"line {fn_info.lineno}" if fn_info else "?"
            reason = _dead_reason(fn_name, fn_info, cg)
            lines.append(
                f"  {_c('✗', _Colors.RED, color)}  {fn_name:<30}  [{loc}]"
            )
            lines.append(
                f"     {_c('Reason:', _Colors.YELLOW, color)} {reason}"
            )
    else:
        lines.append(f"  {_c('No dead code found.', _Colors.GREEN, color)}")

    # ----------------------------------------------------------------
    # Live functions
    # ----------------------------------------------------------------
    section("LIVE FUNCTIONS (reachable)")
    for fn_name in sorted(reach.live_functions):
        fn_info = analysis.functions.get(fn_name)
        loc = f"line {fn_info.lineno}" if fn_info else "?"
        depth = reach.bfs_levels.get(fn_name, "")
        depth_str = f"  depth={depth}" if depth != "" else ""
        recursive_tag = (
            f"  {_c('[recursive]', _Colors.YELLOW, color)}"
            if fn_info and fn_info.is_recursive else ""
        )
        lines.append(
            f"  {_c('✓', _Colors.GREEN, color)}  {fn_name:<30}  "
            f"[{loc}]{depth_str}{recursive_tag}"
        )

    # ----------------------------------------------------------------
    # Call graph (text)
    # ----------------------------------------------------------------
    section("CALL GRAPH")
    for fn_name in sorted(cg.edges.keys()):
        local_callees  = sorted(cg.edges[fn_name])
        ext_callees    = sorted(cg.external_calls.get(fn_name, set()))
        is_dead = fn_name in reach.dead_functions
        label_color = _Colors.RED if is_dead else _Colors.GREEN
        prefix = _c(fn_name, label_color, color)
        all_calls = (
            [_c(c, _Colors.GREEN, color) for c in local_callees] +
            [_c(f"[{c}]", _Colors.BLUE, color) for c in ext_callees]
        )
        call_str = ", ".join(all_calls) if all_calls else "—"
        lines.append(f"  {prefix}  →  {call_str}")

    # ----------------------------------------------------------------
    # Unused imports
    # ----------------------------------------------------------------
    section("UNUSED IMPORTS")
    unused_imports = [
        imp for imp in analysis.imports
        if not any(
            name in (
                # name is "used" if any live function calls something by
                # that name, or it appears in module-level code
                analysis.module_level_names
            )
            for name in imp.names
        )
    ]
    if unused_imports:
        for imp in unused_imports:
            names_str = ", ".join(imp.names)
            lines.append(
                f"  {_c('✗', _Colors.YELLOW, color)}  "
                f"from {imp.module} import {names_str}  [line {imp.lineno}]"
            )
    else:
        lines.append("  All imports appear to be used.")

    # ----------------------------------------------------------------
    # Footer
    # ----------------------------------------------------------------
    lines.append("")
    hr()
    lines.append(
        f"  {_c('DCE analysis complete.', _Colors.BOLD, color)}"
    )
    hr()

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _dead_reason(fn_name: str, fn_info, cg: CallGraph) -> str:
    """Produce a one-line human-readable reason why a function is dead."""
    if fn_info is None:
        return "Not reachable from any entry point."
    if not fn_info.is_method:
        return "Never called from any reachable code path."
    # It's a method — check if class is reachable
    class_name = fn_info.parent_class or fn_name.split(".")[0]
    return (
        f"Method of class '{class_name}'; "
        "class or method never called from reachable code."
    )


def save_report(report: str, path: str) -> None:
    """Write the report (without ANSI codes) to a text file."""
    import re
    clean = re.sub(r"\033\[[0-9;]*m", "", report)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(clean)


def save_cleaned_source(opt: OptimizationResult, path: str) -> None:
    """Write the cleaned Python source to a file."""
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(opt.cleaned_source)