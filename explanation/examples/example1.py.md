# `examples/example1.py`

## What this example teaches

A minimal dead-code scenario.

## Live path

`main -> process -> validate`

Because `main()` runs in the `if __name__ == "__main__":` block, this chain is reachable.

## Dead functions here

- `log_result`
- `format_output`
- `unused_helper`

They are defined but no reachable function calls them.

## Beginner tip

This is the best first example to understand reachability basics.
