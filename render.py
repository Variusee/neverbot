"""Рендер баннера: фон с "в войсе" + число людей в войсе (градиент, TT Trailers)."""
from functools import lru_cache
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ASSETS = Path(__file__).parent / "assets"
BASE_PATH = ASSETS / "banner_base.png"
FONT_PATH = ASSETS / "TTTrailers.ttf"

# --- параметры, снятые с макета ---
FONT_SIZE = 650            # даёт высоту цифр ~457px, как в макете
FONT_WGHT = 400            # Regular
X_STRETCH = 1.58           # в макете цифры растянуты по горизонтали
MAX_WIDTH = 760            # если число длиннее (4+ цифры) — сжимаем, чтобы влезло
CENTER_X = 1164.5          # центр по горизонтали (совпадает с "в войсе")
BASELINE_Y = 596           # низ цифр
TOP_Y = 140                # верх цифр
GRAD_TOP = (255, 255, 255)     # FFFFFF, 0%
GRAD_BOTTOM = (253, 195, 196)  # FDC3C4, 100%

_base = Image.open(BASE_PATH).convert("RGBA")


@lru_cache(maxsize=1)
def _font() -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(str(FONT_PATH), FONT_SIZE)
    f.set_variation_by_axes([FONT_WGHT, 0])
    return f


@lru_cache(maxsize=256)
def render_banner(count: int) -> bytes:
    """PNG-байты баннера для заданного числа людей."""
    w, h = _base.size
    text = str(max(0, int(count)))

    # 1) маска цифр: рисуем в нормальных пропорциях и растягиваем по X, как в макете
    layer_w = 1400
    layer = Image.new("L", (layer_w, h), 0)
    ImageDraw.Draw(layer).text((layer_w / 2, BASELINE_Y), text, font=_font(), fill=255, anchor="ms")
    bbox = layer.getbbox()
    text_w = (bbox[2] - bbox[0]) * X_STRETCH if bbox else 0
    k = X_STRETCH * (min(1.0, MAX_WIDTH / text_w) if text_w else 1.0)
    stretched = layer.resize((round(layer_w * k), h), Image.LANCZOS)
    mask = Image.new("L", (w, h), 0)
    mask.paste(stretched, (round(CENTER_X - stretched.width / 2), 0))

    # 2) вертикальный градиент по высоте цифр (TOP_Y -> BASELINE_Y)
    t = np.clip((np.arange(h) - TOP_Y) / (BASELINE_Y - TOP_Y), 0, 1)[:, None]
    top, bot = np.array(GRAD_TOP), np.array(GRAD_BOTTOM)
    col = (top + (bot - top) * t[:, :, None]).round().astype(np.uint8)  # (h,1,3)
    grad = Image.fromarray(np.broadcast_to(col, (h, w, 3)).copy(), "RGB")

    out = _base.convert("RGB")
    out.paste(grad, (0, 0), mask)
    buf = BytesIO()
    out.save(buf, "PNG", optimize=True)
    return buf.getvalue()


if __name__ == "__main__":
    import sys
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 44
    Path(f"preview_{n}.png").write_bytes(render_banner(n))
    print(f"preview_{n}.png")
