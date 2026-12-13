"use client";
import { useEffect, useRef } from "react";
import { AreaSeries, CandlestickSeries, ColorType, HistogramSeries, LineSeries, createChart, type Time } from "lightweight-charts";
import type { Candle } from "@/lib/api";

export type ChartMode = "area" | "line" | "candle";
export default function MarketChart({ candles, compare, mode = "area", volume = false, overlays = [], theme = "dark" }: {
  candles: Candle[]; compare?: Candle[]; mode?: ChartMode; volume?: boolean; overlays?: { name: string; values: (number | null)[]; color: string }[]; theme?: string;
}) {
  const host = useRef<HTMLDivElement>(null);
  const caption = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!host.current || !candles.length) return;
    const light = theme === "light";
    const text = light ? "#5d6c81" : "#8291a9";
    const grid = light ? "#e8edf4" : "#1c2a3e";
    const chart = createChart(host.current, {
      autoSize: true, layout: { background: { type: ColorType.Solid, color: "transparent" }, textColor: text, attributionLogo: true },
      grid: { vertLines: { color: "transparent" }, horzLines: { color: grid } },
      timeScale: { borderColor: grid, fixLeftEdge: true }, rightPriceScale: { borderColor: grid, scaleMargins: { top: .14, bottom: volume ? .29 : .16 } },
      crosshair: { vertLine: { color: text }, horzLine: { color: text } },
    });
    const base = candles[0].close;
    const normalized = (value: number) => compare?.length ? (value / base - 1) * 100 : value;
    const precision = compare?.length ? 2 : base < 2 ? 5 : 2;
    const priceFormat = { type: "price" as const, precision, minMove: 10 ** -precision };
    const series = mode === "candle"
      ? chart.addSeries(CandlestickSeries, { priceFormat, upColor: "#19c99a", downColor: "#fb697d", borderVisible: false, wickUpColor: "#19c99a", wickDownColor: "#fb697d" })
      : mode === "line"
        ? chart.addSeries(LineSeries, { priceFormat, color: "#23cfa1", lineWidth: 2 })
        : chart.addSeries(AreaSeries, { priceFormat, lineColor: "#25cfa2", lineWidth: 2, topColor: "rgba(28,202,153,.24)", bottomColor: "rgba(28,202,153,.012)" });
    series.setData(candles.map(({ time, open, high, low, close }) => mode === "candle"
      ? { time: time as Time, open: normalized(open), high: normalized(high), low: normalized(low), close: normalized(close) }
      : { time: time as Time, value: normalized(close) }));
    if (volume && candles.some(item => item.volume !== null)) {
      const bars = chart.addSeries(HistogramSeries, { priceScaleId: "", priceFormat: { type: "volume" }, lastValueVisible: false, priceLineVisible: false });
      bars.priceScale().applyOptions({ scaleMargins: { top: .81, bottom: 0 } });
      bars.setData(candles.filter(item => item.volume !== null).map(item => ({
        time: item.time as Time, value: item.volume!, color: item.close >= item.open ? "#20b99469" : "#eb61746b",
      })));
    }
    if (compare?.length) {
      const rebasing = compare[0].close;
      const comparison = chart.addSeries(LineSeries, { color: "#a594ff", lineWidth: 2, priceLineVisible: false, priceFormat });
      comparison.setData(compare.map(item => ({ time: item.time as Time, value: (item.close / rebasing - 1) * 100 })));
    }
    for (const overlay of overlays) {
      const line = chart.addSeries(LineSeries, { color: overlay.color, lineWidth: 1, title: overlay.name, priceLineVisible: false, lastValueVisible: false });
      line.setData(candles.flatMap((item, index) => {
        const value = overlay.values[index];
        return value != null ? [{ time: item.time as Time, value: normalized(value) }] : [];
      }));
    }
    const byDate = new Map(candles.map(item => [item.time, item]));
    chart.subscribeCrosshairMove(({ time }) => {
      const key = typeof time === "object" ? [time.year, String(time.month).padStart(2, "0"), String(time.day).padStart(2, "0")].join("-")
        : typeof time === "number" ? new Date(time * 1000).toISOString().slice(0, 10) : time;
      const candle = key ? byDate.get(key) : undefined;
      if (caption.current) caption.current.textContent = candle
        ? candle.time + "  O " + candle.open.toFixed(precision) + "  H " + candle.high.toFixed(precision) + "  L " + candle.low.toFixed(precision) + "  C " + candle.close.toFixed(precision)
        : compare?.length ? "Percentage return from the first common session" : "";
    });
    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [candles, compare, mode, volume, overlays, theme]);
  return <div className="chart-plot"><div ref={caption} className="chart-tooltip" /><div ref={host} className="chart-host" role="img" aria-label="Interactive historical financial chart. Use the data table for accessible values." /></div>;
}
