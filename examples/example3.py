"""
Example 3: Import analysis and multi-hop call chains
=====================================================
Demonstrates:
  - Multi-level call chains: main → fetch → parse → extract (all live)
  - Dead code in a utility module style
  - Unused imports detection
  - Long dead chain: dead_root → dead_child → dead_leaf (all dead)
  - Functions with decorators
"""

import os
import sys
import json           # USED: parse() uses json.loads
import csv            # DEAD import: no live code uses csv
import hashlib        # DEAD import: only dead code uses it
from typing import List, Dict, Optional


# ── LIVE chain ───────────────────────────────────────────────────────────────

def fetch_data(url: str) -> str:
    """LIVE: called from main. Simulates fetching JSON."""
    # In reality: return requests.get(url).text
    return '{"name": "Alice", "score": 95, "items": [1, 2, 3]}'


def parse_json(raw: str) -> dict:
    """LIVE: called from fetch_data."""
    return json.loads(raw)   # uses the `json` import ← import is LIVE


def extract_fields(data: dict, fields: List[str]) -> Dict:
    """LIVE: called from main."""
    return {k: data[k] for k in fields if k in data}


def format_result(result: dict) -> str:
    """LIVE: called from main."""
    return "\n".join(f"  {k}: {v}" for k, v in result.items())


# ── DEAD chain (dead_root → dead_child → dead_leaf) ─────────────────────────

def dead_root():
    """
    DEAD: Nothing calls this from live code.
    Even though it calls dead_child, that doesn't make dead_child live.
    """
    return dead_child("data")


def dead_child(data: str) -> str:
    """
    DEAD: Only called by dead_root (which is itself dead).
    Demonstrates that reachability is transitive.
    """
    return dead_leaf(data.upper())


def dead_leaf(data: str) -> bytes:
    """
    DEAD: Only called by dead_child.
    Uses the 'hashlib' import — since this is dead, hashlib is an UNUSED import.
    """
    return hashlib.md5(data.encode()).digest()


# ── DEAD utility functions ────────────────────────────────────────────────────

def write_csv(rows: List[List], path: str) -> None:
    """
    DEAD: Uses `csv` — which becomes an UNUSED import.
    """
    import csv as _csv
    with open(path, "w") as f:
        writer = _csv.writer(f)
        writer.writerows(rows)


def pretty_print_json(data: dict) -> None:
    """DEAD: Nice formatter, never called."""
    print(json.dumps(data, indent=2))


def get_env_config() -> dict:
    """DEAD: Reads config from environment, never called."""
    return {
        "debug": os.getenv("DEBUG", "false") == "true",
        "port":  int(os.getenv("PORT", "8080")),
    }


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    url = "https://api.example.com/data"

    raw     = fetch_data(url)
    data    = parse_json(raw)
    result  = extract_fields(data, ["name", "score"])
    display = format_result(result)

    print("Extracted data:")
    print(display)


if __name__ == "__main__":
    main()