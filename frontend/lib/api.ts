import { useQuery } from "@tanstack/react-query";
import { create } from "zustand";
import { supabase } from "./auth";

export const useWorkspace = create<{ theme: "dark" | "light"; collapsed: boolean; toggleTheme: () => void; toggleNav: () => void }>((set) => ({
  theme: "dark", collapsed: false,
  toggleTheme: () => set((state) => {
    const theme = state.theme === "dark" ? "light" : "dark";
    localStorage.setItem("theme", theme);
    document.documentElement.dataset.theme = theme;
    return { theme };
  }),
  toggleNav: () => set((state) => ({ collapsed: !state.collapsed })),
}));

let demoRequest: Promise<string> | undefined;
async function demoToken(): Promise<string> {
  const saved = localStorage.getItem("jebitrade-demo");
  if (saved) return saved;
  if (!demoRequest) {
    demoRequest = fetch("/api/backend/v1/auth/demo", { method: "POST" }).then(async (response) => {
      if (!response.ok) throw new Error("Demo sessions are currently unavailable.");
      const { token } = await response.json();
      localStorage.setItem("jebitrade-demo", token);
      return token;
    }).finally(() => { demoRequest = undefined; });
  }
  return demoRequest;
}
export async function api<T>(path: string, options: RequestInit = {}, access: "private" | "public" | "account" = "public"): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body) headers.set("Content-Type", "application/json");
  let demo = false;
  if (access !== "public") {
    const session = await supabase?.auth.getSession();
    const token = session?.data.session?.access_token;
    if (!token && access === "account") throw new Error("Sign in to access this page.");
    demo = !token;
    headers.set("Authorization", "Bearer " + (token || await demoToken()));
  }
  let response = await fetch("/api/backend/v1" + path, { ...options, headers, cache: "no-store" });
  if (response.status === 401 && demo) {
    localStorage.removeItem("jebitrade-demo");
    headers.set("Authorization", "Bearer " + await demoToken());
    response = await fetch("/api/backend/v1" + path, { ...options, headers, cache: "no-store" });
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(body?.error?.message || "Request failed (" + response.status + ").");
  }
  if (response.status === 204) return undefined as T;
  if (response.headers.get("content-type")?.includes("application/json")) return response.json();
  return response.blob() as Promise<T>;
}

export function useApi<T>(path: string, access: "private" | "public" | "account" = "public", enabled = true, refetchInterval?: number) {
  return useQuery({ queryKey: [access, path], queryFn: ({ signal }) => api<T>(path, { signal }, access), enabled, refetchInterval });
}
export async function download(path: string, filename: string, access: "private" | "public" = "private") {
  const blob = await api<Blob>(path, {}, access);
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export type Quote = { symbol: string; name: string; kind: string; sector?: string; currency: string; price: number; change: number | null; volume: number | null; source: string; mode: string; timestamp: string; stale: boolean; market_cap?: number | null; pe?: number | null; rsi?: number | null; volatility?: number | null; dividend_yield?: number | null };
export type Candle = { time: string; open: number; high: number; low: number; close: number; volume: number | null };
export type History = { candles: Candle[]; source: string; mode: string; currency: string };
export type Holding = { symbol: string; name: string; sector: string; quantity: string; average_price: string; price: string; value: string; pnl: string; return_pct: number };
export type Portfolio = { cash: string; equity: string; invested: string; pnl: string; daily_pnl: string; realized_pnl: string; unrealized_pnl: string; return_pct: number; holdings: Holding[]; allocation: { name: string; value: number }[]; sectors: { name: string; value: number }[]; performance: { time: string; value: number; benchmark: number }[]; effective_holdings: number };
export type Order = { id: string; symbol: string; side: string; kind: string; status: string; quantity: string; trigger_price: string | null; execution_price: string | null; fee: string; created_at: string };
export type Transaction = { id: string; symbol: string; kind: string; quantity: string; price: string; amount: string; fee: string; created_at: string };
