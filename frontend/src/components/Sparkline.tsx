interface Props {
  data: number[];
  width?: number;
  height?: number;
}

export function Sparkline({ data, width = 72, height = 24 }: Props) {
  const clean = data.filter((v) => Number.isFinite(v) && v > 0);
  if (clean.length < 2) return null;
  const min = Math.min(...clean);
  const range = Math.max(...clean) - min || 1;
  const pad = 2;
  const points = clean
    .map((v, i) => {
      const x = (i / (clean.length - 1)) * width;
      const y = height - pad - ((v - min) / range) * (height - pad * 2);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
  const up = clean[clean.length - 1] >= clean[0];
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} aria-hidden>
      <polyline
        fill="none"
        stroke={up ? "var(--mantine-color-teal-5)" : "var(--mantine-color-red-5)"}
        strokeWidth={1.6}
        strokeLinecap="round"
        strokeLinejoin="round"
        points={points}
      />
    </svg>
  );
}
