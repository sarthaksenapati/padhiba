import { useEffect, useMemo, useState } from "react";
import { api, say, type Word } from "./api";
import { Note } from "./App";
import { useMic } from "./useMic";

export function Payoff({ lines, text, lang, photo, read, onRead, onBack }: {
  lines: Word[][]; text: string; lang: string; photo: string | null; read: string[];
  onRead: (r: string[]) => void; onBack: () => void;
}) {
  const lit = useMemo(() => new Set(read), [read]);
  const known = useMemo(() => lines.flat().flatMap((w) => w.units), [lines]);
  const firstOpen = lines.findIndex((l, i) => l.some((_, j) => !lit.has(`${i}.${j}`)));
  const [at, setAt] = useState(Math.max(0, firstOpen));
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [meaning, setMeaning] = useState("");
  const [tries, setTries] = useState(0);
  const [skipped, setSkipped] = useState<number[]>([]);
  const all = lines.flat().length;
  const count = lines.reduce((n, l, i) => n + l.filter((_, j) => lit.has(`${i}.${j}`)).length, 0);
  const open = (now: Set<string>, skip: number[]) => lines.findIndex((l, i) => !skip.includes(i) && l.some((_, j) => !now.has(`${i}.${j}`)));
  const finished = open(lit, skipped) === -1;
  const go = (now: Set<string>, skip: number[]) => {
    setMsg("");
    setTries(0);
    const to = open(now, skip);
    if (to >= 0) setAt(to);
  };
  const line = lines[at];
  const lineText = line.map((w) => w.text).join(" ");

  const mic = useMic(async (clip) => {
    setBusy(true);
    setMsg("");
    try {
      const got = await api.checkLine(clip, lineText, lang);
      const now = new Set(lit);
      got.forEach((ok, j) => ok && now.add(`${at}.${j}`));
      onRead([...now]);
      const missing = line.filter((_, j) => !now.has(`${at}.${j}`)).length;
      if (!missing) {
        go(now, skipped);
      } else {
        setTries((t) => t + 1);
        setMsg(got.some(Boolean) ? `Nearly. ${missing} ${missing === 1 ? "word" : "words"} left on this line.` : "I couldn't match that to this line. Read it slowly, word by word.");
      }
    } catch (e) {
      setMsg((e as Error).message);
    }
    setBusy(false);
  }, 20);
  const listening = mic.state === "listening";
  const waiting = busy || mic.state === "starting";

  useEffect(() => { if (finished) api.meaning(text.slice(0, 200), lang).then(setMeaning, () => {}); }, [finished]);

  if (finished) {
    return (
      <section className="payoff">
        <h1>{count === all ? "You read it." : `You read ${count} of ${all} words.`}</h1>
        {photo && <img src={photo} alt="Your note" />}
        <Note lines={lines} known={known} lang={lang} lit={lit} />
        {meaning && <p className="lede">“{meaning}”</p>}
        <div className="row"><button className="quiet" onClick={() => { onRead([]); setSkipped([]); setTries(0); setAt(0); }}>Read it again</button>
          <button className="button" onClick={onBack}>Back to my lessons</button></div>
      </section>
    );
  }
  return (
    <section className="payoff">
      {photo && <img src={photo} alt="Your note" />}
      <Note lines={lines} known={known} lang={lang} lit={lit} />
      <div className="line">
        <p className="muted">Line {at + 1} of {lines.length}</p>
        <p className="word small script" lang={lang}>
          {line.map((w, j) => <span key={j} className={lit.has(`${at}.${j}`) ? "lit" : ""}>{w.text}{" "}</span>)}
        </p>
        <p role="status">{mic.state === "blocked" ? "The microphone is blocked. Allow it in your browser and try again." : busy ? "Checking" : listening ? "Listening. Read the line." : msg || "\u00a0"}</p>
        <div className="row">
          {msg && !busy && !listening && <button className="quiet" onClick={() => say(lineText, lang).catch(() => setMsg("The sound did not load."))}>Hear it</button>}
          {tries > 1 && !busy && !listening && <button className="quiet" onClick={() => { const s = [...skipped, at]; setSkipped(s); go(lit, s); }}>Move on</button>}
          <button className={"button mic" + (listening ? " on" : "")} disabled={waiting} style={{ "--level": mic.level } as React.CSSProperties}
            onClick={() => (listening ? mic.stop() : mic.start())}>{busy ? "Checking" : waiting ? "Starting" : listening ? "Stop" : "Read this line aloud"}</button>
        </div>
      </div>
    </section>
  );
}
