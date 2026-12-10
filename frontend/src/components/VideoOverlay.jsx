import { forwardRef, useEffect, useRef } from "react";
import { LIMBS, LIMB_COLOR } from "../labels.js";

const BODY = ["nose", "neck_base", "back_middle", "tail_base"];

// Video with the landmark overlay drawn on a canvas, redrawn for every decoded frame
// (requestVideoFrameCallback), so it stays in time with playback, pausing and seeking.
const VideoOverlay = forwardRef(function VideoOverlay({ src, tracks, fps, minLikelihood, onFrame }, videoRef) {
  const canvas = useRef(null);

  useEffect(() => {
    const video = videoRef.current;
    if (!video || !tracks) return;
    let handle;
    const colors = getComputedStyle(document.documentElement);
    const color = (v) => colors.getPropertyValue(v.slice(4, -1)).trim() || "#fff";

    function draw(frame) {
      const c = canvas.current;
      if (!c || !video.videoWidth) return;
      c.width = video.videoWidth;
      c.height = video.videoHeight;
      const ctx = c.getContext("2d");
      ctx.clearRect(0, 0, c.width, c.height);
      const scale = c.width / 540;
      const pt = (name) => {
        const t = tracks.raw[name];
        if (!t || t.x[frame] === null || t.x[frame] === undefined) return null;
        return { x: t.x[frame], y: t.y[frame], p: t.p[frame] };
      };
      const line = (names, stroke) => {
        const pts = names.map(pt).filter((p) => p && p.p >= minLikelihood);
        if (pts.length < 2) return;
        ctx.strokeStyle = stroke;
        ctx.lineWidth = 2.5 * scale;
        ctx.beginPath();
        pts.forEach((p, i) => (i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)));
        ctx.stroke();
      };
      line(BODY, "rgba(255,255,255,.85)");
      for (const limb of LIMBS) line([`${limb}_thai`, `${limb}_knee`, `${limb}_paw`], color(LIMB_COLOR[limb]));
      for (const name of Object.keys(tracks.raw)) {
        const p = pt(name);
        if (!p) continue;
        const confident = p.p >= minLikelihood;
        ctx.beginPath();
        ctx.arc(p.x, p.y, (name.endsWith("_paw") ? 6 : 3.5) * scale, 0, Math.PI * 2);
        ctx.fillStyle = confident ? "#fff" : "rgba(255,255,255,0)";
        ctx.strokeStyle = confident ? "rgba(0,0,0,.6)" : "rgba(255,255,255,.55)";
        ctx.lineWidth = 1.2 * scale;
        if (confident) ctx.fill();
        ctx.stroke();
      }
      // paws on the ground get a ring in their limb colour
      for (const limb of LIMBS) {
        const p = pt(`${limb}_paw`);
        if (p && tracks.contact[limb]?.[frame]) {
          ctx.beginPath();
          ctx.arc(p.x, p.y, 12 * scale, 0, Math.PI * 2);
          ctx.strokeStyle = color(LIMB_COLOR[limb]);
          ctx.lineWidth = 3 * scale;
          ctx.stroke();
        }
      }
    }

    const frameAt = (t) => Math.min(tracks.raw.neck_base.x.length - 1, Math.max(0, Math.round(t * fps)));
    const tick = (_, meta) => {
      const f = frameAt(meta.mediaTime);
      draw(f);
      onFrame?.(f);
      handle = video.requestVideoFrameCallback(tick);
    };
    const onSeeked = () => { const f = frameAt(video.currentTime); draw(f); onFrame?.(f); };
    if ("requestVideoFrameCallback" in video) handle = video.requestVideoFrameCallback(tick);
    else video.addEventListener("timeupdate", onSeeked); // older browsers: coarser sync
    video.addEventListener("seeked", onSeeked);
    video.addEventListener("loadeddata", onSeeked);
    return () => {
      if (handle) video.cancelVideoFrameCallback(handle);
      video.removeEventListener("timeupdate", onSeeked);
      video.removeEventListener("seeked", onSeeked);
      video.removeEventListener("loadeddata", onSeeked);
    };
  }, [tracks, fps, minLikelihood, videoRef, onFrame]);

  return (
    <div className="player">
      <video ref={videoRef} src={src} controls muted playsInline preload="auto" />
      <canvas ref={canvas} aria-hidden="true" />
    </div>
  );
});

export default VideoOverlay;
