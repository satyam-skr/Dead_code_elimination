"""
tests/test_dce.py  —  DCE Test Suite
======================================
Tests are organized by pipeline stage, then by scenario.

Run with:
    python -m pytest tests/ -v
or:
    python tests/test_dce.py
"""

import sys
import os
import ast

# Add project root to sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from dce.parser       import parse_source
from dce.ast_analyzer import analyze
from dce.call_graph   import build_call_graph
from dce.reachability import analyze_reachability
from dce.optimizer    import optimize
from dce.pipeline     import run_dce


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def dce(source: str, **kwargs):
    """Convenience: run the full pipeline on a source string."""
    return run_dce(source=source, **kwargs)


def dead(source: str, **kwargs) -> set:
    """Return just the dead function names."""
    return dce(source, **kwargs).dead_functions


def live(source: str, **kwargs) -> set:
    """Return just the live function names."""
    return dce(source, **kwargs).live_functions


# ---------------------------------------------------------------------------
# Stage 1: Parser tests
# ---------------------------------------------------------------------------

class TestParser:
    def test_valid_source(self):
        r = parse_source("def foo(): pass")
        assert r.tree is not None
        assert r.source_code == "def foo(): pass"

    def test_syntax_error_raises(self):
        try:
            parse_source("def broken(: pass")
            assert False, "Should have raised SyntaxError"
        except SyntaxError:
            pass

    def test_empty_source(self):
        r = parse_source("")
        assert isinstance(r.tree, ast.Module)

    def test_multiline_source(self):
        src = "def a(): pass\ndef b(): pass\n"
        r = parse_source(src)
        assert r.tree is not None


# ---------------------------------------------------------------------------
# Stage 2: AST Analyzer tests
# ---------------------------------------------------------------------------

class TestASTAnalyzer:
    def test_detects_function(self):
        r = analyze(parse_source("def foo(): pass"))
        assert "foo" in r.functions

    def test_detects_multiple_functions(self):
        src = "def a(): pass\ndef b(): pass\ndef c(): pass"
        r = analyze(parse_source(src))
        assert {"a", "b", "c"} == set(r.functions.keys())

    def test_detects_calls(self):
        src = "def a():\n    b()\ndef b(): pass"
        r = analyze(parse_source(src))
        assert "b" in r.functions["a"].calls

    def test_detects_imports(self):
        src = "import os\nfrom sys import path\ndef f(): pass"
        r = analyze(parse_source(src))
        modules = [imp.module for imp in r.imports]
        assert "os" in modules
        assert "sys" in modules

    def test_detects_entry_calls(self):
        src = "def main(): pass\nmain()"
        r = analyze(parse_source(src))
        assert "main" in r.entry_calls

    def test_detects_method(self):
        src = "class A:\n    def method(self): pass"
        r = analyze(parse_source(src))
        assert "A.method" in r.functions
        assert r.functions["A.method"].is_method is True

    def test_detects_recursive_call(self):
        src = "def fib(n):\n    return fib(n-1)"
        r = analyze(parse_source(src))
        assert "fib" in r.functions["fib"].calls


# ---------------------------------------------------------------------------
# Stage 3: Call Graph tests
# ---------------------------------------------------------------------------

class TestCallGraph:
    def test_simple_edge(self):
        src = "def a():\n    b()\ndef b(): pass\na()"
        analysis = analyze(parse_source(src))
        cg = build_call_graph(analysis)
        assert "b" in cg.edges["a"]

    def test_entry_point_detection(self):
        src = "def main(): pass\nmain()"
        analysis = analyze(parse_source(src))
        cg = build_call_graph(analysis)
        assert "main" in cg.entry_points

    def test_recursive_detection(self):
        src = "def f(n):\n    return f(n-1)\nf(5)"
        analysis = analyze(parse_source(src))
        cg = build_call_graph(analysis)
        assert "f" in cg.recursive_fns

    def test_mutual_recursion_detection(self):
        src = (
            "def even(n):\n    return odd(n-1)\n"
            "def odd(n):\n    return even(n-1)\n"
            "even(4)"
        )
        analysis = analyze(parse_source(src))
        cg = build_call_graph(analysis)
        assert "even" in cg.recursive_fns
        assert "odd" in cg.recursive_fns

    def test_no_edge_for_external_call(self):
        src = "def a():\n    print('hi')\na()"
        analysis = analyze(parse_source(src))
        cg = build_call_graph(analysis)
        # print is external — should not appear in edges
        assert "print" not in cg.edges


# ---------------------------------------------------------------------------
# Stage 4: Reachability tests
# ---------------------------------------------------------------------------

class TestReachability:
    def test_simple_dead_function(self):
        src = "def main(): pass\ndef dead(): pass\nmain()"
        assert "dead" in dead(src)

    def test_live_chain_preserved(self):
        src = (
            "def main():\n    a()\n"
            "def a():\n    b()\n"
            "def b(): pass\n"
            "main()"
        )
        assert "main" in live(src)
        assert "a"    in live(src)
        assert "b"    in live(src)

    def test_recursive_function_is_live(self):
        src = "def fib(n):\n    return fib(n-1)\nfib(5)"
        assert "fib" in live(src)
        assert "fib" not in dead(src)

    def test_mutual_recursion_both_live(self):
        src = (
            "def even(n):\n    return odd(n-1)\n"
            "def odd(n):\n    return even(n-1)\n"
            "even(4)"
        )
        assert "even" in live(src)
        assert "odd"  in live(src)

    def test_dead_chain(self):
        """If a dead function calls another, the callee is also dead."""
        src = (
            "def main(): pass\n"
            "def dead_a():\n    dead_b()\n"
            "def dead_b(): pass\n"
            "main()"
        )
        assert "dead_a" in dead(src)
        assert "dead_b" in dead(src)

    def test_bfs_algorithm(self):
        src = "def main():\n    a()\ndef a(): pass\nmain()"
        result = run_dce(source=src, algorithm="bfs")
        # BFS should populate levels
        assert result.reachability.bfs_levels.get("main") == 0
        assert result.reachability.bfs_levels.get("a") == 1

    def test_no_false_positives(self):
        """No live function should appear in the dead set."""
        src = (
            "def main():\n    a()\n    b()\n"
            "def a(): pass\n"
            "def b(): pass\n"
            "main()"
        )
        r = run_dce(source=src)
        overlap = r.live_functions & r.dead_functions
        assert len(overlap) == 0, f"Overlap: {overlap}"

    def test_dunder_methods_preserved(self):
        """__init__ etc. must never be removed."""
        src = (
            "class A:\n"
            "    def __init__(self): pass\n"
            "    def dead_method(self): pass\n"
            "def main():\n    pass\n"
            "main()"
        )
        r = run_dce(source=src)
        # __init__ should be live
        assert "A.__init__" not in r.dead_functions

    def test_extra_entries(self):
        """Extra entry points should make their subtrees live."""
        src = "def a():\n    b()\ndef b(): pass\ndef main(): pass\nmain()"
        # Without extra entry: a and b are dead
        r1 = run_dce(source=src)
        assert "a" in r1.dead_functions

        # With extra entry: a and b are live
        r2 = run_dce(source=src, extra_entries={"a"})
        assert "a" in r2.live_functions
        assert "b" in r2.live_functions


# ---------------------------------------------------------------------------
# Stage 5: Optimizer tests
# ---------------------------------------------------------------------------

class TestOptimizer:
    def test_cleaned_source_is_valid_python(self):
        src = "def main(): pass\ndef dead(): pass\nmain()"
        r = run_dce(source=src)
        # Should be parseable
        try:
            ast.parse(r.cleaned_source)
        except SyntaxError as e:
            assert False, f"Cleaned source has syntax error: {e}"

    def test_dead_function_not_in_cleaned_source(self):
        src = (
            "def main():\n    pass\n"
            "def dead_func():\n    return 42\n"
            "main()"
        )
        r = run_dce(source=src)
        # The dead function definition should not be in the output
        assert "def dead_func" not in r.cleaned_source

    def test_live_function_in_cleaned_source(self):
        src = "def main():\n    helper()\ndef helper(): pass\nmain()"
        r = run_dce(source=src)
        assert "def main" in r.cleaned_source
        assert "def helper" in r.cleaned_source


# ---------------------------------------------------------------------------
# Edge case tests
# ---------------------------------------------------------------------------

class TestEdgeCases:
    def test_empty_module(self):
        r = run_dce(source="")
        assert len(r.dead_functions) == 0

    def test_single_function_no_calls(self):
        """A single function with no module-level call is dead."""
        src = "def orphan(): pass"
        assert "orphan" in dead(src)

    def test_all_functions_live(self):
        src = (
            "def a():\n    b()\n"
            "def b():\n    c()\n"
            "def c(): pass\n"
            "a()"
        )
        r = run_dce(source=src)
        assert len(r.dead_functions) == 0

    def test_nested_function_in_live_parent(self):
        src = (
            "def main():\n"
            "    def inner():\n"
            "        pass\n"
            "    inner()\n"
            "main()"
        )
        r = run_dce(source=src)
        # main should be live; inner is nested inside live main
        assert "main" in r.live_functions

    def test_class_method_reachability(self):
        src = (
            "class Foo:\n"
            "    def active(self): pass\n"
            "    def dormant(self): pass\n"
            "def main():\n"
            "    f = Foo()\n"
            "    f.active()\n"
            "main()"
        )
        r = run_dce(source=src)
        # active is called, dormant is not
        # (conservative: if class is live, all methods may be kept)
        assert "main" in r.live_functions


# ---------------------------------------------------------------------------
# Runner (no pytest needed)
# ---------------------------------------------------------------------------

def run_all_tests():
    """Run all tests without pytest."""
    test_classes = [
        TestParser, TestASTAnalyzer, TestCallGraph,
        TestReachability, TestOptimizer, TestEdgeCases,
    ]
    passed = failed = 0
    for cls in test_classes:
        obj = cls()
        for method_name in [m for m in dir(cls) if m.startswith("test_")]:
            method = getattr(obj, method_name)
            try:
                method()
                print(f"  ✓  {cls.__name__}.{method_name}")
                passed += 1
            except Exception as e:
                print(f"  ✗  {cls.__name__}.{method_name}")
                print(f"       {type(e).__name__}: {e}")
                failed += 1

    print(f"\n{'='*50}")
    print(f"  Results: {passed} passed, {failed} failed")
    print(f"{'='*50}")
    return failed == 0


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)