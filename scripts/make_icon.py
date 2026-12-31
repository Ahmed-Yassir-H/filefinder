"""Draws the app icon: a page with a magnifying glass.

Usage: uv run python scripts/make_icon.py
"""

from pathlib import Path

from PIL import Image, ImageDraw

FOLDER = Path(__file__).resolve().parents[1] / "installer"
SIZE = 1024
BLUE, WHITE, GREY = "#1f55b5", "#ffffff", "#b9c8e6"


def draw() -> Image.Image:
    icon = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    pen = ImageDraw.Draw(icon)
    pen.rounded_rectangle((48, 48, 976, 976), radius=200, fill=BLUE)
    pen.rounded_rectangle((250, 190, 690, 790), radius=44, fill=WHITE)
    for number, width in enumerate((300, 300, 180)):
        top = 290 + number * 100
        pen.rounded_rectangle((320, top, 320 + width, top + 36), radius=18, fill=GREY)
    pen.line((730, 760, 850, 880), fill=WHITE, width=96)
    pen.ellipse((486, 516, 790, 820), fill=WHITE)
    pen.ellipse((530, 560, 746, 776), fill=BLUE)
    return icon


if __name__ == "__main__":
    FOLDER.mkdir(exist_ok=True)
    image = draw()
    image.resize((512, 512), Image.Resampling.LANCZOS).save(FOLDER / "icon.png")
    sizes = [(size, size) for size in (16, 24, 32, 48, 64, 128, 256)]
    image.save(FOLDER / "icon.ico", sizes=sizes)
    image.save(FOLDER / "icon.icns")
    print(f"Saved the icons in {FOLDER}")
