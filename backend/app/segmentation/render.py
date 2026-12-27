"""Full-resolution RGBA products. Never modify the source image or binary mask."""
from PIL import Image, ImageDraw
from math import ceil, floor

from .sam21 import Segmentation, validate_mask


def products(image: Image.Image, result: Segmentation) -> dict[str, Image.Image]:
    if result.status != "ok" or result.prediction is None or result.pixels is None:
        raise ValueError("A successful segmentation is required")
    mask = result.prediction.mask
    validate_mask(mask, image.size)
    layer = Image.new("RGBA", image.size, "#00d9b5")
    layer.putalpha(mask.point(lambda v: 110 if v else 0))
    overlay = Image.alpha_composite(image.convert("RGBA"), layer)
    cutout = Image.new("RGBA", image.size)
    cutout.paste(image.convert("RGB"), mask=mask)
    prompt = image.convert("RGB")
    b = result.pixels
    ImageDraw.Draw(prompt).rectangle((floor(b.x1), floor(b.y1), ceil(b.x2)-1, ceil(b.y2)-1),
                                     outline="#ffc34d", width=max(2, image.width//320))
    return dict(mask=mask, prompt=prompt, layer=layer, overlay=overlay, cutout=cutout)
