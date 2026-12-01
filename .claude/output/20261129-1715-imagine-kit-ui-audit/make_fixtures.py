"""Make throwaway source images for the audit: shapes a person would really hand in."""
import pathlib
from PIL import Image, ImageDraw

out = pathlib.Path(__file__).parent / "fixtures"
out.mkdir(exist_ok=True)

def card(name, size, colour, label):
    im = Image.new("RGB", size, colour)
    d = ImageDraw.Draw(im)
    w, h = size
    d.rectangle([w * .2, h * .2, w * .8, h * .8], outline=(255, 255, 255), width=max(2, w // 100))
    d.ellipse([w * .35, h * .35, w * .65, h * .65], fill=(250, 220, 120))
    d.text((10, 10), label, fill=(255, 255, 255))
    im.save(out / name)

card("landscape.png", (1600, 900), (40, 90, 140), "landscape 16:9")
card("portrait.jpg", (800, 1400), (120, 60, 80), "portrait")
card("square.png", (1024, 1024), (60, 120, 70), "square")
card("tiny.png", (40, 40), (200, 50, 50), "t")
card("panorama.png", (3000, 500), (90, 90, 30), "panorama")
# A very large image: about 8000 x 8000, noisy so it does not compress small.
big = Image.effect_noise((6000, 6000), 80).convert("RGB")
big.save(out / "huge.png")
(out / "notes.txt").write_text("this is not an image\n")
(out / "fake.png").write_text("plain text pretending to be a png\n")
print("ok", sorted(p.name for p in out.iterdir()))
