"use client";
import dynamic from "next/dynamic";
import { useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { toast } from "sonner";
import { api, useApi, type Quote } from "@/lib/api";
import { money, pct } from "@/lib/utils";
import { sizeLongPosition } from "@/lib/position-sizing";
import { DataState, PageHeading, Panel, Stat, Status } from "./common";
import { Button } from "./ui/button";

const EquityChart = dynamic(() => import("./portfolio-charts").then(mod => mod.EquityChart), { ssr: false });
const AllocationChart = dynamic(() => import("./portfolio-charts").then(mod => mod.AllocationChart), { ssr: false });

export function AssetSelect({ name = "symbol", initial = "NIFTY50" }: { name?: string; initial?: string }) {
  const assets = useApi<{ items: Quote[] }>("/markets?limit=30");
  return <label className="field">Instrument<select name={name} defaultValue={initial} key={assets.isSuccess ? "ready" : "loading"}>
    {assets.data?.items.map(row => <option value={row.symbol} key={row.symbol}>{row.symbol} · {row.name}</option>) || <option value={initial}>{initial}</option>}
  </select></label>;
}
function errorMessage(error: unknown) { return error instanceof Error ? error.message : "Could not complete this request."; }
const ratio = (value: number | null | undefined) => value == null ? "—" : pct(value * 100);
const number = (value: number | null | undefined) => value == null ? "—" : value.toLocaleString(undefined, { maximumFractionDigits: 4 });

type Backtest = {
  id: string; currency: string; mode: string; source: string; final_equity: number; equity: { time: string; value: number; benchmark: number }[];
  trades: { time: string; signal_time: string; side: string; price: number; quantity: number; fee: number }[];
  total_return: number; benchmark_return: number; max_drawdown: number; sharpe: number | null; win_rate: number | null; closed_trades: number;
  open_position: boolean; method: string; limitations: string;
};

export function Backtesting() {
  const [running,setRunning] = useState(false);
  const [error,setError] = useState("");
  const [result,setResult] = useState<Backtest>();
  const client = useQueryClient();
  const saved = useApi<{ items: { id: string; symbol: string; strategy: string; total_return: number; mode: string }[] }>("/backtests", "private");
  async function run(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setRunning(true); setError("");
    const fields = Object.fromEntries(new FormData(event.currentTarget));
    const payload = { ...fields, start: fields.start || null, end: fields.end || null };
    try {
      setResult(await api<Backtest>("/backtests", { method: "POST", body: JSON.stringify(payload) }, "private"));
      await client.invalidateQueries({ queryKey: ["private", "/backtests"] });
    } catch (failure) { setError(errorMessage(failure)); } finally { setRunning(false); }
  }
  async function open(id: string) {
    try { setResult(await api<Backtest>("/backtests/" + id, {}, "private")); }
    catch (failure) { toast.error(errorMessage(failure)); }
  }
  return <><PageHeading title="Strategy backtesting" description="Evaluate long-only strategies using next-bar simulated execution." />
    <div className="stack"><Panel title="Backtest configuration"><form className="panel-body form-grid" onSubmit={run}>
      <AssetSelect /><label className="field">Strategy<select name="strategy"><option value="sma">Moving average crossover</option><option value="rsi">RSI</option><option value="macd">MACD</option><option value="bollinger">Bollinger Bands</option></select></label>
      <label className="field">Starting capital (quote currency)<input type="number" min="1" max="1000000000" step="0.01" name="capital" defaultValue="100000" required /></label>
      <label className="field">Start date<input type="date" name="start" /></label><label className="field">End date<input type="date" name="end" /></label>
      <label className="field">Fee (bps)<input type="number" min="0" max="500" step="0.1" name="fee_bps" defaultValue="10" required /></label>
      <label className="field">Slippage (bps)<input type="number" min="0" max="500" step="0.1" name="slippage_bps" defaultValue="5" required /></label>
      <label className="field">History source<select name="simulated"><option value="false">Provider when available</option><option value="true">Simulated</option></select></label>
      <Button type="submit" disabled={running}>{running ? "Running…" : "Run backtest"}</Button>
      {error && <p className="form-error" role="alert">{error}</p>}
    </form></Panel>
    {result && <>
      <div className="grid-stats"><Stat label="Total return" value={ratio(result.total_return)} detail={money(result.final_equity, result.currency) + " final equity"} /><Stat label="Maximum drawdown" value={ratio(result.max_drawdown)} detail="Peak-to-trough" index={1} /><Stat label="Sharpe ratio" value={number(result.sharpe)} detail="Risk-free rate assumed zero" index={2} /><Stat label="Win rate" value={ratio(result.win_rate)} detail={result.closed_trades + " completed positions"} index={3} /></div>
      <Panel title="Strategy equity curve" action={<Status mode={result.mode} />}><EquityChart values={result.equity} currency={result.currency} />
        <div className="panel-body stack muted"><p>{result.source} · Benchmark return {ratio(result.benchmark_return)} · {result.open_position ? "Position open at end" : "No open position at end"}</p><p>{result.method}</p><p>{result.limitations}</p></div>
      </Panel>
      <Panel title="Simulated fills"><DataState empty={!result.trades.length}><div className="table-scroll"><table><thead><tr>{["Signal date","Execution date","Side","Price","Quantity","Fee"].map(title => <th key={title}>{title}</th>)}</tr></thead><tbody>{result.trades.map((trade,index) => <tr key={index}><td>{trade.signal_time}</td><td>{trade.time}</td><td>{trade.side}</td><td>{money(trade.price,result.currency)}</td><td>{number(trade.quantity)}</td><td>{money(trade.fee,result.currency)}</td></tr>)}</tbody></table></div></DataState></Panel>
    </>}
    <Panel title="Saved backtests"><DataState loading={saved.isLoading} error={saved.error} empty={!saved.data?.items.length}>{saved.data?.items.map(row => <div className="market-row" key={row.id}><span><strong>{row.symbol} · {row.strategy.toUpperCase()}</strong> <Status mode={row.mode} /></span><div className="toolbar"><span>{ratio(row.total_return)}</span><Button variant="outline" onClick={() => void open(row.id)}>View result</Button></div></div>)}</DataState></Panel>
    </div>
  </>;
}

type Prediction = {
  mode: string; source: string; currency: string; forecast: number; baseline: number; baseline_mae: number; baseline_rmse: number;
  mae: number; rmse: number; direction: string; accuracy: number; direction_baseline: number; volatility: number; volatility_mae: number;
  anomaly: boolean; anomaly_score: number; train_samples: number; test_samples: number; train_through: string; test_through: string;
  forecast_date_basis: string; features: Record<string, number>; limitations: string;
};
export function AIPage() {
  const [prediction,setPrediction] = useState<Prediction>();
  const [answer,setAnswer] = useState("");
  const [sentiment,setSentiment] = useState<{ label: string; score: number; matched_terms: string[]; method: string }>();
  const [running,setRunning] = useState(false);
  const [error,setError] = useState("");
  async function predict(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setRunning(true); setError("");
    try {
      setPrediction(await api<Prediction>("/ai/predictions", {
        method: "POST", body: JSON.stringify(Object.fromEntries(new FormData(event.currentTarget))),
      }, "private"));
    } catch (failure) { setError(errorMessage(failure)); } finally { setRunning(false); }
  }
  async function ask(event: FormEvent<HTMLFormElement>, mode: "assistant" | "sentiment") {
    event.preventDefault();
    const payload = { method: "POST", body: JSON.stringify(Object.fromEntries(new FormData(event.currentTarget))) };
    try {
      if (mode === "assistant") setAnswer((await api<{ answer: string }>("/ai/assistant", payload)).answer);
      else setSentiment(await api<NonNullable<typeof sentiment>>("/ai/sentiment", payload));
    } catch (failure) { toast.error(errorMessage(failure)); }
  }
  return <><PageHeading title="AI analytics" description="Model evaluation, anomaly detection and explainable market research." />
    <div className="stack">
      <Panel title="Train on historical bars"><form className="panel-body form-grid" onSubmit={predict}><AssetSelect />
        <label className="field">Lookback<select name="days"><option value="365">1 year</option><option value="730">2 years</option><option value="1826">5 years</option></select></label>
        <label className="field">History source<select name="simulated"><option value="false">Provider when available</option><option value="true">Simulated</option></select></label>
        <Button type="submit" disabled={running}>{running ? "Evaluating models…" : "Run analysis"}</Button>{error && <p role="alert" className="form-error">{error}</p>}</form>
      </Panel>
      {prediction && <><div className="grid-stats">
        <Stat label="Next-bar price estimate" value={money(prediction.forecast,prediction.currency)} detail={"Baseline " + money(prediction.baseline,prediction.currency)} />
        <Stat label="Trend classification" value={prediction.direction} detail={"Holdout accuracy " + ratio(prediction.accuracy)} index={1} />
        <Stat label="Volatility forecast" value={ratio(prediction.volatility)} detail="Annualized next-bar estimate" index={2} />
        <Stat label="Anomaly check" value={prediction.anomaly ? "Flagged" : "Within range"} detail={"Isolation score " + number(prediction.anomaly_score)} index={3} />
      </div><Panel title="Chronological holdout" action={<Status mode={prediction.mode} />}>
        <div className="panel-body stack"><div className="metric-list">
          <div><span>Data source / forecast reference date</span><b>{prediction.source} · {prediction.forecast_date_basis}</b></div>
          <div><span>Train / test samples</span><b>{prediction.train_samples} / {prediction.test_samples}</b></div>
          <div><span>Train through / test through</span><b>{prediction.train_through} / {prediction.test_through}</b></div>
          <div><span>Model MAE / baseline MAE</span><b>{number(prediction.mae)} / {number(prediction.baseline_mae)}</b></div>
          <div><span>Model RMSE / baseline RMSE</span><b>{number(prediction.rmse)} / {number(prediction.baseline_rmse)}</b></div>
          <div><span>Majority-class baseline accuracy</span><b>{ratio(prediction.direction_baseline)}</b></div>
          <div><span>Annualized volatility MAE</span><b>{ratio(prediction.volatility_mae)}</b></div>
        </div>
        <h3>Random Forest feature importance</h3><div className="metric-list">{Object.entries(prediction.features).sort((a,b) => b[1]-a[1]).map(([feature,value]) => <div key={feature}><span>{feature.replaceAll("_"," ")}</span><b>{ratio(value)}</b></div>)}</div>
        <p className="muted">{prediction.limitations}</p></div>
      </Panel></>}
      <div className="grid-two">
        <Panel title="Financial assistant"><form className="panel-body stack" onSubmit={event => void ask(event,"assistant")}><label className="field">Ask about a financial concept<textarea name="text" required maxLength={1500} placeholder="How is maximum drawdown calculated?" /></label><Button type="submit">Explain concept</Button>{answer && <p role="status">{answer}</p>}</form></Panel>
        <Panel title="Headline sentiment"><form className="panel-body stack" onSubmit={event => void ask(event,"sentiment")}><label className="field">Headline<textarea name="text" required maxLength={1500} placeholder="Enter a headline to score" /></label><Button type="submit">Analyze sentiment</Button>{sentiment && <div role="status" className="stack"><strong>{sentiment.label} · Score {sentiment.score}</strong><span>Matched terms: {sentiment.matched_terms.join(", ") || "none"}</span><small className="muted">{sentiment.method}</small></div>}</form></Panel>
      </div>
    </div>
  </>;
}

type Risk = { volatility: number; max_drawdown: number; var_95: number | null; observations: number; concentration: number;
  effective_holdings: number; score: number; classification: string; weights: { name: string; value: number }[]; warnings: string[]; method: string };
export function RiskPage() {
  const query = useApi<Risk>("/risk", "private");
  const [size,setSize] = useState<{ quantity: number; exposure: number; riskAmount: number }>();
  const [problem,setProblem] = useState("");
  function calculate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const [capital,percent,entry,stop] = ["capital","risk","entry","stop"].map(key => Number(fields.get(key)));
    setProblem("");
    const estimate = sizeLongPosition(capital, percent, entry, stop);
    if (!estimate) { setProblem("Enter a valid risk budget and a stop below the entry price."); setSize(undefined); return; }
    setSize(estimate);
  }
  const data = query.data;
  return <><PageHeading title="Risk analytics" description="Review simulated portfolio risk and estimate a long position size." />
    <DataState loading={query.isLoading} error={query.error}>{data && <>
      <div className="grid-stats"><Stat label="Portfolio volatility" value={ratio(data.volatility)} detail="Annualized calendar-day returns" /><Stat label="Maximum drawdown" value={ratio(data.max_drawdown)} detail="90-day equity path" index={1} /><Stat label="Historical VaR 95%" value={data.var_95 == null ? "—" : money(data.var_95)} detail={data.observations + " daily observations"} index={2} /><Stat label="Risk score" value={data.score + "/100"} detail={data.classification} index={3} /></div>
      <div className="grid-two">
        <Panel title="Portfolio exposure"><DataState empty={!data.weights.length}><AllocationChart values={data.weights} percent /></DataState><div className="panel-body metric-list"><div><span>Largest equity weight</span><b>{ratio(data.concentration)}</b></div><div><span>Effective holdings</span><b>{data.effective_holdings.toFixed(2)}</b></div></div></Panel>
        <Panel title="Risk score methodology"><div className="panel-body stack"><p>{data.method}</p>{data.warnings.map(item => <p className="down" key={item}>{item}</p>)}</div></Panel>
      </div>
    </>}</DataState>
    <Panel title="Position sizing calculator"><form className="panel-body form-grid" onSubmit={calculate}>
      <label className="field">Capital (INR)<input name="capital" type="number" min=".01" max="1000000000" step=".01" defaultValue="100000" required /></label>
      <label className="field">Modelled risk budget (%)<input name="risk" type="number" min=".01" max="100" step=".01" defaultValue="1" required /></label>
      <label className="field">Entry (INR)<input name="entry" type="number" min=".01" step=".01" required /></label>
      <label className="field">Stop (INR)<input name="stop" type="number" min="0" step=".01" required /></label>
      <Button type="submit">Calculate</Button></form>
      {problem && <p className="panel-body form-error" role="alert">{problem}</p>}{size && <p role="status" className="panel-body">{size.quantity} units · {money(size.exposure)} notional · {money(size.riskAmount)} modelled loss at stop, before fees and gaps</p>}
    </Panel>
  </>;
}
