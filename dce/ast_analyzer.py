"""
dce/ast_analyzer.py  —  Stage 2: AST Analyzer
===============================================
Responsibility
--------------
Walk the Abstract Syntax Tree produced by the parser and extract four kinds
of facts that the call-graph builder needs:

  1. FunctionInfo  — every function (and method) defined in the file,
                     together with which functions it *calls*.
  2. Import facts  — which module names and symbols are imported (so we can
                     flag unused imports).
  3. Assignment facts — simple top-level name bindings (for dead-variable
                        detection).
  4. Entry points  — names that are called at module level (outside any
                     function), i.e. the "roots" of reachability.

How it works: ast.NodeVisitor
------------------------------
`ast.NodeVisitor` is the standard AST walker.  You subclass it, override
`visit_<NodeType>` methods, and call `self.generic_visit(node)` to recurse.
The visitor pattern lets us handle each node type independently without one
giant nested if-tree.

Key AST node types we care about
---------------------------------
  ast.FunctionDef / ast.AsyncFunctionDef  — function definitions
  ast.ClassDef                            — class definitions (contain methods)
  ast.Call                                — a function call  f(...)
  ast.Import / ast.ImportFrom             — import statements
  ast.Assign / ast.AnnAssign             — variable assignments
  ast.Name                               — a name reference (load or store)
"""

import ast
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from .parser import ParseResult


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class FunctionInfo:
    """
    All facts we know about a single function definition.

    Attributes
    ----------
    name         : Qualified name, e.g. "MyClass.my_method" or "helper".
    lineno       : Source line where `def` appears.
    end_lineno   : Last line of the function body.
    calls        : Set of bare names that this function calls.
                   We record the *name* only; resolving it to a FunctionInfo
                   happens in the call-graph stage.
    is_method    : True if defined inside a class body.
    parent_class : Class name if is_method, else None.
    is_recursive : Filled in by the call-graph builder (starts False).
    node         : The raw ast.FunctionDef node (needed by the optimizer).
    decorators   : List of decorator name strings (e.g. ["staticmethod"]).
    is_nested    : True if defined inside another function.
    """
    name: str
    lineno: int
    end_lineno: int
    calls: Set[str] = field(default_factory=set)
    is_method: bool = False
    parent_class: Optional[str] = None
    is_recursive: bool = False
    node: Optional[ast.AST] = field(default=None, repr=False)
    decorators: List[str] = field(default_factory=list)
    is_nested: bool = False


@dataclass
class ImportInfo:
    """One import statement."""
    module: str           # "os", "os.path", etc.
    names: List[str]      # ["path", "getcwd"] or ["*"]
    alias: Optional[str]  # "import numpy as np" → alias="np"
    lineno: int
    is_used: bool = False  # filled in by reachability stage


@dataclass
class AssignmentInfo:
    """A top-level variable assignment."""
    name: str
    lineno: int
    is_used: bool = False


@dataclass
class AnalysisResult:
    """
    All facts extracted from the AST.  Handed to the call-graph builder.

    Attributes
    ----------
    functions       : Dict from qualified name → FunctionInfo.
    imports         : List of ImportInfo objects.
    assignments     : List of top-level AssignmentInfo objects.
    entry_calls     : Names called at module level (outside any function).
    module_level_names : All names referenced at module level.
    """
    functions: Dict[str, FunctionInfo] = field(default_factory=dict)
    imports: List[ImportInfo] = field(default_factory=list)
    assignments: List[AssignmentInfo] = field(default_factory=list)
    entry_calls: Set[str] = field(default_factory=set)
    module_level_names: Set[str] = field(default_factory=set)


# ---------------------------------------------------------------------------
# The visitor
# ---------------------------------------------------------------------------

class _ASTAnalyzerVisitor(ast.NodeVisitor):
    """
    Internal NodeVisitor subclass.  Clients should call `analyze()` instead
    of instantiating this directly.

    State tracked during the walk
    ------------------------------
    _scope_stack   : Stack of strings representing nesting context.
                     ["MyClass", "my_method"] means we are inside
                     MyClass.my_method.  Used to build qualified names.
    _call_stack    : Same idea but for tracking which function we are
                     currently inside when recording calls.
    _class_stack   : Tracks current class name for method detection.
    _result        : The AnalysisResult we accumulate.
    _at_module_level : True when we are not inside any function or class.
    """

    def __init__(self) -> None:
        self._result = AnalysisResult()
        self._scope_stack: List[str] = []   # current qualified-name path
        self._function_stack: List[str] = []  # innermost function names
        self._class_stack: List[str] = []   # innermost class name

    # ------------------------------------------------------------------
    # Function definitions
    # ------------------------------------------------------------------

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._handle_function(node)

    # AsyncFunctionDef has the same structure as FunctionDef for our purposes.
    visit_AsyncFunctionDef = visit_FunctionDef

    def _handle_function(self, node: ast.FunctionDef) -> None:
        """Shared handler for both sync and async function definitions."""
        # Build the qualified name (e.g. "MyClass.my_method")
        parent_class = self._class_stack[-1] if self._class_stack else None
        if parent_class:
            qualified_name = f"{parent_class}.{node.name}"
        elif self._scope_stack:
            # Nested function — prefix with outer function name
            qualified_name = f"{'.'.join(self._scope_stack)}.{node.name}"
        else:
            qualified_name = node.name

        # Collect decorator names (e.g. @property → "property")
        decorators = []
        for dec in node.decorator_list:
            if isinstance(dec, ast.Name):
                decorators.append(dec.id)
            elif isinstance(dec, ast.Attribute):
                decorators.append(dec.attr)

        info = FunctionInfo(
            name=qualified_name,
            lineno=node.lineno,
            end_lineno=getattr(node, "end_lineno", node.lineno),
            is_method=bool(parent_class),
            parent_class=parent_class,
            node=node,
            decorators=decorators,
            is_nested=bool(self._function_stack),
        )

        self._result.functions[qualified_name] = info

        # Push context and recurse into the function body to find nested
        # definitions AND calls made from inside this function.
        self._scope_stack.append(node.name)
        self._function_stack.append(qualified_name)
        self.generic_visit(node)  # ← recurse
        self._function_stack.pop()
        self._scope_stack.pop()

    # ------------------------------------------------------------------
    # Class definitions  (we recurse into them to find methods)
    # ------------------------------------------------------------------

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._class_stack.append(node.name)
        self._scope_stack.append(node.name)
        self.generic_visit(node)
        self._scope_stack.pop()
        self._class_stack.pop()

    # ------------------------------------------------------------------
    # Call expressions
    # ------------------------------------------------------------------

    def visit_Call(self, node: ast.Call) -> None:
        """
        Record every function call.

        We extract the *bare name* of the callee:
          - `foo()`          → "foo"
          - `self.bar()`     → "bar"   (method call — simplified)
          - `obj.method()`   → "method"
          - `module.func()`  → "func"

        This is a deliberate simplification: we are doing *name-based*
        matching, not full type inference.  The call-graph stage resolves
        names to known FunctionInfo objects.
        """
        callee_name = self._extract_callee_name(node.func)
        if callee_name:
            if self._function_stack:
                # We are inside a function — record as a call *from* that function
                current_fn_name = self._function_stack[-1]
                if current_fn_name in self._result.functions:
                    self._result.functions[current_fn_name].calls.add(callee_name)
            else:
                # Module-level call — this is an entry point
                self._result.entry_calls.add(callee_name)
                self._result.module_level_names.add(callee_name)

        self.generic_visit(node)

    def _extract_callee_name(self, func_node: ast.expr) -> Optional[str]:
        """
        Given the `func` field of an ast.Call, return a string name.

        Handles:
          ast.Name      → direct call like foo()
          ast.Attribute → attribute call like obj.method() or self.helper()
        """
        if isinstance(func_node, ast.Name):
            return func_node.id
        if isinstance(func_node, ast.Attribute):
            # Return just the method/attribute name.
            # We intentionally ignore the object part (self, module name, etc.)
            # because we can't resolve it without type inference.
            return func_node.attr
        # For complex callables like (lambda: None)() we give up.
        return None

    # ------------------------------------------------------------------
    # Imports
    # ------------------------------------------------------------------

    def visit_Import(self, node: ast.Import) -> None:
        """Handle: import os, import numpy as np"""
        for alias in node.names:
            self._result.imports.append(ImportInfo(
                module=alias.name,
                names=[alias.asname or alias.name.split(".")[-1]],
                alias=alias.asname,
                lineno=node.lineno,
            ))
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        """Handle: from os import path, getcwd"""
        module = node.module or ""
        names = [alias.asname or alias.name for alias in node.names]
        self._result.imports.append(ImportInfo(
            module=module,
            names=names,
            alias=None,
            lineno=node.lineno,
        ))
        self.generic_visit(node)

    # ------------------------------------------------------------------
    # Top-level assignments
    # ------------------------------------------------------------------

    def visit_Assign(self, node: ast.Assign) -> None:
        """Handle: x = 42  (only at module level)"""
        if not self._function_stack and not self._class_stack:
            for target in node.targets:
                if isinstance(target, ast.Name):
                    self._result.assignments.append(AssignmentInfo(
                        name=target.id,
                        lineno=node.lineno,
                    ))
                    self._result.module_level_names.add(target.id)
        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        """Handle: x: int = 42  (only at module level)"""
        if not self._function_stack and not self._class_stack:
            if isinstance(node.target, ast.Name):
                self._result.assignments.append(AssignmentInfo(
                    name=node.target.id,
                    lineno=node.lineno,
                ))
        self.generic_visit(node)

    # ------------------------------------------------------------------
    # Name references (for import usage tracking)
    # ------------------------------------------------------------------

    def visit_Name(self, node: ast.Name) -> None:
        """Record every name that appears in a Load context."""
        if isinstance(node.ctx, ast.Load):
            self._result.module_level_names.add(node.id)
        self.generic_visit(node)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def analyze(parse_result: ParseResult) -> AnalysisResult:
    """
    Run the AST analyzer on a ParseResult.

    Parameters
    ----------
    parse_result : Output from parser.parse_file() or parser.parse_source().

    Returns
    -------
    AnalysisResult with all extracted facts.
    """
    visitor = _ASTAnalyzerVisitor()
    visitor.visit(parse_result.tree)
    return visitor._result


def summary(result: AnalysisResult) -> str:
    """Return a short human-readable summary of what was found."""
    lines = [
        f"Functions defined : {len(result.functions)}",
        f"Imports           : {len(result.imports)}",
        f"Top-level assigns : {len(result.assignments)}",
        f"Entry-point calls : {sorted(result.entry_calls)}",
    ]
    return "\n".join(lines)