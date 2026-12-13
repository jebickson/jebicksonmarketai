import type { Metadata } from "next";
import { Providers } from "@/components/providers";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "JebiTrade AI", template: "%s | JebiTrade AI" },
  description: "Financial research, portfolio analytics and an INR paper-trading terminal by Jebickson."
};
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en" data-theme="dark" suppressHydrationWarning><body><Providers>{children}</Providers></body></html>;
}
