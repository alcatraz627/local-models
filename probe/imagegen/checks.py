#!/usr/bin/env python3
"""The image eval's checks: the kit's measurements, plus two reads that are not measurements.

The measurements live in imagine-kit/checks.py, the one copy, so the kit a person uses and the
eval that grades it judge a picture the same way. This file re-exports all of it and adds:

- `vlm`: a local vision model's answer to one closed question (level "vlm", never a plain pass)
- `human`: a slot for a person's verdict (level "human")

The kit's `digits` count is a learned detector's read too, so it obeys the same switch.

    run(check, image, ctx) -> {"type", "level", "gate", "pass", "detail"}

`ctx["vlm"]` False switches the vision reads off.
"""
import importlib.util
import json
import pathlib
import re
import subprocess

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent

_spec = importlib.util.spec_from_file_location("kit_checks", ROOT / "imagine-kit" / "checks.py")
kit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(kit)
globals().update({k: v for k, v in vars(kit).items() if not k.startswith("__")})
HERE, ROOT = pathlib.Path(__file__).resolve().parent, pathlib.Path(__file__).resolve().parent.parent.parent


def check_vlm(image, p, ctx):
    """A local vision model's answer to one closed question. A model's read, never a measurement."""
    if not ctx.get("vlm", True):
        return None, {"why": "vision reads were switched off for this run"}
    ask = p["question"] + " Give your answer on a final line that starts with ANSWER: and holds one word or number."
    try:
        out = subprocess.run([str(ROOT / "bin" / "see"), str(image), ask, "--json"],
                             capture_output=True, text=True, timeout=420)
        reply = json.loads(out.stdout)
    except (subprocess.SubprocessError, ValueError) as err:
        return None, {"why": f"the vision read failed: {err}"}
    if not reply.get("ok"):
        return None, {"why": "the vision read failed", "code": reply.get("code")}
    text = reply.get("text", "")
    answer = vlm_answer(text)
    if not answer:
        return None, {"why": "the model gave no ANSWER line", "reply": text[-300:]}
    return vlm_agrees(answer, p["expect"]), {"question": p["question"], "answer": answer, "expect": p["expect"],
                                             "model": reply.get("model")}


def vlm_answer(text):
    """The one word on a reply's last ANSWER line, lower-cased, or "" when there is none."""
    said = re.findall(r"ANSWER:\s*([^\n]+)", text)
    return re.sub(r"[^a-z0-9]", "", said[-1].lower()) if said else ""


def vlm_agrees(answer, expect):
    return answer in [re.sub(r"[^a-z0-9]", "", str(w).lower()) for w in expect]


def check_digits(image, p, ctx):
    """The kit's finger count, unless this run has its vision reads switched off."""
    if not ctx.get("vlm", True):
        return None, {"why": "vision reads were switched off for this run"}
    return kit.check_digits(image, p, ctx)


def check_human(image, p, ctx):
    """A slot for a person's verdict on what no instrument here can judge."""
    return None, {"ask": p.get("ask", "Does this look right?")}


kit.add_check("vlm", check_vlm, "vlm")
kit.add_check("digits", check_digits, "vlm")
kit.add_check("human", check_human, "human")
if set(LEVELS) != set(CHECKS):
    raise RuntimeError(f"check types without a trust level: {sorted(set(CHECKS) ^ set(LEVELS))}")
