import random
from itertools import permutations

from backend.settle import NL, join, settle, split


def text(parts):
    return join([p[0] for p in parts])


def test_agreement_is_left_alone():
    parts = split(["ମା ଆଜି\nଘରେ"] * 3)
    assert parts == [["ମା"], ["ଆଜି"], [NL], ["ଘରେ"]]
    assert text(parts) == "ମା ଆଜି\nଘରେ"


def test_majority_comes_first_whatever_the_order():
    for reads in permutations(["ମା ଆଜି ଘରେ", "ମା ଆଜ ଘରେ", "ମା ଆଜି ଘରେ"]):
        assert split(list(reads)) == [["ମା"], ["ଆଜି", "ଆଜ"], ["ଘରେ"]]


def test_split_and_extra_words_stay_with_their_neighbour():
    for reads in permutations(["a b c", "a b c", "a x y c"]):
        assert split(list(reads)) == [["a"], ["b", "x y"], ["c"]]
    for reads in permutations(["a b c", "a b c", "a b t c"]):
        assert split(list(reads)) == [["a"], ["b", "b t"], ["c"]]


def test_differences_at_the_edges():
    for reads in permutations(["a b\nc d", "x b\nc d", "a b\nc y"]):
        parts = split(list(reads))
        assert text(parts) == "a b\nc d"
        assert set(parts[0]) == {"a", "x"} and set(parts[-1]) == {"d", "y"}


def test_a_missing_word_is_a_doubt_not_a_fact():
    assert split(["a b c", "a c", "a b c"]) == [["a b", "a"], ["c"]]
    assert split(["a\nb c", "a\nc", "a\nb c"]) == [["a"], [NL], ["b c", "c"]]


def test_options_never_cross_a_line():
    for reads in permutations(["a b\nc d", "a b c d", "a b\nx c d"]):
        for p in split(list(reads)):
            assert p == [NL] or not any(NL in o for o in p)


def test_empty_readings_are_ignored():
    assert split(["", "a b", "\n"]) == [["a"], ["b"]]
    assert split(["", ""]) == []


def test_readings_survive_being_cut_up():
    """With random slips, each reading is still one of the ways through the parts."""
    rng = random.Random(1)
    for _ in range(400):
        note = [rng.choice("abcdef") for _ in range(8)]
        reads = []
        for _ in range(3):
            r = note[:]
            r[rng.randrange(8)] = rng.choice(["x", "x y", "", "c"])
            reads.append(" ".join(r))
        ways = {""}
        for p in split(reads):
            ways = {f"{w} {o}".strip() for w in ways for o in p + ([""] if len(p) > 1 else [])}
        assert all(" ".join(r.split()) in ways for r in reads), reads


def test_every_reading_can_be_rebuilt():
    """No reading loses a word when it is cut into options."""
    reads = ["a b c\nd e f", "a q c\nd e f", "a b c\nd z e f"]
    for p in permutations(reads):
        opts = [" ".join(x) for x in split(list(p))]
        assert "q" in " ".join(opts) and "z" in " ".join(opts)


def test_pick_sees_the_line_and_only_real_options():
    seen = []

    def pick(line, options):
        seen.append((line, options[:]))
        return options.index("ଆଜ")

    parts = settle(["ଓ\nମା ଆଜି ଘରେ", "ଓ\nମା ଆଜ ଘରେ", "ଓ\nମା ଆଜି ଘରେ"], pick)
    assert seen == [("ମା {} ଘରେ", ["ଆଜି", "ଆଜ"])]
    assert text(parts) == "ଓ\nମା ଆଜ ଘରେ"
