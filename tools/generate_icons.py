"""Generate PWA icons (192x192, 512x512, and maskable 512x512) using Pillow."""

from pathlib import Path

from PIL import Image, ImageDraw

ICONS_DIR = Path(__file__).resolve().parent.parent / "static" / "icons"


def draw_ev_icon(size: int, *, maskable: bool = False) -> Image.Image:
    """Draw a clean EV lightning-battery emblem on a deep slate-teal canvas."""
    img = Image.new("RGBA", (size, size), (11, 17, 22, 255))
    draw = ImageDraw.Draw(img)

    # Subtle radial-like layered rounded backdrop
    pad = int(size * (0.0 if maskable else 0.06))
    radius = 0 if maskable else int(size * 0.22)
    draw.rounded_rectangle(
        [pad, pad, size - pad, size - pad],
        radius=radius,
        fill=(15, 23, 30, 255),
    )

    # Accent ring
    inset = int(size * (0.20 if maskable else 0.14))
    stroke = max(4, int(size * 0.045))
    draw.ellipse(
        [inset, inset, size - inset, size - inset],
        outline=(20, 184, 166, 255),
        width=stroke,
    )

    # Inner glowing bolt polygon
    cx = size / 2
    cy = size / 2
    scale = size * (0.25 if maskable else 0.30)
    bolt = [
        (cx + scale * 0.12, cy - scale * 0.95),
        (cx - scale * 0.55, cy + scale * 0.08),
        (cx - scale * 0.02, cy + scale * 0.08),
        (cx - scale * 0.14, cy + scale * 0.95),
        (cx + scale * 0.55, cy - scale * 0.08),
        (cx + scale * 0.02, cy - scale * 0.08),
    ]
    draw.polygon(bolt, fill=(45, 212, 191, 255))
    return img


def main():
    ICONS_DIR.mkdir(parents=True, exist_ok=True)
    draw_ev_icon(192, maskable=False).save(ICONS_DIR / "icon-192.png", format="PNG")
    draw_ev_icon(512, maskable=False).save(ICONS_DIR / "icon-512.png", format="PNG")
    draw_ev_icon(512, maskable=True).save(ICONS_DIR / "icon-maskable-512.png", format="PNG")
    print(f"Generated icons in {ICONS_DIR}")


if __name__ == "__main__":
    main()
