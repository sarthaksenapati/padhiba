"""Combine several readings of one photo.

Handwriting comes back slightly different when the same photo is framed
differently. Words all readings agree on are kept. Where they differ, a language
model picks from what was actually read; it can never add a word of its own.
"""
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher

NL = "\n"


def _tokens(text: str) -> list[str]:
    out: list[str] = []
    for line in text.splitlines():
        if ws := line.split():
            out += ([NL] if out else []) + ws
    return out


def split(reads: list[str]) -> list[list[str]]:
    """The note as parts: one option where readings agree, several where not.

    Options are ordered by how many readings had them. Joining the first option
    of every part gives a full note, line breaks included.
    """
    toks = [t for r in reads if (t := _tokens(r))]
    if not toks:
        return []
    like = [sum(SequenceMatcher(None, a, b, False).ratio() for b in toks) for a in toks]
    base = toks[like.index(max(like))]
    disputed = [False] * len(base)
    owned = []  # for each reading, the base word that each of its words belongs to
    for t in toks:
        owner = [0] * len(t)
        for tag, i1, i2, j1, j2 in SequenceMatcher(None, base, t, False).get_opcodes():
            if tag == "equal":
                owner[j1:j2] = range(i1, i2)
                continue
            if i1 == i2 or j1 == j2:  # an extra or missing word is shown with a neighbour on its line
                if i1 > 0 and base[i1 - 1] != NL:
                    i1 -= 1
                elif i2 < len(base):
                    i2 += 1
            owner[j1:j2] = [i1] * (j2 - j1)
            for i in range(i1, i2):
                disputed[i] = base[i] != NL
        owned.append(owner)

    parts: list[list[str]] = []
    i = 0
    while i < len(base):
        k = i + 1
        if not disputed[i]:
            parts.append([base[i]])
        else:
            while k < len(base) and disputed[k]:
                k += 1
            votes = Counter({" ".join(base[i:k]): 0})  # on a tie, the base reading comes first
            votes.update(" ".join(w for w, o in zip(t, owner) if i <= o < k) for t, owner in zip(toks, owned))
            parts.append([w for w, _ in votes.most_common() if w and NL not in w])
        i = k
    return parts


def join(words: list[str]) -> str:
    return " ".join(words).replace(f" {NL} ", NL).replace(f"{NL} ", NL).replace(f" {NL}", NL)


def settle(reads: list[str], pick: Callable[[str, list[str]], int], most: int = 8) -> list[list[str]]:
    """Put the best option of each disputed part first.

    `pick(line with {} in it, options)` returns the index of the best option.
    """
    parts = split(reads)
    first = [p[0] for p in parts]

    def best(i: int) -> int:
        a = max((k + 1 for k in range(i) if parts[k] == [NL]), default=0)
        b = next((k for k in range(i, len(parts)) if parts[k] == [NL]), len(parts))
        return pick(" ".join(first[a:i] + ["{}"] + first[i + 1:b]), parts[i])

    unsure = [i for i, p in enumerate(parts) if len(p) > 1][:most]
    with ThreadPoolExecutor(3) as ex:
        picks = list(ex.map(best, unsure))
    for i, k in zip(unsure, picks):
        parts[i].insert(0, parts[i].pop(k))
    return parts
