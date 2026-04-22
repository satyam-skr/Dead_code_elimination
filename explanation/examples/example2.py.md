# `examples/example2.py`

## What this example teaches

More complex behavior:

- direct recursion (`fibonacci`)
- mutual recursion (`is_even`, `is_odd`)
- class methods
- nested function inside `main`
- dead standalone utility function

## Key understanding points

- Recursion should stay live if reachable from entry points.
- Mutual recursion should keep all functions in the cycle.
- Class methods need careful handling; conservative policy can keep class methods together when class is reachable.
- Nested function (`compute_area`) is live because `main` calls it.

## Beginner tip

Use this example to verify your mental model for recursion and class behavior.
