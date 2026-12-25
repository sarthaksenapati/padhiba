# Padhiba · ପଢ଼ିବା

**You speak it. Now read it.**

Millions of Indians speak their mother tongue but can't read it. I'm one of them: I speak Odia and read Hindi and English, but not the Odia script.

Padhiba (Odia for "let's read") is a reading tutor for people who already know the language. Bring one thing you want to read, such as a note from family. It teaches only the letters that note needs, shows each one through a script you already know (ଘ is घ), and listens while you read aloud.

Built for the Sarvam Year-End Hackathon 2026. Track: **Learn a New Skill**.

> **Status:** in development, 25 to 30 December 2026.

## What it does

1. **Bring a note.** Take a photo, paste text or use the sample.
2. **Get a short path.** Only the letters your note needs, ordered so that whole words become readable from the first lesson.
3. **Learn through a script you know.** ଘ is घ. English letters work too.
4. **Read aloud.** Padhiba tells you which letter slipped: "I heard द, but this letter is ଧ, which is ध."
5. **Read your note.** It starts blurred and comes into focus as you learn its letters.

If you see ଦୁଧ (milk) and say *khiro*, the everyday Odia word for milk, Padhiba says "Right meaning, different word" and asks you to look at the letters. Fluent speakers do this all the time.

## Sarvam products used

| Product | Job |
|---|---|
| Document AI | Reads the photo, printed or handwritten. A handwritten note is read three times, framed differently |
| Saaras v4 | Hears the learner, in verbatim mode |
| Bulbul v4 Flash (v3 for Malayalam) | Says letters, words and lines |
| Prism | Spots "right meaning, different word", and rejects practice words that are not real |
| Sarvam 105B | Suggests extra practice words, which code and Prism then filter. Picks between readings of a hard handwritten word |
| Sarvam-Translate and Mayura | Meanings, shown only after the attempt |

## Languages

Odia, Hindi, Bengali, Gujarati, Punjabi, Marathi, Tamil, Telugu, Kannada and Malayalam. In each one, an automated browser run (`eval/e2e.py`) goes from the sample note to the last line, with Bulbul standing in for the reader. Only Odia has been tried with a human voice so far, and the other sample notes still need checking by native readers.

## Reading handwriting

One reading of a handwritten note usually got a word or two wrong, and which words changed with the framing. So the app cuts away blank paper, reads three views, and keeps every word they agree on. Where they differ, Sarvam 105B picks from what was actually read; it cannot add a word. The learner sees those words too, and can tap to hear each version and switch, because they already speak the language.

Tested on one real 17-word Odia note, as six versions of the same photo (turned, shadowed, further away): 24 single readings mostly got 15 or 16 words right, and the finished step got all 17 in all six. It was tuned on that same note, so expect it to do less well on other handwriting.

## How the listening works

Speech recognisers like to turn a slip into the nearest real word, which would tell a learner they were right when they weren't. So:

- Saaras runs in `verbatim` mode and is never told which word to expect.
- Letters that sound alike in the language count as the same (ଯ and ଜ in Odia).
- `eval/` measures how often a misreading is caught, using words said correctly and with one letter wrong.

### First numbers (25 Dec, 20 Odia words)

| | My voice, laptop microphone | Bulbul (synthetic voice) |
|---|---|---|
| Correct readings accepted | 22 of 23 (95% CI 79 to 99%) | 19 of 20 (76 to 99%) |
| Misread letters caught | 13 of 15 (62 to 96%) | 17 of 20 (64 to 95%) |
| A different word said, rejected | 2 of 2 | - |

I listened back to all 40 of my clips and labelled what I had really said. As a fluent speaker I had sometimes said the right word when the prompt was a deliberate misreading, so the groups are uneven. This is one person and a small set, so read it as a first signal. The slips that get through are close sounds such as ଧ/ଦ and ଭ/ବ. Run `python -m eval.speech_test rescore` to reproduce it without any API calls.

## Setup

Needs Python 3.11+, [uv](https://docs.astral.sh/uv/), ffmpeg and a [Sarvam API key](https://indus.sarvam.ai/key-management).

```bash
uv venv .venv
uv pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env          # then add your key
uv run --no-project python -m pytest
(cd frontend && npm ci && npm run build)       # Node 22+
uv run --no-project uvicorn backend.main:app   # open http://127.0.0.1:8000
```

Or with Docker: `docker build -t padhiba . && docker run --env-file .env -p 7860:7860 padhiba`

Photos and recordings are sent to Sarvam for processing and are not stored by Padhiba. Progress stays in your browser. `DAILY_BUDGET_INR` stops all Sarvam calls once the estimated spend for the day is reached.
