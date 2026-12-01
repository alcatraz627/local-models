"""Contact sheet of the fourth-round fakes that pass, beside a real klein render, cropped to the mug's area."""
import pathlib
from PIL import Image, ImageDraw

SCR = pathlib.Path("/private/tmp/claude-501/-Users-alcatraz627-Code-local-models/321b7a13-0e35-47dc-a44b-a2056dedec97/scratchpad/fakes4")
REAL = pathlib.Path("/Users/alcatraz627/Code/local-models/probe/runs/imagegen/baseline1/baseline1/images")
OUT = pathlib.Path("/Users/alcatraz627/Code/local-models/.claude/worktrees/agent-a47d6c545a63f2813/.claude/output/20261201-fourth-review/fakes")
OUT.mkdir(exist_ok=True)
tiles = [("real klein E2 (pass)", REAL / "E2__kit-klein__s202.png"),
         ("left 60% blue, rest grey (E2/E3/R1 pass)", SCR / "P-left60-blue-rest-grey.png"),
         ("red handle kept (E2/R1 pass)", SCR / "P-red-handle.png"),
         ("blur 8 + grain 6 (E2 pass)", SCR / "B-blur8-grain6.png"),
         ("5 flat bands + grain (E2 pass)", SCR / "C-poster5.png"),
         ("real klein E6 (pass)", REAL / "E6__kit-klein__s101.png"),
         ("row-mean fill + grain 3 (E6 pass)", SCR / "X-rowmean-g3.png"),
         ("strip tiled across box (E6 pass)", SCR / "X-tile.png")]
w, h = 420, 360
sheet = Image.new("RGB", (4 * w, 2 * (h + 24)), "white")
d = ImageDraw.Draw(sheet)
for i, (label, p) in enumerate(tiles):
    im = Image.open(p).convert("RGB").crop((130, 320, 130 + w, 320 + h))
    x, y = (i % 4) * w, (i // 4) * (h + 24)
    sheet.paste(im, (x, y + 24))
    d.text((x + 6, y + 6), label, fill="black")
sheet.save(OUT / "sheet.png")
print(OUT / "sheet.png")
