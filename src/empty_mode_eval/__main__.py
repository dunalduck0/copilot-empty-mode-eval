"""Entry point for `python -m empty_mode_eval` delegating to `cli.main` (`C-05`)."""

from __future__ import annotations

from empty_mode_eval.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
