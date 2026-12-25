"""Padhiba's web server. Photos and recordings are passed on and never stored."""

from __future__ import annotations

import logging
import os
import time
import uuid
from collections import defaultdict, deque
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sarvamai.core.api_error import ApiError

from . import path, sarvam, scoring
from .settle import settle
from .samples import FIRST_WORD, SAMPLES
from .scripts import LANGUAGES, bridge, kind, normalise, sayable, units, words

log = logging.getLogger("padhiba")
app = FastAPI(title="Padhiba", docs_url=None, redoc_url=None, openapi_url=None)

MAX_TEXT = 600
REAL_WORD = 0.85  # Prism scored 12 junk strings at 0.73 or less and 13 of 14 real words above 0.85
MAX_IMAGE = 4 * 1024 * 1024  # the app shrinks photos first; Vercel stops at 4.5 MB
MAX_AUDIO = 2 * 1024 * 1024
IMAGE_TYPES = {"image/jpeg": "jpg", "image/png": "png"}
AUDIO_TYPES = {"audio/webm": "webm", "audio/mp4": "mp4", "audio/ogg": "ogg", "audio/wav": "wav", "audio/x-wav": "wav", "audio/mpeg": "mp3"}

LIMIT_SCALE = float(os.getenv("PADHIBA_LIMIT_SCALE") or 1)  # raise for automated tests

_hits: dict[tuple[str, str], deque] = defaultdict(deque)


def limit(req: Request, name: str, count: int, seconds: int) -> None:
    """Per-visitor limit. Behind the host's proxy the last hop is the real one."""
    who = req.headers.get("x-forwarded-for", "").split(",")[-1].strip() or (req.client.host if req.client else "?")
    q, now = _hits[(name, who)], time.monotonic()
    while q and now - q[0] > seconds:
        q.popleft()
    if len(q) >= count * LIMIT_SCALE:
        raise HTTPException(429, "That was a lot in a short time. Wait a minute, then carry on.")
    q.append(now)


def check_lang(lang: str) -> str:
    if lang not in LANGUAGES:
        raise HTTPException(400, "That language is not supported.")
    return lang


def check_bridge(b: str) -> str:
    return b if b == "latin" else check_lang(b)


@app.exception_handler(ApiError)
def sarvam_error(_: Request, e: ApiError):
    log.warning("sarvam error %s: %s", e.status_code, str(e.body)[:300])
    if e.status_code == 429:
        return JSONResponse({"detail": "The voice service is busy. Try again in a few seconds."}, 503)
    if e.status_code == 402:
        return JSONResponse({"detail": "The demo has used up its Sarvam credits. Please try again later."}, 503)
    if e.status_code in (400, 422):
        return JSONResponse({"detail": "That could not be processed. Try a clearer photo or a new recording."}, 422)
    return JSONResponse({"detail": "The voice service did not answer. Try again."}, 503)


@app.exception_handler(sarvam.BudgetExceeded)
def budget_error(_: Request, e: sarvam.BudgetExceeded):
    return JSONResponse({"detail": "The demo has reached today's limit. It opens again tomorrow."}, 503)


@app.get("/api/languages")
def languages():
    return [{"code": x.code, "name": x.name, "native": x.native, "sample": SAMPLES[x.code]} for x in LANGUAGES.values()]


@app.get("/api/first-word")
def first_word(lang: str, to: str):
    w = FIRST_WORD[check_lang(lang)]
    return {
        "text": w, "bridge": bridge(w, lang, check_bridge(to)),
        "letters": [{"text": u, "bridge": bridge(u, lang, to), "kind": kind(u, lang), "example": w, "say": sayable(u, lang), "twin": None}
                    for u in units(w, lang)],
    }


@app.post("/api/photo")
def photo(req: Request, file: UploadFile = File(), lang: str = Form(), handwritten: bool = Form(False)):
    limit(req, "photo", 24, 600)  # a handwritten note is read three times
    check_lang(lang)
    if file.content_type not in IMAGE_TYPES:
        raise HTTPException(415, "Use a JPG or PNG photo.")
    data = file.file.read(MAX_IMAGE + 1)
    if len(data) > MAX_IMAGE:
        raise HTTPException(413, "That photo is over 4 MB. Use a smaller one.")
    job = sarvam.start_reading(data, "note." + IMAGE_TYPES[file.content_type], file.content_type, lang, handwritten)
    return {"job": job}


@app.get("/api/photo/{job}")
def photo_result(req: Request, job: str, lang: str):
    limit(req, "poll", 90, 60)
    check_lang(lang)
    try:
        uuid.UUID(job)  # unguessable, and the only thing that identifies a photo
    except ValueError:
        raise HTTPException(404, "That photo is no longer here. Add it again.")
    state, text = sarvam.reading_result(job)
    if state == "done" and not words(text, lang):
        return {"state": "empty", "text": ""}
    return {"state": state, "text": text[:MAX_TEXT]}


class ReadsIn(BaseModel):
    reads: list[Annotated[str, Field(max_length=MAX_TEXT)]] = Field(min_length=1, max_length=3)
    lang: str


@app.post("/api/settle")
def settle_reads(req: Request, b: ReadsIn):
    """Several readings of one note, as parts. The best option of each comes first."""
    limit(req, "settle", 8, 600)
    name = LANGUAGES[check_lang(b.lang)].name

    busy = False

    def pick(line: str, options: list[str]) -> int:
        nonlocal busy
        if busy:  # do not make the visitor wait through more retries
            return 0
        try:
            return sarvam.best_word(line, options, name)
        except (ApiError, sarvam.BudgetExceeded) as e:
            busy = True
            log.warning("word choice fell back to the vote: %s", getattr(e, "status_code", e))
            return 0  # keep what most readings had

    return {"parts": settle(b.reads, pick)}


class PathIn(BaseModel):
    text: str = Field(max_length=MAX_TEXT)
    lang: str
    bridge: str
    known: list[str] = Field(default=[], max_length=400)


@app.post("/api/path")
def make_path(body: PathIn, req: Request):
    limit(req, "path", 30, 60)
    lang, to = check_lang(body.lang), check_bridge(body.bridge)
    known = {normalise(k) for k in body.known}
    lessons = path.build(body.text, lang, to, known)

    def letter(x):
        t = scoring.twin(x.text, lang)
        return {"text": x.text, "bridge": x.bridge, "kind": kind(x.text, lang), "example": x.example,
                "say": sayable(x.text, lang), "twin": t}

    def word(w):
        return {"text": w, "units": units(w, lang), "bridge": bridge(w, lang, to)}

    lines = [
        [word(w) for w in words(line, lang)]
        for line in normalise(body.text).replace("।", "।\n").replace("?", "?\n").splitlines()
    ]
    return {
        "lessons": [{"letters": [letter(x) for x in l.letters], "words": [word(w) for w in l.words]} for l in lessons],
        "lines": [l for l in lines if l],
    }


class MoreIn(BaseModel):
    lang: str
    bridge: str
    known: list[str] = Field(max_length=400)
    used: list[str] = Field(default=[], max_length=400)


@app.post("/api/more-words")
def more_words(body: MoreIn, req: Request):
    limit(req, "more", 30, 60)
    lang, to = check_lang(body.lang), check_bridge(body.bridge)
    known = {u for k in body.known for u in units(k[:12], lang)}
    if len(known) < 4:
        return []
    ideas = words(sarvam.suggest_words(LANGUAGES[lang].name, sorted(known)), lang)
    good = [w for w in dict.fromkeys(ideas) if 2 <= len(units(w, lang)) <= 7 and w not in body.used and path.readable(w, lang, known)][:15]
    odds = sarvam.real_words(good, LANGUAGES[lang].name)
    good = [w for w in good if odds[w] >= REAL_WORD]
    return [{"text": w, "units": units(w, lang), "bridge": bridge(w, lang, to)} for w in good[:5]]


@app.get("/api/say")
def say(req: Request, text: str, lang: str):
    limit(req, "say", 200, 60)
    check_lang(lang)
    text = normalise(text).strip()
    if not text or len(text) > 200 or not words(text, lang):
        raise HTTPException(400, "Nothing to say.")
    return Response(sarvam.speak(text, lang), media_type="audio/mpeg", headers={"Cache-Control": "public, max-age=86400"})


@app.get("/api/meaning")
def meaning(req: Request, text: str, lang: str):
    limit(req, "meaning", 150, 60)
    check_lang(lang)
    if not words(text, lang) or len(text) > 200:
        raise HTTPException(400, "Nothing to translate.")
    return {"meaning": sarvam.meaning(normalise(text).strip(), lang)}


def hear(file: UploadFile, lang: str, seconds: float) -> str:
    kind_ = (file.content_type or "").split(";")[0]
    if kind_ not in AUDIO_TYPES:
        raise HTTPException(415, "This browser records in a format we cannot use. Try Chrome or Safari.")
    data = file.file.read(MAX_AUDIO + 1)
    if len(data) > MAX_AUDIO:
        raise HTTPException(413, "That recording is too long.")
    if len(data) < 800:
        return ""
    return sarvam.transcribe(data, lang, seconds=min(max(seconds, 1), 30), filename="reading." + AUDIO_TYPES[kind_])


@app.post("/api/check")
def check(req: Request, file: UploadFile = File(), target: str = Form(max_length=60), lang: str = Form(),
          to: str = Form(), seconds: float = Form(3)):
    limit(req, "check", 80, 60)
    check_lang(lang), check_bridge(to)
    if not words(target, lang):
        raise HTTPException(400, "No word to check.")
    r = scoring.score(target, hear(file, lang, seconds), lang)
    verdict = r.verdict
    if verdict == "wrong" and sarvam.same_meaning(target, r.heard, LANGUAGES[lang].name) >= 0.6:
        verdict = "synonym"
    return {
        "verdict": verdict,
        "heard": {"text": r.heard, "bridge": bridge(r.heard, lang, to)} if r.verdict != "silent" else None,
        "slips": [{"expected": s.expected, "heard": s.heard,
                   "expectedBridge": bridge(s.expected, lang, to) if s.expected else None,
                   "heardBridge": bridge(s.heard, lang, to) if s.heard else None} for s in r.slips],
    }


@app.post("/api/check-line")
def check_line(req: Request, file: UploadFile = File(), target: str = Form(max_length=300), lang: str = Form(), seconds: float = Form(8)):
    limit(req, "check", 80, 60)
    check_lang(lang)
    return {"read": scoring.score_line(target, hear(file, lang, seconds), lang)}


@app.get("/api/health")
def health():
    return {"ok": True}


_dist = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if _dist.exists():
    app.mount("/", StaticFiles(directory=_dist, html=True))
