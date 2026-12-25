import pytest

from backend.scripts import LANGUAGES, bridge, units, words


@pytest.mark.parametrize("word,expected", [
    ("ଘର", ["ଘ", "ର"]),
    ("ପାଣି", ["ପ", "ା", "ଣ", "ି"]),
    ("ଆମ୍ବ", ["ଆ", "ମ୍ବ"]),
    ("ପଢ଼ିବା", ["ପ", "ଢ଼", "ି", "ବ", "ା"]),
])
def test_units_odia(word, expected):
    from backend.scripts import normalise
    assert units(word, "od-IN") == [normalise(e) for e in expected]


def test_words_drops_punctuation_digits_and_latin():
    assert words("ମୋ ଘର, hello ୧୨ 34 ପାଣି।", "od-IN") == ["ମୋ", "ଘର", "ପାଣି"]


@pytest.mark.parametrize("text,lang,known,expected", [
    ("ଘର", "od-IN", "hi-IN", "घर"),
    ("ପଢ଼ିବା", "od-IN", "hi-IN", "पढ़िबा"),
    ("ଯିବା", "od-IN", "hi-IN", "जिबा"),       # ଯ is said "ja"
    ("ହୟ", "od-IN", "hi-IN", "हय"),
    ("ਪੱਕਾ", "pa-IN", "hi-IN", "पक्का"),       # addak doubles
    ("ਪੰਜਾਬੀ", "pa-IN", "hi-IN", "पंजाबी"),
    ("தமிழ்", "ta-IN", "hi-IN", "तमिळ्"),
    ("ಬೆಂಗಳೂರು", "kn-IN", "hi-IN", "बेंगळूरु"),
    ("ಬೆಂಗಳೂರು", "kn-IN", "te-IN", "బెంగళూరు"),  # short e survives
    ("അവൻ", "ml-IN", "hi-IN", "अवन्"),
    ("ଘର", "od-IN", "ta-IN", "கர"),
    ("ଘର", "od-IN", "latin", "ghara"),
    ("ପାଣି", "od-IN", "latin", "paaṇi"),
])
def test_bridge(text, lang, known, expected):
    from backend.scripts import normalise
    assert bridge(text, lang, known) == normalise(expected)


def test_every_pair_bridges_without_leaking_the_source_script():
    for lang, L in LANGUAGES.items():
        for w in words(L.native, lang):
            for known, K in LANGUAGES.items():
                if K.base == L.base:
                    continue
                out = bridge(w, lang, known)
                assert out and not any(L.base <= ord(c) < L.base + 0x80 for c in out), (lang, known, out)
