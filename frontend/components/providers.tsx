"use client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useEffect, useState, type ReactNode } from "react";
import { Toaster } from "sonner";
import { supabase } from "@/lib/auth";
import { useWorkspace } from "@/lib/api";

export function Providers({ children }: { children: ReactNode }) {
  const [client] = useState(() => new QueryClient({ defaultOptions: { queries: { staleTime: 20_000, retry: false } } }));
  const theme = useWorkspace(s => s.theme);
  useEffect(() => {
    const saved = localStorage.getItem("theme") === "light" ? "light" : "dark";
    document.documentElement.dataset.theme = saved;
    useWorkspace.setState({ theme: saved });
    const listener = supabase?.auth.onAuthStateChange((event) => {
      if (event === "SIGNED_IN" || event === "SIGNED_OUT") {
        void client.cancelQueries({ predicate: q => q.queryKey[0] !== "public" }).then(() =>
          client.resetQueries({ predicate: q => q.queryKey[0] !== "public" }));
      }
    });
    return () => listener?.data.subscription.unsubscribe();
  }, [client]);
  return <QueryClientProvider client={client}>{children}<Toaster theme={theme} richColors position="bottom-right" /></QueryClientProvider>;
}
