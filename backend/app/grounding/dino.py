"""Grounding DINO adapter. Uses real pretrained weights, never fabricated predictions."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING

from .contracts import Candidate, deduplicate
from .geometry import Box

if TYPE_CHECKING:
    from PIL.Image import Image


def prepare_caption(query: str) -> str:
    """Phase 2 baseline: single English referring expression, not a translator."""
    text = " ".join(query.strip().lower().split())
    if not text or len(text) > 300:
        raise ValueError("Enter an English query of 1–300 characters")
    text = re.sub(r"^(?:find|locate|select|highlight|detect|show me)\s+", "", text)
    text = text.strip(" .?!")
    if not text or not any(c.isalpha() for c in text):
        raise ValueError("Query must contain an object description")
    return text + "."


class GroundingDino:
    MODEL_ID = "IDEA-Research/grounding-dino-tiny"

    def __init__(self, device: str = "cuda", box_threshold: float = 0.3,
                 text_threshold: float = 0.25, nms_threshold: float = 0.7):
        for threshold in (box_threshold, text_threshold, nms_threshold):
            if not 0 <= threshold <= 1:
                raise ValueError("Thresholds must be in [0, 1]")
        import torch
        from transformers import AutoModelForZeroShotObjectDetection, AutoProcessor

        if device not in {"cpu", "cuda"}:
            raise ValueError("Device must be cpu or cuda")
        if device == "cuda" and not torch.cuda.is_available():
            raise RuntimeError("CUDA unavailable. Enable Kaggle GPU or explicitly select cpu.")
        self.torch = torch
        self.device = device
        self.box_threshold = box_threshold
        self.text_threshold = text_threshold
        self.nms_threshold = nms_threshold
        self.processor = AutoProcessor.from_pretrained(self.MODEL_ID)
        self.model = AutoModelForZeroShotObjectDetection.from_pretrained(
            self.MODEL_ID, use_safetensors=True
        ).to(device).eval()

    def synchronize(self) -> None:
        if self.device == "cuda":
            self.torch.cuda.synchronize()

    def detect(self, image: Image, query: str) -> list[Candidate]:
        return self.detect_literal(image, prepare_caption(query))

    @staticmethod
    def format_literal(query: str) -> str:
        """Keep the exact text and supply only DINO's terminal delimiter."""
        return query if query.endswith(".") else query + "."

    def detect_literal(self, image: Image, query: str) -> list[Candidate]:
        image = image.convert("RGB")
        inputs = self.processor(images=image, text=self.format_literal(query),
                                return_tensors="pt").to(self.device)
        with self.torch.inference_mode():
            outputs = self.model(**inputs)
        # Transformers >=4.51.1 documented API.
        result = self.processor.post_process_grounded_object_detection(
            outputs, inputs.input_ids, threshold=self.box_threshold,
            text_threshold=self.text_threshold, target_sizes=[(image.height, image.width)]
        )[0]
        labels = result.get("text_labels")
        if labels is None:
            labels = result.get("labels")
        if labels is None:
            raise RuntimeError("No text labels returned by Grounding DINO")
        # Some batch decoders represent an empty sequence batch as one empty string.
        # Only accept this sentinel with zero scored boxes. Keep strict pairing otherwise.
        if len(result["boxes"]) == len(result["scores"]) == 0 and labels == [""]:
            return []
        candidates = []
        for xyxy, score, label in zip(result["boxes"].tolist(), result["scores"].tolist(),
                                      labels, strict=True):
            if not isinstance(label, str):
                raise RuntimeError("Unexpected numeric label; verify Transformers version")
            try:
                box = Box(*xyxy).clip(image.width, image.height)
            except ValueError:
                continue
            candidates.append(Candidate(box, float(score), label))
        return deduplicate(candidates, self.nms_threshold)
