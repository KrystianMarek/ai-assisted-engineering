"""Command-line interface for {{PROJECT_NAME}}."""

from __future__ import annotations

import argparse
import json
import sys
from typing import TYPE_CHECKING

from .core import summarize_values

if TYPE_CHECKING:
    from collections.abc import Sequence


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="{{PROJECT_NAME}}")
    parser.add_argument(
        "--values",
        default="10,20,30",
        help="Comma-separated non-negative integers to summarize",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    try:
        parsed = [int(chunk.strip()) for chunk in str(args.values).split(",") if chunk.strip()]
        summary = summarize_values(parsed)
    except ValueError as exc:
        print(json.dumps({"project": "{{PROJECT_NAME}}", "status": "error", "detail": str(exc)}))
        return 1

    print(
        json.dumps(
            {
                "project": summary.project,
                "status": summary.status,
                "count": summary.count,
                "total": summary.total,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
