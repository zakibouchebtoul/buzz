"""Offline-safe pytest collection for optional application dependencies."""

from __future__ import annotations

import importlib.util
from pathlib import Path


collect_ignore: list[str] = []

# The main Buzz test suite imports optional transcription backends during
# collection. In restricted/offline environments those dependencies may not
# be installed, so ignore that suite instead of crashing before collection.
if importlib.util.find_spec("whisper") is None:
    collect_ignore.append(str(Path("tests")))
