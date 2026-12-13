import Link from "next/link";
import { Activity, ArrowRight, CandlestickChart, FlaskConical } from "lucide-react";
import { Brand, QuoteStrip } from "@/components/shell";
import { ChartCard } from "@/components/chart-card";

export default function LandingPage() {
  return <main className="landing">
    <header className="landing-nav"><Brand /><nav className="toolbar" aria-label="Landing"><Link href="/about" className="button button-ghost">About</Link><Link href="/login" className="button button-outline">Sign in</Link><Link href="/dashboard" className="button button-primary">Open terminal <ArrowRight size={16} /></Link></nav></header>
    <QuoteStrip />
    <div className="hero"><div className="hero-copy">
      <p className="eyebrow">RESEARCH · ANALYTICS · PAPER TRADING</p>
      <h1>Study the market.<br />Practice the trade.</h1>
      <p>Explore equities, currencies and digital assets. Test strategies against historical data and run an INR paper portfolio with ₹100,000 in virtual starting capital.</p>
      <div className="toolbar"><Link className="button button-primary" href="/dashboard">Explore the demo <ArrowRight size={16} /></Link><Link className="button button-outline" href="/register">Create an account</Link></div>
    </div><ChartCard symbol="NIFTY50" name="Nifty 50" landing /></div>
    <div className="landing-features grid-three">
      <section className="panel landing-feature"><Activity size={22} /><h2>Market research</h2><p>Compare instruments and inspect technical indicators with source labels on every dataset.</p></section>
      <section className="panel landing-feature"><CandlestickChart size={22} /><h2>Paper trading</h2><p>Place conditional orders, track executions and see your portfolio’s realized and unrealized P&amp;L.</p></section>
      <section className="panel landing-feature"><FlaskConical size={22} /><h2>Strategy and risk</h2><p>Backtest four strategies and evaluate experimental forecasts against a baseline.</p></section>
    </div>
    <footer className="landing-footer"><span>JebiTrade AI · Jebickson</span><nav className="toolbar" aria-label="Resources"><Link href="/help">Help</Link><Link href="/privacy">Privacy</Link><Link href="/terms">Terms and risk</Link><a href="https://jebickson.vercel.app">Portfolio</a><a href="https://github.com/jebickson">GitHub</a></nav></footer>
  </main>;
}
