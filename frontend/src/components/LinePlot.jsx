// Small SVG line plot over video frames: used for paw speed, camera motion and landmark tracks.
const W = 720, PAD_L = 38, PAD_R = 8, PAD_T = 8, PAD_B = 20;

export default function LinePlot({ n, fps, series, height = 200, yMax, yMin = 0, markers = [], hline, playhead,
                                   onSeek, yLabel, shade = [] }) {
  const values = series.flatMap((s) => s.values.filter((v) => v !== null && Number.isFinite(v)));
  const top = yMax ?? Math.max(1e-6, ...values);
  const bottom = Math.min(yMin, ...(yMin === 0 ? [0] : values));
  const x = (f) => PAD_L + (f / Math.max(1, n - 1)) * (W - PAD_L - PAD_R);
  const y = (v) => PAD_T + (1 - (Math.min(v, top) - bottom) / (top - bottom || 1)) * (height - PAD_T - PAD_B);

  const path = (vals) => {
    let d = "", pen = false;
    vals.forEach((v, i) => {
      if (v === null || !Number.isFinite(v)) { pen = false; return; }
      d += `${pen ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`;
      pen = true;
    });
    return d;
  };

  const seconds = Math.floor((n - 1) / fps);
  const ticks = Array.from({ length: seconds + 1 }, (_, s) => s);

  function click(e) {
    if (!onSeek) return;
    const box = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - box.left) / box.width) * W;
    onSeek(Math.max(0, Math.min(n - 1, Math.round(((px - PAD_L) / (W - PAD_L - PAD_R)) * (n - 1)))));
  }

  return (
    <svg className="plot" viewBox={`0 0 ${W} ${height}`} onClick={click} style={{ cursor: onSeek ? "crosshair" : "default" }}
         role="img" aria-label={yLabel}>
      {shade.map(([a, b], i) => (
        <rect key={i} x={x(a)} y={PAD_T} width={Math.max(0, x(b) - x(a))} height={height - PAD_T - PAD_B} fill="var(--soft)" />
      ))}
      <line x1={PAD_L} x2={W - PAD_R} y1={y(bottom)} y2={y(bottom)} stroke="var(--line)" />
      {ticks.map((s) => (
        <g key={s}>
          <line x1={x(s * fps)} x2={x(s * fps)} y1={height - PAD_B} y2={height - PAD_B + 4} stroke="var(--line)" />
          <text x={x(s * fps)} y={height - 5} textAnchor="middle">{s}s</text>
        </g>
      ))}
      <text x={PAD_L - 6} y={y(top) + 4} textAnchor="end">{top.toFixed(top < 10 ? 1 : 0)}</text>
      <text x={PAD_L - 6} y={y(bottom)} textAnchor="end">{bottom.toFixed(bottom > -10 && bottom !== 0 ? 1 : 0)}</text>
      {yLabel && <text x={PAD_L + 4} y={PAD_T + 10}>{yLabel}</text>}
      {hline && (
        <g>
          <line x1={PAD_L} x2={W - PAD_R} y1={y(hline.y)} y2={y(hline.y)} stroke="var(--dim)" strokeDasharray="4 4" />
          <text x={W - PAD_R} y={y(hline.y) - 4} textAnchor="end">{hline.label}</text>
        </g>
      )}
      {series.map((s, i) => (
        <path key={i} d={path(s.values)} fill="none" stroke={s.color} strokeWidth={s.width || 1.5}
              strokeDasharray={s.dashed ? "3 3" : undefined} opacity={s.opacity ?? 1} />
      ))}
      {markers.map((m, i) => {
        const cx = x(m.frame), cy = m.shape === "strike" ? y(bottom) - 6 : PAD_T + 6;
        const pts = m.shape === "strike" ? `${cx - 4},${cy - 6} ${cx + 4},${cy - 6} ${cx},${cy}` : `${cx - 4},${cy + 6} ${cx + 4},${cy + 6} ${cx},${cy}`;
        return <polygon key={i} points={pts} fill={m.faded ? "none" : m.color} stroke={m.color} strokeWidth="1"><title>{m.title}</title></polygon>;
      })}
      {playhead !== undefined && <line x1={x(playhead)} x2={x(playhead)} y1={PAD_T} y2={height - PAD_B} stroke="var(--ink)" strokeWidth="1" opacity=".6" />}
    </svg>
  );
}
