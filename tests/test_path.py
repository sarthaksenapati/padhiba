import json
from pathlib import Path

import pytest

from backend.path import MAX_PER_LESSON, build, word_bank
from backend.scripts import LANGUAGES, units, words

NOTE = "ବାପା, ଆମ ଘର ଭଲ ଅଛି। ତୁମେ କେବେ ଘରକୁ ଆସିବ? ମା ତୁମ କଥା ମନେ ପକାଉଛି।"
OD = "od-IN"


def test_teaches_exactly_the_letters_the_note_needs():
    taught = [l.text for x in build(NOTE, OD, "hi-IN") for l in x.letters]
    assert len(taught) == len(set(taught))
    assert set(taught) == {u for w in words(NOTE, OD) for u in units(w, OD)}


def test_practice_words_only_use_taught_letters():
    have = set()
    for lesson in build(NOTE, OD, "hi-IN"):
        have |= {l.text for l in lesson.letters}
        assert len(lesson.letters) <= MAX_PER_LESSON
        assert lesson.words
        for w in lesson.words:
            assert set(units(w, OD)) <= have


def test_every_word_of_the_note_is_readable_at_the_end():
    lessons = build(NOTE, OD, "hi-IN")
    have = {l.text for x in lessons for l in x.letters}
    assert all(set(units(w, OD)) <= have for w in words(NOTE, OD))


def test_known_letters_are_skipped():
    all_units = {u for w in words(NOTE, OD) for u in units(w, OD)}
    assert build(NOTE, OD, "hi-IN", known=all_units) == []
    some = {"ଘ", "ର"}
    assert not some & {l.text for x in build(NOTE, OD, "hi-IN", known=some) for l in x.letters}


def test_empty_text():
    assert build("hello 123", OD, "hi-IN") == []


@pytest.mark.parametrize("lang", LANGUAGES)
def test_every_language_builds(lang):
    assert build(LANGUAGES[lang].native, lang, "latin")


def test_heldout_test_words_never_leak_into_the_word_bank():
    held = set(json.loads((Path(__file__).parent.parent / "eval/heldout_words.json").read_text("utf8")))
    assert not held & set(word_bank(OD))
