"""SAM 2.1 video streaming adapter. One fresh session per selected clip."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from PIL import Image

from ..grounding.geometry import Box
from ..segmentation.sam21 import MODEL, REVISION


@dataclass(frozen=True)
class Observation:
    index: int
    object_id: int
    mask: Image.Image
    presence_logit: float | None


class Stream(Protocol):
    def step(self, image: Image.Image, prompt: Box | None) -> Observation: ...


class SamVideo:
    """Construct lazily after grounding. Never share memory between clips."""

    def __init__(self, *, allow_download: bool = False):
        import torch
        from transformers import Sam2VideoModel, Sam2VideoProcessor

        if not torch.cuda.is_available() or torch.cuda.device_count() != 1:
            raise RuntimeError("Expected one isolated CUDA device")
        opts = dict(revision=REVISION, local_files_only=allow_download is not True,
                    trust_remote_code=False)
        self.torch = torch
        self.processor = Sam2VideoProcessor.from_pretrained(MODEL, **opts)
        self.model = Sam2VideoModel.from_pretrained(
            MODEL, use_safetensors=True, dtype=torch.float32, **opts
        ).to("cuda:0").eval()
        if self.model.config.model_type != "sam2_video":
            raise RuntimeError("Expected SAM 2 video weights")
        self.session = None
        torch.cuda.synchronize()

    def step(self, image: Image.Image, prompt: Box | None) -> Observation:
        torch = self.torch
        size = (image.height, image.width)
        with torch.inference_mode():
            if self.session is None:
                if prompt is None or prompt.clip(*image.size) != prompt:
                    raise ValueError("Missing or invalid initial box")
                self.session = self.processor.init_video_session(
                    inference_device="cuda:0", video_storage_device="cpu",
                    max_vision_features_cache_size=1, dtype=torch.float32)
                self.processor.add_inputs_to_inference_session(
                    inference_session=self.session, frame_idx=0, obj_ids=1,
                    input_boxes=[[prompt.as_list()]], original_size=size)
            elif prompt is not None:
                raise ValueError("Re-prompting a running track is disabled")
            inputs = self.processor(images=image, return_tensors="pt").to("cuda:0")
            output = self.model(inference_session=self.session, frame=inputs.pixel_values[0])
            if output.object_ids != [1]:
                raise ValueError("Missing or changed track ID")
            logits = output.pred_masks.float().cpu()
            if not torch.isfinite(logits).all().item():
                raise ValueError("Invalid mask logits")
            masks = self.processor.post_process_masks(
                [logits], original_sizes=[size], mask_threshold=0., binarize=True)
            if len(masks) != 1 or tuple(masks[0].shape) != (1, 1, *size):
                raise ValueError("Expected one original-size object mask")
            mask = Image.fromarray(masks[0][0, 0].numpy()).convert("L")
            score = output.object_score_logits
            presence = None if score is None else float(score.item())
            torch.cuda.synchronize()
            return Observation(output.frame_idx, output.object_ids[0], mask, presence)
