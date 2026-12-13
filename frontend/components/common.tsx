"use client";
import { useState, type ReactNode } from "react";
import Link from "next/link";
import { Activity, ArrowDownRight, ArrowUpRight, CircleAlert, Inbox } from "lucide-react";
import { motion, useReducedMotion } from "framer-motion";
import type { Quote } from "@/lib/api";
import { money, pct, compact } from "@/lib/utils";
import { Button } from "./ui/button";

export function PageHeading({ title, description, action }: { title: string; description: string; action?: ReactNode }) {
  return <div className="page-heading"><div><h1>{title}</h1><p>{description}</p></div>{action}</div>;
}
export function Panel({ title, action, children, className = "" }: { title?: string; action?: ReactNode; children: ReactNode; className?: string }) {
  return <section className={"panel " + className}>{(title || action) && <div className="panel-head">{title && <h2>{title}</h2>}{action}</div>}{children}</section>;
}
export function DataState({ loading, error, empty, children, retry }: { loading?: boolean; error?: Error | null; empty?: boolean; children: ReactNode; retry?: () => void }) {
  if (loading) return <div className="loading-stack" role="status" aria-label="Loading data"><div className="skeleton" /><div className="skeleton" /><div className="skeleton" /></div>;
  if (error) return <div className="empty" role="alert"><CircleAlert size={23} /><p>{error.message}</p>{retry && <Button variant="outline" onClick={retry}>Try again</Button>}</div>;
  if (empty) return <div className="empty"><Inbox size={23} /><p>No records to display.</p></div>;
  return <>{children}</>;
}
export function Status({ mode, stale }: { mode: string; stale?: boolean }) {
  return <span className={"pill " + (mode === "live" && !stale ? "pill-green" : mode === "simulated" ? "pill-amber" : "")}><span className="dot" />{mode}{stale ? " · stale" : ""}</span>;
}
export function Change({ value }: { value: number | null }) {
  if (value == null) return <span className="muted" aria-label="Change unavailable">—</span>;
  return <span className={"change " + (value < 0 ? "down" : "up")}>{value < 0 ? <ArrowDownRight size={14} /> : <ArrowUpRight size={14} />}{pct(value)}</span>;
}
export function Stat({ label, value, detail, index = 0 }: { label: string; value: ReactNode; detail: ReactNode; index?: number }) {
  const reduce = useReducedMotion();
  return <motion.div className="panel stat" initial={reduce ? false : { opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .24, delay: reduce ? 0 : index * .04 }}>
    <div className="stat-label">{label}<span className="stat-icon"><Activity size={15} /></span></div><strong>{value}</strong><div className="stat-detail">{detail}</div>
  </motion.div>;
}
export function AssetCell({ quote }: { quote: Pick<Quote, "symbol" | "name" | "kind"> }) {
  const icon = ({ BTC: "₿", ETH: "Ξ", NIFTY50: "N", SENSEX: "S", SPX: "SP" } as Record<string,string>)[quote.symbol] || quote.symbol.slice(0, 2);
  return <Link className="asset-cell" href={"/stocks/" + quote.symbol}><span className={"asset-icon " + quote.kind}>{icon}</span><span><strong>{quote.symbol}</strong><small>{quote.name}</small></span></Link>;
}
export function QuoteTable({ items, expanded = false, action }: { items: Quote[]; expanded?: boolean; action?: (q: Quote) => ReactNode }) {
  const [sort, setSort] = useState<"price" | "change" | null>(null);
  const [desc, setDesc] = useState(true);
  const sorted = sort ? [...items].sort((a, b) => {
    const left = a[sort], right = b[sort];
    if (left === null || right === null) return Number(left === null) - Number(right === null);
    return (left - right) * (desc ? -1 : 1);
  }) : items;
  function toggle(key: "price" | "change") { setDesc(sort === key ? !desc : true); setSort(key); }
  return <div className="table-scroll"><table><thead><tr><th>Asset</th><th aria-sort={sort === "price" ? (desc ? "descending" : "ascending") : "none"}><button onClick={() => toggle("price")}>Price ↕</button></th><th aria-sort={sort === "change" ? (desc ? "descending" : "ascending") : "none"}><button onClick={() => toggle("change")}>Change ↕</button></th>{expanded && <><th>Volume</th><th>Market cap</th><th>RSI</th><th>P/E</th><th>Volatility</th><th>Dividend yield</th><th>Sector</th><th>Source / updated</th></>}<th>Data</th>{action && <th>Actions</th>}</tr></thead><tbody>{sorted.map(q => <tr key={q.symbol}><td><AssetCell quote={q} /></td><td>{money(q.price, q.currency)}</td><td><Change value={q.change} /></td>{expanded && <><td>{q.volume == null ? "—" : compact(q.volume)}</td><td>{q.market_cap == null ? "—" : compact(q.market_cap)}</td><td>{q.rsi?.toFixed(1) ?? "—"}</td><td>{q.pe?.toFixed(1) ?? "—"}</td><td>{q.volatility == null ? "—" : pct(q.volatility)}</td><td>{q.dividend_yield == null ? "—" : pct(q.dividend_yield)}</td><td>{q.sector || "—"}</td><td><span>{q.source}</span><br /><small className="muted">{new Date(q.timestamp).toLocaleString()}</small></td></>}<td><Status mode={q.mode} stale={q.stale} /></td>{action && <td>{action(q)}</td>}</tr>)}</tbody></table></div>;
}
