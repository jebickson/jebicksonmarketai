import { notFound } from "next/navigation";
import { AssetPage } from "@/components/market-pages";
export default async function Page({ params }: { params: Promise<{ symbol: string }> }) {
  const symbol = (await params).symbol.toUpperCase();
  if (!/^[A-Z0-9]{1,24}$/.test(symbol)) notFound();
  return <AssetPage symbol={symbol} />;
}
