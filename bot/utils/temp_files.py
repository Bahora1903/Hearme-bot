"""Async temporary directory management with guaranteed cleanup."""

from __future__ import annotations

import shutil
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path


@asynccontextmanager
async def temp_task_dir(base_dir: Path | str) -> AsyncIterator[Path]:
    """Create a unique temporary directory for a single media task and delete it afterwards."""
    root = Path(base_dir)
    root.mkdir(parents=True, exist_ok=True)
    task_dir = root / uuid.uuid4().hex
    task_dir.mkdir(parents=True, exist_ok=True)
    try:
        yield task_dir
    finally:
        shutil.rmtree(task_dir, ignore_errors=True)
