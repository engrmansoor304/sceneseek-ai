"""Ground once, propagate one ID, retain missing and failed frames explicitly."""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from typing import Callable, Sequence

from PIL import Image, ImageDraw

from ..grounding.contracts import Detector
from ..grounding.geometry import Box
from ..grounding.spatial import VERSION as ENGINE, ground_spatial, plan_query
from ..normalization import LANGUAGES, VERSION as GRAMMAR
from ..segmentation.sam21 import MODEL, REVISION, Selection, pixel_box, validate_mask
from .sam_video import Observation, Stream

VERSION = "video-07-v1"
LIMIT = 96


def validate_clip(size: tuple[int, int], count: int, fps: float) -> None:
    if not (2 <= count <= LIMIT and 1 <= fps <= 30.1 and count / fps <= 8.01
            and max(size) <= 1280 and min(size) >= 32 and size[0]*size[1] <= 1280*720):
        raise ValueError("Expected 2–96 frames, 1–30 fps, <=8 s and <=720p")


def elapsed(start: int) -> float:
    return (perf_counter_ns() - start) / 1e6


def save_png(path: Path, image: Image.Image) -> str:
    with path.open("xb") as file:
        image.save(file, format="PNG")
    return sha256(path.read_bytes()).hexdigest()


def validate_output(obs: Observation, index: int, size: tuple[int, int]) -> None:
    if obs.index != index or obs.object_id != 1:
        raise ValueError("Unexpected frame or track ID")
    validate_mask(obs.mask, size)
    if obs.presence_logit is not None and not isfinite(obs.presence_logit):
        raise ValueError("Non-finite object score")


def export_frame(folder: Path, image: Image.Image, row: dict, obs: Observation, gap: int) -> int:
    """Keep the actual binary output. Never extrapolate or substitute a previous mask."""
    bounds = obs.mask.getbbox()
    box = Box(*bounds) if bounds else None
    absent = obs.presence_logit is not None and obs.presence_logit <= 0
    if not box:
        state = "empty_mask"
    elif absent:
        state = "presence_conflict"
    else:
        state = "reappeared_unverified" if gap else "mask_present"
    gap = gap + 1 if not box or absent else 0
    row.update(status=state, object_id=obs.object_id, presence_logit=obs.presence_logit,
               possible_occlusion_or_exit=bool(gap), consecutive_missing=gap,
               area_px=obs.mask.histogram()[255], mask_xyxy=list(bounds) if bounds else None,
               normalized_xyxy=box.normalized(*image.size).as_list() if box else None)
    stem = f"{obs.index:04d}"
    mask = f"mask-{stem}.png"
    view = f"frame-{stem}.png"
    color = "#ffb562" if gap else "#40e0ba"
    preview = image.copy()
    if box:
        tint = Image.blend(image, Image.new("RGB", image.size, color), .42)
        preview.paste(tint, mask=obs.mask)
        preview_draw = ImageDraw.Draw(preview)
        x,y,u,v = bounds
        preview_draw.rectangle((x,y,u-1,v-1), outline=color, width=2)
    draw = ImageDraw.Draw(preview)
    label = f"ID 1 | {obs.index} | {state}"
    draw.rectangle(draw.textbbox((3,3),label), fill="#0a101b")
    draw.text((3,3),label,fill=color)
    row["artifacts"] = {mask:save_png(folder/mask, obs.mask), view:save_png(folder/view, preview)}
    return gap


def track(frames: Sequence[Image.Image], fps: float, text: str, language: str,
          detector_factory: Callable[[], Detector], stream_factory: Callable[[], Stream],
          folder: Path, *, metadata: dict) -> dict:
    if language not in LANGUAGES or not frames:
        raise ValueError("Invalid language or empty clip")
    size = frames[0].size
    validate_clip(size, len(frames), fps)
    if any(f.mode != "RGB" or f.size != size for f in frames):
        raise ValueError("Each frame must use the same original RGB grid")
    folder.mkdir(parents=True, exist_ok=False)
    rows = [dict(index=i, time_s=i/fps, status="not_attempted", artifacts={}) for i in range(len(frames))]
    report = dict(version=VERSION, scope="Private engineering diagnostic only. No accuracy estimate.",
                  metadata=metadata, size=list(size), source_fps=fps, language=language,
                  query_sha256=sha256(text.encode()).hexdigest(), grammar=GRAMMAR, engine=ENGINE,
                  model=MODEL, revision=REVISION, frames=rows, status="not_started")
    times = report["timing"] = {}
    start = perf_counter_ns()
    stage = "parsing"
    current = None
    try:
        plan = plan_query(text, language)
        report["grounding"] = dict(state=plan.status, reason=plan.reason, relation=plan.relation,
                                   clarification=plan.clarification)
        if plan.status != "ready" or plan.clarification:
            report["status"] = "grounding_skipped"
        else:
            stage = "detector_load"
            clock = perf_counter_ns()
            detector = detector_factory()
            times["detector_load_ms"] = elapsed(clock)
            stage = "grounding"
            clock = perf_counter_ns()
            result = ground_spatial(frames[0], text, language, detector)
            if hasattr(detector, "synchronize"):
                detector.synchronize()
            times["grounding_ms"] = elapsed(clock)
            del detector
            selection = Selection.from_spatial(result)
            report["grounding"].update(asdict(selection), reason=result.decision.reason if result.decision else None,
                                       clarification=result.decision.clarification if result.decision else None)
            if selection.state != "selected":
                report["status"] = "grounding_skipped"
            else:
                prompt = pixel_box(selection.normalized, size)
                report["grounding"]["prompt_xyxy"] = prompt.as_list()
                stage = "video_load"
                clock = perf_counter_ns()
                stream = stream_factory()
                times["video_load_ms"] = elapsed(clock)
                gap = 0
                for i, (image, current) in enumerate(zip(frames, rows)):
                    stage = "initialization" if i == 0 else "propagation"
                    clock = perf_counter_ns()
                    obs = stream.step(image, prompt if i == 0 else None)
                    validate_output(obs, i, size)
                    current["processing_ms"] = elapsed(clock)
                    if i == 0:
                        times["initialization_ms"] = current["processing_ms"]
                    stage = "export"
                    clock = perf_counter_ns()
                    gap = export_frame(folder, image, current, obs, gap)
                    current["export_ms"] = elapsed(clock)
                    if i == 0 and gap:
                        report["status"] = "initial_target_missing"
                        break
                else:
                    report["status"] = "completed_with_gaps" if any(
                        r["possible_occlusion_or_exit"] for r in rows) else "completed"
                    report["unresolved_at_end"] = bool(gap)
                    report["last_gap_frames"] = gap
    except Exception as exc:
        report.update(status="failed", failure_stage=stage, error=type(exc).__name__)
        if current is not None:
            current.update(status="failed", failure_stage=stage, attempt_ms=elapsed(clock))
    propagated = [r["processing_ms"] for r in rows[1:] if "processing_ms" in r]
    duration = sum(propagated)
    times.update(propagated=len(propagated), propagation_total_ms=duration,
                 propagation_median_ms=median(propagated) if propagated else None,
                 propagation_fps=1000*len(propagated)/duration if duration else None,
                 pipeline_ms=elapsed(start))
    report["counts"] = dict(Counter(r["status"] for r in rows))
    with (folder/"report.json").open("x", encoding="utf8") as file:
        json.dump(report, file, allow_nan=False, indent=2)
    return report
