"use client";
import Link from "next/link";
import { ArrowRight, ArrowUpRight, CandlestickChart, Clock3 } from "lucide-react";
import { useApi, type Portfolio, type Quote } from "@/lib/api";
import { money, pct } from "@/lib/utils";
import { AssetCell, Change, DataState, PageHeading, Panel, QuoteTable, Stat, Status } from "./common";
import { ChartCard } from "./chart-card";

export function Dashboard() {
  const portfolio = useApi<Portfolio>("/portfolio", "private");
  const market = useApi<{ items: Quote[] }>("/markets?limit=30");
  const sessions = useApi<{ sessions: { name: string; open: boolean; timezone: string; basis: string }[] }>("/markets/status");
  const data = portfolio.data;
  const movers = [...(market.data?.items.filter(row => row.kind === "stock") || [])].sort((a, b) => (b.change ?? -Infinity) - (a.change ?? -Infinity));
  const leaders = movers.slice(0, 4);
  const marketTable = ["RELIANCE", "TCS", "INFY", "HDFCBANK", "NVDA"].flatMap(symbol => market.data?.items.filter(q => q.symbol === symbol) || []);
  return <>
    <PageHeading title="Market overview" description="Your markets, research and paper portfolio in one workspace." action={<div className="heading-actions"><Status mode="paper trading" /><Link className="button button-primary" href="/terminal"><CandlestickChart size={16} /> Place a paper trade</Link></div>} />
    <DataState loading={portfolio.isLoading} error={portfolio.error} retry={() => void portfolio.refetch()}>
      <div className="grid-stats">
        <Stat label="Portfolio value" value={data ? money(data.equity) : "—"} detail={<>{data ? <Change value={data.return_pct} /> : "—"} since inception</>} />
        <Stat label="Day P&L" value={<span className={Number(data?.daily_pnl) < 0 ? "down" : "up"}>{data ? money(data.daily_pnl) : "—"}</span>} detail="Versus prior daily mark" index={1} />
        <Stat label="Available cash" value={data ? money(data.cash) : "—"} detail="Virtual INR balance" index={2} />
        <Stat label="Open positions" value={data ? data.holdings.length : "—"} detail={data ? money(data.invested) + " marked value" : "—"} index={3} />
      </div>
    </DataState>
    <div className="grid-dashboard">
      <ChartCard symbol="NIFTY50" name="Nifty 50 overview" />
      <Panel title="Market leaders" action={<Link href="/markets" className="text-link toolbar">Markets <ArrowUpRight size={13} /></Link>}>
        <DataState loading={market.isLoading} error={market.error} empty={!leaders.length}>{leaders.map(row => <div className="market-row" key={row.symbol}>
          <AssetCell quote={row} /><div className="value"><strong>{money(row.price, row.currency)}</strong><small><Change value={row.change} /> · {row.mode}</small></div>
        </div>)}</DataState>
        <div className="chart-footer"><span>Ranked by snapshot change</span>{leaders.some(item => item.mode === "simulated") && <Status mode="includes simulated" />}</div>
      </Panel>
    </div>
    <div className="grid-dashboard">
      <Panel title="Market snapshot" action={<Link href="/markets" className="text-link toolbar">All markets <ArrowRight size={14} /></Link>}>
        <DataState loading={market.isLoading} error={market.error} empty={!marketTable.length}><QuoteTable items={marketTable} /></DataState>
      </Panel>
      <Panel title="Trading sessions" action={<Clock3 size={16} className="muted" />}>
        <DataState loading={sessions.isLoading} error={sessions.error}>{sessions.data?.sessions.map(row => <div className="market-row" key={row.name}><span><strong>{row.name}</strong><small className="muted block">{row.timezone}</small></span><span className={"pill " + (row.open ? "pill-green" : "")}><span className="dot" />{row.open ? "Open" : "Closed"}</span></div>)}</DataState>
        <div className="chart-footer">Regular-hours estimates exclude exchange holidays.</div>
      </Panel>
    </div>
    <p className="muted"><small>Paper portfolio return {pct(data?.return_pct || 0)} uses simulated marks. Quotes show their individual source and data mode.</small></p>
  </>;
}
