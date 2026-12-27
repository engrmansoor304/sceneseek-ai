"""Bounding-box utilities. Coordinates are pixel-space xyxy (exclusive max edges)."""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Box:
    x1: float
    y1: float
    x2: float
    y2: float

    def __post_init__(self) -> None:
        if not all(math.isfinite(value) for value in self.as_list()):
            raise ValueError("Box coordinates must be finite")
        if self.x2 <= self.x1 or self.y2 <= self.y1:
            raise ValueError("Box must have positive width and height")

    def as_list(self) -> list[float]:
        return [self.x1, self.y1, self.x2, self.y2]

    @property
    def area(self) -> float:
        return (self.x2 - self.x1) * (self.y2 - self.y1)

    def clip(self, width: int, height: int) -> Box:
        if width <= 0 or height <= 0:
            raise ValueError("Image dimensions must be positive")
        return Box(max(0, min(width, self.x1)), max(0, min(height, self.y1)),
                   max(0, min(width, self.x2)), max(0, min(height, self.y2)))

    def normalized(self, width: int, height: int) -> Box:
        clipped = self.clip(width, height)
        return Box(clipped.x1 / width, clipped.y1 / height,
                   clipped.x2 / width, clipped.y2 / height)


def iou(a: Box, b: Box) -> float:
    intersection = max(0.0, min(a.x2, b.x2) - max(a.x1, b.x1)) * max(
        0.0, min(a.y2, b.y2) - max(a.y1, b.y1))
    return intersection / (a.area + b.area - intersection)
