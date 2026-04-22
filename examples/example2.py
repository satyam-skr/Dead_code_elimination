"""
Example 2: Recursive functions, class methods, dead methods
============================================================
Demonstrates:
  - Recursive function (fibonacci) — LIVE, must not be removed
  - Mutual recursion (is_even/is_odd) — both LIVE
  - Class with a mix of live and dead methods
  - Dead standalone function
  - Nested function inside a live function
"""

# ── Recursive function (called from main) ──────────────────────────────────

def fibonacci(n):
    """Classic recursive fibonacci. References itself → recursive."""
    if n <= 1:
        return n
    return fibonacci(n - 1) + fibonacci(n - 2)   # ← self-call


# ── Mutual recursion ────────────────────────────────────────────────────────

def is_even(n):
    """Mutually recursive with is_odd. Both must survive DCE."""
    if n == 0:
        return True
    return is_odd(n - 1)

def is_odd(n):
    """Mutually recursive with is_even. Both must survive DCE."""
    if n == 0:
        return False
    return is_even(n - 1)


# ── Class with live and dead methods ────────────────────────────────────────

class Calculator:
    """A simple calculator. Only add() and multiply() are used."""

    def __init__(self, name):
        self.name = name

    def add(self, a, b):
        """LIVE: called from main()."""
        return a + b

    def multiply(self, a, b):
        """LIVE: called from main()."""
        return a * b

    def subtract(self, a, b):
        """DEAD: defined but never called from reachable code."""
        return a - b

    def power(self, a, b):
        """DEAD: defined but never called from reachable code."""
        return a ** b

    def _internal_log(self, msg):
        """DEAD: private helper, never used."""
        print(f"[{self.name}] {msg}")


# ── Dead standalone function ─────────────────────────────────────────────────

def export_to_csv(data, filename):
    """
    DEAD: Was planned but never wired up.
    """
    import csv
    with open(filename, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerows(data)


# ── Entry point ──────────────────────────────────────────────────────────────

def main():
    # Recursive function
    print(f"fib(10) = {fibonacci(10)}")

    # Mutual recursion
    print(f"is_even(4) = {is_even(4)}")
    print(f"is_odd(7)  = {is_odd(7)}")

    # Class usage — only add() and multiply() are called
    calc = Calculator("demo")
    print(f"3 + 4 = {calc.add(3, 4)}")
    print(f"3 × 4 = {calc.multiply(3, 4)}")

    # Nested function example
    def compute_area(radius):
        """Nested function — live because main() calls it."""
        import math
        return math.pi * radius ** 2

    area = compute_area(5.0)
    print(f"Area = {area:.2f}")


if __name__ == "__main__":
    main()