"""
dce/optimizer.py  —  Stage 5a: Dead Code Optimizer
====================================================
Responsibility
--------------
Take the live/dead sets from the reachability engine and *surgically remove*
dead function definitions from the AST, then unparse the cleaned AST back to
valid Python source code.

How it works: ast.NodeTransformer
----------------------------------
`ast.NodeTransformer` is like `ast.NodeVisitor` but can *modify* the tree:
  - Return the node unchanged        → keep it
  - Return None                      → DELETE the node
  - Return a different node          → REPLACE it
  - Return a list of nodes           → REPLACE with multiple nodes

We subclass NodeTransformer, override `visit_FunctionDef`, and return None
for any function in the dead set.

ast.unparse()
-------------
`ast.unparse(tree)` (available since Python 3.9) converts a modified AST
back to a string of valid Python code.  It does NOT preserve the original
formatting (blank lines, comments, etc.) — it produces a canonical form.
For a production tool you'd use `libcst` or `asttokens` for comment-
preserving rewriting, but for a compiler assignment, ast.unparse is perfect.

Safety measures
---------------
1.  We NEVER remove a function that is in the live set.
2.  We annotate removed functions in the report with their line numbers so
    the user can diff manually if desired.
3.  We do a post-pass validation: re-parse the cleaned output and confirm
    no syntax errors were introduced (should never happen, but belt and
    suspenders).
4.  Functions decorated with `@staticmethod`, `@classmethod`, `@property`,
    `@abstractmethod`, `@override` are treated conservatively — we keep them
    if their parent class appears anywhere in the live set.
"""

import ast
import sys
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Union

from .reachability import ReachabilityResult
from .ast_analyzer import AnalysisResult, FunctionInfo
from .parser import ParseResult


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class OptimizationResult:
    """
    Output of the optimizer.

    Attributes
    ----------
    cleaned_source   : Python source string with dead code removed.
    removed_functions: List of (name, lineno) pairs that were cut.
    original_lines   : Line count of original source.
    cleaned_lines    : Line count of cleaned source.
    errors           : Any non-fatal issues encountered.
    """
    cleaned_source: str
    removed_functions: List[tuple] = field(default_factory=list)
    original_lines: int = 0
    cleaned_lines: int = 0
    errors: List[str] = field(default_factory=list)

    @property
    def lines_saved(self) -> int:
        return self.original_lines - self.cleaned_lines

    @property
    def reduction_pct(self) -> float:
        if self.original_lines == 0:
            return 0.0
        return 100.0 * self.lines_saved / self.original_lines


# ---------------------------------------------------------------------------
# NodeTransformer
# ---------------------------------------------------------------------------

class _DeadCodeRemover(ast.NodeTransformer):
    """
    AST transformer that removes dead function definitions.

    Parameters
    ----------
    dead_functions : Set of qualified function names to remove.
    live_classes   : Set of class names that contain at least one live method.
                     Methods in live classes are kept even if not explicitly
                     in the live set (conservative approach).
    removed        : Accumulator — we append (name, lineno) here.
    """

    def __init__(
        self,
        dead_functions: Set[str],
        live_classes: Set[str],
        analysis: AnalysisResult,
    ) -> None:
        self._dead = dead_functions
        self._live_classes = live_classes
        self._analysis = analysis
        self.removed: List[tuple] = []

        # Track class context so we can build qualified names during the walk
        self._class_stack: List[str] = []
        self._function_stack: List[str] = []

    # ------------------------------------------------------------------
    # Class definitions — we recurse into them, never delete the class
    # itself (we only remove dead methods inside it)
    # ------------------------------------------------------------------

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        self._class_stack.append(node.name)
        # Recurse — this calls visit_FunctionDef on any methods inside
        result = self.generic_visit(node)
        self._class_stack.pop()
        return result

    # ------------------------------------------------------------------
    # Function / method definitions
    # ------------------------------------------------------------------

    def visit_FunctionDef(self, node: ast.FunctionDef) -> Optional[ast.AST]:
        return self._handle_function_def(node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def _handle_function_def(self, node) -> Optional[ast.AST]:
        """
        Decide whether to keep or remove this function definition.

        Keep if:
          - It is in the live set (always safe).
          - It is a dunder method (implicit calls from the interpreter).
          - Its parent class is in live_classes (conservative: keep all
            methods of reachable classes).
          - It is decorated with @abstractmethod or @override.

        Remove if:
          - It is in the dead set AND none of the above exceptions apply.
        """
        # Build the qualified name for this node
        if self._class_stack:
            qualified = f"{self._class_stack[-1]}.{node.name}"
        elif self._function_stack:
            qualified = f"{'.'.join(self._function_stack)}.{node.name}"
        else:
            qualified = node.name

        # Check if removal is safe
        if qualified not in self._dead:
            # Recurse into the function body for nested functions
            self._function_stack.append(node.name)
            result = self.generic_visit(node)
            self._function_stack.pop()
            return result

        # ----- Removal candidate — apply safety guards -----

        # Guard 1: dunder methods are never removed
        if node.name.startswith("__") and node.name.endswith("__"):
            self._function_stack.append(node.name)
            result = self.generic_visit(node)
            self._function_stack.pop()
            return result

        # Guard 2: if the parent class has any live methods, keep ALL
        # its methods (conservative — avoids class breakage)
        if self._class_stack:
            parent_class = self._class_stack[-1]
            if parent_class in self._live_classes:
                self._function_stack.append(node.name)
                result = self.generic_visit(node)
                self._function_stack.pop()
                return result

        # Guard 3: keep abstract/override decorated functions
        conservative_decorators = {
            "abstractmethod", "override", "property",
            "staticmethod", "classmethod",
        }
        for dec in node.decorator_list:
            dec_name = ""
            if isinstance(dec, ast.Name):
                dec_name = dec.id
            elif isinstance(dec, ast.Attribute):
                dec_name = dec.attr
            if dec_name in conservative_decorators:
                self._function_stack.append(node.name)
                result = self.generic_visit(node)
                self._function_stack.pop()
                return result

        # ----- Safe to remove -----
        self.removed.append((qualified, node.lineno))
        return None   # ← None tells NodeTransformer to DELETE this node


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def optimize(
    parse_result: ParseResult,
    reach_result: ReachabilityResult,
    analysis: AnalysisResult,
) -> OptimizationResult:
    """
    Remove dead functions from the AST and unparse to clean Python source.

    Parameters
    ----------
    parse_result  : Original parse result (tree + source).
    reach_result  : Reachability analysis result.
    analysis      : Full AST analysis (for function info).

    Returns
    -------
    OptimizationResult
    """
    # Determine which classes contain at least one live method
    live_classes: Set[str] = set()
    for fn_name in reach_result.live_functions:
        if "." in fn_name:
            class_name = fn_name.split(".")[0]
            live_classes.add(class_name)

    # Deep-copy the AST so we don't mutate the original
    import copy
    tree_copy = copy.deepcopy(parse_result.tree)

    # Run the transformer
    remover = _DeadCodeRemover(
        dead_functions=reach_result.dead_functions,
        live_classes=live_classes,
        analysis=analysis,
    )
    cleaned_tree = remover.visit(tree_copy)
    ast.fix_missing_locations(cleaned_tree)

    # Unparse back to Python source
    if sys.version_info >= (3, 9):
        cleaned_source = ast.unparse(cleaned_tree)
    else:
        # Fallback for Python < 3.9: use astunparse if available
        try:
            import astunparse
            cleaned_source = astunparse.unparse(cleaned_tree)
        except ImportError:
            cleaned_source = (
                "# ERROR: ast.unparse requires Python 3.9+.\n"
                "# Install astunparse: pip install astunparse\n"
            )

    # Add a header comment
    header = (
        "# === Generated by DCE (Dead Code Eliminator) ===\n"
        f"# Original: {parse_result.filename}\n"
        f"# Removed {len(remover.removed)} dead function(s)\n"
        "# ================================================\n\n"
    )
    cleaned_source = header + cleaned_source

    # Validate: re-parse the output to catch any optimizer bugs
    errors = []
    try:
        ast.parse(cleaned_source)
    except SyntaxError as e:
        errors.append(f"Optimizer produced invalid syntax: {e}")

    original_lines = len(parse_result.source_code.splitlines())
    cleaned_lines = len(cleaned_source.splitlines())

    return OptimizationResult(
        cleaned_source=cleaned_source,
        removed_functions=remover.removed,
        original_lines=original_lines,
        cleaned_lines=cleaned_lines,
        errors=errors,
    )