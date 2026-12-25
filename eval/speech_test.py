"""Can Saaras tell a misreading from the right word, or does it 'fix' it?

  python -m eval.speech_test synth    Bulbul speaks both readings (no microphone needed)
  python -m eval.speech_test human    clips recorded with eval/recorder.py

Each target word is said correctly and with one letter wrong. We need correct
readings accepted and misreadings rejected.
"""

import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from backend import sarvam
from backend.scoring import score

HERE = Path(__file__).parent
CLIPS = HERE.parent / "private" / "recordings" / "speech"
LANG = "od-IN"
MODES = ("verbatim", "transcribe")


def seconds(path: Path) -> float:
    out = subprocess.run(["ffmpeg", "-i", str(path), "-f", "null", "-"], capture_output=True, text=True, encoding="utf8").stderr
    h, m, s = out.rsplit("time=", 1)[1].split()[0].split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def clip(source: str, i: int, kind: str, said: str) -> tuple[bytes, float, str] | None:
    if source == "synth":
        return sarvam.speak(said, LANG, "jyotirmayee_or_edtech", pace=0.9, codec="wav"), 1.5, "a.wav"
    f = CLIPS / f"{i:02d}-{kind}.webm"
    return (f.read_bytes(), seconds(f), f.name) if f.exists() else None


def run(job):
    source, i, target, kind, said, mode = job
    c = clip(source, i, kind, said)
    if c is None:
        return None
    heard = sarvam.transcribe(c[0], LANG, seconds=c[1], filename=c[2], mode=mode)
    return {"i": i, "target": target, "kind": kind, "said": said, "mode": mode, "heard": heard,
            "verdict": score(target, heard, LANG).verdict, "as_said": score(said, heard, LANG).verdict == "correct"}


def main(source: str) -> None:
    pairs = json.loads((HERE / "speech_pairs.json").read_text("utf8"))
    jobs = [(source, i, t, kind, said, mode) for mode in MODES for i, (t, bad) in enumerate(pairs)
            for kind, said in (("right", t), ("wrong", bad))]
    with ThreadPoolExecutor(6) as ex:
        rows = [r for r in ex.map(run, jobs) if r]
    if not rows:
        sys.exit(f"No clips in {CLIPS}. Record them first: python eval/recorder.py")
    for mode in MODES:
        rs = [r for r in rows if r["mode"] == mode]
        right = [r for r in rs if r["kind"] == "right"]
        wrong = [r for r in rs if r["kind"] == "wrong"]
        print(f"\n== {source} / {mode}")
        print(f"correct readings accepted : {sum(r['verdict'] == 'correct' for r in right)}/{len(right)}")
        print(f"misreadings caught        : {sum(r['verdict'] != 'correct' for r in wrong)}/{len(wrong)}")
        print(f"heard exactly as said     : {sum(r['as_said'] for r in rs)}/{len(rs)}")
        for r in rs:
            ok = (r["verdict"] == "correct") == (r["kind"] == "right")
            print(f"  {'  ' if ok else '!!'} {r['kind']:5} target {r['target']}  said {r['said']}  heard {r['heard']!r}  -> {r['verdict']}")
    out = HERE / "results" / f"speech_{source}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf8")
    print("\nestimated spend today (Rs):", sarvam.spend.today())


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "synth")
