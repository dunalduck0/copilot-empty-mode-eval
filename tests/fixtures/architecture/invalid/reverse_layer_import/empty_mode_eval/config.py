"""Invalid config module importing cli (violates A-01)."""

from empty_mode_eval.cli import main


def load_config() -> None:
    return None
