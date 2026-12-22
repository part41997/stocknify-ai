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

    const dark = document.documentElement.classList.contains("dark");
    const chart = createChart(containerRef.current, {
      width: containerRef.current.clientWidth,
      height: 340,
      layout: {
        background: { color: "transparent" },
        textColor: dark ? "#9aa3b2" : "#5b6472",
      },
      grid: {
        vertLines: { color: dark ? "rgba(255,255,255,0.04)" : "rgba(15,23,42,0.08)" },
        horzLines: { color: dark ? "rgba(255,255,255,0.04)" : "rgba(15,23,42,0.08)" },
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

    const themeObserver = new MutationObserver(() => {
      const nextDark = document.documentElement.classList.contains("dark");
      chart.applyOptions({
        layout: {
          background: { color: "transparent" },
          textColor: nextDark ? "#9aa3b2" : "#5b6472",
        },
        grid: {
          vertLines: { color: nextDark ? "rgba(255,255,255,0.04)" : "rgba(15,23,42,0.08)" },
          horzLines: { color: nextDark ? "rgba(255,255,255,0.04)" : "rgba(15,23,42,0.08)" },
        },
      });
    });
    themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });

    return () => {
      resizeObserver.disconnect();
      themeObserver.disconnect();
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
