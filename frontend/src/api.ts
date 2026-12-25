export type Language = { code: string; name: string; native: string; sample: string };
export type Letter = {
  text: string; bridge: string; kind: "consonant" | "vowel" | "sign" | "modifier" | "other";
  example: string; say: string | null; twin: string | null;
};
export type Word = { text: string; units: string[]; bridge: string };
export type Plan = { lessons: { letters: Letter[]; words: Word[] }[]; lines: Word[][] };
export type Slip = { expected: string | null; heard: string | null; expectedBridge: string | null; heardBridge: string | null };
export type Check = {
  verdict: "correct" | "near" | "wrong" | "synonym" | "silent";
  heard: { text: string; bridge: string } | null;
  slips: Slip[];
};
export type Clip = { blob: Blob; seconds: number };

async function call<T>(url: string, init?: RequestInit): Promise<T> {
  let r: Response;
  try {
    r = await fetch(url, init);
  } catch {
    throw new Error("No connection. Check your internet and try again.");
  }
  if (r.ok) return r.json();
  const detail = await r.json().then((b) => b.detail, () => null);
  throw new Error(typeof detail === "string" ? detail : "Something went wrong. Try again.");
}

const json = (body: unknown): RequestInit => ({
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});

function form(clip: Clip, fields: Record<string, string>): RequestInit {
  const f = new FormData();
  f.append("file", clip.blob, "reading");
  f.append("seconds", clip.seconds.toFixed(2));
  for (const [k, v] of Object.entries(fields)) f.append(k, v);
  return { method: "POST", body: f };
}

export const api = {
  languages: () => call<Language[]>("/api/languages"),
  firstWord: (lang: string, to: string) =>
    call<{ text: string; bridge: string; letters: Letter[] }>(`/api/first-word?${new URLSearchParams({ lang, to })}`),
  plan: (text: string, lang: string, bridge: string, known: string[]) =>
    call<Plan>("/api/path", json({ text, lang, bridge, known })),
  moreWords: (lang: string, bridge: string, known: string[], used: string[]) =>
    call<Word[]>("/api/more-words", json({ lang, bridge, known, used })),
  meaning: (text: string, lang: string) =>
    call<{ meaning: string }>(`/api/meaning?${new URLSearchParams({ text, lang })}`).then((r) => r.meaning),
  check: (clip: Clip, target: string, lang: string, to: string) =>
    call<Check>("/api/check", form(clip, { target, lang, to })),
  checkLine: (clip: Clip, target: string, lang: string) =>
    call<{ read: boolean[] }>("/api/check-line", form(clip, { target, lang })).then((r) => r.read),
  async readPhoto(file: File, lang: string, handwritten: boolean): Promise<string> {
    const f = new FormData();
    f.append("file", await shrink(file), "note.jpg");
    f.append("lang", lang);
    f.append("handwritten", String(handwritten));
    const { job } = await call<{ job: string }>("/api/photo", { method: "POST", body: f });
    for (let i = 0; i < 18; i++) {
      await new Promise((ok) => setTimeout(ok, 5000));
      const r = await call<{ state: string; text: string }>(`/api/photo/${encodeURIComponent(job)}?lang=${lang}`);
      if (r.state === "done") return r.text;
      if (r.state === "empty") throw new Error("No words in that language were found. Check the language, or try a closer, brighter photo.");
      if (r.state === "failed") throw new Error("That photo could not be read. Try a closer, brighter one.");
    }
    throw new Error("Reading the photo is taking too long. Try again.");
  },
};

/** Phone photos are huge. 2000 px is plenty for reading, and drawing the photo
 *  also turns it the right way up and drops its location data. */
async function shrink(file: File): Promise<Blob> {
  const img = await createImageBitmap(file).catch(() => {
    throw new Error("This photo could not be opened. Use a JPG or PNG.");
  });
  const k = Math.min(1, 2000 / Math.max(img.width, img.height));
  const c = document.createElement("canvas");
  c.width = Math.round(img.width * k);
  c.height = Math.round(img.height * k);
  const g = c.getContext("2d")!;
  g.fillStyle = "#fff";
  g.fillRect(0, 0, c.width, c.height);
  g.drawImage(img, 0, 0, c.width, c.height);
  return new Promise((ok, no) => c.toBlob((b) => (b ? ok(b) : no(new Error("This photo could not be prepared. Try another."))), "image/jpeg", 0.88));
}

let playing: HTMLAudioElement | null = null;
export function say(text: string, lang: string): Promise<void> {
  playing?.pause();
  playing = new Audio(`/api/say?${new URLSearchParams({ text, lang })}`);
  return playing.play();
}
