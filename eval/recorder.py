"""Local page for recording test clips. Run: python eval/recorder.py

Two sets, in this order:
  1. baseline  the learner tries to read held-out words, before any lesson
  2. speech    the learner says prompts shown in a script they know
Clips go to private/recordings, which git ignores.
"""

import hashlib
import json
import sys
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from backend.scripts import bridge  # noqa: E402

OUT = ROOT / "private" / "recordings"
app = FastAPI()


def items(which: str) -> list[dict]:
    if which in ("baseline", "final"):
        ws = json.loads((ROOT / "eval/heldout_words.json").read_text("utf8"))
        return [{"id": f"{i:02d}", "show": w, "hint": "Read this aloud, or press Can't read it"} for i, w in enumerate(ws)]
    out = []
    for i, (t, bad) in enumerate(json.loads((ROOT / "eval/speech_pairs.json").read_text("utf8"))):
        for kind, said in (("right", t), ("wrong", bad)):
            out.append({"id": f"{i:02d}-{kind}", "show": bridge(said, "od-IN", "hi-IN"),
                        "hint": f"{bridge(said, 'od-IN', 'latin')} · say it the Odia way, exactly as written"})
    return out


def folder(which: str) -> Path:
    if which not in ("baseline", "speech", "final"):
        raise HTTPException(404)
    return OUT / which


@app.get("/items/{which}")
def get_items(which: str):
    d = folder(which)
    done = {p.stem for p in d.glob("*")} if d.exists() else set()
    return [x | {"done": x["id"] in done} for x in items(which)]


@app.post("/clip/{which}/{cid}")
async def save(which: str, cid: str, req: Request, skipped: bool = False):
    d = folder(which)
    if cid not in {x["id"] for x in items(which)}:
        raise HTTPException(404)
    d.mkdir(parents=True, exist_ok=True)
    for old in d.glob(f"{cid}.*"):
        old.unlink()
    (d / f"{cid}.{'skip' if skipped else 'webm'}").write_bytes(b"" if skipped else await req.body())
    return {"ok": True}


@app.get("/audio/{cid}")
def audio(cid: str):
    f = OUT / "speech" / f"{cid}.webm"
    if cid not in {x["id"] for x in items("speech")} or not f.exists():
        raise HTTPException(404)
    return FileResponse(f, media_type="audio/webm")


@app.get("/labels")
def labels():
    f = OUT / "speech_labels.json"
    return json.loads(f.read_text("utf8")) if f.exists() else {}


@app.post("/label/{cid}/{value}")
def label(cid: str, value: str):
    if cid not in {x["id"] for x in items("speech")} or value not in ("right", "wrong", "other", "unsure"):
        raise HTTPException(404)
    d = labels() | {cid: value}
    (OUT / "speech_labels.json").write_text(json.dumps(d, indent=1), "utf8")
    return {"ok": True}


@app.get("/review", response_class=HTMLResponse)
def review():
    """Blind check: which word is on the clip? Neither the prompt nor the
    recogniser's answer is shown, so the label is the listener's own."""
    pairs = json.loads((ROOT / "eval/speech_pairs.json").read_text("utf8"))
    qs = [{"id": f"{i:02d}-{k}", "a": sound(t), "b": sound(b)}
          for k in ("wrong", "right") for i, (t, b) in enumerate(pairs)]
    qs.sort(key=lambda q: hash_order(q["id"]))
    return """<!doctype html><meta charset=utf8><title>Listen back</title>
<style>body{font:18px system-ui;max-width:640px;margin:8vh auto;text-align:center}button{font:inherit;font-size:30px;padding:16px 26px;margin:8px;border-radius:10px;border:1px solid #888;background:#fff;cursor:pointer}.m{color:#555}</style>
<h2>Which sound do you hear?</h2><p class=m>These are Odia sounds in English letters. Ignore the meaning.<br>Capital letters are the heavy sounds: N as in paaNi, L as in sakaaLa, T and D with the tongue curled back.</p><p><audio id=a controls autoplay></audio></p><p id=b></p><p id=n class=m></p>
<script>const q=__Q__;let i=0,done={};const $=x=>document.getElementById(x);
function show(){while(i<q.length&&done[q[i].id])i++;if(i>=q.length){$('b').textContent='All done, thank you.';$('n').textContent='';$('a').hidden=true;return}
$('a').src='/audio/'+q[i].id;$('b').innerHTML='';for(const [v,t] of [['right',q[i].a],['wrong',q[i].b],['other','I said a different word'],['unsure','Can\\'t tell']]){const e=document.createElement('button');e.textContent=t;e.onclick=async()=>{const r=await fetch(`/label/${q[i].id}/${v}`,{method:'POST'});if(r.ok){i++;show()}};$('b').append(e)}
$('n').textContent=(i+1)+' of '+q.length}
fetch('/labels').then(r=>r.json()).then(d=>{done=d;show()})</script>""".replace("__Q__", json.dumps(qs, ensure_ascii=False))


def sound(word: str) -> str:
    """Plain English spelling, with capitals for the retroflex sounds."""
    return bridge(word, "od-IN", "latin").translate(str.maketrans("ṭḍṇḷ", "TDNL"))


def hash_order(cid: str) -> str:
    return hashlib.md5(cid.encode()).hexdigest()


@app.get("/", response_class=HTMLResponse)
def page():
    return """<!doctype html><meta charset=utf8><meta name=viewport content="width=device-width"><title>Recorder</title>
<style>body{font:18px system-ui;max-width:640px;margin:6vh auto;padding:0 20px;text-align:center}
#w{font-size:88px;margin:32px 0 8px;line-height:1.4}button{font:inherit;padding:14px 22px;margin:6px;border-radius:10px;border:1px solid #888;background:#fff;cursor:pointer}
#rec{background:#1B1C4B;color:#fff}#rec.on{background:#c22}.m{color:#555}</style>
<p><button onclick="load('baseline')">1. Baseline reading test</button><button onclick="load('speech')">2. Speech test</button><button onclick="load('final')">Final test (Dec 29)</button></p>
<div id=w>&nbsp;</div><p id=h class=m>Pick a set to begin. Do the baseline first.</p>
<p id=c hidden><button id=rec>Record</button><button id=skip>Can't read it</button><button id=redo>Go back one</button></p><p id=n class=m></p><audio id=a controls hidden></audio>
<script>
let set,q=[],i=0,mr,chunks,stream;const $=x=>document.getElementById(x);
async function load(s){set=s;q=await(await fetch('/items/'+s)).json();i=q.findIndex(x=>!x.done);if(i<0)i=q.length;$('c').hidden=false;$('skip').hidden=s=='speech';
 try{stream=stream||await navigator.mediaDevices.getUserMedia({audio:true})}catch(e){$('h').textContent='Microphone blocked. Allow it in the address bar and reload.';return}show()}
function show(){if(i>=q.length){$('w').textContent='Done';$('h').textContent='All clips saved.';$('rec').disabled=true}else{$('rec').disabled=false;$('w').textContent=q[i].show;$('h').textContent=q[i].hint}
 $('n').textContent=Math.min(i+1,q.length)+' of '+q.length}
$('rec').onclick=()=>{if(mr&&mr.state=='recording'){mr.stop();return}chunks=[];mr=new MediaRecorder(stream);mr.ondataavailable=e=>chunks.push(e.data);
 mr.onstop=async()=>{$('rec').textContent='Record';$('rec').className='';const b=new Blob(chunks,{type:mr.mimeType});const r=await fetch(`/clip/${set}/${q[i].id}`,{method:'POST',body:b});
  if(!r.ok){$('h').textContent='Could not save that clip, try again';return}$('a').src=URL.createObjectURL(b);$('a').hidden=false;i++;show()};
 mr.start();$('rec').textContent='Stop';$('rec').className='on'};
$('skip').onclick=async()=>{await fetch(`/clip/${set}/${q[i].id}?skipped=true`,{method:'POST'});i++;show()};
$('redo').onclick=()=>{if(i>0){i--;show()}};
document.onkeydown=e=>{if(e.code=='Space'&&!$('c').hidden){e.preventDefault();$('rec').click()}};
</script>"""


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8010, log_level="warning")
