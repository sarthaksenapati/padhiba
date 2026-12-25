import { useCallback, useEffect, useRef, useState } from "react";
import type { Clip } from "./api";

export type MicState = "idle" | "starting" | "listening" | "blocked";

/** One tap to start; stops by itself after the reader goes quiet. */
export function useMic(onClip: (c: Clip) => void, maxSeconds: number) {
  const [state, setState] = useState<MicState>("idle");
  const [level, setLevel] = useState(0);
  const stopRef = useRef<() => void>(() => {});
  const cb = useRef(onClip);
  cb.current = onClip;

  const start = useCallback(async () => {
    let stream: MediaStream;
    setState("starting");
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    } catch {
      setState("blocked");
      return;
    }
    const rec = new MediaRecorder(stream);
    const chunks: Blob[] = [];
    const ctx = new AudioContext();
    const meter = ctx.createAnalyser();
    ctx.createMediaStreamSource(stream).connect(meter);
    const buf = new Float32Array(meter.fftSize);
    const began = performance.now();
    let spokeAt = 0, floor = 0.01, dropped = false;

    const timer = setInterval(() => {
      meter.getFloatTimeDomainData(buf);
      const rms = Math.sqrt(buf.reduce((a, x) => a + x * x, 0) / buf.length);
      const now = performance.now();
      if (now - began < 250) floor = Math.max(floor, Math.min(rms * 1.5, 0.03));
      setLevel(Math.min(1, rms * 9));
      if (rms > floor * 2) spokeAt = now;
      const quiet = spokeAt && now - spokeAt > (maxSeconds > 10 ? 2200 : 1200);
      if (quiet || now - began > maxSeconds * 1000) stopRef.current();
    }, 60);

    rec.ondataavailable = (e) => chunks.push(e.data);
    rec.onstop = () => {
      clearInterval(timer);
      stream.getTracks().forEach((t) => t.stop());
      ctx.close();
      if (dropped) return;
      setLevel(0);
      setState("idle");
      cb.current({ blob: new Blob(chunks, { type: rec.mimeType }), seconds: (performance.now() - began) / 1000 });
    };
    stopRef.current = () => rec.state === "recording" && rec.stop();
    cancelRef.current = () => { dropped = true; stopRef.current(); };
    rec.start();
    setState("listening");
  }, [maxSeconds]);

  const cancelRef = useRef<() => void>(() => {});
  useEffect(() => () => cancelRef.current(), []);
  return { state, level, start, stop: () => stopRef.current() };
}
