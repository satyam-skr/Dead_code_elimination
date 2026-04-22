"""
dce/tracer.py  —  Optional Stage 6: Dynamic Validator
=======================================================
Responsibility
--------------
Instrument the original source code to LOG every function call at runtime,
execute the instrumented program, then COMPARE the runtime execution trace
with the static DCE results.

This is inspired by Muzeel's approach: use dynamic analysis to VALIDATE
the static dead-code predictions.

Why dynamic validation?
-----------------------
Static analysis is conservative — it may flag a function as "dead" based
on code structure, but dynamic analysis (actually running the program)
can confirm whether that function was truly never invoked during execution.

  - Static says DEAD + Dynamic confirms DEAD → HIGH CONFIDENCE removal
  - Static says DEAD + Dynamic says ALIVE    → FALSE POSITIVE (keep it!)
  - Static says ALIVE + Dynamic says DEAD    → Potential improvement

How it works
------------
1. Parse the target source.
2. Inject a logging call at the START of every function body.
   We do this via ast.NodeTransformer — we don't touch the original file.
3. Write the instrumented code to a temp file.
4. Execute the temp file as a subprocess, capturing its stderr (where our
   log calls write).
5. Parse the log to build the set of functions actually called at runtime.
6. Compare with the static dead/live sets and produce a validation report.

The injected logging call looks like:
    import os as _dce_os
    _dce_os.write(2, b"DCE_TRACE:function_name\n")

We use os.write to stderr to avoid interfering with the program's stdout.
We use the `_dce_` prefix to minimise name collisions.

Limitations
-----------
- Only works for programs that can be executed without side effects.
- Input-dependent paths: functions only called for certain inputs won't
  show up in the trace (false positives are possible).
- Network/DB calls in the program will execute — be careful.
- The program must terminate within the timeout.
"""

import ast
import os
import subprocess
import sys
import tempfile
import textwrap
from dataclasses import dataclass, field
from typing import Dict, List, Set

from .parser import ParseResult
from .reachability import ReachabilityResult


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

TRACE_PREFIX   = "DCE_TRACE:"     # prefix for log lines written to stderr
INJECT_IMPORT  = "_dce_os"        # alias for the injected `import os`
TIMEOUT_SEC    = 30               # max seconds to let the traced program run


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class TraceResult:
    """
    Results of the dynamic tracing run.

    Attributes
    ----------
    runtime_called    : Functions actually called during program execution.
    runtime_not_called: Functions that existed but were never called.
    false_positives   : Static said DEAD but runtime called them.
    confirmed_dead    : Static said DEAD and runtime agrees (never called).
    confirmed_live    : Static said LIVE and runtime agrees (was called).
    missed_live       : Static said LIVE but runtime never called them
                        (input-dependent — not necessarily wrong).
    """
    runtime_called: Set[str] = field(default_factory=set)
    runtime_not_called: Set[str] = field(default_factory=set)
    false_positives: Set[str] = field(default_factory=set)
    confirmed_dead: Set[str] = field(default_factory=set)
    confirmed_live: Set[str] = field(default_factory=set)
    missed_live: Set[str] = field(default_factory=set)
    execution_error: str = ""


# ---------------------------------------------------------------------------
# AST Instrumenter
# ---------------------------------------------------------------------------

class _TraceInserter(ast.NodeTransformer):
    """
    Injects a trace call at the top of each function body.

    Injected code (as AST):
        _dce_os.write(2, b"DCE_TRACE:<qualified_name>\n")

    We represent this in AST form so we can insert it cleanly without
    string manipulation.
    """

    def __init__(self) -> None:
        self._class_stack: List[str] = []
        self._function_stack: List[str] = []

    def visit_Module(self, node: ast.Module) -> ast.Module:
        """Prepend `import os as _dce_os` to the module."""
        import_node = ast.parse(f"import os as {INJECT_IMPORT}").body[0]
        ast.fix_missing_locations(import_node)
        node.body.insert(0, import_node)
        self.generic_visit(node)
        return node

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        self._class_stack.append(node.name)
        result = self.generic_visit(node)
        self._class_stack.pop()
        return result

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        return self._instrument(node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def _instrument(self, node) -> ast.AST:
        """Insert the trace call as the first statement in the function."""
        if self._class_stack:
            qualified = f"{self._class_stack[-1]}.{node.name}"
        elif self._function_stack:
            qualified = f"{'.'.join(self._function_stack)}.{node.name}"
        else:
            qualified = node.name

        # Build: _dce_os.write(2, b"DCE_TRACE:<name>\n")
        trace_bytes = f"{TRACE_PREFIX}{qualified}\n".encode()
        trace_call = ast.Expr(
            value=ast.Call(
                func=ast.Attribute(
                    value=ast.Name(id=INJECT_IMPORT, ctx=ast.Load()),
                    attr="write",
                    ctx=ast.Load(),
                ),
                args=[
                    ast.Constant(value=2),        # stderr file descriptor
                    ast.Constant(value=trace_bytes),
                ],
                keywords=[],
            )
        )
        ast.fix_missing_locations(trace_call)

        # Push this function so nested function names are qualified
        self._function_stack.append(node.name)

        # Insert trace call before existing body statements
        node.body.insert(0, trace_call)
        self.generic_visit(node)   # recurse for nested functions

        self._function_stack.pop()
        return node


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def run_trace(
    parse_result: ParseResult,
    reach_result: ReachabilityResult,
    program_args: List[str] = None,
    timeout: int = TIMEOUT_SEC,
) -> TraceResult:
    """
    Instrument the source, run it, and compare with static results.

    Parameters
    ----------
    parse_result  : The original parsed source.
    reach_result  : Static reachability result to validate.
    program_args  : Command-line arguments to pass to the traced program.
    timeout       : Max seconds allowed for execution.

    Returns
    -------
    TraceResult with comparison between static and dynamic findings.
    """
    import copy

    # Step 1: Build instrumented AST
    tree_copy = copy.deepcopy(parse_result.tree)
    inserter = _TraceInserter()
    instrumented_tree = inserter.visit(tree_copy)
    ast.fix_missing_locations(instrumented_tree)

    # Step 2: Unparse to a temp file
    if sys.version_info < (3, 9):
        trace_result = TraceResult(execution_error="Tracer requires Python 3.9+")
        return trace_result

    instrumented_source = ast.unparse(instrumented_tree)

    with tempfile.NamedTemporaryFile(
        mode="w", suffix="_dce_traced.py",
        delete=False, encoding="utf-8"
    ) as tmp:
        tmp.write(instrumented_source)
        tmp_path = tmp.name

    # Step 3: Execute the instrumented program
    cmd = [sys.executable, tmp_path] + (program_args or [])
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        stderr_output = proc.stderr
        execution_error = ""
        if proc.returncode != 0 and not stderr_output.startswith(TRACE_PREFIX):
            execution_error = proc.stderr[:500]
    except subprocess.TimeoutExpired:
        execution_error = f"Timed out after {timeout} seconds."
        stderr_output = ""
    except Exception as exc:
        execution_error = str(exc)
        stderr_output = ""
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass

    # Step 4: Parse trace log
    runtime_called: Set[str] = set()
    for line in stderr_output.splitlines():
        if line.startswith(TRACE_PREFIX):
            fn_name = line[len(TRACE_PREFIX):]
            runtime_called.add(fn_name)

    # Step 5: Compare static vs dynamic
    all_fns = reach_result.live_functions | reach_result.dead_functions
    runtime_not_called = all_fns - runtime_called

    static_dead   = reach_result.dead_functions
    static_live   = reach_result.live_functions

    false_positives = static_dead & runtime_called        # static wrong!
    confirmed_dead  = static_dead & runtime_not_called    # static correct
    confirmed_live  = static_live & runtime_called        # static correct
    missed_live     = static_live & runtime_not_called    # input-dependent

    return TraceResult(
        runtime_called=runtime_called,
        runtime_not_called=runtime_not_called,
        false_positives=false_positives,
        confirmed_dead=confirmed_dead,
        confirmed_live=confirmed_live,
        missed_live=missed_live,
        execution_error=execution_error,
    )


def render_trace_report(trace: TraceResult, color: bool = True) -> str:
    """Format the trace comparison as a readable report."""

    class C:
        RED = "\033[91m"; GREEN = "\033[92m"
        YELLOW = "\033[93m"; BOLD = "\033[1m"; RESET = "\033[0m"

    def col(text, c):
        return f"{c}{text}{C.RESET}" if color else text

    lines = [
        "═" * 60,
        col("  Dynamic Validation Report (Tracer)", C.BOLD),
        "─" * 60,
    ]

    if trace.execution_error:
        lines.append(col(f"  Execution error: {trace.execution_error}", C.RED))

    lines += [
        f"  Functions called at runtime      : {len(trace.runtime_called)}",
        f"  Functions NOT called at runtime  : {len(trace.runtime_not_called)}",
        "",
        col(f"  ✓  Confirmed dead (static ∩ runtime-uncalled): "
            f"{len(trace.confirmed_dead)}", C.GREEN),
    ]
    for fn in sorted(trace.confirmed_dead):
        lines.append(f"       {fn}")

    lines += [
        "",
        col(f"  ✗  FALSE POSITIVES (static said dead, runtime called): "
            f"{len(trace.false_positives)}", C.RED),
    ]
    for fn in sorted(trace.false_positives):
        lines.append(col(f"       ⚠  {fn}  ← DO NOT REMOVE", C.RED))

    lines += [
        "",
        f"  ~  Input-dependent live functions (static live, runtime uncalled): "
        f"{len(trace.missed_live)}",
    ]
    for fn in sorted(trace.missed_live):
        lines.append(col(f"       ?  {fn}", C.YELLOW))

    lines.append("═" * 60)
    return "\n".join(lines)