"""Every call to Sarvam goes through here: caching, retries and a spend guard."""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import os
import threading
import time
from pathlib import Path

from dotenv import load_dotenv
from sarvamai import SarvamAI
from sarvamai.core.api_error import ApiError

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
CACHE = Path(os.getenv("PADHIBA_CACHE", ROOT / ".cache"))

STT_MODEL = "saaras:v4"
TTS_MODEL = "bulbul:v4-flash"

# Pay-as-you-go list prices in rupees, checked 25 Dec 2026.
PRICE_STT_PER_MIN = 0.49
PRICE_TTS_PER_1K = 2.00


class BudgetExceeded(RuntimeError):
    pass


class Spend:
    """Running estimate for today, kept on disk so a restart does not reset it."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.limit = float(os.getenv("DAILY_BUDGET_INR") or 60)

    def _file(self) -> Path:
        return CACHE / f"spend-{dt.date.today().isoformat()}.json"

    def today(self) -> dict[str, float]:
        f = self._file()
        return json.loads(f.read_text()) if f.exists() else {}

    def check(self) -> None:
        if sum(self.today().values()) >= self.limit:
            raise BudgetExceeded(f"Daily Sarvam budget of Rs {self.limit:g} reached")

    def add(self, product: str, rupees: float) -> None:
        with self.lock:
            t = self.today()
            t[product] = round(t.get(product, 0) + rupees, 5)
            CACHE.mkdir(parents=True, exist_ok=True)
            tmp = self._file().with_suffix(f".{os.getpid()}.tmp")
            tmp.write_text(json.dumps(t))
            os.replace(tmp, self._file())  # a reader never sees a half-written file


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


def speak(text: str, lang: str, speaker: str, *, pace: float = 0.85, codec: str = "mp3") -> bytes:
    key = hashlib.sha256(json.dumps([TTS_MODEL, text, lang, speaker, pace, codec]).encode()).hexdigest()[:32]
    f = CACHE / "tts" / f"{key}.{codec}"
    if f.exists():
        return f.read_bytes()
    r = _call(
        client().text_to_speech.convert, text=text, language_code=lang, model=TTS_MODEL, speaker=speaker,
        pace=pace, temperature=0.3, output_audio_codec=codec, speech_sample_rate=24000,
    )
    spend.add("bulbul", len(text) / 1000 * PRICE_TTS_PER_1K)
    audio = base64.b64decode("".join(r.audios))
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(audio)
    return audio
