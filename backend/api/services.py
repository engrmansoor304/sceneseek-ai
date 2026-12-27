"""Adapt existing models without exposing an oracle prompt or local model fallback."""
from __future__ import annotations

from dataclasses import asdict
from hashlib import sha256
from typing import Callable
from zipfile import ZipFile

from ..app.grounding.dino import GroundingDino
from ..app.grounding.images import load_image
from ..app.grounding.owlv2 import OwlV2, UnsupportedTextLength
from ..app.grounding.spatial import ground_spatial, plan_query
from ..app.normalization import normalize_query
from ..app.segmentation.render import products
from ..app.segmentation.sam21 import Sam21, Selection
from ..app.tracking.pipeline import track
from ..app.tracking.sam_video import SamVideo
from evaluation.run_video import decode
from .contracts import Result, Task
from .media import FILES

Progress = Callable[[int], None]
DETECTORS = {"dino": GroundingDino, "owlv2": OwlV2}


def resolve(task: Task) -> Result | None:
    """Pure language decisions are available even with no connected worker."""
    expr = task.expression
    if task.operation == "ground":
        parsed = normalize_query(expr.text, expr.language)
        if parsed["status"] != "ok":
            return Result(outcome=parsed["status"], reason=parsed.get("diagnostic"),
                          clarification=parsed.get("clarification"))
    else:
        plan = plan_query(expr.text, expr.language)
        if plan.status != "ready":
            return Result(outcome=plan.status, reason=plan.reason, clarification=plan.clarification)
    return None


class ModelServices:
    """Trusted worker implementation. Construction is lazy and dependency-injectable."""
    def __init__(self, detectors=None, segmenter=Sam21, stream=SamVideo, decoder=decode):
        self.detectors = DETECTORS if detectors is None else detectors
        self.segmenter = segmenter
        self.stream = stream
        self.decoder = decoder

    def run(self, task: Task, progress: Progress) -> Result:
        refusal = resolve(task)
        if refusal:
            return refusal
        progress(10)
        try:
            if task.operation == "track":
                return self.video(task, progress)
            return self.image(task, progress)
        except UnsupportedTextLength:
            return Result(outcome="unsupported_input", reason="model_token_limit")

    def image(self, task: Task, progress: Progress) -> Result:
        image = load_image(task.source)
        expr = task.expression
        detector = self.detectors[task.detector]()
        progress(30)
        details = dict(detector=task.detector, size=list(image.size))
        if task.operation == "ground":
            prompt = normalize_query(expr.text, expr.language)["prompt"]
            hits = detector.detect(image, prompt)
            details["candidates"] = [
                dict(xyxy=c.box.as_list(), normalized=c.box.normalized(*image.size).as_list(),
                     match=c.score, label=c.label) for c in hits]
            return Result(outcome="detected" if hits else "not_detected", details=details)
        grounded = ground_spatial(image, expr.text, expr.language, detector)
        selection = Selection.from_spatial(grounded)
        progress(55)
        decision = grounded.decision
        details.update(engine=grounded.version, relation=grounded.plan.relation,
                       selection=asdict(selection), decision=asdict(decision) if decision else None)
        if selection.state != "selected" or task.operation == "spatial":
            return Result(outcome=selection.state, details=details,
                          reason=decision.reason if decision else grounded.plan.reason,
                          clarification=decision.clarification if decision else grounded.plan.clarification)
        del detector
        mask = self.segmenter().segment(image, selection)
        if mask.status not in ("ok", "empty_mask"):
            raise RuntimeError("Unexpected SAM state")
        details.update(processing_ms=mask.processing_ms, predicted_iou=mask.prediction.predicted_iou,
                       object_logit=mask.prediction.object_logit)
        if mask.status == "empty_mask":
            return Result(outcome="empty_mask", details=details)
        progress(80)
        for kind, product in products(image, mask).items():
            if kind in ("mask", "overlay", "cutout"):
                with (task.folder / FILES[kind]).open("xb") as file:
                    product.save(file, format="PNG")
        return Result(outcome="segmented", details=details)

    def video(self, task: Task, progress: Progress) -> Result:
        frames, fps = self.decoder(task.source, sha256(task.source.read_bytes()).hexdigest())
        expr = task.expression
        output = task.folder / "frames"
        progress(20)

        def stream():
            base = self.stream()

            class ReportingStream:
                def step(self, image, prompt):
                    obs = base.step(image, prompt)
                    progress(25 + (obs.index+1)*60//len(frames))
                    return obs

            return ReportingStream()

        report = track(frames, fps, expr.text, expr.language, self.detectors[task.detector],
                       stream, output, metadata={"detector":task.detector})
        grounding = report.get("grounding", {})
        if report["status"] == "failed":
            if report.get("error") == "UnsupportedTextLength":
                return Result(outcome="unsupported_input", reason="model_token_limit")
            raise RuntimeError("Tracking failed")
        if report["status"] == "grounding_skipped":
            return Result(outcome=grounding["state"], reason=grounding.get("reason"),
                          clarification=grounding.get("clarification"))
        progress(90)
        with ZipFile(task.folder / FILES["tracking"], "x") as archive:
            archive.write(output/"report.json", "report.json")
            for i, row in enumerate(report["frames"]):
                for name in row["artifacts"]:
                    if name not in (f"mask-{i:04d}.png", f"frame-{i:04d}.png"):
                        raise ValueError("Invalid artifact")
                    archive.write(output/name, name)
        return Result(outcome=report["status"], details={key:report[key] for key in
                      ("grounding","counts","size","source_fps","timing","metadata")})
