"""Generate the PWA icons in docs/icons/ (gradient tile + flashcard with "Aa")."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / "docs" / "icons"
C1, C2 = (63, 60, 187), (15, 157, 154)
FONT = "C:/Windows/Fonts/segoeuib.ttf"


def gradient(size: int) -> Image.Image:
    img = Image.new("RGB", (size, size))
    px = img.load()
    for y in range(size):
        for x in range(size):
            t = (x + y) / (2 * size - 2)
            px[x, y] = tuple(round(a + (b - a) * t) for a, b in zip(C1, C2))
    return img


def draw_icon(size: int, safe: float, rounded: bool) -> Image.Image:
    s = 4  # supersample
    big = size * s
    img = gradient(big).convert("RGBA")
    d = ImageDraw.Draw(img)
    inner = big * safe
    off = (big - inner) / 2
    # back card (tilted look via offset), front card
    cw, ch = inner * 0.72, inner * 0.52
    cx, cy = big / 2, big / 2
    back = [cx - cw / 2 + inner * 0.06, cy - ch / 2 - inner * 0.08, cx + cw / 2 + inner * 0.06, cy + ch / 2 - inner * 0.08]
    d.rounded_rectangle(back, radius=inner * 0.07, fill=(255, 255, 255, 90))
    front = [cx - cw / 2 - inner * 0.03, cy - ch / 2 + inner * 0.04, cx + cw / 2 - inner * 0.03, cy + ch / 2 + inner * 0.04]
    d.rounded_rectangle(front, radius=inner * 0.07, fill=(255, 255, 255, 255))
    font = ImageFont.truetype(FONT, int(inner * 0.30))
    fx, fy = (front[0] + front[2]) / 2, (front[1] + front[3]) / 2
    d.text((fx, fy), "Aa", font=font, fill=C1 + (255,), anchor="mm")
    img = img.resize((size, size), Image.LANCZOS)
    if rounded:
        mask = Image.new("L", (size * s, size * s), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, size * s, size * s], radius=size * s * 0.22, fill=255)
        img.putalpha(mask.resize((size, size), Image.LANCZOS))
    return img


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    draw_icon(192, 0.92, True).save(OUT / "icon-192.png")
    draw_icon(512, 0.92, True).save(OUT / "icon-512.png")
    draw_icon(512, 0.72, False).save(OUT / "icon-maskable-512.png")   # content inside the 80% safe zone
    draw_icon(180, 0.86, False).convert("RGB").save(OUT / "apple-touch-icon.png")  # iOS rounds it itself
    (OUT / "icon.svg").write_text(SVG, encoding="utf-8")
    print("icons ->", OUT)


SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="#3f3cbb"/><stop offset="1" stop-color="#0f9d9a"/></linearGradient></defs>
  <rect width="64" height="64" rx="14" fill="url(#g)"/>
  <rect x="13" y="14" width="42" height="30" rx="4" fill="#fff" fill-opacity=".35"/>
  <rect x="9" y="20" width="42" height="30" rx="4" fill="#fff"/>
  <text x="30" y="41" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-weight="700" font-size="17" fill="#3f3cbb">Aa</text>
</svg>
"""

if __name__ == "__main__":
    main()
