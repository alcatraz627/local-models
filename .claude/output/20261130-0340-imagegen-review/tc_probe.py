import importlib.util, sys
spec = importlib.util.spec_from_file_location("tc", "/Users/alcatraz627/Code/local-models/lib/text-check.py")
tc = importlib.util.module_from_spec(spec); spec.loader.exec_module(tc)

cases = {
 "inch mark": 'a 24" monitor showing "HELLO" on screen',
 "scare quote": 'a "vintage" car on a road',
 "unmatched": 'a sign "OPEN and a "closed" door',
 "empty pair": 'a sign reading "" and nothing else',
 "curly": 'a sign “OPEN”',
 "mixed": 'a sign “OPEN"',
 "apostrophe": "a sign saying \"DON'T PANIC\"",
 "price": 'a tag "$24.99"',
 "nonascii": 'a banner "日本語"',
 "emoji/punct": 'a sign "!!!"',
 "two same": 'two signs "OPEN" and "OPEN"',
 "single word": 'a sign "A"',
}
for k, p in cases.items():
    print(k, "->", tc.quoted(p), [tc.tokens(q) for q in tc.quoted(p)])

print("--- matching")
print("curly vs straight apostrophe:", tc.in_order(tc.tokens("DON'T PANIC"), tc.tokens("DON’T PANIC")))
print("straight in OCR, curly in prompt:", tc.in_order(tc.tokens("DON’T PANIC"), tc.tokens("DON'T PANIC")))
print("nonascii vacuous:", tc.in_order(tc.tokens("日本語"), tc.tokens("")))
print("punct-only vacuous:", tc.in_order(tc.tokens("!!!"), tc.tokens("")))
print("scattered words:", tc.in_order(tc.tokens("NO EXIT"), tc.tokens("NO PARKING\nEMERGENCY EXIT")))
print("price OCR with comma:", tc.in_order(tc.tokens("$24.99"), tc.tokens("$24,99")))
print("price OCR split:", tc.in_order(tc.tokens("$24.99"), tc.tokens("$ 24.99")))
print("lower vs upper:", tc.in_order(tc.tokens("open"), tc.tokens("OPEN")))
print("hyphen:", tc.tokens("CHECK-IN"), tc.in_order(tc.tokens("CHECK-IN"), tc.tokens("CHECK IN")))
print("O vs 0:", tc.in_order(tc.tokens("OPEN"), tc.tokens("0PEN")))
