"use client";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { Download, RefreshCcw } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import { toast } from "sonner";
import { api, download, useApi, type Holding, type Order, type Portfolio, type Quote, type Transaction } from "@/lib/api";
import { money, pct } from "@/lib/utils";
import { ChartCard } from "./chart-card";
import { Change, DataState, PageHeading, Panel, Stat, Status } from "./common";
import { Pagination } from "./market-pages";
import { Button } from "./ui/button";

const AllocationChart = dynamic(() => import("./portfolio-charts").then(module => module.AllocationChart), { ssr: false });
const EquityChart = dynamic(() => import("./portfolio-charts").then(module => module.EquityChart), { ssr: false });
export const handleError = (error: unknown) => toast.error(error instanceof Error ? error.message : "The request failed.");

export function Terminal() {
  const query = useSearchParams();
  const initial = query.get("symbol")?.toUpperCase();
  const [symbol,setSymbol] = useState(initial && /^[A-Z0-9]{1,24}$/.test(initial) ? initial : "RELIANCE");
  const [side,setSide] = useState("buy");
  const [kind,setKind] = useState("market");
  const [working,setWorking] = useState(false);
  const [offset,setOffset] = useState(0);
  const [formError,setFormError] = useState("");
  const orderKey = useRef({ payload: "", key: "" });
  const client = useQueryClient();
  const market = useApi<{ items: Quote[] }>("/markets?limit=30");
  const orders = useApi<{ items: Order[]; total: number }>("/orders?limit=10&offset=" + offset, "private");
  const portfolio = useApi<Portfolio>("/portfolio", "private");
  const price = useApi<{ price: string }>("/paper/" + symbol + "/price", "private");
  async function invalidate() {
    await client.invalidateQueries({ predicate: q => q.queryKey[0] === "private" });
  }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (working) return;
    const form = event.currentTarget;
    const fields = new FormData(form);
    const payload = JSON.stringify({ symbol, side, kind, quantity: fields.get("quantity"), trigger_price: kind === "market" ? null : fields.get("trigger_price") });
    if (orderKey.current.payload !== payload) orderKey.current = { payload, key: crypto.randomUUID() };
    setWorking(true);
    setFormError("");
    try {
      const result = await api<Order>("/orders", { method: "POST", body: payload, headers: { "Idempotency-Key": orderKey.current.key } }, "private");
      orderKey.current = { payload: "", key: "" };
      form.reset();
      setOffset(0);
      toast.success(result.status === "filled" ? "Simulated order filled." : "Simulated order placed.");
      await invalidate();
    } catch (error) {
      setFormError(error instanceof Error ? error.message : "The order could not be placed.");
    } finally {
      setWorking(false);
    }
  }
  async function refresh() {
    try {
      await api("/paper/refresh", { method: "POST" }, "private");
      await invalidate();
      toast.success("Pending executions and alerts checked.");
    } catch (error) { handleError(error); }
  }
  async function cancel(id: string) {
    try {
      await api("/orders/" + id + "/cancel", { method: "POST" }, "private");
      await invalidate();
      toast.success("Order cancelled.");
    } catch (error) { handleError(error); }
  }
  return <>
    <PageHeading title="Paper trading terminal" description="Manage simulated INR orders and review executions." action={<Button variant="outline" onClick={() => void refresh()}><RefreshCcw size={15} /> Refresh executions</Button>} />
    <div className="grid-dashboard">
      <ChartCard key={symbol} symbol={symbol} detailed />
      <Panel title="Order ticket" action={<Status mode="simulated" />}>
        <form className="panel-body stack" onSubmit={submit}>
          <div className="metric-list"><div><span>Available virtual cash</span><b>{portfolio.data ? money(portfolio.data.cash) : "—"}</b></div><div><span>Simulated INR mark</span><b>{price.data ? money(price.data.price) : "—"}</b></div></div>
          <div className="segmented" aria-label="Order side"><button type="button" aria-pressed={side === "buy"} onClick={() => { setSide("buy"); if (kind === "stop_loss" || kind === "take_profit") setKind("market"); }}>Buy</button><button type="button" aria-pressed={side === "sell"} onClick={() => setSide("sell")}>Sell</button></div>
          <label className="field">Instrument<select value={symbol} onChange={event => setSymbol(event.target.value)}>{market.data?.items.filter(item => item.kind !== "index").map(item => <option value={item.symbol} key={item.symbol}>{item.symbol} · {item.name}</option>)}{!market.data?.items.some(item => item.symbol === symbol && item.kind !== "index") && <option value={symbol}>{symbol}</option>}</select></label>
          <label className="field">Order type<select value={kind} onChange={e => setKind(e.target.value)}><option value="market">Market</option><option value="limit">Limit</option>{side === "sell" && <><option value="stop_loss">Stop-loss</option><option value="take_profit">Take-profit</option></>}</select></label>
          <label className="field">Quantity<input name="quantity" type="number" step="0.00000001" min="0.00000001" max="100000" required placeholder="0" /></label>
          {kind !== "market" && <label className="field">Trigger price (INR)<input name="trigger_price" type="number" step="0.00000001" min="0.00000001" max="100000000" required /></label>}
          {formError && <p role="alert" className="form-error">{formError}</p>}
          <Button type="submit" disabled={working}>{working ? "Submitting…" : (side === "buy" ? "Submit simulated buy" : "Submit simulated sell")}</Button>
          <p className="muted"><small>Fees are 0.03% per fill, bounded by ₹0.01 and ₹20. Pending orders are checked against available cash or holdings at execution. Configure slippage in <Link className="text-link" href="/settings">Settings</Link>.</small></p>
        </form>
      </Panel>
    </div>
    <Panel title="Orders" action={<Link className="text-link" href="/transactions">Execution history</Link>}>
      <DataState loading={orders.isLoading} error={orders.error} empty={!orders.data?.items.length} retry={() => void orders.refetch()}>
        <div className="table-scroll"><table><thead><tr>{["Asset","Side","Type","Quantity","Trigger","Fill price","Fee","Status","Created","Action"].map(item => <th key={item}>{item}</th>)}</tr></thead>
          <tbody>{orders.data?.items.map(row => <tr key={row.id}><td><Link href={"/stocks/" + row.symbol}>{row.symbol}</Link></td><td className={row.side === "buy" ? "up" : "down"}>{row.side}</td><td>{row.kind.replaceAll("_", " ")}</td><td>{Number(row.quantity)}</td><td>{row.trigger_price === null ? "—" : money(row.trigger_price)}</td><td>{row.execution_price === null ? "—" : money(row.execution_price)}</td><td>{money(row.fee)}</td><td><span className={"pill " + (row.status === "filled" ? "pill-green" : "")}>{row.status}</span></td><td>{new Date(row.created_at).toLocaleString()}</td><td>{row.status === "pending" && <Button variant="outline" onClick={() => void cancel(row.id)}>Cancel</Button>}</td></tr>)}</tbody>
        </table></div>
      </DataState>
      <Pagination offset={offset} size={10} total={orders.data?.total || 0} setOffset={setOffset} />
    </Panel>
  </>;
}

export function HoldingsTable({ holdings }: { holdings: Holding[] }) {
  return <div className="table-scroll"><table><thead><tr>{["Asset","Sector","Quantity","Average cost","Mark","Value","P&L","Return"].map(item => <th key={item}>{item}</th>)}</tr></thead><tbody>
    {holdings.map(row => <tr key={row.symbol}><td><Link className="text-link" href={"/stocks/" + row.symbol}>{row.symbol}</Link><small className="muted block">{row.name}</small></td><td>{row.sector}</td><td>{Number(row.quantity)}</td><td>{money(row.average_price)}</td><td>{money(row.price)}</td><td>{money(row.value)}</td><td className={Number(row.pnl) < 0 ? "down" : "up"}>{money(row.pnl)}</td><td><Change value={row.return_pct} /></td></tr>)}
  </tbody></table></div>;
}

export function PortfolioPage() {
  const [days,setDays] = useState(30);
  const query = useApi<Portfolio>("/portfolio?days=" + days, "private");
  const data = query.data;
  const rankings = [...(data?.holdings || [])].sort((a,b) => b.return_pct - a.return_pct);
  return <>
    <PageHeading title="Portfolio" description="Daily marks, holdings and performance of your simulated INR portfolio." action={<Button variant="outline" onClick={() => void download("/reports/portfolio?format=csv", "portfolio.csv").catch(handleError)}><Download size={16} /> Export CSV</Button>} />
    <DataState loading={query.isLoading} error={query.error} retry={() => void query.refetch()}>
      {data && <>
        <div className="grid-stats"><Stat label="Portfolio value" value={money(data.equity)} detail={<Change value={data.return_pct} />} /><Stat label="Day P&L" value={money(data.daily_pnl)} detail="Prior daily mark" index={1} /><Stat label="Realized P&L" value={money(data.realized_pnl)} detail="Closed positions" index={2} /><Stat label="Unrealized P&L" value={money(data.unrealized_pnl)} detail="Open positions" index={3} /></div>
        <div className="grid-dashboard">
          <Panel title="Performance vs. Nifty 50" action={<div className="segmented">{[7,30,90,365].map(value => <button key={value} onClick={() => setDays(value)} aria-pressed={value === days}>{value}D</button>)}</div>}><EquityChart values={data.performance} /><p className="chart-footer">Simulation · Nifty 50 rebased to the starting equity of this view</p></Panel>
          <Panel title="Asset allocation"><AllocationChart values={data.allocation} /></Panel>
        </div>
        <div className="grid-two">
          <Panel title="Sector allocation"><div className="panel-body metric-list">{data.sectors.map(row => <div key={row.name}><span>{row.name}</span><b>{money(row.value)}</b></div>)}{!data.sectors.length && <p className="muted">No holdings to classify.</p>}</div></Panel>
          <Panel title="Portfolio insights"><div className="panel-body metric-list"><div><span>Lifetime total P&L</span><b>{money(data.pnl)}</b></div><div><span>Best holding</span><b>{rankings[0] ? rankings[0].symbol + " " + pct(rankings[0].return_pct) : "—"}</b></div><div><span>Worst holding</span><b>{rankings.at(-1) ? rankings.at(-1)!.symbol + " " + pct(rankings.at(-1)!.return_pct) : "—"}</b></div><div><span>Effective holdings</span><b>{data.effective_holdings.toFixed(2)}</b></div></div></Panel>
        </div>
        <Panel title="Holdings"><DataState empty={!data.holdings.length}><HoldingsTable holdings={data.holdings} /></DataState></Panel>
      </>}
    </DataState>
  </>;
}

export function TransactionsPage() {
  const [offset,setOffset] = useState(0);
  const query = useApi<{ items: Transaction[]; total: number }>("/transactions?limit=15&offset=" + offset, "private");
  return <><PageHeading title="Transaction history" description="Cash movements and fees for filled simulated trades." action={<Button variant="outline" onClick={() => void download("/reports/transactions?format=csv", "transactions.csv").catch(handleError)}><Download size={16} /> Export CSV</Button>} />
    <Panel title="Paper ledger"><DataState loading={query.isLoading} error={query.error} empty={!query.data?.items.length}><div className="table-scroll"><table><thead><tr>{["Time","Asset","Side","Quantity","Fill price","Fee","Cash movement"].map(item => <th key={item}>{item}</th>)}</tr></thead><tbody>
      {query.data?.items.map(row => <tr key={row.id}><td>{new Date(row.created_at).toLocaleString()}</td><td>{row.symbol}</td><td>{row.kind}</td><td>{Number(row.quantity)}</td><td>{money(row.price)}</td><td>{money(row.fee)}</td><td className={Number(row.amount) < 0 ? "down" : "up"}>{money(row.amount)}</td></tr>)}
    </tbody></table></div></DataState><Pagination offset={offset} size={15} total={query.data?.total || 0} setOffset={setOffset} /></Panel>
  </>;
}
