from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
import rasterio
from skimage.morphology import binary_dilation, skeletonize


ROOT = Path(__file__).resolve().parents[1]
IMAGE_PATH = ROOT / "dataset/train/images/patch_0_0.tif"
MASK_PATH = ROOT / "dataset/train/masks/patch_0_0.tif"
ASSET_DIR = ROOT / "backend/app/static/assets"


def normalize_channel(channel: np.ndarray) -> np.ndarray:
    lo, hi = np.percentile(channel, [2, 98])
    if hi <= lo:
        hi = lo + 1
    scaled = (channel.astype(np.float32) - lo) / (hi - lo)
    return np.clip(scaled * 255, 0, 255).astype(np.uint8)


def rgba_from_mask(mask: np.ndarray, fill: tuple[int, int, int, int]) -> Image.Image:
    alpha = (mask > 0).astype(np.uint8) * fill[3]
    rgba = np.zeros((*mask.shape, 4), dtype=np.uint8)
    rgba[..., 0] = fill[0]
    rgba[..., 1] = fill[1]
    rgba[..., 2] = fill[2]
    rgba[..., 3] = alpha
    return Image.fromarray(rgba)


def make_occluded(mask: np.ndarray) -> np.ndarray:
    image = Image.fromarray((mask > 0).astype(np.uint8) * 255)
    draw = ImageDraw.Draw(image)
    occluders = [
        ("ellipse", (92, 70, 168, 146)),
        ("ellipse", (326, 84, 414, 180)),
        ("rectangle", (215, 245, 296, 310)),
        ("ellipse", (108, 340, 205, 438)),
        ("rectangle", (368, 330, 444, 415)),
    ]
    for kind, box in occluders:
        if kind == "ellipse":
            draw.ellipse(box, fill=0)
        else:
            draw.rectangle(box, fill=0)
    return (np.array(image) > 0).astype(np.uint8)


def draw_graph_overlay(mask: np.ndarray, skeleton: np.ndarray) -> Image.Image:
    base = Image.new("RGBA", (mask.shape[1], mask.shape[0]), (5, 8, 12, 0))
    road = rgba_from_mask(binary_dilation(mask > 0, footprint=np.ones((3, 3))), (35, 211, 238, 90))
    spine = rgba_from_mask(skeleton, (250, 204, 21, 230))
    base.alpha_composite(road)
    base.alpha_composite(spine)
    return base


def main() -> None:
    ASSET_DIR.mkdir(parents=True, exist_ok=True)

    with rasterio.open(IMAGE_PATH) as src:
        image = src.read()
    with rasterio.open(MASK_PATH) as src:
        mask = (src.read(1) > 0).astype(np.uint8)

    rgb = np.stack([normalize_channel(image[i]) for i in [2, 1, 0]], axis=-1)
    satellite = Image.fromarray(rgb).filter(ImageFilter.SHARPEN)
    satellite.save(ASSET_DIR / "satellite.png", optimize=True)

    rgba_from_mask(mask, (56, 189, 248, 175)).save(ASSET_DIR / "road_mask.png", optimize=True)

    occluded = make_occluded(mask)
    rgba_from_mask(occluded, (248, 113, 113, 165)).save(
        ASSET_DIR / "occluded_mask.png", optimize=True
    )

    skeleton = skeletonize(mask > 0).astype(np.uint8)
    rgba_from_mask(skeleton, (250, 204, 21, 235)).save(ASSET_DIR / "skeleton.png", optimize=True)
    draw_graph_overlay(mask, skeleton).save(ASSET_DIR / "healed_graph.png", optimize=True)

    manifest = {
        "image": str(IMAGE_PATH.relative_to(ROOT)),
        "mask": str(MASK_PATH.relative_to(ROOT)),
        "width": int(mask.shape[1]),
        "height": int(mask.shape[0]),
        "roadPixels": int(mask.sum()),
        "skeletonPixels": int(skeleton.sum()),
        "occludedRoadPixels": int(occluded.sum()),
    }
    (ASSET_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(f"Wrote demo assets to {ASSET_DIR}")


if __name__ == "__main__":
    main()
