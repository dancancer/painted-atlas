# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=2,<3", "pillow==12.0.0"]
# ///
"""把画在洋红底上的插画（一格一个）去底、裁紧，排成地图用的整张图。原图在 tools/art/，结果写到 assets/。

    uv run tools/art.py
"""
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
CELL = 224


def sheet(source: Path, columns: int) -> Image.Image:
    rgb = np.asarray(Image.open(source).convert("RGB"), dtype=np.float32)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    # 洋红有多浓就有多透明；边上混进来的洋红一并减掉。插画里本来没有洋红和紫色
    pink = np.clip(np.minimum(r, b) - g, 0, 255) / 255
    alpha = np.clip(1 - pink * 1.04, 0, 1)
    alpha[pink < 0.12] = 1
    solid = (rgb - (1 - alpha[..., None]) * np.array([255, 0, 255])) / np.maximum(alpha[..., None], 0.05)
    art = Image.fromarray(np.dstack([np.clip(solid, 0, 255), alpha * 255]).round().astype(np.uint8), "RGBA")

    step, rows = art.width / columns, round(art.height * columns / art.width)
    out = Image.new("RGBA", (CELL * columns, CELL * rows))
    for i in range(columns * rows):
        x, y = i % columns, i // columns
        one = art.crop((round(x * step), round(y * step), round((x + 1) * step), round((y + 1) * step)))
        one = one.crop(one.getchannel("A").point(lambda v: 255 * (v > 40)).getbbox())
        one.thumbnail((CELL - 8, CELL - 8), Image.Resampling.LANCZOS)
        out.alpha_composite(one, (x * CELL + (CELL - one.width) // 2, (y + 1) * CELL - 4 - one.height))  # 底边对齐，好立在城市上
    return out


if __name__ == "__main__":
    for name, columns in (("places", 4), ("sea", 3), ("land", 4)):
        sheet(ROOT / f"tools/art/{name}.webp", columns).save(ROOT / f"assets/{name}.webp", quality=88, method=6)
