"""Small per-user SQLite database with transactional updates."""

import json
import sqlite3
from dataclasses import asdict
from pathlib import Path

from .countdown import MAX_MINUTES, Countdown
from .settings import Settings


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA synchronous = FULL")
        with self.db:
            self.db.execute("CREATE TABLE IF NOT EXISTS state (name TEXT PRIMARY KEY, value TEXT)")

    def close(self):
        self.db.close()

    def _load(self, name: str, default):
        row = self.db.execute("SELECT value FROM state WHERE name = ?", (name,)).fetchone()
        return json.loads(row[0]) if row else default

    def _save(self, name: str, value) -> None:
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO state VALUES (?, ?)",
                (name, json.dumps(value, separators=(",", ":"))),
            )

    def load_countdown(self) -> Countdown:
        timer = Countdown(**self._load("timer", {}))
        if timer.status not in {"idle", "running", "paused", "expired_pending", "expired"}:
            raise ValueError("Invalid timer status.")
        if timer.status != "idle":
            times = (
                timer.duration,
                timer.started,
                timer.deadline,
                timer.paused,
                timer.anchor,
                timer.tick_deadline,
            )
            if any(type(value) is not int or value < 0 for value in times):
                raise ValueError("Invalid timer timestamps.")
            if (
                not timer.id
                or not 0 < timer.duration <= MAX_MINUTES * 60_000
                or not timer.deadline
                or type(timer.audio_played) is not bool
            ):
                raise ValueError("Invalid timer record.")
            if timer.status == "paused" and not 0 < timer.paused <= timer.duration:
                raise ValueError("Invalid paused duration.")
        return timer

    def save_countdown(self, timer: Countdown) -> None:
        self._save("timer", asdict(timer))

    def load_settings(self) -> Settings:
        return Settings(**self._load("settings", {}))

    def save_settings(self, settings: Settings) -> None:
        self._save("settings", asdict(settings))

    def load_auth(self) -> dict:
        record = self._load("auth", {"credential": None, "failures": 0})
        if type(record["failures"]) is not int or record["failures"] < 0:
            raise ValueError("Invalid PIN attempt count.")
        return record

    def save_auth(self, record: dict) -> None:
        self._save("auth", record)
