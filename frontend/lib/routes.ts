import { Activity, Bell, BookOpen, CandlestickChart, ChartNoAxesCombined, CircleDollarSign, Coins, FlaskConical, Gauge, Globe2, LayoutGrid, ListChecks, Newspaper, ScanLine, Settings, ShieldCheck, Sparkles, Wallet, ArrowLeftRight, FileBarChart2, UserRound } from "lucide-react";

export const groups = [
  { title: "WORKSPACE", links: [
    ["dashboard", "Overview", LayoutGrid], ["markets", "Live markets", Activity], ["crypto", "Crypto markets", Coins], ["forex", "Forex markets", Globe2],
    ["terminal", "Paper trading", CandlestickChart], ["portfolio", "Portfolio", Wallet], ["watchlist", "Watchlist", ListChecks],
  ] },
  { title: "RESEARCH", links: [
    ["screener", "Stock screener", ScanLine], ["ai", "AI analytics", Sparkles], ["news", "Financial news", Newspaper],
    ["backtesting", "Backtesting", FlaskConical], ["risk", "Risk analytics", Gauge],
  ] },
  { title: "ACCOUNT", links: [
    ["alerts", "Price alerts", Bell], ["transactions", "Transactions", ArrowLeftRight], ["reports", "Reports", FileBarChart2],
    ["profile", "Profile", UserRound], ["settings", "Settings", Settings], ["admin", "Administration", ShieldCheck], ["help", "Help", BookOpen],
  ] }
] as const;
export const labels = Object.fromEntries(groups.flatMap(({ links }) => [...links].map(([slug, label]) => [slug, label])));
export const mobileLinks = [["dashboard","Home",LayoutGrid],["markets","Markets",ChartNoAxesCombined],["terminal","Trade",CircleDollarSign],["portfolio","Portfolio",Wallet]] as const;
