"use client";

import { CandlestickSeries, createChart, type IChartApi } from "lightweight-charts";
import { useEffect, useRef } from "react";

export type CandlePoint = {
  time: string;
  open: number;
  high: number;
  low: number;
  close: number;
};

type PriceChartProps = {
  data?: CandlePoint[];
  emptyLabel?: string;
};

export function PriceChart({ data = [], emptyLabel = "No complete candles are available for this symbol." }: PriceChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);

  useEffect(() => {
    if (!containerRef.current) {
      return;
    }

    const chart = createChart(containerRef.current, {
      width: containerRef.current.clientWidth,
      height: 340,
      layout: {
        background: { color: "transparent" },
        textColor: "#9aa3b2",
      },
      grid: {
        vertLines: { color: "rgba(255,255,255,0.04)" },
        horzLines: { color: "rgba(255,255,255,0.04)" },
      },
      rightPriceScale: { borderVisible: false },
      timeScale: { borderVisible: false },
    });

    const series = chart.addSeries(CandlestickSeries, {
      upColor: "#3d9a6a",
      downColor: "#c45c5c",
      borderVisible: false,
      wickUpColor: "#3d9a6a",
      wickDownColor: "#c45c5c",
    });

    if (data.length > 0) {
      series.setData(data);
      chart.timeScale().fitContent();
    }

    chartRef.current = chart;

    const resizeObserver = new ResizeObserver(() => {
      if (containerRef.current) {
        chart.applyOptions({ width: containerRef.current.clientWidth });
      }
    });
    resizeObserver.observe(containerRef.current);

    return () => {
      resizeObserver.disconnect();
      chart.remove();
      chartRef.current = null;
    };
  }, [data]);

  return (
    <div className="relative">
      <div ref={containerRef} className="h-[340px] w-full" />
      {data.length === 0 ? (
        <p className="absolute inset-0 flex items-center justify-center text-sm text-muted-foreground">{emptyLabel}</p>
      ) : null}
    </div>
  );
}
