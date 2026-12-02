"""Persisted countdown preferences."""

from dataclasses import dataclass

DEFAULT_FONT_SIZE = 36
MIN_FONT_SIZE = 20
MAX_FONT_SIZE = 100


@dataclass(frozen=True)
class Settings:
    font_size: int = DEFAULT_FONT_SIZE

    def __post_init__(self):
        if type(self.font_size) is not int or not MIN_FONT_SIZE <= self.font_size <= MAX_FONT_SIZE:
            raise ValueError("Invalid countdown font size.")
