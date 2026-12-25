import pytest
from fastapi.testclient import TestClient

from backend import main, sarvam

OD = "od-IN"
AUDIO = {"file": ("a.webm", b"0" * 2000, "audio/webm;codecs=opus")}


@pytest.fixture
def api(monkeypatch):
    main._hits.clear()
    monkeypatch.setattr(sarvam, "client", lambda: pytest.fail("a test reached Sarvam"))
    return TestClient(main.app)


def heard(monkeypatch, text, same=0.0):
    monkeypatch.setattr(sarvam, "transcribe", lambda *a, **k: text)
    monkeypatch.setattr(sarvam, "same_meaning", lambda *a: same)


def test_path_covers_every_sample(api):
    for x in api.get("/api/languages").json():
        to = "latin" if x["code"] in ("hi-IN", "mr-IN") else "hi-IN"
        r = api.post("/api/path", json={"text": x["sample"], "lang": x["code"], "bridge": to}).json()
        assert r["lessons"] and len(r["lines"]) >= 2, x["code"]
        assert all(l["bridge"] for le in r["lessons"] for l in le["letters"]), x["code"]


def test_check_names_the_letter(api, monkeypatch):
    heard(monkeypatch, "ଦାନ")
    r = api.post("/api/check", files=AUDIO, data={"target": "ଧାନ", "lang": OD, "to": "hi-IN"}).json()
    assert r["verdict"] == "near"
    assert (r["slips"][0]["expectedBridge"], r["slips"][0]["heardBridge"]) == ("ध", "द")


def test_right_meaning_wrong_word(api, monkeypatch):
    heard(monkeypatch, "କ୍ଷୀର", same=0.95)
    assert api.post("/api/check", files=AUDIO, data={"target": "ଦୁଧ", "lang": OD, "to": "hi-IN"}).json()["verdict"] == "synonym"
    heard(monkeypatch, "କଥା", same=0.03)
    assert api.post("/api/check", files=AUDIO, data={"target": "ଭାତ", "lang": OD, "to": "hi-IN"}).json()["verdict"] == "wrong"


def test_a_near_miss_is_never_excused_as_a_synonym(api, monkeypatch):
    heard(monkeypatch, "ଦାନ", same=0.99)
    assert api.post("/api/check", files=AUDIO, data={"target": "ଧାନ", "lang": OD, "to": "hi-IN"}).json()["verdict"] == "near"


def test_check_line(api, monkeypatch):
    heard(monkeypatch, "ବାପା ଘର ଭଲ ଅଛି")
    assert api.post("/api/check-line", files=AUDIO, data={"target": "ବାପା, ଆମ ଘର ଭଲ ଅଛି।", "lang": OD}).json()["read"] == [True, False, True, True, True]


def test_more_words_drops_untaught_letters_and_non_words(api, monkeypatch):
    monkeypatch.setattr(sarvam, "suggest_words", lambda *a: "ଘର ଘର କଲମ ରଘ hello")
    monkeypatch.setattr(sarvam, "real_words", lambda ws, _: {w: 0.97 if w == "ଘର" else 0.14 for w in ws})
    r = api.post("/api/more-words", json={"lang": OD, "bridge": "hi-IN", "known": ["ଘ", "ର", "କ", "ା"]}).json()
    assert [w["text"] for w in r] == ["ଘର"]  # କଲମ needs an untaught letter, ରଘ is not a word


def test_bad_input(api):
    assert api.post("/api/path", json={"text": "x", "lang": "fr-FR", "bridge": "latin"}).status_code == 400
    assert api.post("/api/photo", files={"file": ("a.gif", b"x", "image/gif")}, data={"lang": OD}).status_code == 415
    assert api.get("/api/photo/unknown", params={"lang": OD}).status_code == 404
    assert api.get("/api/say", params={"text": "hello", "lang": OD}).status_code == 400


def test_budget_and_rate_limit(api, monkeypatch):
    monkeypatch.setattr(sarvam.spend, "limit", 0)
    monkeypatch.setattr(sarvam, "client", lambda: type("C", (), {"text": type("T", (), {"translate": None})})())
    assert api.get("/api/meaning", params={"text": "ଘଘଘଘ", "lang": OD}).status_code == 503
    codes = [api.get("/api/photo/none", params={"lang": OD}).status_code for _ in range(61)]
    assert codes[0] == 404
    assert codes[-1] == 429


def test_first_word_is_spelled_by_its_letters(api):
    r = api.get("/api/first-word", params={"lang": OD, "to": "hi-IN"}).json()
    assert (r["text"], r["bridge"], [l["bridge"] for l in r["letters"]]) == ("ଘର", "घर", ["घ", "र"])
    for x in api.get("/api/languages").json():
        assert api.get("/api/first-word", params={"lang": x["code"], "to": "latin"}).json()["letters"]


def test_meaning_skips_a_word_that_was_only_respelled(monkeypatch):
    answers = {("ଖରା", "sarvam-translate:v1"): "Khara", ("ଖରା", "mayura:v1"): "Sun", ("ଆମ", "sarvam-translate:v1"): "Our",
               ("ମା", "sarvam-translate:v1"): "Ma", ("ମା", "mayura:v1"): "Maa"}
    monkeypatch.setattr(sarvam, "_translate", lambda t, _, m: answers[t, m])
    assert [sarvam.meaning(w, OD) for w in ("ଖରା", "ଆମ", "ମା")] == ["Sun", "Our", ""]
