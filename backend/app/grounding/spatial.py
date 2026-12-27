"""Single-relation grounding. No dataset access, model loading or review logic."""
from __future__ import annotations

from dataclasses import dataclass
from math import hypot
from typing import TYPE_CHECKING, Sequence

from ..normalization import normalize_query
from .contracts import Candidate, Detector
from .geometry import Box, iou

if TYPE_CHECKING:
    from PIL.Image import Image


VERSION = "spatial-1"
AXES = {"left_of": (0, -1), "right_of": (0, 1), "above": (1, -1), "below": (1, 1)}
RELATIONS = frozenset(AXES) | {"near"}
# Explicit development heuristics. None of these signals are probabilities.
MIN_MATCH = 0.30
MIN_GEOMETRY = 0.45
MIN_MARGIN = 0.06
SAME_REGION_IOU = 0.85


@dataclass(frozen=True)
class Plan:
    status: str
    grammar: str
    relation: str | None = None
    target: str | None = None
    reference: str | None = None
    reason: str | None = None
    clarification: str | None = None


def plan_query(text: str, language: str) -> Plan:
    """Only the expression and language enter the grammar."""
    parsed = normalize_query(text, language)
    grammar = parsed["version"]
    if parsed["status"] != "ok":
        return Plan(parsed["status"], grammar, reason=parsed["diagnostic"],
                    clarification=parsed["clarification"])
    relation = parsed["relation"]
    if relation not in RELATIONS:
        return Plan("clarify", grammar, reason="missing_relation",
                    clarification="Which reference object and spatial relation should I use?")
    roles = (parsed["target"], parsed["reference"])
    if any(role["plural"] or role["quantity"] not in (None, 1) for role in roles):
        return Plan("clarify", grammar, relation, reason="multiple_objects",
                    clarification="Please specify one target and one reference object.")
    target, reference = (" ".join([*role["attributes"], role["noun"]]) for role in roles)
    return Plan("ready", grammar, relation, target, reference)


@dataclass(frozen=True)
class Region:
    index: int
    candidate: Candidate
    normalized: Box


@dataclass(frozen=True)
class Pair:
    target: Region
    reference: Region
    dx: float
    dy: float
    center_distance: float
    edge_gap: float
    signed_offset: float | None
    geometry: float
    rank_score: float
    rejection: str | None


@dataclass(frozen=True)
class Decision:
    status: str
    reason: str
    targets: tuple[Region, ...]
    references: tuple[Region, ...]
    ranking: tuple[Pair, ...] = ()
    selected: Pair | None = None
    margin: float | None = None
    clarification: str | None = None


@dataclass(frozen=True)
class Result:
    plan: Plan
    decision: Decision | None
    version: str = VERSION


def _regions(items: Sequence[Candidate], size: tuple[int, int]) -> tuple[Region, ...]:
    # Use geometric order for stable role IDs, even if a detector permutes ties.
    ordered = sorted(items, key=lambda c: (-c.score, c.box.as_list(), c.label))
    return tuple(Region(i, c, c.box.normalized(*size)) for i, c in enumerate(ordered))


def _pair(t: Region, r: Region, relation: str) -> Pair:
    a, b = t.normalized, r.normalized
    dx = ((a.x1 + a.x2) - (b.x1 + b.x2)) / 2
    dy = ((a.y1 + a.y2) - (b.y1 + b.y2)) / 2
    distance = hypot(dx, dy)
    gap = hypot(max(0, a.x1 - b.x2, b.x1 - a.x2), max(0, a.y1 - b.y2, b.y1 - a.y2))
    offset = None
    if relation == "near":
        # Contact alone is insufficient for very large boxes with distant centers.
        geometry = max(0.0, 1 - (0.65 * gap + 0.35 * distance) / 0.35)
    else:
        axis, sign = AXES[relation]
        offset = sign * (dx, dy)[axis]
        extent = ((a.x2 - a.x1 + b.x2 - b.x1), (a.y2 - a.y1 + b.y2 - b.y1))[axis] / 2
        # A small center shift on overlapping boxes gives weak directional evidence.
        separation = min(1.0, max(0.0, offset) / max(0.02, extent))
        alignment = max(0.0, offset) / distance if distance else 0.0
        geometry = separation * (0.3 + 0.7 * alignment) * (1 - 0.2 * min(1.0, gap))
    score = 0.65 * geometry + 0.20 * t.candidate.score + 0.15 * r.candidate.score
    rejection = None
    if iou(a, b) >= SAME_REGION_IOU:
        rejection = "same_region"
    elif offset is not None and offset <= 0:
        rejection = "wrong_direction"
    elif geometry < MIN_GEOMETRY:
        rejection = "weak_geometry"
    elif min(t.candidate.score, r.candidate.score) < MIN_MATCH:
        rejection = "weak_visual_match"
    return Pair(t, r, dx, dy, distance, gap, offset, geometry, score, rejection)


def rank_pairs(targets: Sequence[Candidate], references: Sequence[Candidate],
               size: tuple[int, int], relation: str) -> Decision:
    """Rank pixel-space detections from the same image and adapter."""
    if relation not in RELATIONS:
        raise ValueError("Unsupported spatial relation")
    if len(size) != 2 or any(type(n) is not int or n <= 0 for n in size):
        raise ValueError("Expected positive integer image width and height")
    ts, rs = _regions(targets, size), _regions(references, size)
    if not ts or not rs:
        reason = "missing_both" if not ts and not rs else ("missing_target" if not ts else "missing_reference")
        return Decision("not_detected", reason, ts, rs)
    pairs = tuple(sorted((_pair(t, r, relation) for t in ts for r in rs),
                         key=lambda p: (p.rejection is not None, -p.rank_score,
                                        p.target.index, p.reference.index)))
    best = pairs[0]
    if best.rejection:
        return Decision("uncertain", "no_supported_pair", ts, rs, pairs,
                        clarification="Could you describe the two objects or their positions more precisely?")
    margin = None
    if len(pairs) > 1 and pairs[1].rejection is None:
        margin = best.rank_score - pairs[1].rank_score
        contenders = [p for p in pairs if not p.rejection and best.rank_score - p.rank_score < MIN_MARGIN]
        if len(contenders) > 1:
            target_tie = any(p.target != best.target for p in contenders)
            reference_tie = any(p.reference != best.reference for p in contenders)
            role = "both" if target_tie and reference_tie else ("target" if target_tie else "reference")
            question = {"target": "Which target did you mean?", "reference": "Which reference did you mean?",
                        "both": "Which target and reference did you mean?"}[role]
            return Decision("clarify", "ambiguous_" + role, ts, rs, pairs,
                            margin=margin, clarification=question)
    return Decision("selected", "best_supported_pair", ts, rs, pairs, selected=best, margin=margin)


def ground_spatial(image: Image, text: str, language: str, detector: Detector) -> Result:
    """Keep both detector calls independent. Propagate actual inference errors."""
    plan = plan_query(text, language)
    if plan.status != "ready":
        return Result(plan, None)
    assert plan.target and plan.reference and plan.relation
    targets = tuple(detector.detect(image, plan.target))
    references = tuple(detector.detect(image, plan.reference))
    return Result(plan, rank_pairs(targets, references, image.size, plan.relation))
