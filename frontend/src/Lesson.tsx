import { useEffect, useMemo, useState } from "react";
import { api, say, type Check, type Clip, type Letter, type Plan, type Word } from "./api";
import { show, showBridge } from "./App";
import { useMic } from "./useMic";

type Step = { t: "meet"; l: Letter } | { t: "pick"; l: Letter; options: Letter[] } | { t: "read"; w: Word; again?: boolean };

const shuffle = <T,>(a: T[]) => a.map((x) => [Math.random(), x] as const).sort((p, q) => p[0] - q[0]).map((p) => p[1]);

function options(l: Letter, letters: Letter[]): Letter[] {
  const like = letters.filter((x) => x.text !== l.text && x.bridge !== l.bridge && (x.kind === "sign") === (l.kind === "sign"));
  const twin = l.twin && !letters.some((x) => x.text === l.twin) ? [{ ...l, text: l.twin, twin: null }] : [];
  return shuffle([l, ...[...twin, ...shuffle(like)].slice(0, 3)]);
}

export function Lesson({ n, lesson, lang, bridge, known, onDone, onQuit }: {
  n: number; lesson: Plan["lessons"][number]; lang: string; bridge: string; known: string[];
  onDone: (letters: string[]) => void; onQuit: () => void;
}) {
  const first = useMemo<Step[]>(() => [
    ...lesson.letters.map((l): Step => ({ t: "meet", l })),
    ...shuffle(lesson.letters).map((l): Step => ({ t: "pick", l, options: options(l, lesson.letters) })).filter((s) => s.t === "pick" && s.options.length > 1),
    ...lesson.words.map((w): Step => ({ t: "read", w })),
  ], [lesson]);
  const [steps, setSteps] = useState(first);
  const [i, setI] = useState(0);

  useEffect(() => {
    if (lesson.words.length >= 5) return;
    let live = true;
    api.moreWords(lang, bridge, [...known, ...lesson.letters.map((l) => l.text)], lesson.words.map((w) => w.text))
      .then((ws) => live && setSteps((s) => [...s, ...ws.slice(0, 5 - lesson.words.length).map((w): Step => ({ t: "read", w }))]))
      .catch(() => {}); // extra practice only: the lesson is complete without it
    return () => { live = false; };
  }, []);

  const step = steps[i];
  const next = (retry?: Step) => {
    if (retry) setSteps((s) => [...s, retry]);
    if (i + 1 >= steps.length + (retry ? 1 : 0)) onDone(lesson.letters.map((l) => l.text));
    else setI(i + 1);
  };

  return (
    <section className="lesson">
      <div className="bar"><button className="quiet" onClick={onQuit}>Leave lesson {n}</button>
        <progress value={i} max={steps.length} aria-label="Lesson progress" /></div>
      {step.t === "meet" && <Meet key={i} l={step.l} lang={lang} onNext={() => next()} />}
      {step.t === "pick" && <Pick key={i} l={step.l} options={step.options} lang={lang} onNext={(ok) => next(ok ? undefined : { ...step, options: shuffle(step.options) })} />}
      {step.t === "read" && <Read key={i} w={step.w} lang={lang} bridge={bridge} onNext={(ok) => next(ok || step.again ? undefined : { ...step, again: true })} />}
    </section>
  );
}

function Meet({ l, lang, onNext }: { l: Letter; lang: string; onNext: () => void }) {
  const [quiet, setQuiet] = useState(false);
  const play = () => l.say && say(l.say, lang).then(() => setQuiet(false), () => setQuiet(true));
  useEffect(() => { play(); }, []);
  return (
    <div className="step">
      <div className="twins">
        <span className="glyph script" lang={lang}>{show(l)}</span>
        <span className="is">is</span>
        <span className="glyph known script">{showBridge(l)}</span>
      </div>
      <p className="muted">{l.kind === "sign" ? "A vowel sign. It joins the letter beside it." : l.kind === "modifier" ? "A mark that adds a nasal or breath sound." : "\u00a0"}</p>
      <div className="row">
        {l.say && <button className="quiet" onClick={play}>{quiet ? "Sound failed, try again" : "Hear it"}</button>}
        <button className="button" onClick={onNext} autoFocus>Got it</button>
      </div>
    </div>
  );
}

function Pick({ l, options, lang, onNext }: { l: Letter; options: Letter[]; lang: string; onNext: (ok: boolean) => void }) {
  const [picked, setPicked] = useState<string | null>(null);
  const right = picked === l.text;
  return (
    <div className="step">
      <h2>Which one is <span className="script known">{showBridge(l)}</span>?</h2>
      <div className="options script" lang={lang}>
        {options.map((o) => (
          <button key={o.text} disabled={picked !== null}
            className={picked === null ? "" : o.text === l.text ? "yes" : o.text === picked ? "no" : "dim"}
            onClick={() => { setPicked(o.text); if (l.say) say(l.say, lang).catch(() => {}); }}>{show(o)}</button>
        ))}
      </div>
      <div className="row" role="status">
        {picked !== null && <><p>{right ? "Yes." : "Not that one. You will see it again."}</p>
          <button className="button" autoFocus onClick={() => onNext(right)}>Continue</button></>}
      </div>
    </div>
  );
}

function Read({ w, lang, bridge, onNext }: { w: Word; lang: string; bridge: string; onNext: (ok: boolean) => void }) {
  const [res, setRes] = useState<Check | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [shown, setShown] = useState(false);
  const [meaning, setMeaning] = useState("");
  const [tries, setTries] = useState(0);
  const ok = res?.verdict === "correct";

  const mic = useMic(async (clip: Clip) => {
    setBusy(true);
    setError("");
    try {
      const r = await api.check(clip, w.text, lang, bridge);
      setRes(r);
      if (r.verdict !== "silent") setTries((t) => t + 1);
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy(false);
  }, 7);

  useEffect(() => {
    if (ok || shown) api.meaning(w.text, lang).then(setMeaning, () => {});
  }, [ok, shown]);

  const listening = mic.state === "listening";
  const waiting = busy || mic.state === "starting";
  return (
    <div className="step">
      <div className={"word script" + (ok ? " lit" : "")} lang={lang}>{w.text}</div>
      <div className="feedback" role="status">
        {!res && !shown && !error && <p className="muted">{busy ? "Checking" : listening ? "Listening. Read the word." : "You already know this word. Work it out from the letters."}</p>}
        {error && <p className="error">{error}</p>}
        {res && !shown && !busy && <Verdict r={res} lang={lang} />}
        {shown && <p className="big"><span className="script">{w.bridge}</span></p>}
        {(ok || shown) && meaning && <p>It means <b>{meaning.toLowerCase()}</b>.</p>}
        {mic.state === "blocked" && !shown && <p>The microphone is blocked. Allow it in your browser, or read the word aloud and press Show me to check yourself.</p>}
      </div>
      <div className="row">
        {ok || shown ? (
          <>
            <button className="quiet" onClick={() => say(w.text, lang).catch(() => setError("The sound did not load."))}>Hear it</button>
            <button className="button" autoFocus onClick={() => onNext(ok)}>Continue</button>
          </>
        ) : (
          <>
            <button className="quiet" disabled={waiting || listening} onClick={() => setShown(true)}>{tries > 1 ? "Show me the answer" : "Show me"}</button>
            <button className={"button mic" + (listening ? " on" : "")} disabled={waiting} style={{ "--level": mic.level } as React.CSSProperties}
              onClick={() => { if (listening) mic.stop(); else { setRes(null); mic.start(); } }}>
              {busy ? "Checking" : waiting ? "Starting" : listening ? "Stop" : tries ? "Try again" : "Read it aloud"}
            </button>
          </>
        )}
      </div>
    </div>
  );
}

function Verdict({ r, lang }: { r: Check; lang: string }) {
  if (r.verdict === "correct") return <p className="big">You read it.</p>;
  if (r.verdict === "silent") return <p>I didn't catch a word. Try once more, a little louder.</p>;
  if (r.verdict === "synonym") return <p><b>Right meaning, different word.</b> You know what it is. Now say the word these letters spell.</p>;
  const s = r.slips[0];
  if (r.verdict === "near" && s?.expected && s.heard) {
    return (
      <p>So close. I heard <b className="script">{s.heardBridge}</b>, but this letter is{" "}
        <b className="script slip" lang={lang}>{s.expected}</b>, which is <b className="script">{s.expectedBridge}</b>.</p>
    );
  }
  if (r.verdict === "near" && s?.expected) return <p>So close. You missed <b className="script slip" lang={lang}>{s.expected}</b>, which is <b className="script">{s.expectedBridge}</b>.</p>;
  if (r.verdict === "near" && s?.heard) return <p>So close. I heard an extra <b className="script">{s.heardBridge}</b>.</p>;
  return <p>I heard <b className="script">{r.heard?.bridge}</b>. Take it one letter at a time.</p>;
}
