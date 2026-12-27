"""Single-expression OWLv2 baseline using the notebook 01 processor API."""
from __future__ import annotations

from PIL.Image import Image

from .contracts import Candidate, deduplicate
from .dino import prepare_caption
from .geometry import Box


class UnsupportedTextLength(ValueError):
    """The full text cannot fit the loaded OWLv2 position embeddings."""

    def __init__(self, tokens: int, limit: int):
        self.tokens = tokens
        self.limit = limit
        super().__init__(f"OWLv2 requires {tokens} tokens, model capacity is {limit}")


class OwlV2:
    MODEL_ID = "google/owlv2-base-patch16-ensemble"

    def __init__(self, device: str = "cuda", box_threshold: float = 0.30,
                 nms_threshold: float = 0.70):
        if device not in {"cpu", "cuda"}:
            raise ValueError("Device must be cpu or cuda")
        if not (0 <= box_threshold <= 1 and 0 <= nms_threshold <= 1):
            raise ValueError("Thresholds must be in [0, 1]")

        import torch
        from transformers import AutoModelForZeroShotObjectDetection, AutoProcessor

        if device == "cuda" and not torch.cuda.is_available():
            raise RuntimeError("CUDA unavailable. Enable the Kaggle GPU.")
        self.torch = torch
        self.device = device
        self.box_threshold = box_threshold
        self.nms_threshold = nms_threshold
        self.processor = AutoProcessor.from_pretrained(self.MODEL_ID)
        self.model = AutoModelForZeroShotObjectDetection.from_pretrained(
            self.MODEL_ID, use_safetensors=True
        ).to(device).eval()

    def synchronize(self) -> None:
        if self.device == "cuda":
            self.torch.cuda.synchronize()

    def detect(self, image: Image, query: str) -> list[Candidate]:
        return self.detect_literal(image, prepare_caption(query).removesuffix("."))

    @staticmethod
    def format_literal(query: str) -> str:
        return query

    def detect_literal(self, image: Image, query: str) -> list[Candidate]:
        phrase = self.format_literal(query)
        labels = [[phrase]]
        inputs = self.processor(images=image.convert("RGB"), text=labels,
                                truncation=False, return_tensors="pt")
        width = int(inputs.input_ids.shape[-1])
        limit = int(self.model.config.text_config.max_position_embeddings)
        if width > limit:
            # Padding alone is a processor mismatch, not an unsupported expression.
            tokens = len(self.processor.tokenizer(phrase, padding=False, truncation=False,
                                                  add_special_tokens=True)["input_ids"])
            if tokens > limit:
                raise UnsupportedTextLength(tokens, limit)
            raise RuntimeError("OWLv2 processor padding exceeds position capacity")
        inputs = inputs.to(self.device)
        with self.torch.inference_mode():
            outputs = self.model(**inputs)
        result = self.processor.post_process_grounded_object_detection(
            outputs, target_sizes=[(image.height, image.width)],
            threshold=self.box_threshold, text_labels=labels
        )[0]
        candidates = []
        for coords, score in zip(result["boxes"].tolist(), result["scores"].tolist(),
                                 strict=True):
            try:
                box = Box(*coords).clip(image.width, image.height)
            except ValueError:
                continue
            candidates.append(Candidate(box, float(score), phrase))
        return deduplicate(candidates, self.nms_threshold)
