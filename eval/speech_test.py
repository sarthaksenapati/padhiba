"""Can Saaras tell a misreading from the right word, or does it 'fix' it?

  python -m eval.speech_test synth    Bulbul speaks both readings (no microphone needed)
  python -m eval.speech_test human    clips recorded with eval/recorder.py

Each target word is said correctly and with one letter wrong. We need correct
readings accepted and misreadings rejected. For the human clips, what counts is
the word heard on playback (eval/speech_labels.json), not the word prompted.

  python -m eval.speech_test rescore  score the saved transcripts again, no API calls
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


def wilson(k: int, n: int) -> str:
    """95% interval that stays sensible for small n."""
    if not n:
        return "n/a"
    z, p = 1.96, k / n
    mid, half = p + z * z / (2 * n), z * ((p * (1 - p) + z * z / (4 * n)) / n) ** 0.5
    return f"{k}/{n} ({p:.0%}, 95% CI {(mid - half) / (1 + z * z / n):.0%} to {(mid + half) / (1 + z * z / n):.0%})"


def report(source: str, rows: list[dict]) -> None:
    f = HERE / "speech_labels.json"
    labels = json.loads(f.read_text("utf8")) if source == "human" and f.exists() else {}
    for r in rows:
        r["verdict"] = score(r["target"], r["heard"], LANG).verdict
        r["truth"] = labels.get(f"{r['i']:02d}-{r['kind']}", r["kind"])
    for mode in MODES:
        rs = [r for r in rows if r["mode"] == mode]
        by = {k: [r for r in rs if r["truth"] == k] for k in ("right", "wrong", "other")}
        print(f"\n== {source} / {mode}")
        print("correct readings accepted :", wilson(sum(r["verdict"] == "correct" for r in by["right"]), len(by["right"])))
        print("misread letters caught    :", wilson(sum(r["verdict"] != "correct" for r in by["wrong"]), len(by["wrong"])))
        if by["other"]:
            print("different words rejected  :", wilson(sum(r["verdict"] != "correct" for r in by["other"]), len(by["other"])))
        for r in rs:
            if (r["verdict"] == "correct") != (r["truth"] == "right"):
                print(f"  !! {r['truth']:5} target {r['target']}  heard {r['heard']!r}  -> {r['verdict']}")


def main(source: str) -> None:
    if source == "rescore":
        for s in ("human", "synth"):
            report(s, json.loads((HERE / "results" / f"speech_{s}.json").read_text("utf8")))
        return
    pairs = json.loads((HERE / "speech_pairs.json").read_text("utf8"))
    jobs = [(source, i, t, kind, said, mode) for mode in MODES for i, (t, bad) in enumerate(pairs)
            for kind, said in (("right", t), ("wrong", bad))]
    with ThreadPoolExecutor(6) as ex:
        rows = [r for r in ex.map(run, jobs) if r]
    if not rows:
        sys.exit(f"No clips in {CLIPS}. Record them first: python eval/recorder.py")
    report(source, rows)
    out = HERE / "results" / f"speech_{source}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf8")
    print("\nestimated spend today (Rs):", sarvam.spend.today())


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "synth")
