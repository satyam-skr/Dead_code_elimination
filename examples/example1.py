"""
Example 1: Basic dead code scenario
=====================================
Demonstrates:
  - Simple unreachable function
  - Call chain: main → process → validate (all live)
  - log_result and format_output are dead (never called from live code)
  - unused_helper is dead
"""

def main():
    """Entry point."""
    data = process("hello world")
    print(data)

def process(text):
    """Processes input text."""
    cleaned = validate(text)
    return cleaned.upper()

def validate(text):
    """Validates the input."""
    if not isinstance(text, str):
        raise TypeError("Expected string")
    return text.strip()

def log_result(result, level="INFO"):
    """
    DEAD: Logs a result to a file.
    Never called from main() or any reachable function.
    """
    with open("log.txt", "a") as f:
        f.write(f"[{level}] {result}\n")

def format_output(data, width=80):
    """
    DEAD: Formats output for display.
    Was once used, but removed from the call chain.
    """
    return data.center(width, "-")

def unused_helper():
    """
    DEAD: A helper that was written but never integrated.
    """
    return 42

# --- Entry point ---
if __name__ == "__main__":
    main()