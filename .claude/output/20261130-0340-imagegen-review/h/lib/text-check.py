import sys, json, pathlib
w = pathlib.Path(__file__).parent.parent
mode = (w / "mode").read_text().strip()
nf = w / "n"
n = int(nf.read_text()) if nf.exists() else 0
n += 1
nf.write_text(str(n))
if mode == "worse":
    if n == 1:
        print(json.dumps({"quoted": ["A", "B"], "found": ["A"], "missing": ["B"]})); sys.exit(1)
    print(json.dumps({"quoted": ["A", "B"], "found": [], "missing": ["A", "B"]})); sys.exit(1)
if mode == "crash":
    sys.exit(1)
if mode == "noocr":
    print(json.dumps({"quoted": ["A"], "why": "mac-ocr is not installed"})); sys.exit(3)
if mode == "noquote":
    print(json.dumps({"quoted": []})); sys.exit(2)
sys.exit(0)
