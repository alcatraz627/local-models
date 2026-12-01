"""Seed the stand-in kit on port 6287 with a long thread, many threads and one very long prompt."""
import json
import sys
import time
import urllib.request

BASE = "http://127.0.0.1:6287"


def call(path, body=None):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def wait_idle():
    for _ in range(600):
        st = call("/api/state")
        if not any(j["state"] in ("queued", "running") for j in st["jobs"]):
            return st
        time.sleep(0.2)
    raise SystemExit("queue never drained")


def make(prompt, thread="", count=1):
    res = call("/api/generate", {"prompt": prompt, "model": "klein", "thread": thread, "count": count, "server": ""})
    if not res.get("ok"):
        raise SystemExit(res)
    st = wait_idle()
    return res["plan"].get("thread") or st["history"][0]["thread"]


subjects = ["a lighthouse on a cliff at dusk", "a red bicycle against a brick wall", "a bowl of ramen, top view",
            "a fox in snow", "an old typewriter on a desk", "a city tram in the rain", "a cactus in a clay pot",
            "a sailboat on a calm lake", "a cup of coffee with latte art", "a mountain cabin at night",
            "a vintage camera", "a koi pond", "a stack of books", "a desert road", "a paper lantern festival"]
mode = sys.argv[1] if len(sys.argv) > 1 else "all"
if mode in ("all", "threads"):
    for s in subjects:
        make(s)
if mode in ("all", "long"):
    t = make("a long thread: a portrait of a robot gardener")
    for i in range(24):
        call("/api/generate", {"follow": "again", "id": call("/api/state")["history"][0]["id"], "count": 1, "server": ""})
        wait_idle()
if mode in ("all", "longprompt"):
    words = ("An extremely detailed scene of a crowded night market in a rain-soaked city, with neon signs reflected "
             "in puddles, steam rising from food stalls, people with umbrellas, a cat on a crate, string lights, ") * 3
    make(words.strip())
print(json.dumps({"history": len(call("/api/state")["history"])}))
