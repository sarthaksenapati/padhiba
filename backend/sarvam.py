"""Every call to Sarvam goes through here: caching, retries and a spend guard."""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import logging
import os
import random
import re
import threading
import time
import unicodedata
from collections import Counter
from pathlib import Path

from dotenv import load_dotenv
from sarvamai import SarvamAI
from sarvamai.core.api_error import ApiError

from .scripts import bridge

log = logging.getLogger("padhiba")
ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
# Vercel only lets a function write to /tmp.
CACHE = Path(os.getenv("PADHIBA_CACHE") or ("/tmp/padhiba" if os.getenv("VERCEL") else ROOT / ".cache"))

STT_MODEL = "saaras:v4"
TTS_MODEL = "bulbul:v4-flash"

# Pay-as-you-go list prices in rupees, checked 25 Dec 2026.
PRICE_STT_PER_MIN = 0.49
PRICE_TTS_PER_1K = {"bulbul:v4-flash": 2.00, "bulbul:v3": 3.00}
PRICE_TRANSLATE_PER_1K = 2.00
PRICE_PARSE_PER_PAGE = 0.50
PRICE_PRISM_PER_1M = 4.00
PRICE_CHAT_PER_1M = (10.00, 25.00)

VOICES = {
    "od-IN": "jyotirmayee_or_edtech", "hi-IN": "ishita_hi_edtech", "bn-IN": "roopa_bn_conversational",
    "gu-IN": "pooja_gu_conversational", "pa-IN": "harpreet_pa_narration", "mr-IN": "neha_mr_narration",
    "ta-IN": "gokul_ta_narration", "te-IN": "kavitha_te_narration", "kn-IN": "chaitra_kn_narration",
    "ml-IN": "ishita",  # no v4 Flash voice for Malayalam yet
}


class BudgetExceeded(RuntimeError):
    pass


class Spend:
    """Running estimate for today, kept on disk so a restart does not reset it."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.unsaved: Counter[str] = Counter()
        self.limit = float(os.getenv("DAILY_BUDGET_INR") or 60)

    def _file(self) -> Path:
        return CACHE / f"spend-{dt.date.today().isoformat()}.json"

    def today(self) -> dict[str, float]:
        f = self._file()
        return json.loads(f.read_text()) if f.exists() else {}

    def check(self) -> None:
        with self.lock:
            spent = sum(self.today().values()) + sum(self.unsaved.values())
        if spent >= self.limit:
            raise BudgetExceeded(f"Daily Sarvam budget of Rs {self.limit:g} reached")

    def add(self, product: str, rupees: float) -> None:
        """Never fails: the call is already paid for, so its answer must get through."""
        with self.lock:
            self.unsaved[product] += rupees
            try:
                t = self.today()
                for k, v in self.unsaved.items():
                    t[k] = round(t.get(k, 0) + v, 5)
                CACHE.mkdir(parents=True, exist_ok=True)
                tmp = self._file().with_suffix(f".{os.getpid()}.tmp")
                tmp.write_text(json.dumps(t))
                os.replace(tmp, self._file())  # a reader never sees a half-written file
                self.unsaved.clear()
            except OSError as e:  # Windows refuses while another process has the file open
                log.warning("spend not saved yet, kept in memory: %s", e)


spend = Spend()
_client: SarvamAI | None = None


def client() -> SarvamAI:
    global _client
    if _client is None:
        key = os.getenv("SARVAM_API_KEY", "").strip()
        if not key:
            raise RuntimeError("SARVAM_API_KEY is not set. Copy .env.example to .env and add your key.")
        _client = SarvamAI(api_subscription_key=key, timeout=60)
    return _client


def _call(fn, **kw):
    """Retry rate limits and overload only; a 400 or 402 will not get better."""
    spend.check()
    for attempt in range(4):
        try:
            return fn(**kw, request_options={"max_retries": 0})
        except ApiError as e:
            if e.status_code not in (429, 500, 503) or attempt == 3:
                raise
            time.sleep(1.5 * 2**attempt)


def transcribe(audio: bytes, lang: str, *, seconds: float, filename: str = "a.webm", mode: str = "verbatim") -> str:
    """What was said, word for word.

    The target word is deliberately NOT passed as a keyterm: it would bias the
    recogniser towards marking a misreading as correct.
    """
    r = _call(client().speech_to_text.transcribe, file=(filename, audio), model=STT_MODEL, mode=mode, language_code=lang)
    spend.add("saaras", seconds / 60 * PRICE_STT_PER_MIN)
    return r.transcript or ""


def speak(text: str, lang: str, speaker: str | None = None, *, pace: float = 0.85, codec: str = "mp3") -> bytes:
    speaker = speaker or VOICES[lang]
    model = TTS_MODEL if "_" in speaker else "bulbul:v3"
    key = hashlib.sha256(json.dumps([model, text, lang, speaker, pace, codec]).encode()).hexdigest()[:32]
    f = CACHE / "tts" / f"{key}.{codec}"
    if f.exists():
        return f.read_bytes()
    r = _call(
        client().text_to_speech.convert, text=text, language_code=lang, model=model, speaker=speaker,
        pace=pace, temperature=0.3, output_audio_codec=codec, speech_sample_rate=24000,
    )
    spend.add("bulbul", len(text) / 1000 * PRICE_TTS_PER_1K[model])
    audio = base64.b64decode("".join(r.audios))
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(audio)
    return audio


def _cached_text(name: str, parts: list, make) -> str:
    key = hashlib.sha256(json.dumps(parts).encode()).hexdigest()[:32]
    f = CACHE / name / f"{key}.txt"
    if f.exists():
        return f.read_text("utf8")
    out = make()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(out, "utf8")
    return out


def _translate(text: str, lang: str, model: str) -> str:
    def make() -> str:
        r = _call(client().text.translate, input=text, source_language_code=lang, target_language_code="en-IN", model=model)
        spend.add("translate", len(text) / 1000 * PRICE_TRANSLATE_PER_1K)
        return r.translated_text.strip().strip('"\u201c\u201d').strip()

    return _cached_text("meaning", [model, text, lang], make)


def _is_respelling(english: str, text: str, lang: str) -> bool:
    """True when a "translation" is only the same word in English letters."""
    def bones(s: str) -> str:
        s = "".join(c for c in unicodedata.normalize("NFD", s.lower()) if "a" <= c <= "z")
        return re.sub(r"(.)\1+", r"\1", re.sub("[aeiouhy]", "", s.replace("w", "v")))

    return bones(english) == bones(bridge(text, lang, "latin"))


def meaning(text: str, lang: str) -> str:
    """English meaning, or "" when neither translator really knows the word."""
    if len(text.split()) > 2:
        return _translate(text, lang, "sarvam-translate:v1")
    for model in ("sarvam-translate:v1", "mayura:v1"):
        english = _translate(text, lang, model).rstrip(".")
        if not _is_respelling(english, text, lang):
            return english
    return ""


def same_meaning(target: str, heard: str, lang_name: str) -> float:
    """Probability that a reader said another word for the same thing.

    Fluent speakers do this: they see ଦୁଧ, know it is milk, and say କ୍ଷୀର.
    """
    r = _call(
        client().decisions.create, model="sarvam-prism",
        state=f"{lang_name} word on the card: {target}\n{lang_name} word the learner said: {heard}",
        questions={"same": {"type": "noul", "instructions": f"Do these two {lang_name} words mean the same thing in everyday speech?"}},
    )
    spend.add("prism", (r.usage.input_tokens or 0) / 1e6 * PRICE_PRISM_PER_1M)
    return r.answers["same"].noul


def suggest_words(lang_name: str, letters: list[str]) -> str:
    """Raw word ideas. The caller must filter them: a language model does not
    reliably respect a letter list."""
    r = _call(
        client().chat.completions_v2, model="sarvam-105b-conversations", temperature=0.5, max_tokens=500,
        messages=[{"role": "user", "content":
                   f"List 40 different common everyday {lang_name} words that a child knows, 2 to 4 letters long. "
                   f"Prefer words made of these letters: {' '.join(letters)}. "
                   f"Reply with only the words in {lang_name} script, separated by spaces. Do not repeat a word."}],
    )
    if r.usage:
        spend.add("sarvam-105b", (r.usage.prompt_tokens * PRICE_CHAT_PER_1M[0] + r.usage.completion_tokens * PRICE_CHAT_PER_1M[1]) / 1e6)
    return r.choices[0].message.content or ""


def real_words(candidates: list[str], lang_name: str) -> dict[str, float]:
    """Probability that each candidate is a real everyday word, in one request."""
    if not candidates:
        return {}
    r = _call(
        client().decisions.create, model="sarvam-prism", state=f"Checking {lang_name} words for a children's reading book.",
        questions={f"w{i}": {"type": "noul", "instructions": f"Is '{w}' a complete, correctly spelled, common {lang_name} word?"}
                   for i, w in enumerate(candidates)},
    )
    spend.add("prism", (r.usage.input_tokens or 0) / 1e6 * PRICE_PRISM_PER_1M)
    return {w: r.answers[f"w{i}"].noul for i, w in enumerate(candidates)}


def best_word(line: str, options: list[str], lang_name: str) -> int:
    """Which option fits a line of a note.

    On 18 test choices asked 42 times, sarvam-105b was right all 36 times it
    answered and ran out of room 6 times. The quick model answers every time but
    is less steady, so it only steps in then, and two of its answers must agree.
    """
    def ask(seed: int, model: str, room: int) -> int | None:
        order = random.Random(seed).sample(range(len(options)), len(options))
        listed = "\n".join(f"{n}. {line.replace('{}', options[i])}" for n, i in enumerate(order, 1))
        r = _call(
            client().chat.completions_v2, model=model, temperature=0, max_tokens=room,
            messages=[{"role": "user", "content":
                       f"One word in a handwritten {lang_name} note was hard to read. Which sentence is natural, correct {lang_name}?\n"
                       f"{listed}\nReply with only the number."}],
        )
        if r.usage:
            spend.add("sarvam-105b", (r.usage.prompt_tokens * PRICE_CHAT_PER_1M[0] + r.usage.completion_tokens * PRICE_CHAT_PER_1M[1]) / 1e6)
        m = re.search(r"\d+", r.choices[0].message.content or "")
        n = int(m[0]) if m else 0
        return order[n - 1] if 1 <= n <= len(order) else None

    best = ask(0, "sarvam-105b", 3000)
    if best is not None:
        return best
    votes: Counter[int] = Counter()
    for seed in range(3):
        votes[ask(seed, "sarvam-105b-conversations", 10) or 0] += 1
        if max(votes.values()) == 2:
            break
    # on a tie, prefer the option more readings had
    return max(votes, key=lambda i: (votes[i], -i))


def start_reading(image: bytes, filename: str, mime: str, lang: str, handwritten: bool) -> str:
    r = _call(
        client().doc_ai.parse, file=[(filename, image, mime)], language=lang, output_format="md",
        content_type="handwritten" if handwritten else "mixed",
    )
    spend.add("document-ai", PRICE_PARSE_PER_PAGE)
    return r.job_id


def reading_result(job_id: str) -> tuple[str, str]:
    """(state, text) where state is working, done or failed."""
    st = str(_call(client().doc_ai.get_status, job_id=job_id).status)
    if st in ("failed", "rejected"):
        return "failed", ""
    if st not in ("completed", "partially_completed"):
        return "working", ""
    r = _call(client().doc_ai.get_results, job_id=job_id)
    blocks = [b for d in r.documents for pg in d.pages for b in sorted(pg.blocks, key=lambda b: b.reading_order or 0)]
    return "done", "\n".join(b.text for b in blocks if b.text)
