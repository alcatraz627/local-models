"""Joins what two speech models heard in the same recording.

One model knows 30 languages and can be told names to expect. The other knows no Hindi and takes no
names, but hears English much better. So the first says which language it was and which names were
spoken, and English words come from the second with those names put back in.
"""
import difflib
import re

ALIKE = 0.75        # how close two sound keys must be; Frontisk and Frontdesk score 0.92


def bare(word):
    return re.sub(r"\W", "", word.lower())


def sound(text):
    """A rough key of how something sounds, so Quinn and Qwen, or Olama and Ollama, come out alike."""
    t = re.sub(r"[^a-z0-9]", "", text.lower())
    for a, b in (("qu", "kw"), ("q", "k"), ("ph", "f"), ("ck", "k"), ("c", "k"), ("z", "s")):
        t = t.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", t[:1] + re.sub(r"[aeiouy]", "", t[1:]))


def spell(text, names):
    """Write each listed name the owner's way where it was only split, joined or capitalised differently."""
    for n in sorted(names, key=len, reverse=True):
        letters = [re.escape(c) for c in re.sub(r"\W", "", n)]
        if letters:
            text = re.sub(r"(?<!\w)" + r"[\s-]?".join(letters) + r"(?!\w)", lambda _, n=n: n, text, flags=re.I)
    return text


def borrow(heard, named, names):
    """The lines HEARD, with each listed name that NAMED caught put where HEARD has something that sounds like it.

    A name is only ever put in place of words the two models disagree on, so a name one of them
    imagined changes nothing.
    """
    lines = [spell(line, names).split() for line in heard]
    words = [(w, i) for i, line in enumerate(lines) for w in line]
    a, b = [bare(w) for w in spell(named, names).split()], [bare(w) for w, _ in words]
    edits = set()
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op != "replace":
            continue
        for name in names:
            want = [bare(w) for w in name.split()]
            for i in range(i1, i2):
                if a[i:i + len(want)] != want:
                    continue
                spans = [(difflib.SequenceMatcher(None, sound(name), sound("".join(b[s:e]))).ratio(), s - e, s, e)
                         for s in range(j1, j2) for e in range(s + 1, min(j2, s + len(want) + 1) + 1)
                         if words[s][1] == words[e - 1][1]]
                if spans and max(spans)[0] >= ALIKE:
                    edits.add((*max(spans)[2:], name))
    end = len(words)
    for s, e, name in sorted(edits, reverse=True):
        if e <= end:                    # two names never claim the same words
            words[s:e] = [(name + re.search(r"\W*$", words[e - 1][0]).group(), words[s][1])]
            end = s
    return [" ".join(w for w, i in words if i == n) for n in range(len(lines))]
