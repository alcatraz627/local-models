import re
for out in ["/o/img-1700000000.png", "/o/my pic (1).png", "/o/a+b.png", "/o/pic[2].png", "/o/c++.png", "/o/x$y.png", "/o/a|b.png", "/o/(bad.png", "/o/img*.png"]:
    base = out.rsplit("/", 1)[1]
    rx = f"mflux-generate-qwen .*--output .*{base}"
    cmd = f"/v/bin/mflux-generate-qwen --steps 20 --seed 5 --prompt hello --output {out}"
    try:
        print(f"{base!r:28} regex={rx!r:60} matches={bool(re.search(rx, cmd))}")
    except re.error as e:
        print(f"{base!r:28} INVALID regex: {e}")
# looseness: another run's file whose name merely ends with this name
print("prefix collision:", bool(re.search(r"mflux-generate-qwen .*--output .*img-1.png", "mflux-generate-qwen --output /o/xxximg-1.png.old")))
