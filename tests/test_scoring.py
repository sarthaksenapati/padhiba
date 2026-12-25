import pytest

from backend.scoring import Slip, score

OD = "od-IN"


@pytest.mark.parametrize("target,heard", [
    ("ଘର", "ଘର"), ("ଘର", "ଘର।"), ("ଯିବା", "ଜିବା"), ("ଶାଗ", "ସାଗ"), ("ନଈ", "ନଇ"),
    ("ଘର", "ଉଁ ଘର"),
])
def test_same_sound_is_correct(target, heard):
    assert score(target, heard, OD).verdict == "correct"


def test_names_the_letter_that_was_misread():
    r = score("ଧାନ", "ଦାନ", OD)
    assert r.verdict == "near"
    assert r.slips == [Slip("ଧ", "ଦ")]


def test_retroflex_n_is_not_forgiven_in_odia():
    assert score("ପାଣି", "ପାନି", OD).slips == [Slip("ଣ", "ନ")]


def test_skipped_vowel_sign():
    assert score("ପିଲା", "ପିଲ", OD).slips == [Slip("ା", None)]


def test_different_word_is_wrong():
    assert score("ସକାଳ", "ପାଣି", OD).verdict == "wrong"


@pytest.mark.parametrize("heard", ["", "...", "hello"])
def test_nothing_usable_heard(heard):
    assert score("ଘର", heard, OD).verdict == "silent"


def test_correction_after_a_misread_counts():
    assert score("ଧାନ", "ଦାନ ଧାନ", OD).verdict == "correct"
