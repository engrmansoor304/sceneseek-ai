"""Validate an image before loading; render real candidates without modifying the input."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

from .contracts import Candidate


def load_image(path: Path) -> Image.Image:
    if path.stat().st_size > 20 * 1024 * 1024:
        raise ValueError("Image exceeds 20 MiB")
    with Image.open(path) as source:
        if source.format not in {"JPEG", "PNG", "WEBP"}:
            raise ValueError("Use a JPEG, PNG or WebP image")
        if source.width * source.height > 16_000_000:
            raise ValueError("Image exceeds 16 megapixels")
        return ImageOps.exif_transpose(source).convert("RGB")


def annotate(image: Image.Image, candidates: list[Candidate]) -> Image.Image:
    canvas = image.copy()
    draw = ImageDraw.Draw(canvas)
    for index, item in enumerate(candidates, 1):
        box = item.box.as_list()
        draw.rectangle(box, outline="#00dfb2", width=max(2, image.width // 350))
        text = f"#{index} {item.label} {item.score:.2f}"
        x, y = box[0], max(0, box[1] - 18)
        draw.text((x, y), text, fill="white", stroke_width=2, stroke_fill="black")
    return canvas
