# `dce.py` (CLI Entry Point)

## What this file does

This file is the command-line interface for the project. When you run:

```bash
python dce.py some_file.py
```

this file parses your CLI arguments, runs the DCE pipeline, prints a report, optionally writes outputs, and returns a useful exit code for CI.

## Main parts

- Argument parsing (`argparse`): reads flags like `--algorithm`, `--output`, `--report`, `--trace`.
- Pipeline call: calls `run_dce(...)` from `pipeline.py`.
- Output handling: prints report, writes report/cleaned source to files if requested.
- Optional dynamic trace: calls `tracer.py` when `--trace` is enabled.
- Exit code policy: exits with code `1` if dead code exists, else `0`.

## Why this design is good

- Keeps user interaction separate from compiler logic.
- Easy to plug into CI checks.
- Supports both static analysis and optional dynamic validation.

## Beginner tip

Think of this file as the "front desk" of the program. It does not perform analysis itself; it sends work to pipeline stages and shows results.
