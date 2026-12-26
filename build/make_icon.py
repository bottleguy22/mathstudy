from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
OUT_ICO = ASSETS / "vellum.ico"
OUT_PNG = ASSETS / "vellum-icon-256.png"
WEB_ICON_ICO = ROOT / "web" / "icon.ico"
WEB_ICON_PNG = ROOT / "web" / "icon-256.png"

NAVY = (38, 59, 85, 255)
NAVY_DEEP = (26, 42, 62, 255)
CHAMPAGNE = (216, 197, 163, 255)
BURGUNDY = (113, 59, 73, 255)
BURGUNDY_DEEP = (86, 42, 54, 255)
IVORY = (243, 237, 226, 255)
GOLD = (165, 138, 97, 255)
GOLD_SOFT = (165, 138, 97, 120)
RULE_NAVY = (38, 59, 85, 85)


def build_vellum_icon() -> None:
    size = 1024
    scale = size / 128.0
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    draw.rounded_rectangle(
        [6 * scale, 6 * scale, 122 * scale, 122 * scale],
        radius=24 * scale,
        fill=NAVY,
        outline=GOLD,
        width=int(3.5 * scale),
    )
    draw.rounded_rectangle(
        [14 * scale, 14 * scale, 114 * scale, 114 * scale],
        radius=18 * scale,
        outline=GOLD_SOFT,
        width=int(1.4 * scale),
    )
    draw.rounded_rectangle(
        [23 * scale, 34 * scale, 105 * scale, 95 * scale],
        radius=7 * scale,
        fill=BURGUNDY,
        outline=GOLD,
        width=int(2.0 * scale),
    )

    draw.rectangle([28 * scale, 42 * scale, 62 * scale, 90 * scale], fill=CHAMPAGNE)
    draw.rectangle([66 * scale, 42 * scale, 100 * scale, 90 * scale], fill=CHAMPAGNE)
    draw.rounded_rectangle([30 * scale, 38 * scale, 63 * scale, 86 * scale], radius=3 * scale, fill=IVORY)
    draw.rounded_rectangle([65 * scale, 38 * scale, 98 * scale, 86 * scale], radius=3 * scale, fill=IVORY)

    for y in (50, 58, 66, 74):
        end_left = 51 if y == 74 else 56
        end_right = 86 if y == 74 else 92
        draw.line([37 * scale, y * scale, end_left * scale, y * scale], fill=RULE_NAVY, width=int(2.2 * scale))
        draw.line([72 * scale, y * scale, end_right * scale, y * scale], fill=GOLD_SOFT, width=int(1.8 * scale))

    draw.line([64 * scale, 38 * scale, 64 * scale, 91 * scale], fill=NAVY_DEEP, width=int(2.2 * scale))
    ribbon = [
        (77 * scale, 38 * scale),
        (86 * scale, 38 * scale),
        (86 * scale, 65 * scale),
        (81.5 * scale, 59.5 * scale),
        (77 * scale, 65 * scale),
    ]
    draw.polygon(ribbon, fill=BURGUNDY_DEEP, outline=GOLD)

    ASSETS.mkdir(parents=True, exist_ok=True)
    web_icon_png = image.resize((256, 256), Image.Resampling.LANCZOS)
    web_icon_png.save(OUT_PNG, format="PNG")
    web_icon_png.save(WEB_ICON_PNG, format="PNG")
    sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)]
    image.save(OUT_ICO, format="ICO", sizes=sizes)
    image.save(WEB_ICON_ICO, format="ICO", sizes=sizes)
    print(f"Ícone gerado com sucesso: {OUT_ICO}")


if __name__ == "__main__":
    build_vellum_icon()
