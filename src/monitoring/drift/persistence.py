"""
Thread-safe persistence layer for River drift detector states and event history.
Persists detector parameters, rolling counters, and detected drift events locally.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import threading
import time
from typing import Any, Dict, List, Optional

logger = logging.getLogger("drift_persistence")

DEFAULT_STORAGE_DIR = Path("data/monitoring/drift")


class DriftPersistenceManager:
    """Manages thread-safe serialization and deserialization of drift detectors."""

    def __init__(self, storage_dir: Optional[Path | str] = None):
        self.storage_dir = Path(storage_dir or DEFAULT_STORAGE_DIR)
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.state_file = self.storage_dir / "drift_state.json"
        self.events_file = self.storage_dir / "drift_events.jsonl"
        self._lock = threading.Lock()

    def record_event(self, event: Dict[str, Any]) -> None:
        """Appends a detected drift event to the JSONL log in a thread-safe manner."""
        with self._lock:
            try:
                event_record = dict(event)
                if "timestamp" not in event_record:
                    event_record["timestamp"] = time.time()
                line = json.dumps(event_record) + "\n"
                with open(self.events_file, "a", encoding="utf-8") as f:
                    f.write(line)
            except Exception as e:
                logger.error("Failed to append drift event to %s: %s", self.events_file, e)

    def load_events(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Reads the most recent drift events from the JSONL log."""
        with self._lock:
            if not self.events_file.exists():
                return []
            try:
                events = []
                with open(self.events_file, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line:
                            try:
                                events.append(json.loads(line))
                            except json.JSONDecodeError:
                                continue
                # Return newest first
                events.reverse()
                return events[:limit]
            except Exception as e:
                logger.error("Failed to read drift events from %s: %s", self.events_file, e)
                return []

    def save_state(self, state: Dict[str, Any]) -> bool:
        """Saves overall detector telemetry and feature metadata atomically."""
        with self._lock:
            try:
                tmp_file = self.state_file.with_suffix(".tmp")
                with open(tmp_file, "w", encoding="utf-8") as f:
                    json.dump(state, f, indent=2)
                # Atomic replace on POSIX, replace on Windows
                if os.name == "nt" and self.state_file.exists():
                    self.state_file.unlink()
                tmp_file.rename(self.state_file)
                return True
            except Exception as e:
                logger.error("Failed to save drift detector state to %s: %s", self.state_file, e)
                return False

    def load_state(self) -> Optional[Dict[str, Any]]:
        """Loads saved detector state from disk, if available."""
        with self._lock:
            if not self.state_file.exists():
                return None
            try:
                with open(self.state_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                logger.error("Failed to load drift detector state from %s: %s", self.state_file, e)
                return None

    def clear(self) -> None:
        """Clears state and events (used for controlled test resets)."""
        with self._lock:
            if self.state_file.exists():
                try:
                    self.state_file.unlink()
                except Exception:
                    pass
            if self.events_file.exists():
                try:
                    self.events_file.unlink()
                except Exception:
                    pass
