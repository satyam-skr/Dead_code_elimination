#!/usr/bin/env python3
"""
dce.py  —  Command-Line Interface
===================================
Usage examples:
    python dce.py examples/example1.py
    python dce.py examples/example1.py --algorithm bfs
    python dce.py examples/example1.py --output cleaned.py --report report.txt
    python dce.py examples/example1.py --trace
    python dce.py examples/example1.py --no-color
"""

import argparse
import os
import sys

# Add project root to path so `import dce` works regardless of CWD
sys.path.insert(0, os.path.dirname(__file__))

from dce.pipeline import run_dce
from dce.reporter import save_report, save_cleaned_source


def main():
    parser = argparse.ArgumentParser(
        prog="dce",
        description="Dead Code Elimination for Python source files.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python dce.py examples/example1.py
  python dce.py examples/example2.py --algorithm bfs --trace
  python dce.py myfile.py --output myfile_clean.py --report report.txt
        """,
    )

    parser.add_argument(
        "file",
        help="Python source file to analyze.",
    )
    parser.add_argument(
        "--algorithm", choices=["dfs", "bfs"], default="dfs",
        help="Reachability algorithm (default: dfs).",
    )
    parser.add_argument(
        "--output", metavar="PATH",
        help="Write cleaned source to this path.",
    )
    parser.add_argument(
        "--report", metavar="PATH",
        help="Write plain-text report to this path.",
    )
    parser.add_argument(
        "--no-optimize", action="store_true",
        help="Skip the optimizer (report only).",
    )
    parser.add_argument(
        "--trace", action="store_true",
        help="Run dynamic tracer to validate static results.",
    )
    parser.add_argument(
        "--trace-args", nargs="*", default=[],
        help="Arguments to pass to the traced program.",
    )
    parser.add_argument(
        "--entry", nargs="*", default=[],
        help="Extra function names to treat as entry points.",
    )
    parser.add_argument(
        "--no-color", action="store_true",
        help="Disable ANSI colors in terminal output.",
    )

    args = parser.parse_args()

    # -----------------------------------------------------------------
    # Run pipeline
    # -----------------------------------------------------------------
    try:
        result = run_dce(
            filepath=args.file,
            algorithm=args.algorithm,
            optimize_output=not args.no_optimize,
            extra_entries=set(args.entry) if args.entry else None,
            color=not args.no_color,
        )
    except FileNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    except SyntaxError as e:
        print(f"Syntax error: {e}", file=sys.stderr)
        sys.exit(1)

    # -----------------------------------------------------------------
    # Print report to stdout
    # -----------------------------------------------------------------
    print(result.report)

    # -----------------------------------------------------------------
    # Save outputs
    # -----------------------------------------------------------------
    if args.report:
        save_report(result.report, args.report)
        print(f"\nReport saved to: {args.report}")

    if args.output and result.optimization:
        save_cleaned_source(result.optimization, args.output)
        print(f"Cleaned source saved to: {args.output}")

    # -----------------------------------------------------------------
    # Optional dynamic trace
    # -----------------------------------------------------------------
    if args.trace:
        print("\n" + "═" * 60)
        print("  Running dynamic tracer...")
        print("═" * 60)
        try:
            from dce.tracer import run_trace, render_trace_report
            trace = run_trace(
                parse_result=result.parse_result,
                reach_result=result.reachability,
                program_args=args.trace_args,
            )
            print(render_trace_report(trace, color=not args.no_color))
        except Exception as exc:
            print(f"Tracer error: {exc}", file=sys.stderr)

    # -----------------------------------------------------------------
    # Exit code: 1 if dead code was found (useful in CI pipelines)
    # -----------------------------------------------------------------
    sys.exit(1 if result.dead_functions else 0)


if __name__ == "__main__":
    main()