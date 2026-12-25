import { useEffect, useMemo, useState } from "react";
import { api, joinParts, preparePhoto, say, turnPhoto, type Language, type Letter, type Plan, type Word } from "./api";
import { Lesson } from "./Lesson";
import { Payoff } from "./Payoff";

type Saved = {
  lang: string; bridge: string; text: string; plan: Plan | null;
  done: number; known: Record<string, string[]>; read: string[];
};
const KEY = "padhiba.v1";
const EMPTY: Saved = { lang: "od-IN", bridge: "hi-IN", text: "", plan: null, done: 0, known: {}, read: [] };

function load(): Saved {
  try {
    return { ...EMPTY, ...JSON.parse(localStorage.getItem(KEY) ?? "{}") };
  } catch {
    return EMPTY;
  }
}

export function App() {
  const [s, setS] = useState<Saved>(load);
  const [langs, setLangs] = useState<Language[]>([]);
  const [photo, setPhoto] = useState<string | null>(null);
  const [parts, setParts] = useState<string[][]>([]);
  const [view, setView] = useState<"home" | "confirm" | "path" | "lesson" | "payoff">(s.plan ? "path" : "home");
  const [error, setError] = useState("");
  const patch = (p: Partial<Saved>) => setS((old) => ({ ...old, ...p }));

  useEffect(() => { localStorage.setItem(KEY, JSON.stringify(s)); }, [s]);
  useEffect(() => { api.languages().then(setLangs, (e) => setError(e.message)); }, []);
  useEffect(() => { window.scrollTo(0, 0); }, [view]);

  const known = s.known[s.lang] ?? [];
  const lang = langs.find((l) => l.code === s.lang);

  async function begin(text: string) {
    const plan = await api.plan(text, s.lang, s.bridge, known);
    if (!plan.lines.length) throw new Error(`There are no ${lang?.name ?? ""} words in that text yet.`);
    patch({ text, plan, done: 0, read: [] });
    setView("path");
  }

  return (
    <div className="app">
      <header>
        <button className="brand" onClick={() => setView(s.plan ? "path" : "home")}>Padhiba</button>
        {s.plan && view !== "home" && view !== "confirm" && (
          <button className="quiet" onClick={() => setView("home")}>New note</button>
        )}
      </header>
      <main lang="en">
        {error && <p className="error" role="alert">{error}</p>}
        {view === "home" && lang && (
          <Home langs={langs} lang={lang} bridge={s.bridge}
            onLang={(code) => patch({ lang: code, bridge: sameScript(code, s.bridge) ? "latin" : s.bridge })}
            onBridge={(bridge) => patch({ bridge })}
            onText={(text, url, p = []) => { patch({ text }); setPhoto(url); setParts(p); setView("confirm"); }} />
        )}
        {view === "confirm" && lang && (
          <Confirm lang={lang} text={s.text} parts={parts} photo={photo} onPhoto={setPhoto} onBack={() => setView("home")} onGo={begin} />
        )}
        {view === "path" && s.plan && (
          <Path plan={s.plan} known={known} done={s.done} lang={s.lang}
            onLesson={() => setView("lesson")} onPayoff={() => setView("payoff")} />
        )}
        {view === "lesson" && s.plan && s.plan.lessons[s.done] && (
          <Lesson key={s.done} n={s.done + 1} lesson={s.plan.lessons[s.done]} lang={s.lang} bridge={s.bridge} known={known}
            onQuit={() => setView("path")}
            onDone={(letters) => {
              patch({ done: s.done + 1, known: { ...s.known, [s.lang]: [...new Set([...known, ...letters])] } });
              setView("path");
            }} />
        )}
        {view === "payoff" && s.plan && (
          <Payoff lines={s.plan.lines} text={s.text} lang={s.lang} photo={photo} read={s.read}
            onRead={(read) => patch({ read })} onBack={() => setView("path")} />
        )}
      </main>
    </div>
  );
}

const sameScript = (a: string, b: string) => a === b || [a, b].every((x) => x === "hi-IN" || x === "mr-IN");

function Home({ langs, lang, bridge, onLang, onBridge, onText }: {
  langs: Language[]; lang: Language; bridge: string;
  onLang: (c: string) => void; onBridge: (c: string) => void; onText: (t: string, photo: string | null, parts?: string[][]) => void;
}) {
  const [hand, setHand] = useState(true);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  async function pick(file: File | undefined) {
    if (!file) return;
    setError("");
    try {
      const views = await preparePhoto(file, hand);
      const url = URL.createObjectURL(views[0]);
      setBusy(url);
      const parts = await api.readPhoto(views, lang.code, hand);
      onText(joinParts(parts), url, parts);
    } catch (e) {
      setError((e as Error).message);
      setBusy("");
    }
  }

  if (busy) {
    return (
      <section className="reading">
        <img src={busy} alt="Your photo" />
        <p role="status">Reading your photo. This takes about ten seconds.</p>
      </section>
    );
  }
  return (
    <section className="home">
      <h1>You speak it.<br />Now read it.</h1>
      <FirstWord lang={lang} bridge={bridge} />
      <h2 className="ask">Now bring something you want to read</h2>
      <p className="lede">A note from family, a sign, a wedding card. Padhiba teaches only the letters it needs, through a script you already know, and listens while you read.</p>
      <div className="pair">
        <label>I speak
          <select value={lang.code} onChange={(e) => onLang(e.target.value)}>
            {langs.map((l) => <option key={l.code} value={l.code}>{l.name} · {l.native}</option>)}
          </select>
        </label>
        <label>I can already read
          <select value={bridge} onChange={(e) => onBridge(e.target.value)}>
            <option value="latin">English letters</option>
            {langs.filter((l) => !sameScript(l.code, lang.code)).map((l) => (
              <option key={l.code} value={l.code}>{l.name} · {l.native}</option>
            ))}
          </select>
        </label>
      </div>
      <div className="bring">
        <label className="button big">
          Add a photo of a note
          <input type="file" accept="image/jpeg,image/png" onChange={(e) => { pick(e.target.files?.[0]); e.target.value = ""; }} />
        </label>
        <label className="tick"><input type="checkbox" checked={hand} onChange={(e) => setHand(e.target.checked)} /> It is handwritten</label>
        {error && <p className="error" role="alert">{error}</p>}
        <div className="alts">
          <button className="quiet" onClick={() => onText(lang.sample, null)}>Try a sample note</button>
          <button className="quiet" onClick={() => onText("", null)}>Paste text</button>
        </div>
        <p className="fine">Your photo goes to Sarvam AI to be read. Padhiba does not keep it.</p>
      </div>
    </section>
  );
}

/** A visitor reads their first word before being asked for anything. */
function FirstWord({ lang, bridge }: { lang: Language; bridge: string }) {
  const [w, setW] = useState<Awaited<ReturnType<typeof api.firstWord>> | null>(null);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    let live = true;
    setOpen(false);
    api.firstWord(lang.code, bridge).then((r) => live && setW(r), () => live && setW(null));
    return () => { live = false; };
  }, [lang.code, bridge]);
  if (!w) return <div className="first" />;
  return (
    <div className="first">
      <ul className="keys">
        {w.letters.map((l, i) => (
          <li key={i}><span className="script" lang={lang.code}>{show(l)}</span> is <span className="script">{showBridge(l)}</span></li>
        ))}
      </ul>
      <p className="giant script" lang={lang.code}>{w.text}</p>
      <p className="answer" role="status">
        {open ? <span><b className="script">{w.bridge}</b>, house. You just read {lang.name}.</span> : (
          <button className="button" onClick={() => { setOpen(true); say(w.text, lang.code).catch(() => {}); }}>So what does this say?</button>
        )}
      </p>
    </div>
  );
}

function Confirm({ lang, text, parts, photo, onPhoto, onBack, onGo }: {
  lang: Language; text: string; parts: string[][]; photo: string | null; onPhoto: (url: string) => void; onBack: () => void; onGo: (t: string) => Promise<void>;
}) {
  const [draft, setDraft] = useState(text);
  const [picks, setPicks] = useState(() => parts.map((p) => p[0]));
  const unsure = parts.map((p, i) => ({ options: p, i })).filter((u) => u.options.length > 1);
  const untouched = draft === joinParts(picks.map((w) => [w])); // choices make sense only until the text is edited by hand
  const choose = (i: number, w: string) => {
    const next = picks.map((p, k) => (k === i ? w : p));
    setPicks(next);
    setDraft(joinParts(next.map((x) => [x])));
    say(w, lang.code).catch(() => {});
  };
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return (
    <section className="confirm">
      <h2>{photo ? "Here is what the photo says" : "Your note"}</h2>
      {photo && <p>If someone who reads {lang.name} is nearby, ask them to check it. You can edit it here.</p>}
      <div className={photo ? "side" : ""}>
        {photo && (
          <div>
            <img src={photo} alt="Your note" />
            <button className="quiet" onClick={() => turnPhoto(photo).then(onPhoto, () => setError("The photo could not be turned."))}>Turn photo</button>
          </div>
        )}
        <textarea lang={lang.code} className="script" value={draft} maxLength={600} rows={6} aria-label={`Note in ${lang.name}`}
          placeholder={`Paste something in ${lang.name}`} onChange={(e) => setDraft(e.target.value)} />
      </div>
      {unsure.length > 0 && untouched && (
        <div className="unsure">
          <p>{unsure.length === 1 ? "This word was" : "These words were"} hard to read. Tap to hear each one, and leave the one that sounds right.</p>
          {unsure.map((u) => (
            <div key={u.i} role="group" aria-label="Pick the right word">
              {u.options.map((w) => (
                <button key={w} className="script" lang={lang.code} aria-pressed={picks[u.i] === w} onClick={() => choose(u.i, w)}>{w}</button>
              ))}
            </div>
          ))}
        </div>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      <div className="row">
        <button className="quiet" onClick={onBack}>Back</button>
        <button className="button" disabled={busy || !draft.trim()} onClick={async () => {
          setBusy(true);
          setError("");
          try { await onGo(draft); } catch (e) { setError((e as Error).message); setBusy(false); }
        }}>{busy ? "Making your lessons" : "Make my lessons"}</button>
      </div>
    </section>
  );
}

/** The note itself is the progress bar: words sharpen as their letters are learned. */
export function Note({ lines, known, lang, lit }: { lines: Word[][]; known: string[]; lang: string; lit?: Set<string> }) {
  const have = useMemo(() => new Set(known), [known]);
  return (
    <div className="note script" lang={lang}>
      {lines.map((line, i) => (
        <p key={i}>
          {line.map((w, j) => {
            const share = w.units.filter((u) => have.has(u)).length / w.units.length;
            return (
              <span key={j} className={lit?.has(`${i}.${j}`) ? "lit" : ""}
                style={{ opacity: 0.22 + 0.78 * share, filter: share === 1 ? "none" : `blur(${(3.2 * (1 - share)).toFixed(1)}px)` }}>
                {w.text}{" "}
              </span>
            );
          })}
        </p>
      ))}
    </div>
  );
}

export const show = (l: Letter) => (l.kind === "sign" || l.kind === "modifier" ? "\u25cc" + l.text : l.text);
export const showBridge = (l: Letter) =>
  (l.kind === "sign" || l.kind === "modifier") && !/^[a-z]/.test(l.bridge) ? "\u25cc" + l.bridge : l.bridge;

function Path({ plan, known, done, lang, onLesson, onPayoff }: {
  plan: Plan; known: string[]; done: number; lang: string; onLesson: () => void; onPayoff: () => void;
}) {
  const left = plan.lessons.slice(done).reduce((n, l) => n + l.letters.length, 0);
  const all = plan.lines.flat();
  const have = new Set(known);
  const clear = all.filter((w) => w.units.every((u) => have.has(u))).length;
  return (
    <section className="path">
      <Note lines={plan.lines} known={known} lang={lang} />
      <p className="count" role="status">
        {left ? <><b>{left}</b> letters to go. You can read <b>{clear}</b> of {all.length} words.</> : <>You know every letter in this note.</>}
      </p>
      {left ? (
        <button className="button big" onClick={onLesson}>{done ? `Start lesson ${done + 1}` : "Start the first lesson"}</button>
      ) : (
        <button className="button big" onClick={onPayoff}>Read the note aloud</button>
      )}
      <ol className="lessons">
        {plan.lessons.map((l, i) => (
          <li key={i} className={i < done ? "done" : i === done ? "now" : ""}>
            <span className="num">{i < done ? "✓" : i + 1}</span>
            <span className="glyphs script" lang={lang}>
              {l.letters.map((x) => (
                <button key={x.text} disabled={!(i < done && x.say)} onClick={() => x.say && say(x.say, lang).catch(() => {})}
                  aria-label={i < done ? `Hear ${x.bridge}` : undefined}>{show(x)}</button>
              ))}
            </span>
            <span className="muted">{l.words.length} {l.words.length === 1 ? "word" : "words"}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}
