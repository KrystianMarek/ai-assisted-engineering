"""falsify-compatible verdict emission contract.

Contract:
- stdout carries exactly one JSON object (the verdict / Policy Decision Record);
- stderr carries human-readable progress logs;
- exit code 0 = accepted (pass), 1 = rejected (fail), 2 = blocked / environment error.
"""

from __future__ import annotations

import json
import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping

    from .models import ExitCode


def log_progress(message: str) -> None:
    """Write human-readable progress to stderr so stdout remains pure JSON."""
    print(message, file=sys.stderr, flush=True)


def emit_json(payload: Mapping[str, object], exit_code: ExitCode) -> ExitCode:
    """Print exactly one JSON object to stdout and return the contract exit code."""
    print(json.dumps(payload, indent=2, sort_keys=True), flush=True)
    return exit_code
