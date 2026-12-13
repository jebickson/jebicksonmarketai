import Link from "next/link";
import { Brand } from "./shell";

const pages = {
  about: { title: "About JebiTrade AI", sections: [
    ["A financial research workspace", "JebiTrade AI combines market snapshots, interactive charts, paper trading, portfolio analytics and strategy research. The project was built by Jebickson."],
    ["Paper accounting", "Each account starts with ₹100,000 in virtual capital. Demo workspaces include sample positions and transactions. Portfolio and execution marks use deterministic simulated instruments in INR."],
  ] },
  help: { title: "Help and documentation", sections: [
    ["Place a paper trade", "Open Paper trading, choose an eligible asset and enter a side, quantity and order type. Conditional orders use an INR trigger. Use Refresh executions to process pending work when scheduled monitoring is disabled."],
    ["Read market data labels", "Simulated values come from a deterministic model. Historical data represents completed provider bars. Delayed data is a cached or entitlement-dependent provider snapshot. The live label is reserved for recent entitled stream trades. An em dash indicates a missing metric."],
    ["Research and reports", "Open Backtesting to test a strategy against the next session’s opening fills. Open Reports to download CSV or PDF or print a report. The API documentation is available from the backend at /docs."],
    ["Account access", "Email accounts require Supabase configuration. Use the confirmation email before signing in. Demo sessions are separate browser sessions and expire after two days."],
  ] },
  privacy: { title: "Privacy", sections: [
    ["Account data", "When Supabase authentication is enabled, your email is used for account verification and delivery. The application stores profile information and simulated account activity associated with your account ID."],
    ["Demo sessions", "Your browser stores an anonymous demo session token and the display theme. Demo data expires with the session token. Saved demo orders and analytics are scoped to that session."],
    ["Third-party services", "Market data providers receive asset symbol queries. External news links open the publisher’s site. Hosting providers may retain operational logs according to their policies."],
  ] },
  terms: { title: "Terms and risk disclosure", sections: [
    ["Educational use", "JebiTrade AI is a research and paper-trading application. Orders and balances are simulated. Market information and analytics are provided for educational use."],
    ["Data and model limitations", "Quotes can be stale, delayed or simulated. Models use limited observations, and their results may differ from actual outcomes. Historical performance does not guarantee future results."],
    ["Trading risk", "Real investing can result in losses. Simulated execution omits material features of real markets, including liquidity, taxes and market impact. Independently verify information before making financial decisions."],
  ] },
} as const;

export type InfoPage = keyof typeof pages;
export const infoPages = Object.keys(pages);
export function Information({ page }: { page: InfoPage }) {
  const { title, sections } = pages[page];
  return <main className="landing"><header className="landing-nav"><Brand /><Link className="button button-outline" href="/dashboard">Open dashboard</Link></header>
    <article className="workspace prose-content"><h1>{title}</h1>{sections.map(([heading, text]) => <section className="stack" key={heading}><h2>{heading}</h2><p>{text}</p></section>)}
      <footer className="toolbar"><Link href="/about">About</Link><Link href="/help">Help</Link><Link href="/privacy">Privacy</Link><Link href="/terms">Terms</Link><a href="https://jebickson.vercel.app">Developer portfolio</a><a href="https://github.com/jebickson">GitHub</a></footer>
    </article>
  </main>;
}
