import type { ReactNode } from "react";

import { EmptyState } from "@/components/states/empty-state";
import { ErrorState } from "@/components/states/error-state";
import { LoadingState } from "@/components/states/loading-state";

export function ResourceState<T>({
  loading,
  error,
  data,
  onRetry,
  empty,
  isEmpty,
  loadingLabel,
  children,
}: {
  loading: boolean;
  error: string | null;
  data: T | null;
  onRetry?: () => void;
  empty?: { title: string; detail?: string };
  isEmpty?: (data: T) => boolean;
  loadingLabel?: string;
  children: (data: T) => ReactNode;
}) {
  if (loading) {
    return <LoadingState label={loadingLabel} />;
  }
  if (error) {
    return <ErrorState detail={error} onRetry={onRetry} />;
  }
  if (!data || (isEmpty && isEmpty(data))) {
    return <EmptyState title={empty?.title ?? "No data available"} detail={empty?.detail} />;
  }
  return <>{children(data)}</>;
}
