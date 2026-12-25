"""Letters of the Indian scripts: splitting text into them, and showing a letter
of one script through another script the learner already reads.

The Unicode blocks of these scripts are laid out in parallel (they descend from
ISCII), so most letters map by a fixed offset. The tables below hold the places
where the offset is missing or gives the wrong *sound*.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass

DEVA = 0x0900


@dataclass(frozen=True)
class Language:
    code: str  # code for STT (REST), TTS, Mayura and transliteration
    name: str
    native: str
    base: int  # first code point of the script's Unicode block


LANGUAGES: dict[str, Language] = {
    lang.code: lang
    for lang in [
        Language("od-IN", "Odia", "ଓଡ଼ିଆ", 0x0B00),
        Language("hi-IN", "Hindi", "हिन्दी", 0x0900),
        Language("bn-IN", "Bengali", "বাংলা", 0x0980),
        Language("gu-IN", "Gujarati", "ગુજરાતી", 0x0A80),
        Language("pa-IN", "Punjabi", "ਪੰਜਾਬੀ", 0x0A00),
        Language("mr-IN", "Marathi", "मराठी", 0x0900),
        Language("ta-IN", "Tamil", "தமிழ்", 0x0B80),
        Language("te-IN", "Telugu", "తెలుగు", 0x0C00),
        Language("kn-IN", "Kannada", "ಕನ್ನಡ", 0x0C80),
        Language("ml-IN", "Malayalam", "മലയാളം", 0x0D00),
    ]
}

# Offsets inside a block, shared by every script here.
_NUKTA, _VIRAMA = 0x3C, 0x4D
_JOINERS = "\u200c\u200d"


def _is_consonant(o: int) -> bool:
    return 0x15 <= o <= 0x39 or 0x58 <= o <= 0x5F


def _is_independent_vowel(o: int) -> bool:
    return 0x04 <= o <= 0x14 or o in (0x60, 0x61)


def _is_sign(o: int) -> bool:  # dependent vowel signs, incl. length marks
    return 0x3E <= o <= 0x4C or 0x55 <= o <= 0x57 or o in (0x62, 0x63)


def _is_modifier(o: int) -> bool:  # candrabindu, anusvara, visarga
    return 0x00 <= o <= 0x03


# Letters that live outside the parallel layout.
_EXTRA_CONSONANTS = {
    0x0980: {0x4E, 0x70, 0x71},  # khanda ta, Assamese ra and wa
    0x0A00: {0x72, 0x73},  # vowel carriers iri and ura
    0x0B00: {0x71},  # wa
    0x0D00: set(range(0x7A, 0x80)),  # chillu letters
}
_EXTRA_MODIFIERS = {0x0A00: {0x70, 0x71}}  # tippi, addak


def normalise(text: str) -> str:
    return unicodedata.normalize("NFC", text).replace("\ufeff", "")


def _kind(ch: str, base: int) -> str | None:
    if ch in _JOINERS:
        return "joiner"
    o = ord(ch) - base
    if not 0 <= o < 0x80:
        return None
    if o in _EXTRA_CONSONANTS.get(base, ()):
        return "consonant"
    if o in _EXTRA_MODIFIERS.get(base, ()):
        return "modifier"
    if o == _NUKTA:
        return "nukta"
    if o == _VIRAMA:
        return "virama"
    if _is_consonant(o):
        return "consonant"
    if _is_independent_vowel(o):
        return "vowel"
    if _is_sign(o):
        return "sign"
    if _is_modifier(o):
        return "modifier"
    return None


def words(text: str, lang: str) -> list[str]:
    """Words written in the language's own script; everything else is dropped."""
    base = LANGUAGES[lang].base
    out, cur = [], ""
    for ch in normalise(text):
        if _kind(ch, base):
            cur += ch
        elif cur:
            out.append(cur)
            cur = ""
    if cur:
        out.append(cur)
    out = [w.strip(_JOINERS) for w in out]
    return [w for w in out if any(_kind(c, base) in ("consonant", "vowel") for c in w)]


def units(word: str, lang: str) -> list[str]:
    """The things a reader has to recognise, in order.

    A consonant (or a joined cluster, which has its own shape) is one unit, and
    each vowel sign or modifier on it is another: ଘର -> ଘ ର, ପାଣି -> ପ ା ଣ ି.
    """
    base = LANGUAGES[lang].base
    out: list[str] = []
    join_next = False
    for ch in normalise(word):
        k = _kind(ch, base)
        if k is None or k == "joiner":
            continue
        if k in ("nukta", "virama") and out:
            out[-1] += ch
            join_next = k == "virama"
        elif k == "consonant" and join_next:
            out[-1] += ch
            join_next = False
        else:
            out.append(ch)
            join_next = False
    return out


# --- bridging -------------------------------------------------------------

_v = chr(DEVA + _VIRAMA)
# Source letter -> Devanagari with the same *sound*, where the offset misleads.
_TO_DEVA = {
    "ଯ": "ज", "ୟ": "य", "ୱ": "व",
    "য": "ज", "য়": "य", "ৎ": "त" + _v, "ৰ": "र", "ৱ": "व",
    "ੰ": "ं", "ੲ": "इ", "ੳ": "उ",
    "ன": "न", "ற": "र", "ஃ": "ः",
    "ఱ": "र", "ಱ": "र", "റ": "र", "ഩ": "न",
    "ൺ": "ण" + _v, "ൻ": "न" + _v, "ർ": "र" + _v, "ൽ": "ल" + _v, "ൾ": "ळ" + _v, "ൿ": "क" + _v,
}
_TO_DEVA = {normalise(k): v for k, v in _TO_DEVA.items()}

# Devanagari readers do not know the short e/o signs that southern scripts use.
_DEVA_DISPLAY = str.maketrans({"ॆ": "े", "ॊ": "ो", "ऎ": "ए", "ऒ": "ओ", "ऴ": "ळ", "ऱ": "र", "ऩ": "न"})

# Tamil writes one letter for a whole series.
_TAMIL_SERIES = {
    **dict.fromkeys("खगघ", "க"), **dict.fromkeys("छझ", "ச"), **dict.fromkeys("ठडढ", "ட"),
    **dict.fromkeys("थदध", "த"), **dict.fromkeys("फबभ", "ப"),
}

_LATIN = dict(zip(
    "कखगघङचछजझञटठडढणतथदधनपफबभमयरलळऴवशषसह",
    "k kh g gh ng ch chh j jh ny ṭ ṭh ḍ ḍh ṇ t th d dh n p ph b bh m y r l ḷ zh v sh sh s h".split(),
))
_LATIN_VOWELS = dict(zip(
    "अआइईउऊऋएऐओऔऎऒ", "a aa i ee u oo ri e ai o au e o".split()
))
_LATIN_SIGNS = dict(zip("ािीुूृेैोौॆॊ", "aa i ee u oo ri e ai o au e o".split()))


def to_devanagari(text: str, lang: str) -> str:
    """Sound-preserving Devanagari, still with short e/o kept distinct."""
    base = LANGUAGES[lang].base
    text = normalise(text)
    if base == DEVA:
        return text
    out = ""
    i = 0
    while i < len(text):
        pair, ch = text[i : i + 2], text[i]
        if len(pair) == 2 and pair in _TO_DEVA:
            out += _TO_DEVA[pair]
            i += 2
            continue
        if ch == "ੱ":  # addak doubles the consonant after it
            nxt = to_devanagari(text[i + 1 : i + 2], lang)
            out += nxt + _v if nxt else ""
        elif ch in _TO_DEVA:
            out += _TO_DEVA[ch]
        elif _kind(ch, base) and ch not in _JOINERS:
            out += chr(ord(ch) - base + DEVA)
        else:
            out += ch
        i += 1
    return normalise(out)


def _deva_to_latin(text: str) -> str:
    out = ""
    pending = False  # a consonant is waiting for its vowel
    for ch in normalise(text):
        if ch in _LATIN:
            out += ("a" if pending else "") + _LATIN[ch]
            pending = True
        elif ch in _LATIN_SIGNS:
            out += _LATIN_SIGNS[ch]
            pending = False
        elif ch == _v:
            pending = False
        elif ch == chr(DEVA + _NUKTA):
            continue
        else:
            out += "a" if pending else ""
            pending = False
            out += _LATIN_VOWELS.get(ch, {"ं": "n", "ँ": "n", "ः": "h"}.get(ch, ch))
    return out + ("a" if pending else "")


def bridge(text: str, lang: str, known: str) -> str:
    """Show `text` (in `lang`'s script) in the script of `known`, or 'latin'."""
    deva = to_devanagari(text, lang)
    if known == "latin":
        return _deva_to_latin(deva)
    base = LANGUAGES[known].base
    if base == LANGUAGES[lang].base:
        return normalise(text)
    if base == DEVA:
        return deva.translate(_DEVA_DISPLAY)
    out = ""
    for ch in deva:
        if base == 0x0B80 and ch in _TAMIL_SERIES:
            out += _TAMIL_SERIES[ch]
            continue
        o = ord(ch) - DEVA
        if not 0 <= o < 0x80:
            out += ch
            continue
        for cand in (ch, ch.translate(_DEVA_DISPLAY)):
            target = chr(ord(cand) - DEVA + base)
            if unicodedata.name(target, ""):
                out += target
                break
        # unassigned (a nukta in Tamil, say): the sound has no sign, so drop it
    return normalise(out)


# --- showing and saying a letter on its own --------------------------------

_SIGN_TO_VOWEL = {0x3E: 0x06, 0x3F: 0x07, 0x40: 0x08, 0x41: 0x09, 0x42: 0x0A, 0x43: 0x0B,
                  0x46: 0x0E, 0x47: 0x0F, 0x48: 0x10, 0x4A: 0x12, 0x4B: 0x13, 0x4C: 0x14}


def kind(unit: str, lang: str) -> str:
    """'sign' and 'modifier' only exist attached to a letter."""
    return _kind(unit[0], LANGUAGES[lang].base) or "other"


def sayable(unit: str, lang: str) -> str | None:
    """Text that makes a voice say this letter's sound; None if it has none alone."""
    base = LANGUAGES[lang].base
    if kind(unit, lang) == "sign":
        v = _SIGN_TO_VOWEL.get(ord(unit[0]) - base)
        if v is None or not unicodedata.name(chr(base + v), ""):
            return None
        return chr(base + v)
    return None if kind(unit, lang) == "modifier" else unit
