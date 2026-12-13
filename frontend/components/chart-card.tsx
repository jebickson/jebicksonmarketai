"use client";
import dynamic from "next/dynamic";
import { CandlestickChart, ChartArea, ChartNoAxesCombined, Maximize, Minimize } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useApi, useWorkspace, type History, type Quote } from "@/lib/api";
import { money } from "@/lib/utils";
import { Change, DataState, Status } from "./common";
import type { ChartMode } from "./market-chart";

const MarketChart = dynamic(() => import("./market-chart"), { ssr: false, loading: () => <div className="chart-host skeleton" /> });
const StudyChart = dynamic(() => import("./portfolio-charts").then(mod => mod.StudyChart), { ssr: false });
const ranges = [["1W", 7], ["1M", 30], ["3M", 90], ["6M", 180], ["1Y", 365]] as const;
const styles = [["area", "Area chart", ChartArea], ["line", "Line chart", ChartNoAxesCombined], ["candle", "Candlestick chart", CandlestickChart]] as const;
const overlaysList = [["sma", "SMA 20", "#f3b96c"], ["ema", "EMA 20", "#b9a5ff"], ["bollinger_upper", "Bollinger upper", "#6ebdf1"],
  ["bollinger_lower", "Bollinger lower", "#6ebdf1"], ["vwap", "VWAP", "#e994d8"], ["support", "Support", "#7cce95"],
  ["resistance", "Resistance", "#f58b99"]] as const;
const studyKeys = ["rsi", "macd", "macd_signal", "atr", "sma", "ema", "bollinger_upper", "bollinger_lower", "vwap", "support", "resistance"] as const;
type IndicatorData = { time: string[]; mode: string; source: string } & Record<(typeof studyKeys)[number], (number | null)[]>;

export function ChartCard({ symbol, detailed = false, name, landing = false }: { symbol: string; detailed?: boolean; name?: string; landing?: boolean }) {
  const [days, setDays] = useState(90);
  const [mode, setMode] = useState<ChartMode>(detailed ? "candle" : "area");
  const [volume, setVolume] = useState(detailed);
  const [compare, setCompare] = useState("");
  const [indicator, setIndicator] = useState("");
  const [oscillator, setOscillator] = useState<"" | "rsi" | "macd" | "atr">("");
  const [full, setFull] = useState(false);
  const root = useRef<HTMLElement>(null);
  const theme = useWorkspace(s => s.theme);
  const quote = useApi<Quote>("/markets/" + symbol + "/quote");
  const history = useApi<History>("/markets/" + symbol + "/history?days=" + days);
  const comparison = useApi<History>("/markets/" + compare + "/history?days=" + days, "public", Boolean(compare));
  const assets = useApi<{ items: Quote[] }>("/markets?limit=30", "public", detailed);
  const studies = useApi<IndicatorData>("/markets/" + symbol + "/indicators?days=" + Math.max(days, 90), "public", detailed);
  useEffect(() => {
    const listener = () => setFull(document.fullscreenElement === root.current);
    document.addEventListener("fullscreenchange", listener);
    return () => document.removeEventListener("fullscreenchange", listener);
  }, []);
  const [series, second] = useMemo(() => {
    const base = history.data?.candles ?? [];
    if (!comparison.data?.candles.length) return [base, undefined] as const;
    const compareDates = new Set(comparison.data.candles.map(bar => bar.time));
    const firstDates = new Set(base.map(bar => bar.time));
    return [base.filter(bar => compareDates.has(bar.time)), comparison.data.candles.filter(bar => firstDates.has(bar.time))] as const;
  }, [history.data, comparison.data]);
  const overlay = useMemo(() => {
    const selected = overlaysList.filter(([key]) => key === indicator || (indicator === "bollinger_upper" && key === "bollinger_lower"));
    if (!selected.length || !studies.data || studies.data.mode !== history.data?.mode) return [];
    const byDate = new Map(studies.data.time.map((time, index) => [time, index]));
    return selected.map(([key, label, color]) => ({
      name: label, color, values: series.map(bar => studies.data?.[key]?.[byDate.get(bar.time) ?? -1] ?? null),
    }));
  }, [studies.data, series, indicator, history.data?.mode]);
  async function toggleFullscreen() {
    if (document.fullscreenElement) await document.exitFullscreen();
    else if (root.current?.requestFullscreen) await root.current.requestFullscreen();
  }
  const latest = series.at(-1);
  const source = history.data;
  const activeQuote = !landing ? quote.data : undefined;
  const headlinePrice = activeQuote?.price ?? latest?.close;
  return <section className="panel chart-card" ref={root}>
    <div className="chart-header"><div><div className="chart-title"><h2>{name || quote.data?.name || symbol}</h2>{activeQuote && <Status mode={activeQuote.mode} stale={activeQuote.stale} />}</div>
      <div className="chart-price"><strong>{headlinePrice == null ? "—" : money(headlinePrice, activeQuote?.currency || source?.currency)}</strong>
        {activeQuote && <Change value={activeQuote.change} />}</div>
    </div><div className="toolbar">
      <div className="segmented" aria-label="Historical range">{ranges.map(([label, value]) => <button key={label} onClick={() => setDays(value)} aria-pressed={days === value}>{label}</button>)}</div>
      {detailed && <><div className="segmented">{styles.map(([value, label, Icon]) => <button key={value} onClick={() => setMode(value)} aria-pressed={mode === value} aria-label={label} title={label}><Icon size={16}/></button>)}</div><button className="icon-button" onClick={() => void toggleFullscreen().catch(() => setFull(false))} aria-label={full ? "Exit fullscreen" : "Fullscreen chart"}>{full ? <Minimize size={17} /> : <Maximize size={17} />}</button></>}
    </div></div>
    {detailed && <div className="toolbar panel-body">
      <label className="field">Compare<select value={compare} onChange={e => setCompare(e.target.value)}><option value="">No comparison</option>{assets.data?.items.filter(item => item.symbol !== symbol).map(item => <option key={item.symbol}>{item.symbol}</option>)}</select></label>
      <label className="field">Overlay<select value={indicator} onChange={e => setIndicator(e.target.value)}><option value="">No overlay</option>{overlaysList.filter(([key]) => key !== "bollinger_lower").map(([key, label]) => <option key={key} value={key}>{key === "bollinger_upper" ? "Bollinger Bands" : label}</option>)}</select></label>
      <label className="field">Lower study<select value={oscillator} onChange={e => setOscillator(e.target.value as typeof oscillator)}><option value="">None</option><option value="rsi">RSI</option><option value="macd">MACD</option><option value="atr">ATR</option></select></label>
      <label className="field"><span>Volume</span><input type="checkbox" checked={volume} onChange={e => setVolume(e.target.checked)} /></label>
    </div>}
    <DataState loading={history.isLoading || Boolean(compare && comparison.isLoading)} error={history.error || comparison.error} empty={!series.length} retry={() => { void history.refetch(); if (compare) void comparison.refetch(); }}>
      <MarketChart candles={series} compare={second} mode={mode} volume={volume} overlays={overlay} theme={theme} />
    </DataState>
    {oscillator && studies.data && studies.data.mode === source?.mode && <StudyChart title={oscillator.toUpperCase()}
      values={studies.data.time.flatMap((time,index) => time >= (series[0]?.time || "") && time <= (latest?.time || "") ?
        [{ time, value: studies.data?.[oscillator]?.[index] ?? null, signal: studies.data?.macd_signal[index] }] : [])} secondary={oscillator === "macd"} />}
    {compare && comparison.data && <div className="chart-footer"><span>{compare} · {comparison.data.source}</span><Status mode={comparison.data.mode} /></div>}
    {indicator === "vwap" && overlay[0]?.values.every(value => value === null) && <div className="chart-footer">VWAP is unavailable for this range.</div>}
    <div className="chart-footer"><span>{source?.source || "Historical bars"}{latest && " · Through " + latest.time + " UTC"}</span><span className="toolbar">{source && <Status mode={source.mode} />}{symbol} · {source?.currency || "—"}</span></div>
    {detailed && source && <details className="data-disclosure"><summary>Historical data and indicator values</summary>
      {studies.data && <div className="metric-list">
        {studyKeys.map(key => <div key={key}><span>{key.toUpperCase().replaceAll("_", " ")}</span><b>{studies.data?.[key]?.at(-1)?.toFixed(3) ?? "Unavailable"}</b></div>)}
      </div>}
      <div className="table-scroll"><table><thead><tr>{["Date UTC","Open","High","Low","Close","Volume"].map(key => <th key={key}>{key}</th>)}</tr></thead><tbody>{[...series].reverse().map(row => <tr key={row.time}><td>{row.time}</td><td>{row.open}</td><td>{row.high}</td><td>{row.low}</td><td>{row.close}</td><td>{row.volume ?? "—"}</td></tr>)}</tbody></table></div>
    </details>}
  </section>;
}
