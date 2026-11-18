"""Resolve the Lite home separately from other Pulse installations."""
import os
from pathlib import Path

HOME_ENV = "PULSE_LITE_HOME"


def resolve_home(values=()):
    if any(not value.strip() for value in values):
        raise ValueError("Specify a nonempty home directory.")
    alternatives = {Path(value).expanduser().resolve() for value in values}
    if len(alternatives) > 1:
        raise ValueError("The supplied home flags resolve to different homes.")
    return next(iter(alternatives), Path(os.environ.get(HOME_ENV) or "~/.pulse-lite").expanduser().resolve())
