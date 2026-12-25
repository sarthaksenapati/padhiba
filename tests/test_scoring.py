import pytest

from backend.scoring import Slip, score, score_line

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


def test_soft_final_vowel_written_as_aa():
    assert score("ଗଛ", "ଗଛା", OD).verdict == "correct"
    assert score("ଡାଳ", "ଡାଲା", OD).slips == [Slip("ଳ", "ଲ")]
    assert score("ଝିଅ", "ଜିଆ", OD).verdict != "correct"


def test_a_written_aa_still_has_to_be_read():
    assert score("ପିଲା", "ପିଲ", OD).verdict == "near"


def test_final_virama_is_not_a_slip():
    assert score("ଫୁଲ", "ଫୁଲ୍", OD).verdict == "correct"


def test_extra_final_nasal_is_forgiven_but_a_written_one_must_be_read():
    assert score("મા", "માં", "gu-IN").verdict == "correct"
    assert score("ਮਾਂ", "ਮਾ", "pa-IN").verdict == "near"


def test_small_words_run_together_in_speech():
    line = "ମୋ ମା କୁ ଭଲ"
    for heard in ("ମୋ ମା କୁ ଭଲ", "ମୋ ମାକୁ ଭଲ", "ମୋ ମାଆକୁ ଭଲ", "ମୋ ମା'କୁ ଭଲ", "ମୋମା କୁ ଭଲ"):
        assert score_line(line, heard, "od-IN") == [True] * 4, heard
    assert score_line("ବାପା ଘରକୁ", "ବାପା ଘର କୁ", "od-IN") == [True, True]


def test_joined_words_do_not_hide_a_skipped_or_wrong_one():
    assert score_line("ମୋ ମା କୁ ଭଲ", "ମୋ ମା ଭଲ", "od-IN") == [True, True, False, True]
    assert score_line("ବାପା ଓ ମା", "ବାପା ମା", "od-IN") == [True, False, True]
    assert score_line("ମୋ ମା କୁ ଭଲ", "ମୋ ମାଖୁ ଭଲ", "od-IN") == [True, False, False, True]
    assert score_line("घर को", "घर", "hi-IN") == [True, False]
