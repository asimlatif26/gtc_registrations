"use client";
// Camera QR scanner (getUserMedia + jsQR). Works on phone and laptop browsers; needs HTTPS or localhost.
import jsQR from "jsqr";
import { useEffect, useRef, useState } from "react";

export function QrScanner({ onScan, paused }: { onScan: (text: string) => void; paused?: boolean }) {
  const video = useRef<HTMLVideoElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [error, setError] = useState<string | null>(null);
  const last = useRef<{ text: string; at: number } | null>(null);
  const cb = useRef(onScan);
  const pausedRef = useRef(paused);
  useEffect(() => {
    cb.current = onScan;
    pausedRef.current = paused;
  });

  useEffect(() => {
    let stream: MediaStream | null = null;
    let raf = 0;
    let stopped = false;
    const tick = () => {
      if (stopped) return;
      const v = video.current;
      const c = canvas.current;
      if (v && c && v.readyState === v.HAVE_ENOUGH_DATA && !pausedRef.current) {
        c.width = v.videoWidth;
        c.height = v.videoHeight;
        const ctx = c.getContext("2d", { willReadFrequently: true });
        if (ctx) {
          ctx.drawImage(v, 0, 0, c.width, c.height);
          const img = ctx.getImageData(0, 0, c.width, c.height);
          const hit = jsQR(img.data, img.width, img.height, { inversionAttempts: "dontInvert" });
          const t = Date.now();
          // ignore the same code for 3 s so one card isn't submitted many times
          if (hit?.data && !(last.current && last.current.text === hit.data && t - last.current.at < 3000)) {
            last.current = { text: hit.data, at: t };
            cb.current(hit.data);
          }
        }
      }
      raf = requestAnimationFrame(tick);
    };
    navigator.mediaDevices
      ?.getUserMedia({ video: { facingMode: "environment" }, audio: false })
      .then((s) => {
        if (stopped) {
          s.getTracks().forEach((t) => t.stop());
          return;
        }
        stream = s;
        if (video.current) {
          video.current.srcObject = s;
          video.current.play().catch(() => {});
        }
        raf = requestAnimationFrame(tick);
      })
      .catch(() => setError("Camera not available. Allow camera access, or tick students in the list instead."));
    if (!navigator.mediaDevices) setTimeout(() => setError("This browser can't use the camera here (needs HTTPS)."), 0);
    return () => {
      stopped = true;
      cancelAnimationFrame(raf);
      stream?.getTracks().forEach((t) => t.stop());
    };
  }, []);

  return (
    <div className="flex flex-col gap-2">
      {error ? (
        <p className="rounded border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">{error}</p>
      ) : (
        <video ref={video} muted playsInline className="aspect-square w-full max-w-sm rounded-lg bg-black object-cover" />
      )}
      <canvas ref={canvas} className="hidden" />
    </div>
  );
}
