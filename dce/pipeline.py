"""
dce/pipeline.py  —  Pipeline Orchestrator
==========================================
Wires together all pipeline stages into a single easy-to-call function.

This is the module equivalent of a compiler's "driver" — it knows the
correct order of passes and passes data between them.
"""

from dataclasses import dataclass, field
from typing import List, Optional, Set

from .parser       import parse_file, parse_source, ParseResult
from .ast_analyzer import analyze, AnalysisResult
from .call_graph   import build_call_graph, CallGraph
from .reachability import analyze_reachability, ReachabilityResult
from .optimizer    import optimize, OptimizationResult
from .reporter     import generate_report


@dataclass
class DCEResult:
    """Complete output from the DCE pipeline."""
    parse_result  : ParseResult
    analysis      : AnalysisResult
    call_graph    : CallGraph
    reachability  : ReachabilityResult
    optimization  : Optional[OptimizationResult]
    report        : str

    @property
    def dead_functions(self) -> Set[str]:
        return self.reachability.dead_functions

    @property
    def live_functions(self) -> Set[str]:
        return self.reachability.live_functions

    @property
    def cleaned_source(self) -> Optional[str]:
        return self.optimization.cleaned_source if self.optimization else None


def run_dce(
    filepath: str = None,
    source: str = None,
    filename: str = "<string>",
    algorithm: str = "dfs",
    optimize_output: bool = True,
    extra_entries: Set[str] = None,
    color: bool = True,
) -> DCEResult:
    """
    Run the complete DCE pipeline on a Python file or source string.

    Parameters
    ----------
    filepath        : Path to a .py file on disk (mutually exclusive with source).
    source          : Python source string (mutually exclusive with filepath).
    filename        : Label used in reports when source is provided.
    algorithm       : "dfs" (default) or "bfs" for reachability traversal.
    optimize_output : If True, run the optimizer to produce cleaned source.
    extra_entries   : Additional function names to treat as live roots.
    color           : Include ANSI colors in the report.

    Returns
    -------
    DCEResult
    """
    if filepath is None and source is None:
        raise ValueError("Provide either 'filepath' or 'source'.")

    # Stage 1: Parse
    if filepath:
        parse_result = parse_file(filepath)
    else:
        parse_result = parse_source(source, filename=filename)

    # Stage 2: Analyze
    analysis = analyze(parse_result)

    # Stage 3: Build call graph
    cg = build_call_graph(analysis)

    # Stage 4: Reachability
    reach = analyze_reachability(cg, algorithm=algorithm, extra_entries=extra_entries)

    # Stage 5a: Optimize (optional)
    opt = optimize(parse_result, reach, analysis) if optimize_output else None

    # Stage 5b: Report
    report = generate_report(
        filename=parse_result.filename,
        analysis=analysis,
        cg=cg,
        reach=reach,
        opt=opt,
        color=color,
    )

    return DCEResult(
        parse_result=parse_result,
        analysis=analysis,
        call_graph=cg,
        reachability=reach,
        optimization=opt,
        report=report,
    )