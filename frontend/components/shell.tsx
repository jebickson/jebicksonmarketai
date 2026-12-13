"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ArrowUpRight, Bell, ChartSpline, ChevronDown, Command, Menu, Moon, PanelLeftClose, PanelLeftOpen, Search, Sun, X } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { groups, labels, mobileLinks } from "@/lib/routes";
import { useApi, useWorkspace, type Quote } from "@/lib/api";
import { money, pct } from "@/lib/utils";
import { supabase } from "@/lib/auth";

export function Brand({ compact = false }: { compact?: boolean }) {
  return <Link href="/" className="brand" aria-label="JebiTrade AI home"><span className="brand-icon"><ChartSpline size={20} /></span>{!compact && <span>JebiTrade <b>AI</b><small>FINANCIAL TERMINAL</small></span>}</Link>;
}

export function QuoteStrip() {
  const market = useApi<{ items: Quote[] }>("/markets?limit=30");
  const [stream, setStream] = useState<Quote[]>();
  const [connected, setConnected] = useState(false);
  useEffect(() => {
    const origin = process.env.NEXT_PUBLIC_BACKEND_WS || (window.location.hostname === "localhost" ? "ws://127.0.0.1:8000" : "");
    if (!origin) return;
    let socket: WebSocket | undefined;
    let reconnect: ReturnType<typeof setTimeout>;
    let closed = false;
    let delay = 1000;
    function open() {
      socket = new WebSocket(origin.replace(/\/$/, "") + "/ws/markets");
      socket.onmessage = event => {
        try {
          const update = JSON.parse(event.data);
          if (update.type === "snapshot" && Array.isArray(update.items)) {
            setStream(update.items);
            setConnected(true);
            delay = 1000;
          }
        } catch { return; }
      };
      socket.onclose = () => {
        if (closed) return;
        setConnected(false);
        setStream(undefined);
        reconnect = setTimeout(open, delay);
        delay = Math.min(delay * 2, 30000);
      };
    }
    open();
    return () => { closed = true; clearTimeout(reconnect); socket?.close(); };
  }, []);
  const refetch = market.refetch;
  useEffect(() => {
    if (connected) return;
    const timer = setInterval(() => void refetch(), 45_000);
    return () => clearInterval(timer);
  }, [connected, refetch]);
  const symbols = ["NIFTY50", "SENSEX", "SPX", "BTC", "ETH", "USDINR", "AAPL", "NVDA"];
  return <div className="ticker" aria-label="Market snapshot">{symbols.map(symbol => {
    const quote = (stream || market.data?.items)?.find(item => item.symbol === symbol);
    return <Link href={"/stocks/" + symbol} className="ticker-item" key={symbol} title={quote ? quote.source + " · " + new Date(quote.timestamp).toLocaleString() : undefined}><strong>{symbol}</strong><span>{quote ? money(quote.price, quote.currency) : "—"}</span><span className={quote?.change == null ? "muted" : quote.change < 0 ? "down" : "up"}>{quote?.change != null ? pct(quote.change) : "—"}</span>{quote && <small>{quote.mode}{quote.stale ? " · stale" : ""}</small>}</Link>;
  })}</div>;
}

export function Shell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const section = pathname.split("/")[1];
  const { collapsed, theme, toggleTheme, toggleNav } = useWorkspace();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [account, setAccount] = useState(false);
  const [term, setTerm] = useState("");
  const results = useApi<{ items: Quote[] }>("/markets?q=" + encodeURIComponent(term), "public", searchOpen && Boolean(term));
  const notifications = useApi<{ unread: number }>("/notifications?limit=1", "private");
  const profile = useApi<{ administrator: boolean }>("/profile", "account", account);
  useEffect(() => {
    const subscription = supabase?.auth.onAuthStateChange((_, session) => setAccount(Boolean(session)));
    return () => subscription?.data.subscription.unsubscribe();
  }, []);
  useEffect(() => {
    const id = setTimeout(() => setTerm(search.trim()), 250);
    return () => clearTimeout(id);
  }, [search]);
  useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") { event.preventDefault(); setSearchOpen(open => !open); }
      if (event.key === "Escape") { setSearchOpen(false); setMobileOpen(false); }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, []);
  return <div className={"shell" + (collapsed ? " collapsed" : "")}>
    <a href="#main" className="skip-link">Skip to content</a>
    {mobileOpen && <button className="mobile-scrim" onClick={() => setMobileOpen(false)} aria-label="Close navigation" />}
    <aside className={"sidebar" + (mobileOpen ? " visible" : "")}>
      <div className="sidebar-brand"><Brand compact={collapsed && !mobileOpen} /><button onClick={toggleNav} className="icon-button collapse-button" title={collapsed ? "Expand sidebar" : "Collapse sidebar"} aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}>{collapsed ? <PanelLeftOpen size={17} /> : <PanelLeftClose size={17} />}</button></div>
      <nav className="side-links" aria-label="Primary">{groups.map(({ title, links }) => <div className="nav-group" key={title}><h2>{title}</h2>{links.filter(([href]) => href !== "admin" || profile.data?.administrator).map(([href, label, Icon]) => <Link key={href} href={"/" + href} title={label} aria-current={section === href ? "page" : undefined} onClick={() => setMobileOpen(false)}><Icon size={17} /><span>{label}</span></Link>)}</div>)}</nav>
      <Link href={account ? "/profile" : "/login"} className="account-link"><span className="avatar">{account ? "JT" : "D"}</span><span className="account-text"><strong>{account ? "My account" : "Demo workspace"}</strong><small>{account ? "Profile and session" : "Personal simulation"}</small></span><ChevronDown className="account-text" size={14} /></Link>
    </aside>
    <div className="shell-main">
      <header className="topbar">
        <div className="top-left"><button className="icon-button mobile-menu" onClick={() => setMobileOpen(true)} aria-label="Open navigation"><Menu size={21} /></button><span>Workspace</span><span className="slash">/</span><strong>{labels[section] || "Asset details"}</strong></div>
        <div className="top-actions">
          <button className="search-button" onClick={() => setSearchOpen(true)} aria-label="Search markets"><Search size={16} /><span>Search markets...</span><kbd><Command size={11} /> K</kbd></button>
          <button className="icon-button" onClick={toggleTheme} aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}>{theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}</button>
          <Link className="icon-button notification-button" href="/alerts" aria-label={(notifications.data?.unread || 0) + " unread notifications"}><Bell size={18} />{Boolean(notifications.data?.unread) && <i />}</Link>
        </div>
      </header>
      <QuoteStrip />
      <main id="main" className="workspace">{children}</main>
    </div>
    <nav className="bottom-nav" aria-label="Mobile">{mobileLinks.map(([href,label,Icon]) => <Link key={href} href={"/" + href} aria-current={section === href ? "page" : undefined}><Icon size={20} />{label}</Link>)}<button onClick={() => setMobileOpen(true)}><Menu size={20} />More</button></nav>
    {searchOpen && <dialog open className="search-modal" aria-label="Search markets"><div className="search-modal-head"><Search size={20} /><input autoFocus placeholder="Search a ticker, company or currency" aria-label="Query" value={search} onChange={e => setSearch(e.target.value)} /><button className="icon-button" onClick={() => setSearchOpen(false)} aria-label="Close search"><X size={19} /></button></div><div className="search-results">{results.data?.items.map(q => <Link key={q.symbol} href={"/stocks/" + q.symbol} onClick={() => setSearchOpen(false)}><strong>{q.symbol}</strong><span>{q.name}</span><ArrowUpRight size={16} /></Link>)}{term && results.isFetched && !results.data?.items.length && <p className="muted">No matching assets.</p>}</div></dialog>}
  </div>;
}
