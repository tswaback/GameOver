"""Countdown transitions, independent of Qt and Windows."""

from dataclasses import dataclass, replace
from math import ceil
from typing import Literal, Protocol
from uuid import uuid4

Status = Literal["idle", "running", "paused", "expired_pending", "expired"]
MAX_MINUTES = 999_999
ACTIVE = {"running", "paused"}


@dataclass(frozen=True)
class Clock:
    wall: int
    ticks: int
    boot: str | None


@dataclass(frozen=True)
class Countdown:
    status: Status = "idle"
    id: str = ""
    duration: int = 0
    started: int = 0
    deadline: int = 0
    paused: int = 0
    anchor: int = 0
    tick_deadline: int = 0
    boot: str | None = None
    audio_played: bool = False


class TimerStore(Protocol):
    def load_countdown(self) -> Countdown: ...

    def save_countdown(self, timer: Countdown) -> None: ...


def remaining(timer: Countdown, now: Clock) -> int:
    if timer.status == "paused":
        return timer.paused
    if timer.status != "running":
        return 0
    wall_remaining = timer.deadline - now.wall
    if timer.boot is not None and now.boot == timer.boot:
        wall_remaining = min(wall_remaining, timer.tick_deadline - now.ticks)
    elif now.wall < timer.anchor:
        return 0
    return max(0, min(timer.duration, wall_remaining))


class Timer:
    def __init__(self, store: TimerStore):
        self.store = store
        self.state = store.load_countdown()

    def _save(self, state: Countdown) -> None:
        self.store.save_countdown(state)
        self.state = state

    def start(self, minutes: int, now: Clock) -> None:
        if self.state.status not in {"idle", "expired"}:
            raise ValueError("A countdown is already scheduled.")
        if type(minutes) is not int or not 1 <= minutes <= MAX_MINUTES:
            raise ValueError("Enter a positive whole number of minutes.")
        duration = minutes * 60_000
        self._save(
            Countdown(
                "running",
                uuid4().hex,
                duration,
                now.wall,
                now.wall + duration,
                anchor=now.wall,
                tick_deadline=now.ticks + duration,
                boot=now.boot,
            )
        )

    def tick(self, now: Clock) -> tuple[int, bool]:
        """Return remaining milliseconds and whether to play the cue."""
        left = remaining(self.state, now)
        if self.state.status != "running":
            return left, False
        if left == 0:
            self._save(replace(self.state, status="expired_pending"))
            return 0, False
        if now.boot is not None and self.state.boot != now.boot:
            self._save(
                replace(self.state, anchor=now.wall, boot=now.boot, tick_deadline=now.ticks + left)
            )
        cue = left <= 5000 and not self.state.audio_played
        if cue:
            self._save(replace(self.state, audio_played=True))
        return left, cue

    def confirm_lock(self) -> None:
        if self.state.status == "expired_pending":
            self._save(replace(self.state, status="expired"))

    def pause(self, now: Clock) -> None:
        left = remaining(self.state, now)
        if self.state.status == "running" and left > 0:
            self._save(replace(self.state, status="paused", paused=left))

    def resume(self, now: Clock) -> None:
        if self.state.status == "paused":
            left = self.state.paused
            self._save(
                replace(
                    self.state,
                    status="running",
                    deadline=now.wall + left,
                    paused=0,
                    anchor=now.wall,
                    tick_deadline=now.ticks + left,
                    boot=now.boot,
                )
            )

    def stop(self, now: Clock) -> None:
        if self.state.status in ACTIVE and remaining(self.state, now) > 0:
            self._save(Countdown())


GREEN = (62, 255, 81)
YELLOW = (255, 240, 28)
RED = (255, 49, 61)


def color_at(fraction: float) -> tuple[int, int, int]:
    if fraction >= 0.5:
        first, second, position = YELLOW, GREEN, min(1, (fraction - 0.5) * 2)
    else:
        first, second, position = RED, YELLOW, max(0, (fraction - 0.1) / 0.4)
    return tuple(round(a + (b - a) * position) for a, b in zip(first, second))


@dataclass(frozen=True)
class Display:
    text: str
    color: tuple[int, int, int]
    scale: int = 1
    pulse_hz: float = 0


def display(left: int, duration: int, paused: bool = False) -> Display:
    seconds = ceil(left / 1000)
    if 0 < seconds <= 30:
        frequency = 1.0 if seconds >= 16 else 1.8 if seconds >= 6 else 3.2
        return Display(str(seconds), RED, 2, 0 if paused else frequency)
    minutes, seconds = divmod(seconds, 60)
    return Display(f"{minutes:02d}:{seconds:02d}", color_at(left / duration))
