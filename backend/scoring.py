"""Did the learner read the word, and if not, which letter went wrong?

The transcript comes from speech, so letters that sound the same in the
language must count as the same: a reader cannot be wrong about ଯ versus ଜ out
loud. Everything here is deterministic; near misses are passed on to a second
judge by the caller instead of being guessed at.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from .scripts import normalise, to_devanagari, units, words

# Applied to the Devanagari form, so one table covers every script.
_SAME_EVERYWHERE = str.maketrans({
    "ी": "ि", "ू": "ु", "ई": "इ", "ऊ": "उ", "ँ": "ं",
    "ॆ": "े", "ॊ": "ो", "ऎ": "ए", "ऒ": "ओ", "ष": "श",
})
_SAME_BY_LANG = {
    "od-IN": str.maketrans({"श": "स", "ष": "स", "व": "ब"}),
    "bn-IN": str.maketrans({"ष": "श", "स": "श", "ण": "न", "व": "ब"}),
}


def sound_key(unit: str, lang: str) -> str:
    deva = to_devanagari(unit, lang)
    if lang in _SAME_BY_LANG:
        deva = deva.translate(_SAME_BY_LANG[lang])
    return deva.translate(_SAME_EVERYWHERE)


@dataclass
class Slip:
    expected: str | None  # None: an extra letter was said
    heard: str | None  # None: the letter was skipped


@dataclass
class Result:
    verdict: str  # "correct" | "near" | "wrong" | "silent"
    heard: str
    slips: list[Slip]
    similarity: float

    def as_dict(self) -> dict:
        return asdict(self)


def _align(a: list[str], b: list[str]) -> list[tuple[int | None, int | None]]:
    n, m = len(a), len(b)
    d = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        d[i][0] = i
    for j in range(m + 1):
        d[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            d[i][j] = min(d[i-1][j-1] + (a[i-1] != b[j-1]), d[i-1][j] + 1, d[i][j-1] + 1)
    path, i, j = [], n, m
    while i or j:
        if i and j and d[i][j] == d[i-1][j-1] + (a[i-1] != b[j-1]):
            i, j = i - 1, j - 1
            path.append((i, j))
        elif i and d[i][j] == d[i-1][j] + 1:
            i -= 1
            path.append((i, None))
        else:
            j -= 1
            path.append((None, j))
    return path[::-1]


def score(target: str, transcript: str, lang: str) -> Result:
    heard_words = words(transcript, lang)
    if not heard_words:
        return Result("silent", normalise(transcript).strip(), [], 0.0)
    t = units(target, lang)
    tk = [sound_key(u, lang) for u in t]

    # People say "um" or repeat themselves: judge the closest run of words.
    want = max(1, len(words(target, lang)))
    best = None
    for size in {want, want + 1, 1}:
        for k in range(max(1, len(heard_words) - size + 1)):
            chunk = heard_words[k : k + size]
            h = [u for w in chunk for u in units(w, lang)]
            path = _align(tk, [sound_key(u, lang) for u in h])
            slips = [
                Slip(t[i] if i is not None else None, h[j] if j is not None else None)
                for i, j in path
                if i is None or j is None or tk[i] != sound_key(h[j], lang)
            ]
            cand = (len(slips), -k, " ".join(chunk), slips)  # later attempt wins a tie
            if best is None or cand[:2] < best[:2]:
                best = cand
    n, _, heard, slips = best
    sim = max(0.0, 1 - n / max(1, len(t)))
    verdict = "correct" if n == 0 else "near" if n == 1 else "wrong"
    return Result(verdict, heard, slips, round(sim, 3))
