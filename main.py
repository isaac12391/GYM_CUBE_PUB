#!/usr/bin/env python3
#
"""Run the GYM CUBE display and physical-button interface."""

import os

os.environ.setdefault("SDL_VIDEO_WINDOW_POS", "0,0")

try:
    from app import GymLogger
except ModuleNotFoundError as error:
    if error.name != "pygame":
        raise
    raise SystemExit(
        "pygame is required to run GYM CUBE. Install dependencies with "
        "`python -m pip install -r requirements.txt`."
    ) from error


if __name__ == "__main__":
    GymLogger().run()