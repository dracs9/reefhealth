/** Tiny inline trend of recent Health Scores (0–100 scale, fixed so sites compare). */
export function Sparkline({ values, width = 96, height = 24 }: { values: number[]; width?: number; height?: number }) {
  if (!values.length) return <span className="text-xs text-text-faint">—</span>;
  const pad = 3;
  const x = (i: number) => (values.length === 1 ? width / 2 : pad + (i * (width - 2 * pad)) / (values.length - 1));
  const y = (v: number) => pad + ((100 - v) / 100) * (height - 2 * pad);
  const pts = values.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  const last = values.length - 1;
  return (
    <svg
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      role="img"
      aria-label={`Last ${values.length} Health Scores, latest ${Math.round(values[last])}`}
    >
      <line x1={0} x2={width} y1={y(50)} y2={y(50)} stroke="var(--border)" strokeWidth={1} />
      {values.length > 1 && (
        <polyline points={pts} fill="none" stroke="var(--primary)" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
      )}
      <circle cx={x(last)} cy={y(values[last])} r={3} fill="var(--primary)" stroke="var(--bg)" strokeWidth={1.5} />
    </svg>
  );
}
