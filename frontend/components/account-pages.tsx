"use client";
import { useState, type FormEvent } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { useQueryClient } from "@tanstack/react-query";
import { Bookmark, Download, ExternalLink, Printer, RefreshCcw, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { api, download, useApi, useWorkspace } from "@/lib/api";
import { supabase } from "@/lib/auth";
import { DataState, PageHeading, Panel, Stat, Status } from "./common";
import { Pagination } from "./market-pages";
import { AssetSelect } from "./research-pages";
import { handleError } from "./trading-pages";
import { Button } from "./ui/button";

export function AlertsPage() {
  type Alert = { id: string; symbol: string; condition: string; threshold: string; triggered_at: string | null };
  type Notification = { id: string; message: string; read: boolean; created_at: string };
  const client = useQueryClient();
  const [busy,setBusy] = useState(false);
  const [offset,setOffset] = useState(0);
  const alerts = useApi<{ items: Alert[]; monitoring: boolean; interval: number }>("/alerts", "private");
  const notifications = useApi<{ items: Notification[]; unread: number; total: number }>("/notifications?limit=12&offset=" + offset, "private", true, 45_000);
  const conditions: Record<string,string> = { above: "Price at or above (INR)", below: "Price at or below (INR)", change: "Absolute change at or above (%)", volume: "Volume at or above" };
  async function change(path: string, options: RequestInit, confirmation: string) {
    try {
      await api(path, options, "private");
      await client.invalidateQueries({ predicate: query => query.queryKey[0] === "private" && /^(\/alerts|\/notifications)/.test(String(query.queryKey[1])) });
      toast.success(confirmation);
    } catch (error) { handleError(error); }
  }
  async function createAlert(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    setBusy(true);
    await change("/alerts", { method: "POST", body: JSON.stringify(Object.fromEntries(new FormData(form))) }, "Alert saved.");
    setBusy(false);
  }
  return <><PageHeading title="Price alerts" description="Set one-time alerts against the simulated market feed." action={<Button variant="outline" onClick={() => void change("/paper/refresh",{ method: "POST" },"Simulated conditions checked.")}><RefreshCcw size={15} /> Check alerts</Button>} />
    <div className="stack">
      <Panel title="Create an alert"><form className="panel-body form-grid" onSubmit={createAlert}><AssetSelect initial="RELIANCE" /><label className="field">Condition<select name="condition">{Object.entries(conditions).map(([key,label]) => <option key={key} value={key}>{label}</option>)}</select></label><label className="field">Threshold<input type="number" name="threshold" step="any" min="0.00000001" max="100000000000" required /></label><Button type="submit" disabled={busy}>Create alert</Button></form>
        <p className="chart-footer">{alerts.data?.monitoring ? "Background monitoring every " + alerts.data.interval + " seconds while the API process is running." : "Background monitoring is disabled. Check alerts manually to evaluate thresholds."}</p>
      </Panel>
      <Panel title="Your alerts"><DataState loading={alerts.isLoading} error={alerts.error} empty={!alerts.data?.items.length}>
        <div className="table-scroll"><table><thead><tr>{["Instrument","Condition","Threshold","Status","Actions"].map(key => <th key={key}>{key}</th>)}</tr></thead><tbody>{alerts.data?.items.map(row => <tr key={row.id}><td>{row.symbol}</td><td>{conditions[row.condition]}</td><td>{Number(row.threshold).toLocaleString()}</td><td>{row.triggered_at ? "Triggered" : "Watching"}</td><td><Button variant="ghost" aria-label={"Delete alert for " + row.symbol} onClick={() => void change("/alerts/" + row.id,{ method: "DELETE" },"Alert deleted.")}><Trash2 size={15} /> Delete</Button></td></tr>)}</tbody></table></div>
      </DataState></Panel>
      <Panel title={"Notifications · " + (notifications.data?.unread || 0) + " unread"} action={Boolean(notifications.data?.unread) && <Button variant="outline" onClick={() => void change("/notifications/all/read",{ method: "POST" },"Notifications marked as read.")}>Mark all as read</Button>}>
        <DataState loading={notifications.isLoading} error={notifications.error} empty={!notifications.data?.items.length}>{notifications.data?.items.map(row => <div className="market-row" key={row.id}><span><strong>{row.message}</strong><small className="muted block">{new Date(row.created_at).toLocaleString()}{row.read ? " · Read" : " · Unread"}</small></span>{!row.read && <Button variant="ghost" onClick={() => void change("/notifications/" + row.id + "/read",{ method: "POST" },"Marked as read.")}>Mark read</Button>}</div>)}</DataState>
        <Pagination offset={offset} size={12} setOffset={setOffset} total={notifications.data?.total || 0} />
      </Panel>
    </div>
  </>;
}

type Article = { id: string; title: string; summary: string; source: string; symbol: string | null; category: string; published_at: string; url: string | null; mode: string; sentiment: { label: string } };
export function NewsPage() {
  const query = useSearchParams();
  const [filters,setFilters] = useState(() => new URLSearchParams({ category: ["all","market","company","crypto"].includes(query.get("category") || "") ? query.get("category")! : "all", ...(query.get("symbol") ? { symbol: query.get("symbol")!.slice(0,24) } : {}) }));
  const [offset,setOffset] = useState(0);
  const [saved,setSaved] = useState(false);
  const client = useQueryClient();
  const news = useApi<{ items: Article[]; total: number }>("/news?" + filters + "&limit=15&offset=" + offset, "public", !saved);
  const bookmarks = useApi<{ items: Article[] }>("/news/bookmarks", "private");
  const source = saved ? bookmarks : news;
  const savedIds = new Set(bookmarks.data?.items.map(item => item.id));
  async function bookmark(item: Article) {
    const existing = savedIds.has(item.id);
    try {
      if (existing) await api("/news/bookmarks/" + item.id, { method: "DELETE" }, "private");
      else await api("/news/bookmarks", { method: "POST", body: JSON.stringify({ article_id: item.id, category: filters.get("category"), symbol: filters.get("symbol") }) }, "private");
      await client.invalidateQueries({ queryKey: ["private","/news/bookmarks"] });
      toast.success(existing ? "Bookmark removed." : "Article saved.");
    } catch (failure) { handleError(failure); }
  }
  return <><PageHeading title="Financial news" description="Review attributed headlines and filter by topic or sentiment." action={<div className="segmented"><button aria-pressed={!saved} onClick={() => setSaved(false)}>News feed</button><button aria-pressed={saved} onClick={() => setSaved(true)}>Bookmarks</button></div>} /><div className="stack">
    {!saved && <Panel title="News filters"><form className="panel-body form-grid" onSubmit={event => { event.preventDefault(); const values = new URLSearchParams(); for (const [key,value] of new FormData(event.currentTarget)) if (typeof value === "string" && value.trim()) values.set(key,value.trim()); setOffset(0); setFilters(values); }}>
      <label className="field">Category<select name="category" defaultValue={filters.get("category") || "all"}>{["all","market","company","crypto"].map(value => <option key={value}>{value}</option>)}</select></label>
      <label className="field">Asset symbol<input name="symbol" maxLength={24} defaultValue={filters.get("symbol") || ""} placeholder="Any symbol" /></label>
      <label className="field">Search headlines<input type="search" name="q" maxLength={100} placeholder="Keyword" /></label>
      <label className="field">Sentiment<select name="mood"><option value="">All sentiment</option>{["positive","neutral","negative"].map(value => <option key={value}>{value}</option>)}</select></label>
      <Button type="submit">Apply filters</Button>
    </form></Panel>}
    <DataState loading={source.isLoading} error={source.error} empty={!source.data?.items.length}><div className="news-list">
      {source.data?.items.map(article => <article className="panel news-item" key={article.id}><div className="news-meta"><Status mode={article.mode} /><span>{article.source}</span><time dateTime={article.published_at}>{new Date(article.published_at).toLocaleString()}</time><span className={article.sentiment.label === "positive" ? "up" : article.sentiment.label === "negative" ? "down" : ""}>{article.sentiment.label}</span>{article.symbol && <Link className="text-link" href={"/stocks/" + article.symbol}>{article.symbol}</Link>}</div>
        <h2 className="mt-2">{article.title}</h2>{article.summary && <p>{article.summary}</p>}
        <div className="toolbar mt-2">{article.url && <a href={article.url} target="_blank" rel="noopener noreferrer" className="button button-outline"><ExternalLink size={14} /> Publisher</a>}<Button variant="ghost" onClick={() => void bookmark(article)}><Bookmark size={15} />{savedIds.has(article.id) ? "Remove bookmark" : "Bookmark"}</Button></div>
      </article>)}
    </div></DataState>{!saved && <Pagination offset={offset} setOffset={setOffset} size={15} total={news.data?.total || 0} />}
  </div></>;
}

const reportsList = { performance: "Portfolio performance", portfolio: "Holdings and allocation", transactions: "Trading history", pnl: "Profit and loss", risk: "Risk analysis", backtests: "Backtesting results" };
export function ReportsPage() {
  const [kind,setKind] = useState<keyof typeof reportsList>("performance");
  const query = useApi<{ columns: string[]; rows: (string | number | null)[][] }>("/reports/" + kind, "private");
  return <><PageHeading title="Reports" description="Export or print your simulated trading and research records." action={<div className="heading-actions">
    {(["csv","pdf"] as const).map(format => <Button key={format} variant="outline" onClick={() => void download("/reports/" + kind + "?format=" + format, "jebitrade-" + kind + "." + format).catch(handleError)}><Download size={15} /> {format.toUpperCase()}</Button>)}
    <Button onClick={() => window.print()} disabled={!query.data}><Printer size={16} /> Print</Button>
  </div>} />
    <Panel title={reportsList[kind]} action={<label className="field heading-actions"><span className="sr-only">Report type</span><select value={kind} onChange={event => setKind(event.target.value as keyof typeof reportsList)}>{Object.entries(reportsList).map(([key,label]) => <option value={key} key={key}>{label}</option>)}</select></label>}>
      <DataState loading={query.isLoading} error={query.error} empty={!query.data?.rows.length}><div className="table-scroll"><table><thead><tr>{query.data?.columns.map(key => <th key={key}>{key}</th>)}</tr></thead><tbody>{query.data?.rows.map((row,index) => <tr key={index}>{row.map((value,col) => <td key={col}>{value ?? "—"}</td>)}</tr>)}</tbody></table></div></DataState>
    </Panel>
  </>;
}

export function ProfilePage() {
  const client = useQueryClient();
  const router = useRouter();
  const profile = useApi<{ display_name: string; email: string | null; demo: boolean; administrator: boolean }>("/profile", "private");
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      await api("/profile", { method: "PATCH", body: JSON.stringify(Object.fromEntries(new FormData(event.currentTarget))) }, "private");
      await client.invalidateQueries({ queryKey: ["private", "/profile"] });
      toast.success("Profile updated.");
    } catch (error) { handleError(error); }
  }
  async function logout() {
    const result = await supabase?.auth.signOut({ scope: "local" });
    if (result?.error) { handleError(result.error); return; }
    client.removeQueries({ predicate: query => query.queryKey[0] !== "public" });
    router.replace("/login");
  }
  return <><PageHeading title="User profile" description="Manage your display name and account session." /><Panel title="Account">
    <DataState loading={profile.isLoading} error={profile.error}>{profile.data && <form className="panel-body stack" key={profile.data.display_name} onSubmit={save}>
      <label className="field">Display name<input name="display_name" defaultValue={profile.data.display_name} minLength={2} maxLength={80} required /></label>
      <p className="muted">{profile.data.email || "Anonymous demo session"}{profile.data.administrator && " · Administrator"}</p>
      <div className="toolbar"><Button type="submit">Save profile</Button>{profile.data.demo ? <Link className="button button-outline" href="/register">Create an account</Link> : <Button variant="outline" onClick={() => void logout()}>Sign out</Button>}</div>
    </form>}</DataState>
  </Panel></>;
}

type Preferences = { theme: "dark" | "light"; slippage_bps: number; email_alerts: boolean; email_configured: boolean };
export function SettingsPage() {
  const client = useQueryClient();
  const settings = useApi<Preferences>("/settings", "private");
  const theme = useWorkspace(state => state.theme);
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const selected = fields.get("theme") === "light" ? "light" : "dark";
    try {
      await api("/settings", { method: "PUT", body: JSON.stringify({ theme: selected, slippage_bps: Number(fields.get("slippage_bps")), email_alerts: fields.has("email_alerts") }) }, "private");
      document.documentElement.dataset.theme = selected;
      localStorage.setItem("theme", selected);
      useWorkspace.setState({ theme: selected });
      await client.invalidateQueries({ queryKey: ["private", "/settings"] });
      toast.success("Settings updated.");
    } catch (error) { handleError(error); }
  }
  return <><PageHeading title="Settings" description="Set theme, paper-trading slippage and alert preferences." />
    <Panel title="Workspace preferences"><DataState loading={settings.isLoading} error={settings.error}>{settings.data && <form className="panel-body stack" key={theme} onSubmit={save}>
      <label className="field">Theme<select name="theme" defaultValue={theme}><option value="dark">Dark</option><option value="light">Light</option></select></label>
      <label className="field">Slippage (basis points)<input type="number" min="0" max="500" name="slippage_bps" defaultValue={settings.data.slippage_bps} required /></label>
      <label className="toolbar"><input type="checkbox" name="email_alerts" disabled={!settings.data.email_configured} defaultChecked={settings.data.email_alerts} /> Receive alert emails</label>
      {!settings.data.email_configured && <p className="muted">Email alerts require SMTP and a verified email account.</p>}
      <div><Button type="submit">Save settings</Button></div>
    </form>}</DataState></Panel>
  </>;
}

type AdminStats = { users: number; active: number; demo_workspaces: number; trades: number; providers: Record<string,string>;
  system: Record<string,string | boolean>; usage: { responses: Record<string,number>; errors: { request_id: string; route: string; status: number; timestamp: string }[] } };
export function AdminPage() {
  const client = useQueryClient();
  const [userOffset,setUserOffset] = useState(0);
  const [auditOffset,setAuditOffset] = useState(0);
  const stats = useApi<AdminStats>("/admin/stats", "account");
  const users = useApi<{ items: { id: string; display_name: string; active: boolean; last_seen: string }[]; total: number }>("/admin/users?limit=15&offset=" + userOffset, "account");
  const audits = useApi<{ items: { id: string; actor_id: string; action: string; target: string; detail: string | null; created_at: string }[]; total: number }>("/admin/audit?limit=15&offset=" + auditOffset, "account");
  async function update(id: string, enabled: boolean) {
    try {
      await api("/admin/users/" + id, { method: "PATCH", body: JSON.stringify({ active: enabled }) }, "account");
      await client.invalidateQueries({ queryKey: ["account"] });
      toast.success(enabled ? "Account enabled." : "Account disabled.");
    } catch (error) { handleError(error); }
  }
  const data = stats.data;
  return <><PageHeading title="Admin dashboard" description="Review account access, operational health and recent audit activity." />
    <DataState loading={stats.isLoading} error={stats.error}>{data && <>
      <div className="grid-stats"><Stat label="Registered users" value={data.users} detail="Verified accounts" /><Stat label="Active users" value={data.active} detail="Past 30 days" index={1} /><Stat label="Simulated trades" value={data.trades} detail="Completed fills" index={2} /><Stat label="Demo workspaces" value={data.demo_workspaces} detail="Anonymous accounts" index={3} /></div>
      <div className="grid-three">
        <Panel title="Market data providers"><div className="panel-body metric-list">{Object.entries(data.providers).map(([key,value]) => <div key={key}><span>{key}</span><b>{value}</b></div>)}</div></Panel>
        <Panel title="System health"><div className="panel-body metric-list">{Object.entries(data.system).map(([key,value]) => <div key={key}><span>{key.replaceAll("_"," ")}</span><b>{typeof value === "boolean" ? value ? "On" : "Off" : value}</b></div>)}</div></Panel>
        <Panel title="API responses"><div className="panel-body metric-list">{Object.entries(data.usage.responses).map(([key,value]) => <div key={key}><span>{key}</span><b>{value}</b></div>)}</div></Panel>
      </div>
      <div className="stack">
        <Panel title="Registered accounts"><DataState loading={users.isLoading} error={users.error} empty={!users.data?.items.length}>{users.data?.items.map(user => <div className="market-row" key={user.id}><span><strong>{user.display_name}</strong><small className="muted block">{user.id} · {user.active ? "Enabled" : "Disabled"} · {new Date(user.last_seen).toLocaleString()}</small></span><Button variant="outline" onClick={() => void update(user.id,!user.active)}>{user.active ? "Disable access" : "Enable access"}</Button></div>)}</DataState><Pagination offset={userOffset} setOffset={setUserOffset} size={15} total={users.data?.total || 0} /></Panel>
        <Panel title="Recent server errors"><DataState empty={!data.usage.errors.length}>{data.usage.errors.map(row => <div className="market-row" key={row.request_id}><strong>{row.status} · {row.route}</strong><small className="muted">{row.request_id} · {new Date(row.timestamp).toLocaleString()}</small></div>)}</DataState></Panel>
        <Panel title="Audit logs"><DataState loading={audits.isLoading} error={audits.error} empty={!audits.data?.items.length}>{audits.data?.items.map(row => <div className="market-row" key={row.id}><span><strong>{row.action}</strong><small className="muted block">{row.target} · {row.actor_id || "system"}{row.detail ? " · " + row.detail : ""}</small></span><small className="muted">{new Date(row.created_at).toLocaleString()}</small></div>)}</DataState><Pagination offset={auditOffset} setOffset={setAuditOffset} size={15} total={audits.data?.total || 0} /></Panel>
      </div>
    </>}</DataState>
  </>;
}
