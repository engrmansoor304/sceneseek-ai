"""Model-independent candidate and detector contract."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Protocol, TYPE_CHECKING

from .geometry import Box, iou

if TYPE_CHECKING:
    from PIL.Image import Image


@dataclass(frozen=True)
class Candidate:
    box: Box
    score: float
    label: str

    def __post_init__(self) -> None:
        if not math.isfinite(self.score) or not 0 <= self.score <= 1:
            raise ValueError("Model score must be finite and in [0, 1]")


class Detector(Protocol):
    def detect(self, image: Image, query: str) -> list[Candidate]: ...


def deduplicate(candidates: list[Candidate], threshold: float = 0.7) -> list[Candidate]:
    """Greedy same-label suppression in descending model score order."""
    if not math.isfinite(threshold) or not 0 <= threshold <= 1:
        raise ValueError("NMS threshold must be in [0, 1]")
    kept: list[Candidate] = []
    for candidate in sorted(candidates, key=lambda item: item.score, reverse=True):
        if not any(candidate.label.casefold() == other.label.casefold()
                   and iou(candidate.box, other.box) > threshold for other in kept):
            kept.append(candidate)
    return kept
