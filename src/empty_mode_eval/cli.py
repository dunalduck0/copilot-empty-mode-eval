import argparse
from collections.abc import Sequence

from empty_mode_eval.config import ConfigurationError, load_config


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="empty-mode-eval",
        description="Compare direct Azure Responses and Copilot SDK empty-mode behavior.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser(
        "validate-config",
        help="validate local target configuration without making network calls",
    )

    compare = commands.add_parser("compare", help="run a paired provider comparison")
    compare.add_argument("--scenario", action="append", dest="scenarios")
    compare.add_argument("--repetitions", type=int, default=1)
    compare.add_argument(
        "--live",
        action="store_true",
        help="allow live provider requests after offline checks pass",
    )

    report = commands.add_parser("report", help="summarize local JSONL results")
    report.add_argument("--input", default="run-data/results.jsonl")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "validate-config":
        try:
            load_config()
        except ConfigurationError as error:
            parser.exit(2, f"{parser.prog}: error: {error}\n")
        print("Configuration is valid.")
        return 0

    if args.command == "compare":
        parser.error("comparison is unavailable until provider adapters are implemented")

    if args.command == "report":
        parser.error("reporting is unavailable until local result storage is implemented")

    parser.error("unknown command")
    return 2
