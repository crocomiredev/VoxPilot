"""Draws VoxPilot's icon (assets/voxpilot.ico + .png). Run: python tools/make_icon.py"""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
ORANGE, DARK, EDGE = (255, 113, 0, 255), (12, 7, 4, 255), (58, 29, 6, 255)


def draw(size: int = 1024) -> Image.Image:
    s = size
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    r = s * 0.16
    d.rounded_rectangle((s * .03, s * .03, s * .97, s * .97), radius=r, fill=DARK, outline=ORANGE, width=int(s * .045))
    # the "V": a bold Elite-style chevron
    w = s * .13
    left = [(s * .13, s * .24), (s * .13 + w, s * .24), (s * .39, s * .70), (s * .39 - w * .55, s * .80)]
    right = [(s * .65, s * .24), (s * .65 - w, s * .24), (s * .39, s * .70), (s * .39 + w * .55, s * .80)]
    d.polygon(left, fill=ORANGE)
    d.polygon(right, fill=ORANGE)
    d.polygon([(s * .39 - w * .55, s * .80), (s * .39, s * .70), (s * .39 + w * .55, s * .80), (s * .39, s * .88)],
              fill=ORANGE)
    # sound waves (voice)
    cx, cy = s * .55, s * .52
    for i, rad in enumerate((s * .15, s * .24)):
        d.arc((cx - rad + s * .08, cy - rad, cx + rad + s * .08, cy + rad), start=-40, end=40, fill=ORANGE,
              width=int(s * (.055 - i * .008)))
    return im


def main():
    big = draw(1024)
    out = ROOT / "assets"
    out.mkdir(exist_ok=True)
    big.resize((256, 256), Image.LANCZOS).save(out / "voxpilot.png")
    big.resize((256, 256), Image.LANCZOS).save(out / "voxpilot.ico",
                                               sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128),
                                                      (256, 256)])
    print("wrote", out / "voxpilot.ico")


if __name__ == "__main__":
    main()
