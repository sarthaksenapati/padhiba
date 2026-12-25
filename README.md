# Padhiba · ପଢ଼ିବା

**You speak it. Now read it.**

Millions of Indians speak their mother tongue but can't read it. I'm one of them: I speak Odia and read Hindi and English, but not the Odia script.

Padhiba (Odia for "let's read") is a reading tutor for people who already know the language. Bring one thing you want to read, such as a note from family. It teaches only the letters that note needs, shows each one through a script you already know (ଘ is घ), and listens while you read aloud.

Built for the Sarvam Year-End Hackathon 2026. Track: **Learn a New Skill**.

> **Status:** in development, 25 to 30 December 2026.

| Part | State |
|---|---|
| Splitting words into letters, 10 languages | Working, tested |
| Showing a letter through another script | Working, tested |
| Finding which letter was misread | Working; first accuracy numbers below |
| Turning a text into short lessons | Working, tested |
| Photo reading, web app | Next |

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
uv run --no-project python -m eval.speech_test synth
```
