"""Versioned public envelopes and the private service boundary."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Operation = Literal["ground", "spatial", "segment", "track"]
DetectorName = Literal["dino", "owlv2"]
Status = Literal["queued", "running", "cancelling", "cancelled", "completed", "failed"]
Outcome = Literal["detected", "selected", "not_detected", "uncertain", "clarify",
                  "unsupported", "unsupported_input", "invalid", "segmented", "empty_mask",
                  "initial_target_missing", "completed", "completed_with_gaps"]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Expression(Contract):
    text: str = Field(min_length=1, max_length=300)
    language: str = Field(min_length=1, max_length=24)


class Health(Contract):
    status: Literal["ok"]
    api: Literal["v1"]
    mode: Literal["local_development","worker_configured"]
    worker_configured: bool


class Capabilities(Health):
    languages: list[str]
    grammar: str
    spatial: str
    detectors: list[DetectorName]
    segmentation: str
    normalization: bool
    video_validator: bool
    limits: dict[str, int]


class Phrase(Contract):
    noun: str
    attributes: list[str]
    quantity: int | None
    plural: bool


class Normalized(Contract):
    raw: str
    language: str
    version: str
    status: Literal["ok", "invalid", "clarify", "unsupported"]
    prompt: str | None
    relation: str | None
    target: Phrase | None
    reference: Phrase | None
    diagnostic: str | None = None
    reason: str | None = None
    clarification: str | None = None


class Error(Contract):
    code: str
    message: str


class Failure(Contract):
    error: Error


class Problem(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(code)
        self.status = status
        self.error = Error(code=code, message=message)


class JobView(Contract):
    id: str
    operation: Operation
    status: Status
    progress: int = Field(ge=0, le=100)
    error: Error | None = None


class Artifact(Contract):
    id: str
    kind: Literal["mask", "overlay", "cutout", "tracking"]
    media_type: Literal["image/png", "application/zip"]
    size: int
    sha256: str


class Result(Contract):
    outcome: Outcome
    reason: str | None = None
    clarification: str | None = None
    details: dict = Field(default_factory=dict)
    artifacts: list[Artifact] = Field(default_factory=list)


@dataclass(frozen=True)
class Task:
    operation: Operation
    detector: DetectorName
    expression: Expression
    folder: Path

    @property
    def source(self) -> Path:
        return self.folder / ("input.mp4" if self.operation == "track" else "input.image")
