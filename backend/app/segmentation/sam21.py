"""SAM 2.1 single-image box prompting with a fail-closed spatial-1 boundary."""
from __future__ import annotations

from dataclasses import dataclass
import math
from time import perf_counter_ns
from typing import Callable, Protocol, TYPE_CHECKING

from PIL import Image

from ..grounding.geometry import Box

if TYPE_CHECKING:
    from ..grounding.spatial import Result

MODEL = "facebook/sam2.1-hiera-tiny"
REVISION = "de431c4043854a71d8101e17995dfe596bf101a5"


class SegmentationError(RuntimeError):
    """An attempted segmentation failed. No prediction is available."""


class UnsupportedEnvironment(SegmentationError):
    pass


class ModelLoadError(SegmentationError):
    pass


class InvalidMask(SegmentationError):
    pass


def pixel_box(box: Box, size: tuple[int, int]) -> Box:
    """Continuous xyxy, exclusive maximum. Reject bad coordinates instead of clipping."""
    if len(size) != 2 or any(type(v) is not int or v <= 0 for v in size):
        raise ValueError("Invalid image dimensions")
    if not isinstance(box, Box) or any(type(x) not in (int, float) or not 0 <= x <= 1 for x in box.as_list()):
        raise ValueError("Expected a normalized xyxy box")
    w, h = size
    return Box(box.x1*w, box.y1*h, box.x2*w, box.y2*h)


@dataclass(frozen=True)
class Selection:
    state: str
    normalized: Box | None = None
    detector_match: float | None = None
    spatial_rank: float | None = None

    def __post_init__(self):
        if self.state == "selected":
            pixel_box(self.normalized, (1, 1))
            for value in (self.detector_match, self.spatial_rank):
                if value is not None and (type(value) not in (float, int) or not 0 <= value <= 1):
                    raise ValueError("Invalid grounding signal")

    @classmethod
    def from_spatial(cls, result: Result) -> Selection:
        if result.plan.status != "ready" or result.plan.clarification:
            return cls(result.plan.status if result.plan.status != "selected" else "invalid_plan")
        decision = result.decision
        if decision is None or decision.status != "selected":
            return cls(decision.status if decision else "missing_decision")
        pair = decision.selected
        if decision.clarification or pair is None or pair.rejection:
            return cls("unresolved")
        return cls("selected", pair.target.normalized, pair.target.candidate.score, pair.rank_score)


@dataclass(frozen=True)
class Prediction:
    mask: Image.Image
    predicted_iou: float | None = None
    object_logit: float | None = None


@dataclass(frozen=True)
class Segmentation:
    status: str
    selection: Selection
    size: tuple[int, int]
    pixels: Box | None = None
    prediction: Prediction | None = None
    load_ms: float | None = None
    processing_ms: float | None = None


class Predictor(Protocol):
    def predict(self, image: Image.Image, pixels: Box) -> Prediction: ...


class Segmenter(Protocol):
    def segment(self, image: Image.Image, selection: Selection) -> Segmentation: ...


def validate_mask(mask: Image.Image, size: tuple[int, int]) -> None:
    if not isinstance(mask, Image.Image) or mask.mode != "L" or mask.size != size:
        raise InvalidMask("Expected original-size single-channel mask")
    if sum(mask.histogram()[1:255]):
        raise InvalidMask("Mask must contain only 0 and 255")


def _scalar(value):
    if value is None:
        return None
    if value.numel() != 1:
        raise InvalidMask("Expected one score for one box")
    return float(value.item())


class TransformersPredictor:
    def __init__(self, allow_download: bool):
        try:
            import torch
            from transformers import Sam2Model, Sam2Processor
            if not torch.cuda.is_available():
                raise UnsupportedEnvironment("SAM 2.1 requires a CUDA-enabled remote runtime here")
        except (ImportError, OSError, RuntimeError) as exc:
            raise UnsupportedEnvironment("Check CUDA, PyTorch, torchvision and Transformers SAM 2 support") from exc
        self.torch = torch
        opts = dict(revision=REVISION, local_files_only=not allow_download, trust_remote_code=False)
        self.processor = Sam2Processor.from_pretrained(MODEL, **opts)
        self.model = Sam2Model.from_pretrained(
            MODEL, use_safetensors=True, dtype=torch.float32, **opts
        ).to("cuda:0").eval()
        torch.cuda.synchronize()

    def predict(self, image: Image.Image, pixels: Box) -> Prediction:
        with self.torch.inference_mode():
            inputs = self.processor(images=image, input_boxes=[[pixels.as_list()]], return_tensors="pt")
            sizes = inputs.pop("original_sizes")
            outputs = self.model(**inputs.to("cuda:0"), multimask_output=False)
            logits = outputs.pred_masks.float().cpu()
            if not self.torch.isfinite(logits).all().item():
                raise InvalidMask("Non-finite mask logits")
            masks = self.processor.post_process_masks(logits, sizes, mask_threshold=0.0, binarize=True)
            if len(masks) != 1 or tuple(masks[0].shape) != (1, 1, image.height, image.width):
                raise InvalidMask("Unexpected single-box mask dimensions")
            mask = Image.fromarray(masks[0][0, 0].numpy()).convert("L")
            return Prediction(mask, _scalar(getattr(outputs, "iou_scores", None)),
                              _scalar(getattr(outputs, "object_score_logits", None)))


class Sam21:
    """Reuse one predictor per worker. The default loader reads the local cache only."""

    def __init__(self, *, allow_download: bool = False, factory: Callable[[], Predictor] | None = None):
        self._factory = factory or (lambda: TransformersPredictor(allow_download is True))
        self._predictor: Predictor | None = None

    def segment(self, image: Image.Image, selection: Selection) -> Segmentation:
        if selection.state != "selected":
            return Segmentation("skipped", selection, image.size)
        pixels = pixel_box(selection.normalized, image.size)
        load_ms = None
        if self._predictor is None:
            start = perf_counter_ns()
            try:
                self._predictor = self._factory()
            except UnsupportedEnvironment:
                raise
            except Exception as exc:
                raise ModelLoadError("Failed to load the pinned SAM 2.1 model or processor") from exc
            load_ms = (perf_counter_ns() - start) / 1e6
        start = perf_counter_ns()
        try:
            prediction = self._predictor.predict(image.convert("RGB"), pixels)
            validate_mask(prediction.mask, image.size)
            for value in (prediction.predicted_iou, prediction.object_logit):
                if value is not None and not math.isfinite(value):
                    raise InvalidMask("Non-finite segmentation score")
            status = "ok" if prediction.mask.getbbox() else "empty_mask"
        except SegmentationError:
            raise
        except Exception as exc:
            raise SegmentationError("SAM 2.1 prediction failed") from exc
        return Segmentation(status, selection, image.size, pixels, prediction, load_ms,
                            (perf_counter_ns() - start) / 1e6)

    def ground_result(self, image: Image.Image, result: Result) -> Segmentation:
        return self.segment(image, Selection.from_spatial(result))
