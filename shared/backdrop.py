"""Optional high-resolution raster backdrop loader.

Checks ``assets/backdrops/<set>_<variant>.png`` (or ``.jpg`` / ``.webp``) and
returns a 1920x1080 RGB image if present. Returns ``None`` when absent so
episodes always degrade gracefully to built-in Beat Story sets on any host.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from PIL import Image

from . import ASSETS_DIR

_EXTS = (".png", ".jpg", ".jpeg", ".webp")


def find_backdrop(set_name: str, variant: str = "default") -> Optional[Path]:
    folder = ASSETS_DIR / "backdrops"
    if not folder.is_dir():
        return None
    for stem in (f"{set_name}_{variant}", set_name):
        for ext in _EXTS:
            candidate = folder / f"{stem}{ext}"
            if candidate.is_file():
                return candidate
    return None


def load_backdrop(set_name: str, variant: str = "default", size=(1920, 1080)) -> Optional[Image.Image]:
    path = find_backdrop(set_name, variant)
    if path is None:
        return None
    im = Image.open(path).convert("RGB")
    if im.size != size:
        im = im.resize(size, Image.Resampling.LANCZOS)
    return im


def backdrop_plate(ctx, f, spec):
    """Beat Story FX (phase='bg'): replace flat set background with raster art if present."""
    im = load_backdrop(spec.get("set", "meeting"), spec.get("variant", "day"), size=ctx.im.size)
    if im is not None:
        ctx.im.paste(im, (0, 0))


backdrop_plate.phase = "bg"

