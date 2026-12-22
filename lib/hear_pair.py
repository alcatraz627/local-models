"""Joins what two speech models heard in the same recording.

One model knows 30 languages and can be told names to expect. The other knows no Hindi and takes no
names, but hears English much better. So the first says which language it was and which names were
spoken, and English words come from the second with those names put back in.
"""
import difflib
import functools
import re
from pathlib import Path

ALIKE = 0.75        # how close two sound keys must be; Frontisk and Frontdesk score 0.92


def bare(word):
    return re.sub(r"\W", "", word.lower())


def sound(text):
    """A rough key of how something sounds, so Quinn and Qwen, or Olama and Ollama, come out alike."""
    t = re.sub(r"[^a-z0-9]", "", text.lower())
    for a, b in (("qu", "kw"), ("q", "k"), ("ph", "f"), ("ck", "k"), ("c", "k"), ("z", "s")):
        t = t.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", t[:1] + re.sub(r"[aeiouy]", "", t[1:]))


DICTIONARY = Path("/usr/share/dict/words")
PLAIN = {"claude", "code", "opus", "sonnet", "fable", "gcc", "work", "agent", "mac", "dev", "test"}       # half of many a name, and said alone too


@functools.lru_cache(1)
def listed():
    try:
        return {w.strip() for w in DICTIONARY.read_text().splitlines()}
    except OSError:
        return None


def ordinary(word):
    """Whether a word is in the dictionary, in this form or without its ending."""
    if listed() is None:
        return word.isalpha() and word.islower()
    stem = re.sub(r"(?:s|ed|ing|es)$", "", word)
    return bool({word, stem, re.sub(r"ing$", "e", word), re.sub(r"ed$", "e", word), re.sub(r"ies$", "y", word), re.sub(r"(.)\1$", r"\1", stem)} & listed())


def spell(text, names, named=""):
    """Write each listed name the owner's way where it was only split, joined or capitalised differently.

    "Which local models are good" is not about the project local-models. So ordinary words standing apart become a name only
    when NAMED, the model that knows the names, wrote it as one.
    """
    for n in sorted(names, key=len, reverse=True):
        letters = [re.escape(c) for c in re.sub(r"\W", "", n)]
        def own_way(m, n=n):
            apart = m[0].lower().split()
            talk = len(apart) > 1 and " " not in n and all(len(w) > 1 and (w in PLAIN or ordinary(w)) for w in apart)
            return m[0] if talk and not re.search(rf"(?<!\w){re.escape(n)}(?!\w)", named, re.I) else n
        if letters:
            text = re.sub(r"(?<!\w)" + r"[\s-]?".join(letters) + r"(?!\w)", own_way, text, flags=re.I)
    return text


NTH = "first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth"
FIGURES = {w: str(n) for n, w in enumerate("one two three four five six seven eight nine ten".split(), 1)}
MARK = re.compile(rf"(?:and |then )*(?:(?:the )?(?:{NTH}) (?:line|point|thing|item|part|bullet)|(?:next )?bullet(?: point)?|(?:(?:point|item|thing) )?number \d+|end (?:of )?(?:the )?list|new (?:line|paragraph)|scratch that)\b")


def stops(text, named):
    """The commas and full stops NAMED put around a spoken list mark, where TEXT has the same words and left them out."""
    a, b = named.split(), text.split()
    same = [[FIGURES.get(bare(w), bare(w)) for w in side] for side in (a, b)]
    for op, i1, i2, j1, _ in difflib.SequenceMatcher(None, *same, autojunk=False).get_opcodes():
        for k in range(i2 - i1 if op == "equal" else 0):
            stop, has = re.search(r"[.,:;!?]*$", a[i1 + k])[0], re.search(r"[.,:;!?]*$", b[j1 + k])[0]
            opens = MARK.match(" ".join(same[1][j1 + k + 1:j1 + k + 6]))
            ends = any(m and m.end() == len(" ".join(same[1][s:j1 + k + 1])) for s in range(max(0, j1 + k - 3), j1 + k + 1) if (m := MARK.match(" ".join(same[1][s:j1 + k + 1]))))
            if stop and (not has or has == "," and opens) and (opens or ends):
                b[j1 + k] = b[j1 + k].rstrip(",") + stop
                if stop in ".!?":
                    b[j1 + k + 1:j1 + k + 2] = [w[:1].upper() + w[1:] for w in b[j1 + k + 1:j1 + k + 2]]
    return " ".join(b)


TENS = {w: n for n, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
UNITS = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())} | {"o": 0, "oh": 0}
SMALL_WORDS = set("a an the and or in on at of to for from with by as is was are were be it its this that these those so but if i you we he she they my your our me us them there their then than do does did have has had just oh uh um yeah yes okay ok well".split())
SHORT = (("won't", "will not"), ("can't", "can not"), ("cannot", "can not"), ("gonna", "going to"), ("wanna", "want to"), ("n't", " not"),
         ("'re", " are"), ("'ll", " will"), ("'ve", " have"), ("'m", " am"), ("'s", " is"), ("'d", " would"))


def squeezed(text):
    """The letters and figures alone, with numbers as figures and short forms written out, so "pop-up" is "pop up" and "471" is "four seven one"."""
    text = text.lower().replace("’", "'")
    for a, b in SHORT:
        text = text.replace(a, b)
    out, last = [], 0
    for w in re.findall(r"[a-z]+|\d+", text):
        if w in UNITS and out and last in TENS and 0 < UNITS[w] < 10:
            out[-1] = str(int(out[-1]) + UNITS[w])
        else:
            out.append(str(UNITS[w]) if w in UNITS else str(TENS[w] * 10) if w in TENS else w)
        last = w
    return "".join(out)


def doubts(text, named, names):
    """Where the two models heard different words, as [first word, after the last, what NAMED has], counted in the words of TEXT.

    Only what would read differently: not a comma, a figure for a number, a split word, a small word, or something NAMED has that
    is no word at all.
    """
    a, b = named.split(), text.split()
    known = {bare(w) for n in names for w in n.split()}
    def real(words):
        return all(ordinary(bare(w)) and len(bare(w)) > 1 or bare(w) in known or bare(w) in ("a", "i") or re.search(r"\d", w) for w in words)
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, [bare(w) for w in a], [bare(w) for w in b], autojunk=False).get_opcodes():
        old, new = ([w for w in side if bare(w) not in ("uh", "um", "hmm")] for side in (b[j1:j2], a[i1:i2]))
        if op != "replace" or not old or not new or len(old) > 2 or len(new) > 2 or squeezed(" ".join(old)) == squeezed(" ".join(new)):
            continue
        if all(bare(w) in SMALL_WORDS for w in old + new) or all(bare(w) in known for w in old) or real(old) and not real(new):
            continue
        out.append([j1, j2, re.sub(r"^\W+|\W+$", "", " ".join(new))])
    return out


def borrow(heard, named, names):
    """The lines HEARD, with each listed name that NAMED caught put where HEARD has something that sounds like it.

    A name is only ever put in place of words the two models disagree on, so a name one of them
    imagined changes nothing.
    """
    lines = [spell(line, names, named).split() for line in heard]
    words = [(w, i) for i, line in enumerate(lines) for w in line]
    a, b = [bare(w) for w in spell(named, names, named).split()], [bare(w) for w, _ in words]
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
