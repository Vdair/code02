"""Cross-host Chinese font resolver with graceful fallback.

Priority:
1. Environment variable ``BEAT_STORY_FONT`` (if valid file)
2. Repository-local bundled font in ``assets/fonts/``
3. Common macOS / Linux / Windows CJK system fonts
4. Pillow default bitmap font (last-resort safety so rendering never crashes)
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Optional

from PIL import ImageFont

from . import ASSETS_DIR

_CANDIDATE_PATTERNS = [
    # Repo-bundled fonts (recommended for identical cross-host output)
    str(ASSETS_DIR / "fonts" / "*.ttf"),
    str(ASSETS_DIR / "fonts" / "*.otf"),
    str(ASSETS_DIR / "fonts" / "*.ttc"),
]

_SYSTEM_CANDIDATES = [
    # macOS
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/Library/Fonts/Arial Unicode.ttf",
    # Linux
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
    # Windows
    "C:/Windows/Fonts/msyhbd.ttc",
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/simhei.ttf",
    "C:/Windows/Fonts/simsun.ttc",
]


def _pick_font_path(bold: bool = False) -> Optional[str]:
    env_font = os.environ.get("BEAT_STORY_FONT")
    if env_font and Path(env_font).is_file():
        return env_font

    fonts_dir = ASSETS_DIR / "fonts"
    if fonts_dir.is_dir():
        files = sorted(
            p for p in fonts_dir.iterdir()
            if p.suffix.lower() in {".ttf", ".otf", ".ttc"} and p.is_file()
        )
        if bold:
            for p in files:
                if any(k in p.stem.lower() for k in ("bold", "heavy", "medium", "black")):
                    return str(p)
        if files:
            return str(files[0])

    for path in _SYSTEM_CANDIDATES:
        if Path(path).is_file():
            return path
    return None


@lru_cache(maxsize=64)
def get_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    path = _pick_font_path(bold=bold)
    if path is None:
        return ImageFont.load_default()
    try:
        index = 2 if (bold and path.endswith("PingFang.ttc")) else 0
        return ImageFont.truetype(path, int(size), index=index)
    except Exception:
        try:
            return ImageFont.truetype(path, int(size))
        except Exception:
            return ImageFont.load_default()


def font_status() -> dict:
    path = _pick_font_path(bold=False)
    return {"resolved": path, "source": "bundled" if (path and str(ASSETS_DIR) in path) else ("system" if path else "fallback")}
