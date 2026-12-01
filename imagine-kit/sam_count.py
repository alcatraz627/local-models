"""Count the things of one kind in a picture with SAM 3, for the kit's optional digit check.

It runs inside the kit's SAM 3 environment (./install.sh --sam3), not the main
one, and prints one JSON line: {"count", "scores", "secs"}. SAM 3 is a learned
detector, so a count from it is a vision model's read, never a measurement.

    .sam3/venv/bin/python sam_count.py IMAGE "finger" [THRESHOLD]
"""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main():
    image_path, prompt = sys.argv[1], sys.argv[2]
    threshold = float(sys.argv[3]) if len(sys.argv) > 3 else 0.5
    start = time.time()
    from PIL import Image
    from sam3 import build_sam3_image_model
    from sam3.model.sam3_image_processor import Sam3Processor
    # The installed package leaves out its tokenizer's word list; the source copy has it.
    model = build_sam3_image_model(bpe_path=str(HERE / ".sam3" / "src" / "assets" / "bpe_simple_vocab_16e6.txt.gz"))
    processor = Sam3Processor(model, confidence_threshold=threshold)
    state = processor.set_image(Image.open(image_path).convert("RGB"))
    state = processor.set_text_prompt(prompt, state)
    scores = [round(float(s), 3) for s in state["scores"]]
    print(json.dumps({"count": len(scores), "scores": scores, "secs": round(time.time() - start, 1)}))


if __name__ == "__main__":
    main()
