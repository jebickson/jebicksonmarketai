"use client";
import Link from "next/link";
import { BookmarkPlus, CandlestickChart, Download, Search } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { api, download, useApi, type Quote } from "@/lib/api";
import { money, pct } from "@/lib/utils";
import { Change, DataState, PageHeading, Panel, QuoteTable, Stat, Status } from "./common";
import { ChartCard } from "./chart-card";
import { Button } from "./ui/button";

function showError(error: unknown) { toast.error(error instanceof Error ? error.message : "Request failed."); }

export function MarketPage({ kind = "" }: { kind?: string }) {
  const [query, setQuery] = useState("");
  const [term, setTerm] = useState("");
  const [category, setCategory] = useState(kind);
  const [offset, setOffset] = useState(0);
  useEffect(() => {
    const id = setTimeout(() => { setTerm(query.trim()); setOffset(0); }, 250);
    return () => clearTimeout(id);
  }, [query]);
  const path = "/markets?" + new URLSearchParams({ q: term, offset: String(offset), limit: "12", ...(category ? { kind: category } : {}) });
  const data = useApi<{ items: Quote[]; total: number }>(path);
  const full = useApi<{ items: Quote[] }>("/markets?limit=30");
  const items = (full.data?.items || []).filter(q => (!category || q.kind === category) && q.change !== null);
  const sorted = [...items].sort((a,b) => (b.change || 0) - (a.change || 0));
  const best = sorted.find(row => (row.change || 0) > 0);
  const worst = sorted.findLast(row => (row.change || 0) < 0);
  const title = kind === "crypto" ? "Cryptocurrency markets" : kind === "forex" ? "Forex markets" : "Live markets";
  return <>
    <PageHeading title={title} description="Explore provider snapshots and clearly labelled simulations." />
    <div className="grid-three">
      <Stat label="Tracked instruments" value={items.length || "—"} detail="Selected market universe" />
      <Stat label="Top gainer" value={best?.symbol || "—"} detail={best ? <><Change value={best.change} /> <Status mode={best.mode} /></> : "No positive moves"} />
      <Stat label="Top loser" value={worst?.symbol || "—"} detail={worst ? <><Change value={worst.change} /> <Status mode={worst.mode} /></> : "No negative moves"} />
    </div>
    <div className="stack">
      <Panel title="Market heatmap"><div className="panel-body heatmap">
        {items.map(row => <Link key={row.symbol} href={"/stocks/" + row.symbol} style={{ backgroundColor: "color-mix(in srgb, " + ((row.change || 0) >= 0 ? "var(--accent)" : "var(--negative)") + " " + Math.min(39, 9 + Math.abs(row.change || 0) * 8) + "%, var(--surface))" }}>
          <strong>{row.symbol}</strong><span>{pct(row.change || 0)}</span><small>{row.mode}</small>
        </Link>)}
      </div></Panel>
      <Panel title="Instruments" action={<div className="toolbar">
        {!kind && <label className="field"><span className="sr-only">Asset class</span><select value={category} onChange={event => { setCategory(event.target.value); setOffset(0); }}><option value="">All asset classes</option><option value="stock">Stocks</option><option value="index">Indices</option><option value="crypto">Crypto</option><option value="forex">Forex</option></select></label>}
        <label className="field"><span className="sr-only">Search instruments</span><input type="search" maxLength={80} value={query} placeholder="Search symbols" onChange={event => setQuery(event.target.value)} /></label>
      </div>}>
        <DataState loading={data.isLoading} error={data.error} empty={!data.data?.items.length} retry={() => void data.refetch()}><QuoteTable items={data.data?.items || []} expanded /></DataState>
        <Pagination offset={offset} total={data.data?.total || 0} size={12} setOffset={setOffset} />
      </Panel>
    </div>
  </>;
}

export function Pagination({ offset, total, size, setOffset }: { offset: number; total: number; size: number; setOffset: (offset: number) => void }) {
  if (total <= size && !offset) return null;
  return <div className="pagination"><span className="muted">{offset + 1}–{Math.min(total, offset + size)} of {total}</span><Button variant="outline" disabled={offset <= 0} onClick={() => setOffset(Math.max(0, offset - size))}>Previous</Button><Button variant="outline" disabled={offset + size >= total} onClick={() => setOffset(offset + size)}>Next</Button></div>;
}

export function AssetPage({ symbol }: { symbol: string }) {
  const quote = useApi<Quote>("/markets/" + symbol + "/quote");
  const client = useQueryClient();
  const item = quote.data;
  async function save() {
    try {
      await api("/watchlist", { method: "POST", body: JSON.stringify({ symbol }) }, "private");
      await client.invalidateQueries({ queryKey: ["private", "/watchlist"] });
      toast.success(symbol + " is on your watchlist.");
    } catch (error) { showError(error); }
  }
  return <DataState loading={quote.isLoading} error={quote.error} retry={() => void quote.refetch()}>
    {item && <div className="stack"><PageHeading title={item.name} description={item.symbol + " · " + item.kind + " · " + item.currency}
      action={<div className="heading-actions"><Button variant="outline" onClick={() => void save()}><BookmarkPlus size={16} /> Add to watchlist</Button>
        {item.kind !== "index" && <Link className="button button-primary" href={"/terminal?symbol=" + item.symbol}><CandlestickChart size={16} /> Paper trade</Link>}</div>} />
      <div className="grid-three"><Stat label="Snapshot price" value={money(item.price, item.currency)} detail={<Status mode={item.mode} stale={item.stale} />} /><Stat label="Snapshot change" value={<Change value={item.change} />} detail={item.source} /><Stat label="Source timestamp" value={new Date(item.timestamp).toLocaleDateString()} detail={new Date(item.timestamp).toLocaleTimeString()} /></div>
      <ChartCard symbol={symbol} detailed />
      {(item.kind === "stock" || item.kind === "crypto") && <Link className="text-link" href={"/news?symbol=" + symbol + "&category=" + (item.kind === "crypto" ? "crypto" : "company")}>Explore related news</Link>}
    </div>}
  </DataState>;
}

const filters = [
  ["min_price","Min price"],["max_price","Max price"],["min_market_cap","Min market cap"],["min_volume","Min volume"],
  ["min_change","Min change %"],["max_pe","Max P/E"],["min_rsi","Min RSI"],["max_rsi","Max RSI"],
  ["max_volatility","Max volatility %"],["min_dividend_yield","Min dividend yield %"],
] as const;
const sectors = ["Technology", "Energy", "Financials", "Consumer discretionary", "Consumer staples", "Healthcare"];

export function Screener() {
  const [filtersQuery,setFiltersQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const size = 8;
  const data = useApi<{ items: Quote[]; total: number }>("/screener?limit=" + size + "&offset=" + offset + filtersQuery);
  function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const params = new URLSearchParams();
    for (const [key,value] of new FormData(event.currentTarget)) if (typeof value === "string" && value !== "") params.set(key, value);
    setOffset(0);
    setFiltersQuery("&" + params.toString());
  }
  return <><PageHeading title="Stock screener" description="Screen the tracked universe by price, volume, sector and technical measurements."
    action={<Button variant="outline" onClick={() => void download("/screener?export=csv" + filtersQuery, "stock-screener.csv", "public").catch(showError)}><Download size={16} /> Export CSV</Button>} />
    <div className="stack"><Panel title="Filters"><form className="panel-body form-grid" onSubmit={apply} onReset={() => { setFiltersQuery(""); setOffset(0); }}>
      {filters.map(([key,label]) => <label className="field" key={key}>{label}<input name={key} type="number" step="any" min={key === "min_change" ? -100 : 0} max={key.includes("rsi") || key.includes("yield") ? 100 : undefined} placeholder="Any" /></label>)}
      <label className="field">Sector<select name="sector"><option value="">Any</option>{sectors.map(sector => <option key={sector}>{sector}</option>)}</select></label>
      <label className="field">Sort by<select name="sort">{["symbol","price","change","volume","market_cap","pe","rsi","volatility","dividend_yield"].map(key => <option key={key} value={key}>{key.replaceAll("_"," ")}</option>)}</select></label>
      <label className="field">Order<select name="descending"><option value="false">Ascending</option><option value="true">Descending</option></select></label>
      <div className="toolbar"><Button type="submit"><Search size={15} />Apply</Button><Button type="reset" variant="outline">Reset</Button></div>
    </form></Panel>
    <Panel title={(data.data?.total ?? 0) + " matching stocks"}><DataState loading={data.isLoading} error={data.error} empty={!data.data?.items.length}><QuoteTable items={data.data?.items || []} expanded /></DataState><Pagination size={size} total={data.data?.total || 0} offset={offset} setOffset={setOffset} /></Panel>
    <p className="muted">Price and market capitalization use each instrument’s quoted currency. Missing metrics are excluded by active filters.</p></div>
  </>;
}

export function WatchlistPage() {
  const client = useQueryClient();
  const watchlist = useApi<{ items: Quote[] }>("/watchlist", "private");
  const markets = useApi<{ items: Quote[] }>("/markets?limit=30");
  async function change(symbol: string, remove = false) {
    try {
      await api("/watchlist" + (remove ? "/" + symbol : ""), remove ? { method: "DELETE" } : { method: "POST", body: JSON.stringify({ symbol }) }, "private");
      await client.invalidateQueries({ queryKey: ["private", "/watchlist"] });
      toast.success(remove ? "Removed " + symbol + "." : "Added " + symbol + ".");
    } catch (error) { showError(error); }
  }
  return <><PageHeading title="Watchlist" description="Track selected instruments and see watchlist alert notifications." />
    <Panel title="My watchlist" action={<form className="toolbar" onSubmit={event => { event.preventDefault(); const value = new FormData(event.currentTarget).get("symbol"); if (value) void change(String(value)); }}>
      <label className="field"><span className="sr-only">Asset to add</span><select required name="symbol" defaultValue=""><option value="" disabled>Select an asset</option>{markets.data?.items.filter(q => !watchlist.data?.items.some(item => item.symbol === q.symbol)).map(row => <option key={row.symbol}>{row.symbol}</option>)}</select></label>
      <Button type="submit">Add asset</Button>
    </form>}><DataState loading={watchlist.isLoading} error={watchlist.error} empty={!watchlist.data?.items.length}><QuoteTable expanded items={watchlist.data?.items || []} action={row => <Button variant="ghost" onClick={() => void change(row.symbol, true)}>Remove</Button>} /></DataState></Panel></>;
}
