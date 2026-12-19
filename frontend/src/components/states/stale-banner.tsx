export function StaleBanner({
  timestamp,
  detail = "The latest available timestamp is older than the freshness window.",
}: {
  timestamp?: string | null;
  detail?: string;
}) {
  return (
    <div className="rounded-lg border border-primary/30 bg-primary/10 px-3 py-2 text-sm">
      <p className="font-medium text-primary">Stale data</p>
      <p className="text-muted-foreground">
        {detail}
        {timestamp ? ` Last timestamp: ${timestamp}.` : ""}
      </p>
    </div>
  );
}
