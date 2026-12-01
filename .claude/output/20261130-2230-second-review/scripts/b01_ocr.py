"""B01 OCR lane: drop Halvorsen's Units cell from Apple Vision's real read and score it."""
import json, subprocess, sys, pathlib
WT = pathlib.Path("/Users/alcatraz627/Code/local-models/probe/vision")
sys.path.insert(0, str(WT))
from run import score_ocr_find
FX = pathlib.Path("/private/tmp/claude-501/-Users-alcatraz627-Code-local-models/321b7a13-0e35-47dc-a44b-a2056dedec97/scratchpad/fx/B01")
for s in ("s0", "s1", "s2"):
    truth = json.loads((FX / s / "truth.json").read_text())
    lines = subprocess.run(["mac-ocr", str(FX / s / "image.png")], capture_output=True, text=True).stdout.splitlines()
    units = lines.index("Units")
    v = str(truth["value"])
    cut = lines[:units + 1] + [x for x in lines[units + 1:] if x != v]
    wrong = lines[:units + 1] + [(str(truth["value"] + 1) if x == v else x) for x in lines[units + 1:]]
    print(s, "value", v, "| real read:", score_ocr_find("B01", "\n".join(lines), truth)["status"],
          "| Units cell deleted:", score_ocr_find("B01", "\n".join(cut), truth)["status"],
          "| Units cell misread as", truth["value"] + 1, ":", score_ocr_find("B01", "\n".join(wrong), truth)["status"])
