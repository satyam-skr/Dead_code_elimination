"""
dce/parser.py  —  Stage 1: Source Parser
=========================================
Responsibility
--------------
Read a Python source file from disk (or an in-memory string) and turn it into
a Python Abstract Syntax Tree (AST) using the built-in `ast` module.

Why a separate module?
----------------------
In a real compiler, the "front-end" is always its own stage.  Keeping parsing
isolated means the rest of the pipeline never has to touch raw text.  If we
later wanted to support multiple input formats (e.g. .pyi stub files), only
this module changes.

Key concepts for beginners
---------------------------
- ast.parse(source)  → returns an `ast.Module` node, which is the root of the
  entire syntax tree.  Every statement, expression, function, and class is a
  node hanging off this root.
- ast.fix_missing_locations(tree)  → fills in `lineno` / `col_offset` fields
  that are missing on synthetic nodes.  We call it here so that every later
  pass can safely read `.lineno` on any node.
"""

import ast
import os
from dataclasses import dataclass, field
from typing import Optional


# ---------------------------------------------------------------------------
# Data transfer object: what we hand to the next stage
# ---------------------------------------------------------------------------

@dataclass
class ParseResult:
    """
    Everything the parser produces.  The rest of the pipeline consumes this.

    Attributes
    ----------
    tree        : The root ast.Module node.
    source_code : Original source text (kept for unparse / diff display).
    filename    : Path of the file that was parsed (for error messages).
    """
    tree: ast.Module
    source_code: str
    filename: str


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def parse_file(path: str) -> ParseResult:
    """
    Parse a Python source file on disk.

    Parameters
    ----------
    path : Absolute or relative path to a .py file.

    Returns
    -------
    ParseResult

    Raises
    ------
    FileNotFoundError  if the file does not exist.
    SyntaxError        if the file is not valid Python (propagated from ast).
    """
    if not os.path.isfile(path):
        raise FileNotFoundError(f"[Parser] File not found: {path!r}")

    with open(path, "r", encoding="utf-8") as fh:
        source = fh.read()

    return parse_source(source, filename=path)


def parse_source(source: str, filename: str = "<string>") -> ParseResult:
    """
    Parse a Python source string (useful for unit tests).

    Parameters
    ----------
    source   : Python source code as a string.
    filename : Label used in error messages.

    Returns
    -------
    ParseResult
    """
    try:
        # type_comments=True lets ast collect PEP 484 # type: ... annotations
        # as structured data rather than raw comment strings.
        tree = ast.parse(source, filename=filename, type_comments=True)
    except SyntaxError as exc:
        raise SyntaxError(
            f"[Parser] Syntax error in {filename!r}: {exc}"
        ) from exc

    # Ensure every node has location info — important for the optimizer stage
    # which may create synthetic nodes and needs consistent lineno fields.
    ast.fix_missing_locations(tree)

    return ParseResult(tree=tree, source_code=source, filename=filename)


# ---------------------------------------------------------------------------
# Debug helper
# ---------------------------------------------------------------------------

def dump_ast(result: ParseResult, annotate_fields: bool = True) -> str:
    """
    Return a pretty-printed text representation of the AST.
    Useful for debugging — call this in a REPL to see what ast.parse built.

    Example
    -------
    >>> from dce.parser import parse_source, dump_ast
    >>> r = parse_source("def foo(): pass")
    >>> print(dump_ast(r))
    """
    return ast.dump(result.tree, annotate_fields=annotate_fields, indent=2)