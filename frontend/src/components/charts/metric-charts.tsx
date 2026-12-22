type BarItem = {
  label: string;
  value: number | null | undefined;
};

type LinePoint = {
  label: string;
  strategy?: number;
  buy_hold?: number;
  momentum?: number;
};

export function AccuracyBars({ items }: { items: BarItem[] }) {
  return (
    <div className="space-y-3">
      {items.map((item) => {
        const width = item.value == null ? 0 : Math.max(0, Math.min(100, item.value * 100));
        return (
          <div key={item.label} className="space-y-1">
            <div className="flex items-center justify-between text-sm">
              <span>{item.label}</span>
              <span className="tabular text-muted-foreground">{item.value == null ? "—" : `${(item.value * 100).toFixed(1)}%`}</span>
            </div>
            <div className="h-2 rounded-full bg-muted">
              <div className="h-2 rounded-full bg-primary" style={{ width: `${width}%` }} />
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function CalibrationBars({
  buckets,
}: {
  buckets: Array<{ bucket: string; accuracy?: number | null; mean_confidence?: number | null; count?: number }>;
}) {
  if (buckets.length === 0) {
    return <p className="text-sm text-muted-foreground">Calibration buckets appear after evaluated predictions.</p>;
  }
  return (
    <div className="grid gap-3 sm:grid-cols-5">
      {buckets.map((bucket) => {
        const accuracy = bucket.accuracy == null ? 0 : bucket.accuracy * 100;
        const confidence = bucket.mean_confidence == null ? 0 : bucket.mean_confidence * 100;
        return (
          <div key={bucket.bucket} className="rounded-md border px-2 py-3 text-center">
            <div className="mx-auto flex h-24 items-end justify-center gap-1">
              <div className="w-3 rounded-t bg-primary" style={{ height: `${bucket.count ? Math.max(8, accuracy) : 4}%` }} title="Accuracy" />
              <div className="w-3 rounded-t bg-muted-foreground/50" style={{ height: `${bucket.count ? Math.max(8, confidence) : 4}%` }} title="Confidence" />
            </div>
            <p className="mt-2 text-xs font-medium">{bucket.bucket}</p>
            <p className="text-[11px] text-muted-foreground">{bucket.count ?? 0} samples</p>
          </div>
        );
      })}
    </div>
  );
}

export function PerformanceLines({ points }: { points: LinePoint[] }) {
  if (points.length === 0) {
    return <p className="text-sm text-muted-foreground">Historical strategy returns appear after evaluations are stored.</p>;
  }
  const width = 640;
  const height = 220;
  const values = points.flatMap((point) => [point.strategy ?? 0, point.buy_hold ?? 0, point.momentum ?? 0]);
  const min = Math.min(...values, 0);
  const max = Math.max(...values, 0);
  const span = max - min || 1;
  const x = (index: number) => (points.length === 1 ? width / 2 : (index / (points.length - 1)) * (width - 24) + 12);
  const y = (value: number) => height - 16 - ((value - min) / span) * (height - 32);
  const path = (key: "strategy" | "buy_hold" | "momentum") =>
    points.map((point, index) => `${index === 0 ? "M" : "L"} ${x(index)} ${y(point[key] ?? 0)}`).join(" ");
  const markers = (key: "strategy" | "buy_hold" | "momentum", className: string) =>
    points.map((point, index) => (
      <circle key={`${key}-${index}`} cx={x(index)} cy={y(point[key] ?? 0)} r="3.5" fill="currentColor" className={className} />
    ));

  return (
    <div className="space-y-2">
      <svg viewBox={`0 0 ${width} ${height}`} className="h-56 w-full text-foreground">
        <line x1="12" x2={width - 12} y1={y(0)} y2={y(0)} stroke="currentColor" className="text-border" strokeWidth="1" />
        <path d={path("strategy")} fill="none" stroke="currentColor" className="text-primary" strokeWidth="2" />
        <path d={path("buy_hold")} fill="none" stroke="currentColor" className="text-muted-foreground" strokeWidth="2" />
        <path d={path("momentum")} fill="none" stroke="currentColor" className="text-chart-4" strokeWidth="2" />
        {markers("strategy", "text-primary")}
        {markers("buy_hold", "text-muted-foreground")}
        {markers("momentum", "text-chart-4")}
      </svg>
      <div className="flex flex-wrap gap-3 text-xs text-muted-foreground">
        <span>Strategy</span>
        <span>Buy and hold</span>
        <span>Momentum</span>
      </div>
    </div>
  );
}
