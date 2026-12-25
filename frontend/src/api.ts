import { inkBox } from "./trim";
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
  /** Reads every view of the photo at once and settles where they differ. */
  async readPhoto(views: Blob[], lang: string, handwritten: boolean): Promise<string[][]> {
    const done = await Promise.allSettled(views.map((v) => readView(v, lang, handwritten)));
    const reads = done.flatMap((d) => (d.status === "fulfilled" ? [d.value] : []));
    if (!reads.length) throw (done[0] as PromiseRejectedResult).reason;
    return (await call<{ parts: string[][] }>("/api/settle", json({ reads, lang }))).parts;
  },
};

async function readView(photo: Blob, lang: string, handwritten: boolean): Promise<string> {
  const f = new FormData();
  f.append("file", photo, "note.jpg");
  f.append("lang", lang);
  f.append("handwritten", String(handwritten));
  const { job } = await call<{ job: string }>("/api/photo", { method: "POST", body: f });
  for (let i = 0; i < 36; i++) {
    await new Promise((ok) => setTimeout(ok, 2500));
    const r = await call<{ state: string; text: string }>(`/api/photo/${encodeURIComponent(job)}?lang=${lang}`);
    if (r.state === "done") return r.text;
    if (r.state === "empty") throw new Error("No words in that language were found. Check the language, or try a closer, brighter photo.");
    if (r.state === "failed") throw new Error("That photo could not be read. Try a closer, brighter one.");
  }
  throw new Error("Reading the photo is taking too long. Try again.");
}

/** Parts of a note back into text. A part that is a line break has no spaces. */
export const joinParts = (parts: string[][]) => parts.map((p) => p[0]).join(" ").replace(/ ?\n ?/g, "\n");

const toJpeg = (c: HTMLCanvasElement) => new Promise<Blob>((ok, no) =>
  c.toBlob((b) => (b ? ok(b) : no(new Error("This photo could not be prepared. Try another."))), "image/jpeg", 0.88));

function canvas(w: number, h: number) {
  const c = document.createElement("canvas");
  c.width = Math.round(w);
  c.height = Math.round(h);
  return [c, c.getContext("2d", { willReadFrequently: true })!] as const;
}

/** Darkest ink to black, paper to white, no colour. */
function contrast(c: HTMLCanvasElement, g: CanvasRenderingContext2D) {
  const d = g.getImageData(0, 0, c.width, c.height), p = d.data, n = p.length / 4;
  const count = new Uint32Array(256);
  for (let i = 0; i < p.length; i += 4) count[(p[i] = Math.round(0.3 * p[i] + 0.59 * p[i + 1] + 0.11 * p[i + 2]))]++;
  const below = (share: number) => { let v = 0, a = count[0]; while (a < n * share && v < 255) a += count[++v]; return v; };
  const lo = below(0.005), hi = Math.max(lo + 1, below(0.5) * 0.97);
  for (let i = 0; i < p.length; i += 4) p[i] = p[i + 1] = p[i + 2] = ((p[i] - lo) / (hi - lo)) * 255;
  g.putImageData(d, 0, 0);
}

/** Phone photos are huge and mostly blank paper. Cut to the writing, at most
 *  2000 px. Drawing the photo again also drops its location data.
 *  Handwriting gets three views, because Document AI misreads different words
 *  when the same note is framed differently. The first view is for people. */
export async function preparePhoto(file: File, handwritten: boolean): Promise<Blob[]> {
  const img = await createImageBitmap(file).catch(() => {
    throw new Error("This photo could not be opened. Use a JPG or PNG.");
  });
  const small = Math.min(1, 400 / Math.max(img.width, img.height));
  const [sc, sg] = canvas(img.width * small, img.height * small);
  sg.drawImage(img, 0, 0, sc.width, sc.height);
  const px = sg.getImageData(0, 0, sc.width, sc.height).data;
  const gray = new Uint8ClampedArray(sc.width * sc.height);
  for (let i = 0; i < gray.length; i++) gray[i] = 0.3 * px[i * 4] + 0.59 * px[i * 4 + 1] + 0.11 * px[i * 4 + 2];
  const ink = inkBox(gray, sc.width, sc.height);

  const view = (pad: number, scale: number, strong: boolean) => {
    const b = ink ?? { x: 0, y: 0, w: sc.width, h: sc.height };
    const x = Math.max(0, b.x - pad), y = Math.max(0, b.y - pad);
    const w = Math.min(sc.width, b.x + b.w + pad) - x, h = Math.min(sc.height, b.y + b.h + pad) - y;
    const fx = img.width / sc.width, fy = img.height / sc.height;
    const k = Math.min(1, 2000 / Math.max(w * fx, h * fy)) * (ink ? 1 : scale); // nothing to trim: vary the size instead
    const [c, g] = canvas(w * fx * k, h * fy * k);
    g.fillStyle = "#fff";
    g.fillRect(0, 0, c.width, c.height);
    g.drawImage(img, x * fx, y * fy, w * fx, h * fy, 0, 0, c.width, c.height);
    if (strong) contrast(c, g);
    return toJpeg(c);
  };
  return Promise.all(handwritten ? [view(0, 1, false), view(8, 0.9, true), view(24, 0.8, true)] : [view(0, 1, false)]);
}

/** A quarter turn clockwise, for photos taken sideways. */
export async function turnPhoto(url: string): Promise<string> {
  const img = await createImageBitmap(await (await fetch(url)).blob());
  const [c, g] = canvas(img.height, img.width);
  g.translate(c.width, 0);
  g.rotate(Math.PI / 2);
  g.drawImage(img, 0, 0);
  return URL.createObjectURL(await toJpeg(c));
}

let playing: HTMLAudioElement | null = null;
export function say(text: string, lang: string): Promise<void> {
  playing?.pause();
  playing = new Audio(`/api/say?${new URLSearchParams({ text, lang })}`);
  return playing.play();
}
