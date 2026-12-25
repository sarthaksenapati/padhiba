"""Turn a text into the shortest useful set of lessons.

Only letters the text needs are taught. They are ordered so that whole words
from the text become readable as early as possible, and every practice word uses
only letters taught so far.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path

from .scripts import LANGUAGES, bridge, units, words

PER_LESSON = 4
MAX_PER_LESSON = 5
MAX_WORDS = 8


@dataclass
class Letter:
    text: str
    bridge: str
    example: str  # a word from the text that uses it


@dataclass
class Lesson:
    letters: list[Letter]
    words: list[str]  # readable now, and using something new

    def as_dict(self) -> dict:
        return asdict(self)


@lru_cache
def word_bank(lang: str) -> tuple[str, ...]:
    f = Path(__file__).parent / "data" / f"words_{lang}.txt"
    return tuple(words(f.read_text("utf8"), lang)) if f.exists() else ()


def readable(word: str, lang: str, known: set[str]) -> bool:
    return set(units(word, lang)) <= known


def teaching_order(text_words: list[str], lang: str, known: set[str]) -> list[list[str]]:
    """Groups of new letters; each group completes one more word."""
    freq = Counter(u for w in text_words for u in units(w, lang))
    have = set(known)
    left = {w: list(dict.fromkeys(units(w, lang))) for w in dict.fromkeys(text_words)}
    groups = []
    while left:
        def cost(w: str):
            new = [u for u in left[w] if u not in have]
            return (len(new), -sum(freq[u] for u in new), len(left[w]), w)

        w = min(left, key=cost)
        new = [u for u in left.pop(w) if u not in have]
        if new:
            groups.append(sorted(new, key=lambda u: (len(u) > 1, -freq[u])))
            have |= set(new)
    return groups


def build(text: str, lang: str, bridge_to: str, known: set[str] = frozenset(), extra: list[str] = ()) -> list[Lesson]:
    text_words = words(text, lang)
    lessons_units: list[list[str]] = [[]]
    for group in teaching_order(text_words, lang, set(known)):
        if len(group) > MAX_PER_LESSON:  # a long word: spread it over lessons
            for u in group:
                if len(lessons_units[-1]) >= PER_LESSON:
                    lessons_units.append([])
                lessons_units[-1].append(u)
            continue
        cur = lessons_units[-1]
        if len(cur) >= PER_LESSON or len(cur) + len(group) > MAX_PER_LESSON:
            lessons_units.append([])
        lessons_units[-1].extend(group)

    pool = list(dict.fromkeys([*text_words, *extra, *word_bank(lang)]))
    have, used, lessons = set(known), set(), []
    for new in filter(None, lessons_units):
        have |= set(new)
        fresh = [w for w in pool if w not in used and len(units(w, lang)) > 1
                 and readable(w, lang, have) and set(units(w, lang)) & set(new)]
        chosen = fresh[:MAX_WORDS]
        used |= set(chosen)
        lessons.append(Lesson(
            [Letter(u, bridge(u, lang, bridge_to), next(w for w in text_words if u in units(w, lang))) for u in new],
            chosen,
        ))
    return lessons
